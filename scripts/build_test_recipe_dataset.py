"""Build the 40-dish test library without replacing the live recipe catalog."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.recipe_dataset import compile_dataset, inventory_balance


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_inputs(root):
    config = root / "config/test_recipes_v1"
    spec = json.loads((config / "recipes.json").read_text())
    food_specs = json.loads((config / "foods.json").read_text())
    sources = json.loads((config / "sources.json").read_text())
    references, archives = {}, {}
    for name, path, key in [
        ("foundation", root / "data/raw/diet-data-check/usda_sample.zip", "FoundationFoods"),
        ("sr_legacy", root / "data/raw/diet-data-check/usda_sr_legacy_2018_04.zip", "SRLegacyFoods"),
    ]:
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.endswith(".json"))
            rows = json.loads(archive.read(member))[key]
        archives[name] = {"filename": path.name, "member": member, "sha256": sha256(path)}
        references.update({(name, row["fdcId"]): row for row in rows})
    snapshots = {s["key"]: (root / "data/raw/test-recipes-v1/howtocook" / s["local_file"]).read_text()
                 for s in sources["sources"]}
    return spec, food_specs, sources, references, snapshots, archives


def verify_cases(dataset, cases):
    results = []
    for case in cases:
        balance = inventory_balance(dataset, case["selections"], case["inventory_g"])
        by_id = {row["ingredient"]: row for row in balance}
        errors = []
        for key, expected in case["expected_rows"].items():
            for field, value in expected.items():
                if key not in by_id or Decimal(by_id[key][field]) != Decimal(value):
                    errors.append(f"{key}.{field}")
        if "expected_ingredient_keys" in case and set(by_id) != set(case["expected_ingredient_keys"]):
            errors.append("ingredient_keys")
        results.append({"id": case["id"], "passed": not errors, "mismatches": errors, "balance": balance})
    if not all(r["passed"] for r in results):
        raise ValueError("Independent accounting cases failed")
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", type=Path, default=ROOT / "data/processed/test-recipes-v1")
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    out = args.output_dir
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        p.error("Dataset exists; choose another output folder or explicitly --overwrite")
    spec, food_specs, sources, references, snapshots, archives = load_inputs(ROOT)
    dataset = compile_dataset(spec, food_specs, sources, references, snapshots)
    config = ROOT / "config/test_recipes_v1"
    cases = json.loads((config / "quantity_cases.json").read_text())["cases"]
    case_results = verify_cases(dataset, cases)
    coverage = {
        "recipe_count": len(dataset["recipes"]), "food_count": len(dataset["foods"]),
        "group_counts": dict(Counter(r["group"] for r in dataset["recipes"])),
        "role_counts": dict(Counter(r["role"] for r in dataset["recipes"])),
        "fish_species_recipe_counts": {k: sum(k in r["ingredients_g"] for r in dataset["recipes"] if r["group"] == "fish") for k in ["salmon", "cod"]},
        "project_adapted_recipes": 40, "unmodified_original_recipes": 0,
        "reference_source_snapshots": len(sources["sources"]),
        "source_snapshot_hash_checks_passed": True, "all_macro_profiles_present": True,
        "all_ingredients_have_explicit_grams": True,
        "independent_accounting_cases_passed": len(case_results),
        "kitchen_tested_recipes": 0, "dietitian_reviewed_recipes": 0,
        "complete_lunch_recipes": 0, "held_out_model_accuracy_evaluation": False,
        "live_catalog_replaced": False,
    }
    manifest = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "dataset_sha256": dataset["dataset_sha256"], "food_archives": archives,
                "config_sha256": {f.name: sha256(f) for f in sorted(config.glob("*.json"))},
                "builder_sha256": sha256(Path(__file__)),
                "calculation_module_sha256": sha256(ROOT / "src/meal_agent/recipe_dataset.py"),
                "source_commit": sources["commit"],
                "nutrition_documentation": "https://fdc.nal.usda.gov/Foundation_Foods_Documentation/"}
    labels = {"chicken": "鸡肉", "pork": "猪肉", "beef": "牛肉", "lamb": "羊肉", "duck": "鸭肉", "fish": "鱼类", "shrimp": "虾类", "vegetable": "蔬菜"}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".build-40-", dir=out) as temp:
        stage = Path(temp)
        dump(stage / "dataset.json", dataset)
        dump(stage / "recipes.json", dataset["recipes"])
        dump(stage / "foods.json", dataset["foods"])
        dump(stage / "coverage.json", coverage)
        dump(stage / "manifest.json", manifest)
        dump(stage / "quantity-case-results.json", case_results)
        with (stage / "recipes.csv").open("w", encoding="utf-8-sig", newline="") as f:
            fields = ["id", "title", "category", "role", "servings", "energy_kcal", "protein_g", "fat_g", "carbohydrate_g", "allergens", "source_url", "quantity_origin", "review_status"]
            writer = csv.DictWriter(f, fields)
            writer.writeheader()
            for r in dataset["recipes"]:
                writer.writerow({"id": r["id"], "title": r["title"], "category": labels[r["group"]], "role": r["role"], "servings": 1,
                                 **r["nutrition_per_base_serving"], "allergens": ";".join(r["declared_allergens"]),
                                 "source_url": r["reference"]["url"], "quantity_origin": r["quantity_origin"], "review_status": r["review_status"]})
        with (stage / "ingredients.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["recipe_id", "ingredient_id", "label", "grams", "state", "weight_basis", "fdc_id", "nutrient_source_url", "quantity_origin"])
            for r in dataset["recipes"]:
                for key, grams in r["ingredients_g"].items():
                    food = dataset["foods"][key]
                    writer.writerow([r["id"], key, food["label"], grams, food["state"], food["weight_basis"], food["fdc_id"], food["source_url"], r["quantity_origin"]])
        lines = ["# 40道项目测试菜谱", "", "这40道均为用户授权的项目测试改编配方。来源食谱提供参考，表中克数和简化做法由项目明确指定，不是从原配方恢复出的数值。", "",
                 "用途：验证食材解析、份量缩放、营养算术、库存及采购克数。不是独立模型准确率测试集，也不代表已通过厨房实测或营养师审核。", "",
                 "共34道蛋白质菜、6道蔬菜配菜；它们均不是单独认证的完整午餐，需要另外组合主食及适当配菜。", "",
                 "营养按所选USDA食物的生/干/原包装可食输入重量计算，包括所有列出的油、黄油和酱汁。未校正烹饪损失、吸油量、剩余料汁或熟食重量。来源网页的预估热量不采用。", "",
                 "## 目录", "", "| 编号 | 菜名 | 类别 | 能量估算 kcal/份 | 蛋白质估算 g/份 |", "|---|---|---|---:|---:|"]
        for r in dataset["recipes"]:
            n = r["nutrition_per_base_serving"]
            lines.append(f"| {r['id']} | {r['title']} | {labels[r['group']]} | {Decimal(n['energy_kcal']):.1f} | {Decimal(n['protein_g']):.1f} |")
        for r in dataset["recipes"]:
            lines += ["", f"## {r['id']} {r['title']}", "", "份数：1份菜。角色：" + ("蔬菜配菜" if r["role"] == "vegetable_side" else "蛋白质菜，另配主食及适当蔬菜") + "。", "",
                      "| 食材（指定状态） | 输入克数 |", "|---|---:|"]
            lines += [f"| {dataset['foods'][k]['label']} | {v} |" for k, v in r["ingredients_g"].items()]
            lines += ["", "过程水：" + r["process_water_g"] + "g；不是采购项或熟食产量，蒸锅水另备，煮制缺水时补饮用水。", "", "改编说明："]
            lines += ["- " + note for note in r["adaptation_notes"]]
            lines += ["", "项目简化做法："] + [f"{i}. {s['text']}" for i, s in enumerate(r["steps"], 1)]
            n = r["nutrition_per_base_serving"]
            lines += ["", f"输入营养估算：{Decimal(n['energy_kcal']):.1f} kcal；蛋白质{Decimal(n['protein_g']):.1f}g；脂肪{Decimal(n['fat_g']):.1f}g；碳水{Decimal(n['carbohydrate_g']):.1f}g。",
                      "", "食材已声明过敏原：" + ("、".join(r["declared_allergens"]) or "此配方未列出主要过敏原；不等于无交叉接触风险认证") + "。",
                      "", f"[参考原配方：{r['reference']['key']}]({r['reference']['url']})；原文快照校验值：`{r['reference']['sha256']}`。"]
        (stage / "菜谱目录与配方.md").write_text("\n".join(lines) + "\n")
        (stage / "数据说明.md").write_text("# 测试菜谱数据说明\n\n已按约定建立40道：鸡6、猪6、牛6、羊3、鸭3、鱼6、虾4、蔬菜6；不含火鸡。三文鱼与鳕鱼各3道。\n\n全部为项目改编测试配方，不是40道原方逐字复刻。39份HowToCook原文固定在同一提交版本并校验，46种USDA食材有明确状态与营养字段。用量是项目指定的测试克数，不是来源中的缺失用量猜测。\n\n文件：dataset.json为完整机器数据；recipes.json与foods.json为分表；recipes.csv和ingredients.csv可用表格软件查看；菜谱目录与配方.md为中文可读版本；coverage.json为覆盖统计；manifest.json为来源与版本校验信息；quantity-case-results.json为8个独立算术案例的验证结果。\n\n仍有边界：未厨房实测、未营养师审核；非独立NLP准确率评测；菜谱不是完整午餐；未实现生熟产率、保存期或复热日程。此数据单独保存，没有替换网页当前的10道原型库。\n\n重建方法见项目docs/test-recipe-dataset.md。\n")
        for file in stage.iterdir():
            os.replace(file, out / file.name)
    print(json.dumps({"output": str(out), "dataset_sha256": dataset["dataset_sha256"], **coverage}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
