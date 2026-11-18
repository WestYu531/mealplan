#!/usr/bin/env python3
"""Find recipes from an explicit ingredient list (English or listed Chinese aliases)."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.retrieval import check_index, load_aliases, open_index, parse_ingredients, search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ingredients", required=True, help='Comma-separated names, e.g. "chicken breast, broccoli, egg"')
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--max-minutes", type=float)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/foodcom/recipes_lunch.parquet")
    parser.add_argument("--index", type=Path, default=ROOT / "indexes/recipes.sqlite")
    parser.add_argument("--json", action="store_true", help="Print structured output instead of readable output")
    args = parser.parse_args()
    try:
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        connection = open_index(args.index)
        try:
            check_index(connection, args.input, aliases)
            result = search(connection, parse_ingredients(args.ingredients, aliases), aliases,
                            args.top_k, args.max_minutes)
        finally:
            connection.close()
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Search failed: {exc}\nIf the index is missing, run: python scripts/build_recipe_index.py", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print("查询食材：" + ", ".join(result["query_ingredients"]))
    if result["unrecognized_ingredients"]:
        print("以下名称未在索引中匹配到，请检查名称或补充别名：" + ", ".join(result["unrecognized_ingredients"]))
    print("按匹配食材种类数优先、缺少种类数次之排序。常用调料也计入缺少食材。")
    print("当前仅匹配食材种类，未检查用量与过敏安全；做法保留数据原文。")
    print("缺少清单依据来源食材表，步骤可能另含配料；来源时间未核验，可能漏算等待时间。")
    if not result["results"]:
        print("没有找到符合条件的食谱。可以调整食材名称或放宽时间限制。")
    for index, record in enumerate(result["results"], 1):
        print(f"\n{index}. {record['title']} [{record['recipe_id']}]")
        minutes = record["total_minutes"]
        print(f"总时间（来源）：{str(minutes) + ' 分钟' if minutes is not None else '未知'}；份数（来源）：{record['servings'] or '未知'}")
        print("匹配到的食材：" + ", ".join(record["matched_ingredients"]))
        print("还缺的食材：" + (", ".join(record["missing_ingredients"]) or "无（仅按名称匹配）"))
        print("本菜未用到的已有食材：" + (", ".join(record["unused_query_ingredients"]) or "无"))
        print("做法：")
        for step, instruction in enumerate(record["instructions"], 1):
            print(f"  {step}. {instruction}")
        print("来源链接（按编号构造，未逐条核验）：" + record["source_url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
