"""Seeded random audit with optional public-page recovery; never promotes recipes."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.data_audit import VERSION, audit_local, exact_servings, extract_source, parse_ingredient

AGENT = "MealPlanCourseDataAudit/1.0"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sample_records(path, size, seed):
    import pyarrow.parquet as pq
    rng, sample, count = random.Random(seed), [], 0
    counts = Counter()
    for batch in pq.ParquetFile(path).iter_batches(batch_size=2048):
        for record in batch.to_pylist():
            count += 1
            counts.update(record["quality_flags"])
            if len(sample) < size:
                sample.append(record)
            else:
                position = rng.randrange(count)
                if position < size:
                    sample[position] = record
    return sorted(sample, key=lambda r: r["source_recipe_id"]), count, counts


def read_url(url):
    if urlparse(url).hostname != "www.food.com":
        raise ValueError("Only public www.food.com URLs are supported")
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=15) as response:
        final = response.geturl()
        if urlparse(final).hostname != "www.food.com":
            raise ValueError("Unexpected redirect host")
        body = response.read(4_000_001)
        if len(body) > 4_000_000:
            raise ValueError("Response exceeds audit size limit")
        return body.decode("utf-8", "replace"), final, response.status


def fetch_source(record, cache, robots):
    key = record["source_recipe_id"]
    destination = cache / f"{key}.json"
    if destination.exists():
        saved = json.loads(destination.read_text())
        if saved["requested_url"] != record["source_url"]:
            raise ValueError("Cached source URL differs from selected record")
        # Recompute derived fields from cached original strings when rules change.
        if saved["status"] == "source_ingredient_lines_recovered":
            saved["parsed_ingredients"] = [parse_ingredient(x) for x in saved["ingredient_lines"]]
            saved["all_lines_explicit_mass"] = all(x["grams"] is not None for x in saved["parsed_ingredients"])
            saved["exact_servings"] = exact_servings(saved.get("yield_raw"))
            destination.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n")
        return saved
    result = {"requested_url": record["source_url"], "checked_at_utc": datetime.now(timezone.utc).isoformat()}
    if not robots.can_fetch(AGENT, record["source_url"]):
        result["status"] = "robots_disallowed"
    else:
        try:
            body, final, status = read_url(record["source_url"])
            result.update(extract_source(body, record, final))
            result.update(final_url=final, http_status=status, page_sha256=hashlib.sha256(body.encode()).hexdigest())
        except HTTPError as exc:
            result.update(status="source_unavailable", http_status=exc.code)
        except Exception as exc:
            result.update(status="source_unavailable", error_type=type(exc).__name__)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/foodcom/recipes_lunch.parquet")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--sample-size", type=int, default=200)
    parser.add_argument("--seed", type=int, default=6120)
    parser.add_argument("--fetch-sources", action="store_true")
    args = parser.parse_args()
    if args.sample_size < 1:
        parser.error("sample-size must be positive")
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    expected = {"audit_version": VERSION, "input_sha256": sha256(args.input),
                "sample_size_requested": args.sample_size, "seed": args.seed}
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != expected:
        parser.error("Output folder belongs to a different sample/input/version; choose a new folder")
    manifest_path.write_text(json.dumps(expected, indent=2) + "\n")
    sample, population, flags = sample_records(args.input, args.sample_size, args.seed)
    (out / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n")
    print(f"Selected {len(sample)} random records from {population}; seed={args.seed}", flush=True)
    sources = {}
    if args.fetch_sources:
        cache = out / "source-cache"
        cache.mkdir(exist_ok=True)
        # Stop if robots cannot be checked; do not bypass source restrictions.
        robots_body, _, _ = read_url("https://www.food.com/robots.txt")
        (out / "robots.txt").write_text(robots_body)
        robots = RobotFileParser()
        robots.parse(robots_body.splitlines())
        # Two polite workers; cached records are resumable without new requests.
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(fetch_source, r, cache, robots): r["recipe_id"] for r in sample}
            for i, future in enumerate(as_completed(jobs), 1):
                sources[jobs[future]] = future.result()
                if i % 20 == 0 or i == len(sample):
                    print(f"Source checks: {i}/{len(sample)}", flush=True)
                time.sleep(0.05)
    results = []
    for record in sample:
        local = audit_local(record)
        source = sources.get(record["recipe_id"], {"status": "not_checked"})
        recovered = source["status"] == "source_ingredient_lines_recovered"
        if local["retrieval_gate"] == "exclude_explicit_non_meal":
            disposition = "exclude_from_standalone_lunch"
        elif recovered:
            disposition = "source_recovered_needs_standardization"
        else:
            disposition = "source_unresolved_needs_review"
        results.append({"recipe_id": record["recipe_id"], "title": record["title"],
                        "category": record["category"], "local": local, "source": source,
                        "disposition": disposition, "precise_calculation_ready": False})
    recovered = [r for r in results if r["source"]["status"] == "source_ingredient_lines_recovered"]
    summary = {
        **expected, "population": population, "sample_size_actual": len(sample),
        "sampling": "simple random sample without replacement (seeded reservoir); not human annotated",
        "population_flags": dict(flags),
        "sample_flags": dict(Counter(f for r in results for f in r["local"]["flags"])),
        "source_statuses": dict(Counter(r["source"]["status"] for r in results)),
        "dispositions": dict(Counter(r["disposition"] for r in results)),
        "recovered_with_exact_servings": sum(r["source"]["exact_servings"] is not None for r in recovered),
        "recovered_with_changed_ingredient_count": sum(r["source"]["ingredient_count_changed"] for r in recovered),
        "recovered_all_lines_mass": sum(r["source"]["all_lines_explicit_mass"] for r in recovered),
        "ingredient_line_kinds": dict(Counter(p["kind"] for r in recovered for p in r["source"]["parsed_ingredients"])),
        "human_reviewed": 0, "promoted_to_quantified_catalog": 0,
        "limitations": ["Source recovery is not accuracy certification or nutrition mapping.",
                        "No units, densities, serving counts, raw/cooked basis or USDA identities are guessed.",
                        "Source unavailable is unresolved, not invalid; heuristic omissions can be false positives.",
                        "No estimate of final accurate recipe count is justified without human review."]}
    (out / "audit-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    (out / "audit-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    # Source-backed review candidates with ingredient lines kept together, not
    # zipped onto the snapshot's incomplete ingredient-name arrays.
    import pyarrow as pa
    import pyarrow.parquet as pq
    candidate_schema = pa.schema([
        ("recipe_id", pa.string()), ("title", pa.string()),
        ("source_url", pa.string()), ("checked_at_utc", pa.string()),
        ("ingredient_lines", pa.list_(pa.string())), ("yield_raw_json", pa.string()),
        ("exact_servings", pa.string()), ("source_nutrition_json", pa.string()),
        ("disposition", pa.string()), ("human_review_status", pa.string()),
        ("precise_calculation_ready", pa.bool_()),
    ])
    candidates = [{"recipe_id": r["recipe_id"], "title": r["title"],
                   "source_url": r["source"]["final_url"],
                   "checked_at_utc": r["source"]["checked_at_utc"],
                   "ingredient_lines": r["source"]["ingredient_lines"],
                   "yield_raw_json": json.dumps(r["source"]["yield_raw"], ensure_ascii=False),
                   "exact_servings": r["source"]["exact_servings"],
                   "source_nutrition_json": json.dumps(r["source"]["nutrition_raw"], ensure_ascii=False),
                   "disposition": r["disposition"], "human_review_status": "not_reviewed",
                   "precise_calculation_ready": False}
                  for r in recovered if r["disposition"] != "exclude_from_standalone_lunch"]
    pq.write_table(pa.Table.from_pylist(candidates, schema=candidate_schema), out / "source-recovered-candidates.parquet", compression="zstd")
    # A review worksheet, not invented manual labels.
    import csv
    with (out / "review-worksheet.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["recipe_id", "title", "source_url", "automated_disposition", "human_decision", "ingredients_complete", "quantities_units_verified", "servings_verified", "raw_cooked_basis", "usda_mapping_verified", "notes"])
        for r in results:
            writer.writerow([r["recipe_id"], r["title"], r["source"]["requested_url"] if "requested_url" in r["source"] else "", r["disposition"], *([""] * 7)])
    lines = ["# 菜谱数据抽样审查", "", f"总体：{population:,} 条午餐候选；固定种子 {args.seed} 随机抽样 {len(sample)} 条。", "",
             "这是自动结构审查与原页面字段恢复，不是人工准确性评测。", "", "## 原页面检查", ""]
    labels = {"source_ingredient_lines_recovered": "已恢复来源食材用量原文", "source_unavailable": "原页面不可用，保留待处理",
              "source_recovered_needs_standardization": "来源已恢复，进入标准化候选队列",
              "exclude_from_standalone_lunch": "标题规则判为调味料或腌料，暂不作为独立午餐候选",
              "source_unresolved_needs_review": "来源问题尚未解决"}
    lines += [f"- {labels.get(k, k)}：{v}" for k, v in summary["source_statuses"].items()]
    lines += ["", f"- 恢复后有明确份数：{summary['recovered_with_exact_servings']}",
              f"- 来源食材行数与下载文件不同：{summary['recovered_with_changed_ingredient_count']}",
              f"- 所有食材行均可直接解析质量单位：{summary['recovered_all_lines_mass']}",
              "- 人工核验：0；进入正式数量库：0。", "", "## 自动分流", ""]
    lines += [f"- {labels.get(k, k)}：{v}" for k, v in summary["dispositions"].items()]
    lines += ["", "## 午餐总体字段问题（全量扫描，问题可重叠）", "", "| 问题 | 条数 |", "|---|---:|"]
    flag_labels = {"quantity_ingredient_count_mismatch": "食材与数量列表长度不同", "quantity_value_missing": "原始数量缺失",
                   "servings_missing": "份数缺失", "quantity_units_not_available": "当前下载文件没有可用单位",
                   "nutrition_basis_not_verified": "营养份量口径尚未验证"}
    lines += [f"| {label} | {flags.get(key, 0):,} |" for key, label in flag_labels.items()]
    lines += ["", "## 样本中恢复后的食材行", "", "| 类型 | 行数 |", "|---|---:|"]
    kind_labels = {"mass": "可直接解析质量单位", "volume": "杯、勺等体积单位，需要食材特定换算依据",
                   "count_or_package_needs_weight": "个数或包装，需要单件重量或包装净重",
                   "range": "范围用量，不能擅自选取数值", "qualified_quantity_needs_review": "替代、可选、括号规格或额外用量，需检查",
                   "unparsed": "尚未解析", "unicode_fraction_needs_review": "Unicode 分数，需检查"}
    lines += [f"| {kind_labels.get(k, k)} | {v} |" for k, v in summary["ingredient_line_kinds"].items()]
    lines += ["", "## 结论边界", "", "原页面补回用量不代表已经得到克数：杯、勺、个、包装、范围和可选食材都需要继续核对。份数不明确时不从营养或总重量倒推。", "", "当前不能据此推算最终准确菜谱总数。请在 review-worksheet.csv 完成人工核验，再统计可用率；所有结果保存在独立审查目录，不替换现有食谱或索引。"]
    (out / "audit-report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
