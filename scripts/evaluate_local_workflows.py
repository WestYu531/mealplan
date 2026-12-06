"""Local-model UI journey, five-day operations and real connection-refusal recovery.

All generated plans/sessions use disposable project roots. Existing indexes are
read-only. No model fallback, paid API, cloud VM, or user-session mutation.
"""
import argparse,copy,json,os,shutil,socket,sys,tempfile
from pathlib import Path
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from evaluate_product_acceptance import journey,check_plan
from evaluate_local_model_m1 import write,sha
from meal_agent.model_provider import prep_parser,runtime_config
from meal_agent.local_parsers import LocalIntentParser,LocalPrepParser
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep_workflow import execute_prep_turn
from meal_agent.meal_prep_storage import prep_session_path,load_prep_state
from meal_agent.meal_prep_conversation import fresh_prep_state,empty_prep_intent
from meal_agent.meal_prep import validate_prep_plan,validate_prep_request
from meal_agent.service import execute_turn
from meal_agent.western_chat_ui import fresh_state
from meal_agent.intent import empty_intent,empty_quantity,IntentResponseError
from meal_agent.storage import load_session


def clone(folder):
    root=Path(folder);shutil.copytree(ROOT/'config',root/'config')
    shutil.copytree(ROOT/'data/verified',root/'data/verified')
    (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
    return root


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
    if out.exists():raise SystemExit('Preserve previous results; use a new output directory')
    out.mkdir(parents=True)
    write(out/'preregistration.json',{'source_sha256':{str(f.relative_to(ROOT)):sha(f) for f in (ROOT/'src/meal_agent').glob('*.py')},'paid_api_calls':0,'scope':'Authored integration acceptance, not held-out NLP accuracy'})
    ui=journey(ROOT,live_model=True,runtime_data=True);write(out/'ui-journey.json',ui)
    print(json.dumps({'part':'ui','passed':ui['passed'],'steps':ui.get('steps'),'error':ui.get('error')}),flush=True)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='mealplan-local-runtime-') as folder:
        root=clone(folder);catalog,library=load_prep_library(root)
        request=json.loads((root/'config/examples/meal_prep_request.json').read_text())
        request.update(first_lunch_date='2026-12-07',prep_start='2026-12-06T14:00',prep_end='2026-12-06T18:00')
        request=validate_prep_request(request,catalog)
        path=prep_session_path(root,'m2-local')
        parser=prep_parser(root)
        state=execute_prep_turn('Confirmed form',fresh_prep_state(),parser,root,path,direct_intent=empty_prep_intent(),form_request=request,workflow='langgraph')['state']
        validate_prep_plan(state['plan'],catalog,library)
        for text in ['Show my five-day plan.','Use five different mains for this week.']:
            before=copy.deepcopy(state);outcome=execute_prep_turn(text,state,parser,root,path,workflow='langgraph')
            state=outcome['state'];validate_prep_plan(state['plan'],catalog,library)
            if text.startswith('Show'):
                assert state['plan']==before['plan'] and outcome['status']=='shown'
            else:
                assert outcome['status']=='planned' and state['plan']['request']['repetition']=='variety'
                assert len({m['recipe_id'] for m in state['plan']['meals']})==5
                assert state['plan']['request']['lunch']==before['plan']['request']['lunch']
            rows.append({'text':text,'passed':True,'status':outcome['status'],'usage':outcome.get('usage')})
        assert load_prep_state(root,'m2-local')==state
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        config=runtime_config(root);config.update(base_url=f'http://127.0.0.1:{port}',request_timeout_seconds=1)
        for kind in ['ordinary','prep']:
            if kind=='ordinary':
                current=fresh_state();target=root/'data/processed/sessions/outage.json'
                direct={**empty_intent('plan'),'planning_mode':'quantified','days':3,'quantity':{**empty_quantity(),'inventory_mode':'clear','complete_lunch':True}}
                current=execute_turn('Confirmed form',current,None,None,{},root,target,direct_intent=direct,workflow='langgraph')['state']
                bad=LocalIntentParser(root,config)
            else:current=state;target=path;bad=LocalPrepParser(root,config)
            before=copy.deepcopy(current);body=target.read_bytes();bad.client.request=Mock(wraps=bad.client.request)
            try:
                if kind=='ordinary':execute_turn('Please swap the first lunch.',current,bad,None,{},root,target,workflow='langgraph')
                else:execute_prep_turn('Please swap Monday lunch.',current,bad,root,target,workflow='langgraph')
            except IntentResponseError:pass
            else:raise AssertionError('Connection refusal did not stop the turn')
            assert current==before and target.read_bytes()==body and bad.client.request.call_count==1
            rows.append({'part':kind+'_outage','passed':True,'network_attempts':1,'saved_session_unchanged':True})
    write(out/'prep-and-recovery.json',rows)
    summary={'passed':ui['passed'] and all(r['passed'] for r in rows),'ui_steps':len(ui.get('steps',[])),
             'prep_and_recovery_checks':len(rows),'paid_api_calls':0,'cloud_fallback':False,'user_sessions_touched':False}
    write(out/'summary.json',summary);print(json.dumps(summary),flush=True)
    if not summary['passed']:raise SystemExit(1)


if __name__=='__main__':main()
