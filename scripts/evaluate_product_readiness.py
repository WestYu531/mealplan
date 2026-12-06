"""Part 2: actual-runtime recovery matrix and optionally budgeted live UI journey.

All sessions and generated menus are isolated. Fault injection tests are labeled
separately from live parsing; passing these is not held-out NLP accuracy.
"""
import argparse,copy,json,os,shutil,sys,tempfile,time,traceback
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.intent import empty_intent,empty_quantity,IntentResponseError,decode_response
from meal_agent.service import execute_turn
from meal_agent.storage import load_session
from meal_agent.western_chat_ui import fresh_state
from meal_agent.quantified import load_active_catalog
from meal_agent.planning_repository import digest
from evaluate_product_acceptance import journey,check_plan
from acceptance_budget import AcceptanceBudget


def item(key,g,form):
    return {'ingredient':key,'quantity':g,'unit':'g','state':form,'basis_confirmed':True,'operation':'set','replaces':None}
def intent(q=None,**fields):
    return {**empty_intent('plan'),'planning_mode':'quantified','quantity':{**empty_quantity(),**(q or {})},**fields}


def recovery(root):
    checks=[];started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='mealplan-product-recovery-') as tmp:
        isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        session=isolated/'data/processed/sessions/acceptance.json'
        def turn(state,parsed=None,parser=None):
            return execute_turn('Acceptance fixture',state,parser,None,{},isolated,session,direct_intent=parsed,workflow='langgraph')
        state=fresh_state();out=turn(state,intent({'inventory_mode':'set','items':[item('chicken_breast','700','raw'),item('broccoli','600','raw'),item('pasta','300','dry')]},days=3,ingredient_context='inventory'))
        assert out['status']=='planned',out['message'];state=out['state'];old=copy.deepcopy(state)
        check_plan(state['quantity_plan'],load_active_catalog(isolated,state['quantity_plan']))
        checks.append({'id':'R1','passed':True,'case':'Actual 100k catalog produces a committed three-lunch seed'})
        for identifier,parsed in [
            ('R2',intent({'target_updates':[{'nutrient':'protein_g','bound':'min','value':'100000','unit':'g'}],'target_scope':'per_meal'})),
            ('R3',intent({'replacement_groups':['fish']},intent='replace')),
            ('R4',intent(max_minutes=10)),
        ]:
            before=copy.deepcopy(state);out=turn(state,parsed)
            assert not out['quantity_changed'] and out['state']['quantity_plan']==before['quantity_plan'],out['message']
            assert out['state']['quantity_pending'],out['message']
            checks.append({'id':identifier,'passed':True,'case':{'R2':'Impossible protein target stays pending without relaxing it','R3':'Missing swap day retains fish preference and asks for day','R4':'Unsupported cooking-time condition preserves the menu'}[identifier],'status':out['status']})
            cancelled=turn(out['state'],intent({'cancel_pending':True}))
            assert cancelled['status']=='cancelled' and cancelled['state']['quantity_plan']==before['quantity_plan']
            state=cancelled['state'];assert state['quantity_pending'] is None
        checks.append({'id':'R5','passed':True,'case':'Cancel each pending edit restores confirmed menu and clears questions'})
        # Every failure must preserve byte-identical saved state and existing
        # plans, not just the same in-memory title.
        def fingerprint():
            return {str(p.relative_to(isolated)):digest(p) for folder in ['data/processed/sessions','data/processed/quantified-plans'] for p in (isolated/folder).rglob('*') if p.is_file()}
        class FailingParser:
            def __init__(self,kind):self.kind=kind
            def parse(self,text,previous):
                previous['messages'].append({'role':'assistant','text':'must not leak into state'})
                if self.kind=='json':return decode_response('{invalid','STOP'),None
                raise TimeoutError('Injected timeout; no actual network request')
        for identifier,kind,error in [('R6','json',IntentResponseError),('R7','timeout',TimeoutError)]:
            before=fingerprint();original=copy.deepcopy(state)
            try:turn(state,parser=FailingParser(kind));raise AssertionError('Expected parser failure')
            except error:pass
            assert state==original and fingerprint()==before
            checks.append({'id':identifier,'passed':True,'case':kind+' parser failure leaves session and plans unchanged','fault_injected':True})
        before=fingerprint();original=copy.deepcopy(state)
        edit=intent({'inventory_mode':'patch','items':[item('chicken_breast','900','raw')]})
        with patch('meal_agent.graph_workflow.save_session',side_effect=OSError('Injected disk failure')):
            try:turn(state,edit);raise AssertionError('Expected session publication failure')
            except OSError:pass
        assert state==original and fingerprint()==before
        checks.append({'id':'R8','passed':True,'case':'Failed session publication rolls back only the new plan','fault_injected':True})
        restored=load_session(session,{})
        assert restored['quantity_plan']==state['quantity_plan']
        check_plan(restored['quantity_plan'],load_active_catalog(isolated,restored['quantity_plan']))
        checks.append({'id':'R9','passed':True,'case':'Restore after failures retains valid original stock and shopping arithmetic'})
    return {'passed':True,'checks':checks,'actual_cloud_calls':0,'elapsed_seconds':round(time.monotonic()-started,3)}


