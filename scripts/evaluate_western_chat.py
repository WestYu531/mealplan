"""Bounded real-model M2 smoke test. Requires --live and existing Google ADC.

This checks one authored multi-turn scenario, not held-out NLP accuracy.
No production sessions are changed. Credentials and SDK request internals are
never printed. A failed model step stops the scenario and retains its report.
"""
import argparse
import copy
from datetime import datetime
import json
import time
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.conversation import new_state
from meal_agent.intent import GeminiIntentParser
from meal_agent.quantified import load_active_catalog,validate_plan
from meal_agent.service import execute_turn, resolve_workflow

CASES=[
 ('I have 500 g of beef and 400 g of lamb. Plan three lunches.','clarification'),
 ('The beef is top sirloin and the lamb is boneless lamb cubes. Both stated amounts are raw edible weights.','planned'),
 ('I just found a piece of salmon at home as well.','clarification'),
 ('It is farmed Atlantic salmon, 200 g of raw edible flesh.','clarification'),
 ('Include this newly added ingredient in at least one lunch.','planned'),
 ('Change the plan to two days; keep the other conditions.','planned'),
 ('Replace day 2 with a fish main; keep the other day and all confirmed conditions.','replaced'),
 ('I also found 200 g of raw edible spinach. Keep all previous conditions.','clarification'),
 ('Stock only; using the newly added spinach is optional.','planned')]


CHINESE_CASES=[
 ('我有500克去骨的生牛上腰脊肉，400克去骨的生羊肉块，都是可食生重。帮我安排三天午餐。','planned'),
 ('又发现200克生的可食菠菜，只追加到库存，不要求一定用进菜单，其他条件保持。','planned'),
 ('请把菠菜至少安排进一顿午餐，其他条件不变。','planned')]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='Make up to nine Google model calls; may incur usage charges')
    parser.add_argument('--language',choices=['en','zh'],default='en')
    parser.add_argument('--workflow',choices=['auto','legacy','langgraph'])
    args=parser.parse_args()
    cases=CASES if args.language=='en' else CHINESE_CASES
    if not args.live: parser.error('Use --live to explicitly run this model smoke test; unit tests do not use a model')
    workflow=resolve_workflow(ROOT,args.workflow)
    catalog=load_active_catalog(ROOT)
    llm=GeminiIntentParser(ROOT)
    results=[]
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary);(root/'data/verified').mkdir(parents=True)
        (root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        for index,(text,expected) in enumerate(cases,1):
            row={'step':index,'query':text,'expected_status':expected}
            try:
                before=copy.deepcopy(state)
                started=time.perf_counter()
                class Recorder:
                    def parse(self,text,state):
                        parsed,usage=llm.parse(text,state)
                        row['parsed_intent']=parsed
                        return parsed,usage
                outcome=execute_turn(text,state,Recorder(),None,{},root,root/'data/processed/sessions/live-smoke.json',workflow=workflow)
                state=outcome['state'];plan=state.get('quantity_plan')
                row.update(status=outcome['status'],message=outcome['message'],usage=outcome['usage'],workflow=outcome['workflow_engine'],nodes=outcome['workflow_trace'],elapsed_seconds=round(time.perf_counter()-started,3))
                assert outcome['workflow_engine']==workflow
                if workflow=='langgraph': assert outcome['workflow_trace'].count('parse_intent')==1
                assert outcome['status']==expected,'Unexpected workflow outcome'
                if plan: validate_plan(plan,catalog)
                if args.language=='zh':
                    if index==2: assert 'spinach' not in plan['request']['required_ingredients']
                    if index==3: assert 'spinach' in plan['request']['required_ingredients'] and any('spinach' in m['ingredients_g'] for m in plan['meals'])
                if args.language=='en' and index==2:
                    assert {i['ingredient']:i['quantity'] for i in plan['request']['inventory']}=={'beef_sirloin':'500','lamb_cubes':'400'}
                if args.language=='en' and index==4:
                    assert any(i['ingredient']=='salmon' and i['quantity']=='200' for i in state['quantity_pending']['items'])
                if args.language=='en' and index in [5,6,7,9]:
                    assert 'salmon' in plan['request']['required_ingredients']
                    assert any('salmon' in m['ingredients_g'] for m in plan['meals'])
                if args.language=='en' and index==7:
                    assert plan['meals'][0]['recipe_id']==before['quantity_plan']['meals'][0]['recipe_id']
                    assert any(k in plan['meals'][1]['ingredients_g'] for k in ['salmon','cod'])
                if args.language=='en' and index==9: assert 'spinach' not in plan['request']['required_ingredients']
                row['passed']=True
            except Exception as exc:
                row.update(passed=False,error_type=type(exc).__name__)
            results.append(row)
            print(json.dumps({'step':index,'passed':row['passed'],'status':row.get('status'),'error_type':row.get('error_type')}),flush=True)
            if not row['passed']: break
    folder=ROOT/'data/processed/evaluation'/('western-chat-'+args.language+'-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
    folder.mkdir(parents=True,exist_ok=False)
    report={'kind':'authored_live_multiturn_smoke_not_accuracy_benchmark','model':llm.model,'workflow':workflow,
            'catalog_sha256':catalog['catalog_sha256'],'passed':len(results)==len(cases) and all(r['passed'] for r in results),'results':results}
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'report':str(folder/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__': raise SystemExit(main())
