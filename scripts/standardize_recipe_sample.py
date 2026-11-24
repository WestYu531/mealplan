"""Build a food reference index and a gated, source-backed recipe review batch."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.source_standardization import build_aliases, nutrient_profile, standardize_recipe


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def load_foods(paths):
    foods, sources = {}, {}
    for name, path, root_key in paths:
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.endswith(".json"))
            rows = json.loads(archive.read(member))[root_key]
        sources[name] = {"filename": path.name, "member": member, "sha256": digest(path), "records": len(rows)}
        for food in rows:
            foods[(name, food["fdcId"])] = food
    return foods, sources


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit", type=Path, default=ROOT / "data/processed/source-audit/seed-6120-n200-v1/audit-results.json")
    p.add_argument("--mappings", type=Path, default=ROOT / "config/source_food_mappings.json")
    p.add_argument("--foundation", type=Path, default=ROOT / "data/raw/diet-data-check/usda_sample.zip")
    p.add_argument("--sr-legacy", type=Path, default=ROOT / "data/raw/diet-data-check/usda_sr_legacy_2018_04.zip")
    p.add_argument("--output-dir", type=Path, default=ROOT / "data/processed/source-standardization/batch-001")
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    out = args.output_dir
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        p.error("Output folder exists; choose a new folder or explicitly use --overwrite")
    out.mkdir(parents=True, exist_ok=True)
    foods, sources = load_foods([("foundation", args.foundation, "FoundationFoods"),
                                ("sr_legacy", args.sr_legacy, "SRLegacyFoods")])
    mappings = json.loads(args.mappings.read_text())
    aliases = build_aliases(mappings["rules"], foods)
    audit = json.loads(args.audit.read_text())
    candidates = [r for r in audit if r["disposition"] == "source_recovered_needs_standardization"]
    recipes = [standardize_recipe(r, aliases, foods) for r in candidates]
    all_lines = [i for r in recipes for i in r["ingredients"]]
    statuses = Counter(i["status"] for i in all_lines)
    roles = Counter(r["role"] for r in recipes)
    blockers = Counter(b for i in all_lines for b in i["blockers"])
    ranked = sorted((r for r in recipes if r["role"] == "meal_candidate_needs_review" and r["servings"]),
                    key=lambda r: (bool(r["title_ingredient_review_hints"]), -(r["resolved_ingredients"] / r["total_ingredients"]),
                                   r["total_ingredients"] - r["resolved_ingredients"], r["recipe_id"]))
    manifest = {"schema_version": "source-standardization-1", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "audit_sha256": digest(args.audit), "mappings_sha256": digest(args.mappings), "sources": sources,
                "mapping_engine_sha256": digest(ROOT / "src/meal_agent/source_standardization.py"),
                "recipe_records": len(recipes), "curated_food_references": len(mappings["rules"]),
                "ingredient_lines": len(all_lines), "ingredient_statuses": dict(statuses),
                "roles": dict(roles), "ingredient_blockers": dict(blockers),
                "title_ingredient_conflict_hints": sum(bool(r["title_ingredient_review_hints"]) for r in recipes),
                "fully_resolved_reference_recipes": sum(r["resolved_ingredients"] == r["total_ingredients"] for r in recipes),
                "production_ready": 0, "promoted_to_live_catalog": 0,
                "limitations": ["Reference portion weights are estimates, not kitchen measurements.",
                                "All ingredients must resolve before any complete recipe nutrition can be shown.",
                                "No recipe is promoted without edible-weight, completeness, preparation and suitability review.",
                                "Title classification is a review aid, not a human label."]}
    with tempfile.TemporaryDirectory(prefix=".standardize-", dir=out) as tmp:
        stage = Path(tmp)
        with sqlite3.connect(stage / "food-reference.sqlite") as db:
            db.execute("CREATE TABLE foods (fdc_id INTEGER PRIMARY KEY, source TEXT NOT NULL, description TEXT NOT NULL, per_100g_json TEXT NOT NULL, missing_macros_json TEXT NOT NULL, portions_json TEXT NOT NULL)")
            for (source, identifier), food in foods.items():
                profile = nutrient_profile(food)
                db.execute("INSERT INTO foods VALUES (?,?,?,?,?,?)", (identifier, source, food["description"],
                           json.dumps(profile["per_100g"]), json.dumps(profile["missing_macros"]), json.dumps(food.get("foodPortions", []))))
            db.execute("CREATE INDEX food_description ON foods(description)")
        dump(stage / "manifest.json", manifest)
        dump(stage / "standardized-recipes.json", recipes)
        dump(stage / "priority-review.json", ranked[:15])
        dump(stage / "curated-food-references.json", [
            {**r, **nutrient_profile(foods[(r["source"], r["fdc_id"])]),
             "source_url": f"https://fdc.nal.usda.gov/food-details/{r['fdc_id']}/nutrients",
             "portions": foods[(r["source"], r["fdc_id"])].get("foodPortions", [])}
            for r in mappings["rules"]])
        with (stage / "ingredient-review.csv").open("w", encoding="utf-8-sig", newline="") as f:
            fields = ["recipe_id", "title", "source_text", "status", "reference_description", "fdc_id", "grams_estimate", "blockers", "human_decision", "confirmed_edible_grams", "confirmed_food_id", "notes"]
            writer = csv.DictWriter(f, fields)
            writer.writeheader()
            for recipe in recipes:
                for line in recipe["ingredients"]:
                    writer.writerow({"recipe_id": recipe["recipe_id"], "title": recipe["title"],
                                     **{key: line.get(key, "") for key in fields[2:7]},
                                     "blockers": "; ".join(line["blockers"])})
        lines = ["# 第一批菜谱标准化结果", "", "此批次将来源食材逐项对应 USDA 记录；参考份量换算属于估算，不能当成厨房实测。", "",
                 f"- USDA 参考库：{len(foods):,} 条（Foundation {sources['foundation']['records']} 条；SR Legacy {sources['sr_legacy']['records']:,} 条）。",
                 f"- 已逐项配置的食物对应关系：{len(mappings['rules'])} 种。",
                 f"- 来源候选：{len(recipes)} 道；食材原文：{len(all_lines):,} 行。",
                 f"- 有食物专属换算依据和完整宏量营养字段：{statuses['reference_estimate_available']} 行。",
                 f"- 仍需解决：{statuses['unresolved']} 行。",
                 f"- 全部食材均得到参考估算的菜谱：{manifest['fully_resolved_reference_recipes']} 道。",
                 "- 加入演示正式数量库：0 道；现有数量库未修改。", "",
                 "## 午餐适用性初筛", "",
                 f"- 继续核验的餐食候选：{roles['meal_candidate_needs_review']} 道。",
                 f"- 标题提示可能是配菜、甜点、酱料等：{roles['component_or_non_lunch_needs_review']} 道。",
                 "- 标题规则可能误判，以上不是人工确认的完整午餐数。", "",
                 f"- 标题主要食材未出现在来源食材列表的复核提示：{manifest['title_ingredient_conflict_hints']} 道（不是自动补料依据）。", "",
                 "## 优先核验队列", "", "| 菜谱 | 已有参考估算/全部食材 | 仍需确认的食材原文 |", "|---|---:|---|"]
        for recipe in ranked[:15]:
            unresolved = [i["source_text"].replace("|", "/") for i in recipe["ingredients"] if i["status"] != "reference_estimate_available"]
            lines.append(f"| {recipe['title']} | {recipe['resolved_ingredients']}/{recipe['total_ingredients']} | {'；'.join(unresolved)} |")
        lines += ["", "## 尚未解决的问题", "", "| 问题 | 食材行数（问题可能重叠） |", "|---|---:|"]
        labels = {"food_identity_not_curated": "具体食物、品牌或配方还没有核对",
                  "matching_food_specific_portion_missing_or_ambiguous": "缺少与该食物及切法一致的份量重量",
                  "food_state_needs_specific_mapping": "生熟、罐装、烟熏或解冻状态需另选对应记录",
                  "alternative_optional_package_or_unbounded_amount": "有替代、可选、包装或适量表述",
                  "quantity_needs_review": "数量或单位需核实", "source_macros_missing": "来源缺少宏量营养字段"}
        lines += [f"| {labels.get(k, k)} | {v} |" for k, v in blockers.most_common()]
        lines += ["", "## 数据边界", "", "不将一罐的包装净重当成沥干重量，不将熟重当生重，不将带骨重量当可食重量，不给适量调味料编造克数，不把黄芥末替代 Dijon 芥末，不把未知植物油默认当橄榄油。", "", "单项有参考估算不等于整道菜可计算；只要仍有未解决食材，recipe_nutrition 就保持为空。生产准入字段始终为 false。", "", "下一步按 ingredient-review.csv 核对缺失项，补充明确的重量、商品标签或来源份量依据，再完成食谱和做法审查。", "", "官方依据：[USDA 下载页](https://fdc.nal.usda.gov/download-datasets/)；[USDA 份量与营养说明](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/)。"]
        (stage / "standardization-report.md").write_text("\n".join(lines) + "\n")
        for file in stage.iterdir():
            os.replace(file, out / file.name)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
