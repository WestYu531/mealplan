"""Generate or replace a five-day prep plan from explicit JSON; no model calls."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep import plan_meal_prep,replace_prep_meal
from meal_agent.meal_prep_storage import save_prep_plan,render_prep_plan


def main():
    parser=argparse.ArgumentParser(description=__doc__);group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--request',type=Path);group.add_argument('--plan',type=Path)
    parser.add_argument('--replace-day',type=int);parser.add_argument('--role',choices=['main','staple','vegetable_side'],default='main');parser.add_argument('--recipe-id')
    args=parser.parse_args()
    try:
        old=json.loads(args.plan.read_text()) if args.plan else None
        catalog,library=load_prep_library(ROOT,old)
        if args.request:plan=plan_meal_prep(catalog,library,json.loads(args.request.read_text()))
        else:
            if args.replace_day is None:parser.error('--plan requires --replace-day')
            outcome=replace_prep_meal(catalog,library,old,args.replace_day,role=args.role,identifier=args.recipe_id)
            if outcome['status']!='replaced':print(outcome['message']);return 3
            plan=outcome['plan']
        if plan['status']!='estimated':print(plan['message']);return 3
        _,folder=save_prep_plan(ROOT,plan,catalog,library)
        print(render_prep_plan(plan,catalog));print('Saved: '+str(folder),file=sys.stderr)
    except (OSError,ValueError,KeyError,TypeError) as exc:print(str(exc),file=sys.stderr);return 2
    return 0


if __name__=='__main__':raise SystemExit(main())
