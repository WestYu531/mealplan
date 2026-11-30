"""Five authored English M3 model calls in disposable sessions (may be charged).

No retries or model fallback. This is functional smoke testing, not an NLP
accuracy benchmark. The offline M3 gate should be run first.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.conversation import new_state
from meal_agent.complete_lunch import compose_complete,resolve_component
from meal_agent.intent import GeminiIntentParser
from meal_agent.quantified import load_active_catalog,validate_request,make_plan,with_inventory_feedback,validate_plan
from meal_agent.service import execute_turn
from meal_agent.storage import session_path


def fresh():
    state=new_state()
    state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
    return state


def seeded_state(catalog):
    state=fresh()
    request=validate_request({'days':2,'complete_lunch':True},catalog)
    meals=[]
    for day,key in [(1,'western:C02'),(2,'western:C03')]:
        recipe=next(r for r in catalog['recipes'] if r['id']==key)
        meals.append({**compose_complete(recipe,'1',catalog,request,{'staple_id':'ST01','side_id':'western:V01'}),'day':day})
    state['quantity_plan']=with_inventory_feedback(make_plan(meals,request,catalog),catalog)
    return state


def run(pending_followup_only=False):
    catalog=load_active_catalog(ROOT)
    if 'lunch_composition' not in catalog: raise ValueError('Activate the M3 catalog first.')
    parser=GeminiIntentParser(ROOT)
    rows=[]
    report={'kind':'authored_m3_live_smoke_not_nlp_accuracy','model':parser.model,
        'catalog_sha256':catalog['catalog_sha256'],'maximum_model_calls':1 if pending_followup_only else 5,'setup':'Locally authored pending component fixture' if pending_followup_only else 'Fresh generation plus a source-backed seeded component sequence','results':rows,'passed':False}
    queries=[
        ('fresh_generation','I have no stock and will buy everything. Plan three complete lunches, each with 400 to 750 kcal and at least 30 g of protein. These are per-lunch targets.','planned'),
        ('seeded_component_sequence','Keep the chicken main and vegetable side on day one. Replace only its pasta component with plain boiled russet potato.','replaced'),
        ('seeded_component_sequence','On day two keep the chicken and pasta, but replace only the vegetable side with '+next(r['title'] for r in catalog['recipes'] if r['id']=='western:V02')+'.','replaced'),
        ('seeded_component_sequence','Change just the staple component to plain pearl barley. Keep the main and vegetable side.','clarification'),
        ('seeded_component_sequence','Day one.','replaced')]
    with tempfile.TemporaryDirectory(prefix='mealplan-m3-live-') as directory:
        root=Path(directory);(root/'data/verified').mkdir(parents=True)
        (root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
        state=fresh()
        if pending_followup_only:
            from meal_agent.quantity_conversation import handle_quantity_intent
            from meal_agent.intent import empty_intent,empty_quantity
            state=seeded_state(catalog)
            setup={**empty_intent('plan'),'quantity':{**empty_quantity(),'replacement_component':{'role':'staple','id':'ST02'}}}
            pending=handle_quantity_intent(state,setup,catalog)
            if pending['status']!='clarification':raise ValueError('Invalid local pending fixture.')
            state=pending['state']
        selected=queries[-1:] if pending_followup_only else queries
        for index,(case,query,status) in enumerate(selected,start=4 if pending_followup_only else 0):
            if index==1: state=seeded_state(catalog)
            before=state.get('quantity_plan')
            row={'case':case,'query':query,'expected_status':status,'passed':False}
            rows.append(row)
            start=time.monotonic()
            try:
                outcome=execute_turn(query,state,parser,None,{},root,session_path(root,'m3-live'),workflow='langgraph')
                state=outcome['state'];row.update(status=outcome['status'],message=outcome['message'],elapsed_seconds=round(time.monotonic()-start,3))
                if outcome['status']!=status: break
                plan=state.get('quantity_plan')
                if plan: validate_plan(plan,catalog)
                if index==0:
                    assert plan['request']['complete_lunch'] and plan['request']['days']==3
                    assert plan['request']['targets']=={'energy_kcal':{'min':'400','max':'750'},'protein_g':{'min':'30'}}
                elif index in [1,2,4]:
                    day=2 if index==2 else 1
                    key='side_id' if index==2 else 'staple_id'
                    expected='western:V02' if index==2 else 'ST02' if index==4 else 'ST03'
                    assert plan['meals'][day-1]['component_selection'][key]==expected
                    assert plan['meals'][day-1]['components'][0]==before['meals'][day-1]['components'][0]
                    assert plan['meals'][2-day]==before['meals'][2-day]
                elif index==3:
                    assert plan==before
                    pending=state['quantity_pending']
                    component=pending.get('replacement_component') or pending.get('queued_swap',{}).get('component')
                    assert component and resolve_component(catalog,component['role'],component['id'])=='ST02'
                row['passed']=True
            except Exception as exc:
                row.update(error_type=type(exc).__name__,elapsed_seconds=round(time.monotonic()-start,3))
                break
    report['passed']=len(rows)==(1 if pending_followup_only else 5) and all(r['passed'] for r in rows)
    report['attempted_turns']=len(rows)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path)
    parser.add_argument('--pending-followup-only',action='store_true',help='One model call using an explicitly locally authored queued-component fixture; no prior model results are replayed.')
    args=parser.parse_args()
    folder=args.output_dir or ROOT/'data/processed/evaluation'/datetime.now().strftime('m3-live-%Y%m%d-%H%M%S')
    if folder.exists(): parser.error('Choose a new report directory.')
    report=run(args.pending_followup_only);folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':report['passed'],'attempted_turns':report['attempted_turns'],'report':str(folder/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
