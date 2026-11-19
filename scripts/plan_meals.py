#!/usr/bin/env python3
"""Create a local draft lunch menu and merged ingredient-type shopping list."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.planning import plan_lunches, render_plan
from meal_agent.retrieval import check_index, load_aliases, open_index, parse_ingredients
from meal_agent.storage import save_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ingredients", required=True)
    parser.add_argument("--days", type=int, default=3)
    parser.add_argument("--max-minutes", type=float)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/foodcom/recipes_lunch.parquet")
    parser.add_argument("--index", type=Path, default=ROOT / "indexes/recipes.sqlite")
    parser.add_argument("--save-dir", type=Path, help="New directory for JSON and readable Markdown")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of readable Markdown")
    args = parser.parse_args()
    try:
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        connection = open_index(args.index)
        try:
            check_index(connection, args.input, aliases)
            plan = plan_lunches(connection, parse_ingredients(args.ingredients, aliases), aliases,
                                days=args.days, max_minutes=args.max_minutes)
        finally:
            connection.close()
        destination = args.save_dir or ROOT / "data/processed/plans" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        save_plan(plan, destination)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Planning failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2) if args.json else render_plan(plan))
    print(f"已保存到：{destination.resolve()}", file=sys.stderr)
    # Incomplete is explicit both in structured output and the exit code.
    return 0 if plan["status"] == "draft" else 3


if __name__ == "__main__":
    raise SystemExit(main())
