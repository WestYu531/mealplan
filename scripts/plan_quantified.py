#!/usr/bin/env python3
"""Gram-based lunch planning and full recomputation after replacement, no LLM."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.quantified import load_active_catalog, plan_quantified, replace_quantified, render_quantified
from meal_agent.quantified_storage import save_quantified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--request", type=Path)
    group.add_argument("--plan", type=Path)
    parser.add_argument("--replace-day", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        original = json.loads(args.plan.read_text()) if args.plan else None
        catalog = load_active_catalog(ROOT, original)
        if args.request:
            plan = plan_quantified(catalog, json.loads(args.request.read_text()))
            if plan["status"] != "estimated":
                print(plan["message"])
                return 3
        else:
            if args.replace_day is None:
                parser.error("--plan requires --replace-day")
            result = replace_quantified(catalog, original, args.replace_day)
            if result["status"] != "replaced":
                print(result["message"])
                return 3
            plan = result["plan"]
        _, folder = save_quantified(ROOT, plan, catalog)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print("无法完成数量规划：" + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2) if args.json else render_quantified(plan, catalog))
    print("已保存：" + str(folder), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
