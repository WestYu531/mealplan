"""Five authored M4 model calls in a disposable conversation (may be charged).

No retries, fallback calls, production sessions or VM startup. Tests functional
behavior only, not held-out accuracy or actual kitchen/storage performance.
"""
import argparse
import copy
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep import validate_prep_plan,replace_prep_meal
from meal_agent.meal_prep_conversation import fresh_prep_state,PrepIntentParser
from meal_agent.meal_prep_workflow import execute_prep_turn
from meal_agent.meal_prep_storage import prep_session_path


FIRST_QUERY="""Plan five Monday-to-Friday lunches for one person, starting Monday November 30, 2026,
at 12:00 each day, in America/Los_Angeles time. I will do one preparation session on Sunday
November 29, starting 14:00 and ending 18:00. I have a hob and oven, but no grill pan.
I accept up to two lunches per main dish. I have freezer space at -18 C or below, a home
fridge at 4 C or below, can maintain that cold chain during transport and at work, and have
a microwave and food thermometer at lunch. I have no stock and will buy everything.
Each complete lunch should have 400–750 kcal and at least 30 g protein; these are per-lunch
targets. There is no later preparation session. Do not promise that the cooking fits the
window; unknown task times can stay unknown."""


def run():
    catalog,library=load_prep_library(ROOT);parser=PrepIntentParser(ROOT);rows=[]
    report={'kind':'authored_m4_live_functional_smoke_not_nlp_accuracy','model':parser.model,
        'catalog_sha256':catalog['catalog_sha256'],'prep_library_sha256':library['library_sha256'],
        'maximum_model_calls':5,'results':rows,'passed':False}
    with tempfile.TemporaryDirectory(prefix='mealplan-m4-live-') as temporary:
        root=Path(temporary);folder=root/'data/verified';folder.mkdir(parents=True)
        (folder/'western_catalog.json').write_text(json.dumps(catalog));(folder/'meal_prep_library.json').write_text(json.dumps(library))
        state=fresh_prep_state()
        for index in range(5):
            before=copy.deepcopy(state.get('plan'))
            if index==0:query,expected=FIRST_QUERY,'planned'
            elif index==1:
                target=None
                for key in ['western:F01','western:F03']:
                    candidate=replace_prep_meal(catalog,library,before,4,identifier=key)
                    if candidate['status']=='replaced':target=key;break
                if not target:raise ValueError('The authored fish-swap setup has no eligible alternative.')
                title=next(r['title'] for r in catalog['recipes'] if r['id']==target)
                query,expected='Replace only Thursday lunch, day four, with '+title+'. Retain the other days and all confirmed preparation and nutrient conditions.','replaced'
            elif index==2:query,expected='Change the Sunday November 29 preparation start to 08:00, keeping the end at 18:00 and all other conditions unchanged.','planned'
            elif index==3:query,expected='Actually I do not have freezer space. Keep the one Sunday preparation session.','clarification'
            else:query,expected='Cancel that pending change and keep my saved plan.','cancelled'
            row={'query':query,'expected_status':expected,'passed':False};rows.append(row);start=time.monotonic()
            try:
                outcome=execute_prep_turn(query,state,parser,root,prep_session_path(root,'live'),workflow='langgraph')
                state=outcome['state'];plan=state.get('plan')
                row.update(status=outcome['status'],message=outcome['message'],elapsed_seconds=round(time.monotonic()-start,3))
                if outcome['status']!=expected:break
                validate_prep_plan(plan,catalog,library)
                if index==0:
                    assert plan['request']['repetition']=='moderate' and len(plan['meals'])==5
                    assert plan['request']['lunch']['targets']=={'energy_kcal':{'min':'400','max':'750'},'protein_g':{'min':'30'}}
                    assert [r['storage'] for r in plan['daily_handling']]==['refrigerated']*3+['frozen']*2
                elif index==1:
                    assert plan['meals'][3]['recipe_id']==target
                    assert all(plan['meals'][i]==before['meals'][i] for i in [0,1,2,4])
                elif index==2:
                    assert plan['request']['prep_start']=='2026-11-29T08:00'
                    assert plan['daily_handling'][2]['storage']=='frozen'
                else:
                    assert plan==before
                    if index==4:assert state['draft']['freezer'] is True and not state['questions']
                row['passed']=True
            except Exception as exc:
                row.update(error_type=type(exc).__name__,elapsed_seconds=round(time.monotonic()-start,3));break
    report['passed']=len(rows)==5 and all(r['passed'] for r in rows);report['attempted_turns']=len(rows)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path);args=parser.parse_args()
    folder=args.output_dir or ROOT/'data/processed/evaluation'/datetime.now().strftime('m4-live-%Y%m%d-%H%M%S')
    if folder.exists():parser.error('Choose a new report directory.')
    report=run();folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':report['passed'],'attempted_turns':report['attempted_turns'],'report':str(folder/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