def extended_live(root,budget):
    """A live compound target/main edit, then visible UI failure recovery.

    The seed is explicitly constructed through the graph without an LLM. The
    edit is real Gemini parsing; the three later failures are injected offline.
    """
    from dotenv import load_dotenv
    from streamlit.testing.v1 import AppTest
    from meal_agent.intent import GeminiIntentParser
    load_dotenv(root/'.env',override=False)
    checks=[];started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='mealplan-product-live-extended-') as tmp:
        isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        session=isolated/'data/processed/sessions/extended.json'
        seed=intent({'complete_lunch':True,'inventory_mode':'set','items':[item('chicken_breast','700','raw'),item('broccoli','600','raw'),item('pasta','300','dry')]},days=3,ingredient_context='inventory')
        result=execute_turn('Explicit non-model seed fixture',fresh_state(),None,None,{},isolated,session,direct_intent=seed,workflow='langgraph')
        assert result['status']=='planned',result['message']
        previous=copy.deepcopy(result['state']['quantity_plan'])
        env={'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph'}
        with patch.dict(os.environ,env),budget.instrument():
            app=AppTest.from_file(str(root/'app.py'),default_timeout=60);app.query_params['session']='extended';app.run();assert not app.exception
            query='Set the minimum protein to 20 g and maximum energy to 1000 kcal per lunch. Allow main-dish portion adjustments. Then replace only the main dish on day 2. Keep my inventory, days 1 and 3, and all other conditions.'
            app.chat_input(key='western_chat').set_value(query).run();assert not app.exception
            state=copy.deepcopy(app.session_state['meal_state']);plan=state['quantity_plan']
            assert state['quantity_pending'] is None, str(state['quantity_pending'])
            assert plan['request']['targets']=={'protein_g':{'min':'20'},'energy_kcal':{'max':'1000'}},str(plan['request'])
            assert plan['request']['allow_portion_adjustment'] is True and plan['request']['inventory']==previous['request']['inventory']
            assert plan['meals'][1]['recipe_id']!=previous['meals'][1]['recipe_id']
            for i in [0,2]:
                assert {k:v for k,v in plan['meals'][i].items() if k!='allocation'}=={k:v for k,v in previous['meals'][i].items() if k!='allocation'}
            detail=check_plan(plan,load_active_catalog(isolated,plan))
            checks.append({'id':'L8','passed':True,'case':'Live compound numeric-target and single-day main edit','query':query,'detail':detail})
            def fingerprint():return {str(p.relative_to(isolated)):digest(p) for folder in ['data/processed/sessions','data/processed/quantified-plans'] for p in (isolated/folder).rglob('*') if p.is_file()}
            snapshot=fingerprint()
            for code,failure in [('L9',IntentResponseError('Injected incomplete JSON')),('L10',TimeoutError('Injected API timeout'))]:
                with patch.object(GeminiIntentParser,'parse',side_effect=failure):
                    app.chat_input(key='western_chat').set_value('Change my chicken inventory to 900 g.').run()
                assert not app.exception and app.session_state['meal_state']==state and fingerprint()==snapshot
                assert app.warning or app.error
                checks.append({'id':code,'passed':True,'case':'Visible UI error retains exact state and files','fault_injected':type(failure).__name__})
            parsed=intent({'inventory_mode':'patch','items':[item('chicken_breast','900','raw')]})
            with patch.object(GeminiIntentParser,'parse',return_value=(parsed,{})),patch('meal_agent.graph_workflow.save_session',side_effect=OSError('Injected disk failure')):
                app.chat_input(key='western_chat').set_value('Change my chicken inventory to 900 g.').run()
            assert not app.exception and app.session_state['meal_state']==state and fingerprint()==snapshot
            checks.append({'id':'L11','passed':True,'case':'Visible save failure rolls back new artifacts','fault_injected':True})
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=60);restored.query_params['session']='extended';restored.run()
            assert not restored.exception and restored.session_state['meal_state']==state
            checks.append({'id':'L12','passed':True,'case':'Reload after three UI failures restores exact successful live edit'})
    return {'passed':True,'checks':checks,'actual_live_edit_requests':1,'seed_kind':'Explicit non-model graph fixture','elapsed_seconds':round(time.monotonic()-started,3)}


