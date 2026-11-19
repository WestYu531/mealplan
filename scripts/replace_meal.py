#!/usr/bin/env python3
"""Replace one day of a saved plan and save a new version on success."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.planning import render_plan
from meal_agent.replacement import replace_lunch
from meal_agent.retrieval import check_index, load_aliases, open_index
from meal_agent.storage import save_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="Path to saved meal-plan.json")
    parser.add_argument("--day", type=int, required=True)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/foodcom/recipes_lunch.parquet")
    parser.add_argument("--index", type=Path, default=ROOT / "indexes/recipes.sqlite")
    parser.add_argument("--save-dir", type=Path, help="New directory; existing output is never overwritten")
    parser.add_argument("--json", action="store_true", help="Print the operation result including its plan")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        connection = open_index(args.index)
        try:
            check_index(connection, args.input, aliases)
            result = replace_lunch(connection, plan, args.day, aliases)
        finally:
            connection.close()
        if result["status"] == "replaced":
            destination = args.save_dir or ROOT / "data/processed/plans" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-revised")
            save_plan(result["plan"], destination)
            print(f"已保存新版本到：{destination.resolve()}", file=sys.stderr)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Replacement failed: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["message"])
        if result["status"] == "replaced":
            print(render_plan(result["plan"]))
    return 0 if result["status"] == "replaced" else 3


if __name__ == "__main__":
    raise SystemExit(main())
