#!/usr/bin/env python3
"""Offline acceptance on real recipes, with explicit gold intents (no LLM calls)."""
import argparse
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.conversation import handle_intent, new_state
from meal_agent.intent import empty_intent
from meal_agent.menu_quality import POLICY_VERSION, dish_family, non_meal_reason, possible_unlisted_ingredients
from meal_agent.planning import plan_lunches
from meal_agent.retrieval import canonical, check_index, load_aliases, open_index


def verify_invariants(plan, aliases):
    if plan is None:
        return
    assert len(plan["meals"]) == plan["planned_days"]
    assert len({meal["recipe_id"] for meal in plan["meals"]}) == len(plan["meals"])
    expected = {}
    inventory = set(plan["inventory_ingredients"])
    for meal in sorted(plan["meals"], key=lambda item: item["day"]):
        if plan["max_minutes"] is not None:
            assert meal["total_minutes"] is not None and meal["total_minutes"] <= plan["max_minutes"]
            assert meal.get("instruction_time_floor", 0) <= plan["max_minutes"]
        assert non_meal_reason(meal) is None
        for ingredient in {canonical(x, aliases) for x in meal["ingredient_names"]} - inventory:
            expected.setdefault(ingredient, []).append(meal["day"])
    assert {item["ingredient"]: item["needed_on_days"] for item in plan["shopping_list"]} == expected
    assert all(item["quantity"] is None and item["unit"] is None for item in plan["shopping_list"])


def metrics(plan):
    families = [dish_family(meal) for meal in plan["meals"]]
    known = [family for family in families if family != "unknown"]
    return {"planned_days": plan["planned_days"], "shopping_types": len(plan["shopping_list"]),
            "repeated_known_family_count": len(known) - len(set(known)),
            "explicit_non_meal_titles": sum(bool(non_meal_reason(meal)) for meal in plan["meals"]),
            "possible_omission_recipes": sum(bool(possible_unlisted_ingredients(meal)) for meal in plan["meals"]),
            "titles": [meal["title"] for meal in plan["meals"]]}


def evaluate(connection, aliases, cases):
    results = []
    base = plan_lunches(connection, ["chicken breast", "broccoli", "egg"], aliases, 3, 30)
    for case in cases:
        state = new_state()
        if case.get("base"):
            state["plan"] = copy.deepcopy(base)
        turns, passed = [], True
        for turn in case["turns"]:
            previous = copy.deepcopy(state)
            try:
                parsed = {**empty_intent(), **turn["intent"]}
                outcome = handle_intent(connection, state, parsed, aliases)
                state = outcome["state"]
                assert outcome["status"] == turn["expect"], f"expected {turn['expect']}, got {outcome['status']}"
                if turn.get("expect_filled"):
                    assert state["plan"]["planned_days"] == state["plan"]["requested_days"]
                if not outcome["plan_changed"]:
                    assert state["plan"] == previous["plan"]
                if outcome["status"] == "replaced":
                    day = parsed["replace_day"] or previous["pending"]["day"]
                    assert [m for m in state["plan"]["meals"] if m["day"] != day] == [m for m in previous["plan"]["meals"] if m["day"] != day]
                verify_invariants(state["plan"], aliases)
                turns.append({"text": turn["text"], "expected": turn["expect"], "actual": outcome["status"], "passed": True})
            except Exception as exc:
                passed = False
                turns.append({"text": turn["text"], "expected": turn["expect"], "passed": False,
                              "error": type(exc).__name__ + ": " + str(exc)})
                break
        results.append({"case_id": case["id"], "passed": passed, "turns": turns})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--baseline", type=Path, help="Optional pre-fix snapshot, not a held-out benchmark")
    args = parser.parse_args()
    destination = args.output_dir or ROOT / "data/processed/evaluation" / datetime.now().strftime("%Y%m%d-%H%M%S")
    if destination.exists():
        parser.error("Choose a new output directory; existing reports are not overwritten")
    source = ROOT / "config/acceptance_cases.json"
    spec = json.loads(source.read_text())
    aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
    connection = open_index(ROOT / "indexes/recipes.sqlite")
    started = time.perf_counter()
    try:
        check_index(connection, ROOT / "data/processed/foodcom/recipes_lunch.parquet", aliases)
        results = evaluate(connection, aliases, spec["cases"])
        comparisons = []
        if args.baseline:
            for case in json.loads(args.baseline.read_text()):
                plan = plan_lunches(connection, case["ingredients"], aliases, case["days"], case["max_minutes"])
                verify_invariants(plan, aliases)
                comparisons.append({"case_id": case["case_id"], "before": metrics(case["plan"]), "after": metrics(plan)})
    finally:
        connection.close()
    report = {"scope": spec["scope"], "policy": POLICY_VERSION, "live_model_calls": 0,
              "passed_cases": sum(item["passed"] for item in results), "total_cases": len(results),
              "seconds": round(time.perf_counter()-started, 3),
              "case_file_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "cases": results, "development_snapshot_comparison": comparisons,
              "human_meal_quality_review": "pending; automated rules do not certify complete lunches"}
    lines = ["# MealPlan 首轮自动验收", "",
             f"规则版本：{POLICY_VERSION}；通过 {report['passed_cases']}/{report['total_cases']} 个案例；真实模型调用：0。", "",
             "输入采用人工编写的结构化意图，数据来自真实食谱库。这不是自然语言识别准确率，也不是独立留出集上的质量评测。", "",
             "| 案例 | 结果 | 测试输入 |", "| --- | --- | --- |"]
    for item in results:
        lines.append(f"| {item['case_id']} | {'通过' if item['passed'] else '失败'} | " + "；".join(turn["text"] for turn in item["turns"]) + " |")
    if comparisons:
        lines += ["", "## 开发案例前后对比", "", "这些输入参与了问题发现与修正，不能作为泛化能力证明。", "",
                  "| 案例 | 补购种类 前→后 | 已识别菜型重复 前→后 | 安排天数 前→后 |", "| --- | --- | --- | --- |"]
        for item in comparisons:
            a, b = item["before"], item["after"]
            lines.append(f"| {item['case_id']} | {a['shopping_types']} → {b['shopping_types']} | {a['repeated_known_family_count']} → {b['repeated_known_family_count']} | {a['planned_days']} → {b['planned_days']} |")
    lines += ["", "人工检查仍待完成：完整午餐与口味、源食材表漏项、实际用时、份量、跨天实际可操作性。不要只凭补购变少就认定菜单更好。", ""]
    destination.mkdir(parents=True)
    (destination / "acceptance-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (destination / "acceptance-report.md").write_text("\n".join(lines))
    print(json.dumps({"passed": report["passed_cases"], "total": report["total_cases"], "output": str(destination)}, ensure_ascii=False))
    return 0 if report["passed_cases"] == report["total_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