def prep_live(root,budget):
    """Live five-day nutrient edit with a documented, non-model seed plan."""
    from dotenv import load_dotenv
    from streamlit.testing.v1 import AppTest
    from meal_agent.meal_prep_data import load_prep_library
    from meal_agent.meal_prep_conversation import fresh_prep_state,empty_prep_intent
    from meal_agent.meal_prep_workflow import execute_prep_turn
    from meal_agent.meal_prep_storage import prep_session_path
    from meal_agent.meal_prep import validate_prep_plan,validate_prep_request
    from datetime import date,timedelta
    load_dotenv(root/'.env',override=False);started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='mealplan-product-prep-live-') as tmp:
        isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        req=json.loads((root/'config/examples/meal_prep_request.json').read_text());today=date.today();monday=today+timedelta(days=(7-today.weekday())%7 or 7)
        req.update(first_lunch_date=monday.isoformat(),prep_start=(monday-timedelta(days=1)).isoformat()+'T14:00',prep_end=(monday-timedelta(days=1)).isoformat()+'T18:00')
        catalog,library=load_prep_library(isolated)
        req=validate_prep_request(req,catalog)
        result=execute_prep_turn('Explicit reviewed form seed',fresh_prep_state(),None,isolated,prep_session_path(isolated,'liveprep'),direct_intent=empty_prep_intent(),form_request=req,workflow='langgraph')
        assert result['status']=='planned',result['message']
        previous=result['state']['plan']
        with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph'}),budget.instrument():
            app=AppTest.from_file(str(root/'app.py'),default_timeout=60);app.query_params.update(mode='prep',prep_session='liveprep');app.run();assert not app.exception
            query='Set the minimum protein to 20 g per lunch for all five lunches. Keep my other nutrition targets, inventory, preparation dates, equipment, freezer and safety confirmations unchanged.'
            app.chat_input(key='p4_chat').set_value(query).run();assert not app.exception
            state=app.session_state['prep_state'];plan=state['plan']
            assert plan['request']['lunch']['targets']['protein_g']=={'min':'20'},str(state['questions'])
            assert plan['request']['lunch']['targets']['energy_kcal']==previous['request']['lunch']['targets']['energy_kcal']
            assert plan['request']['lunch']['inventory']==previous['request']['lunch']['inventory']
            for key in ['prep_start','prep_end','first_lunch_date','freezer','cold_chain','thermometer','microwave','equipment']:assert plan['request'][key]==previous['request'][key]
            catalog,library=load_prep_library(isolated,plan);validate_prep_plan(plan,catalog,library)
            assert len(plan['meals'])==5 and all(Decimal(m['nutrition']['protein_g'])>=20 for m in plan['meals'])
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=60);restored.query_params.update(mode='prep',prep_session='liveprep');restored.run()
            assert not restored.exception and restored.session_state['prep_state']['plan']==plan
    return {'passed':True,'actual_live_edit_requests':1,'query':query,'seed_kind':'Explicit reviewed form fixture, no model','validated_lunches':5,'dates_storage_inventory_preserved':True,'restore_passed':True,'elapsed_seconds':round(time.monotonic()-started,3)}


def run(root,output,live=False,budget=None):
    output=Path(output)
    if output.exists():raise ValueError('Preserve prior acceptance evidence; choose a new output folder.')
    output.mkdir(parents=True)
    report={'stage':'Part 2 product acceptance','started_utc':datetime.now(timezone.utc).isoformat(),'passed':False,
            'live_model_requested':live,'scope':'Development product checks, not independently labeled NLP accuracy.'}
    before={str(p):digest(p) for p in [root/'data/verified/western_catalog.json',root/'data/verified/meal_prep_library.json',root/'data/delivery/mealplan-100k-v1/manifest.json']}
    try:
        report['recovery']=recovery(root)
        if live:
            if budget is None:raise ValueError('An explicitly authorized budget is required for live requests.')
            with budget.instrument():report['live_ui_journey']=journey(root,live_model=True,runtime_data=True)
            if report['live_ui_journey']['passed']:
                report['extended_live']=extended_live(root,budget)
                report['five_day_live']=prep_live(root,budget)
            report['passed']=all(report.get(k,{}).get('passed',False) for k in ['live_ui_journey','extended_live','five_day_live'])
        else:
            report['offline_ui_journey']=journey(root,runtime_data=True)
            report['offline_checks_passed']=report['offline_ui_journey']['passed']
            report['remaining']='Live Gemini journey not run; Part 2 is not fully accepted.'
    except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc())
    report['production_catalogs_and_release_unchanged']=all(digest(Path(p))==h for p,h in before.items())
    report['passed']=report['passed'] and report['production_catalogs_and_release_unchanged']
    if budget is not None:report['budget']=budget.summary()
    (output/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--live-model',action='store_true');p.add_argument('--budget-ledger',type=Path);p.add_argument('--budget-usd',type=str);a=p.parse_args()
    if a.live_model and (a.budget_ledger is None or a.budget_usd is None):p.error('Live acceptance requires --budget-ledger and an authorized --budget-usd.')
    b=AcceptanceBudget(a.budget_ledger,a.budget_usd) if a.live_model else None
    report=run(ROOT,a.output_dir,a.live_model,b);print(json.dumps({k:report.get(k) for k in ['passed','offline_checks_passed','error','remaining']}));raise SystemExit(0 if report.get('passed') or not a.live_model and report.get('offline_checks_passed') else 2)
