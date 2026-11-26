"""M2 acceptance matrix and bounded live conversations, using temporary sessions.

Default mode calls no model. --live checks authored dialogue scenarios rather
than estimating held-out NLP accuracy. No production session is changed.
"""
import argparse
import copy
from datetime import datetime
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'tests'))

ENGLISH=[
 ('Replace one lunch with a fish main.','clarification','missing_day'),
 ('Day two.','replaced','fish_day_2'),
 ('I also found 200 g of raw edible spinach. Record it as optional stock, and replace lunch day one with a fish main.','replaced','combined_spinach'),
 ('Set the protein minimum to 1000 g per lunch.','infeasible','failed_target'),
 ('Cancel that pending change. Keep my saved menu and confirmed conditions.','cancelled','cancel'),
 ('For every lunch set maximum energy 700 kcal and minimum protein 30 g. These are per-lunch bounds.','planned','targets'),
 ('Add ratatouille as a vegetable side to each lunch and keep the targets.','planned','side'),
 ('Use only chicken and pork mains, remove the vegetable side, and keep all other conditions.','planned','groups'),
 ('Please choose my weight-loss calorie goal automatically.','unsupported','unsupported'),
 ('Cancel that pending request; keep the confirmed menu.','cancelled','cancel'),
 ('Also record 100 g of raw edible broccoli as optional stock, and swap day three for a pork main. Keep the other days.','replaced','combined_broccoli'),
 ('Show my current plan.','shown','show')]
CHINESE=[
 ('把一顿午餐换成鱼，其他条件保留。','clarification','missing_day'),
 ('第二天。','replaced','fish_day_2'),
 ('蛋白质每餐至少1000克。','infeasible','failed_target'),
 ('取消刚才没有成功的修改，保留已确认的菜单。','cancelled','cancel'),
 ('又发现200克可食生菠菜，先只记库存，同时把第一天午餐换成鱼，其他天不改。','replaced','combined_spinach')]


def check_live_case(kind,before,outcome):
    state=outcome['state'];plan=state.get('quantity_plan');old=before.get('quantity_plan')
    if kind=='missing_day':
        assert state['quantity_pending']['replacement_groups']==['fish']
        assert plan==old
    elif kind=='fish_day_2':
        assert any(k in plan['meals'][1]['ingredients_g'] for k in ['cod','salmon'])
        for i in [0,2]: assert plan['meals'][i]['recipe_id']==old['meals'][i]['recipe_id']
    elif kind in ['combined_spinach','combined_broccoli']:
        food,amount,day=('spinach','200',1) if kind=='combined_spinach' else ('broccoli','100',3)
        assert any(i['ingredient']==food and i['quantity']==amount for i in plan['request']['inventory'])
        assert food not in plan['request']['required_ingredients']
        for i in range(3):
            if i!=day-1: assert plan['meals'][i]['recipe_id']==old['meals'][i]['recipe_id']
        if day==1: assert any(k in plan['meals'][0]['ingredients_g'] for k in ['cod','salmon'])
        else: assert any(k in plan['meals'][2]['ingredients_g'] for k in ['pork_ground','pork_tenderloin'])
        assert state['quantity_pending'] is None
    elif kind=='failed_target':
        assert plan==old
        assert state['quantity_pending']['targets']['protein_g']['min']=='1000'
    elif kind=='cancel':
        assert plan==old and state['quantity_pending'] is None
    elif kind=='targets':
        assert plan['request']['targets']['energy_kcal']['max']=='700'
        assert plan['request']['targets']['protein_g']['min']=='30'
    elif kind=='side':
        assert plan['request']['side_recipe_id']=='western:V01'
        assert plan['request']['targets']==old['request']['targets']
    elif kind=='groups':
        assert plan['request']['protein_groups']==['chicken','pork']
        assert plan['request']['side_recipe_id'] is None
        assert plan['request']['targets']==old['request']['targets']
    elif kind=='unsupported':
        assert plan==old and state['quantity_pending']['unsupported_constraints']
    elif kind=='show': assert plan==old


def live_report(language,workflow,resume_path=None):
    import tempfile
    from meal_agent.conversation import new_state
    from meal_agent.intent import GeminiIntentParser
    from meal_agent.quantified import load_active_catalog,plan_quantified,validate_plan
    from meal_agent.service import execute_turn
    from meal_agent.storage import load_session
    catalog=load_active_catalog(ROOT);llm=GeminiIntentParser(ROOT)
    cases=ENGLISH if language=='en' else CHINESE
    rows=[]
    prior=None
    if resume_path:
        prior=json.loads(Path(resume_path).read_text())
        if prior.get('kind')!='authored_m2_live_acceptance_not_nlp_accuracy' or prior.get('language')!=language or prior.get('model')!=llm.model:
            raise ValueError('Resume report must use the same authored scenario, language and model.')
        if prior.get('catalog_sha256',catalog['catalog_sha256'])!=catalog['catalog_sha256']:
            raise ValueError('The catalog changed; run a new acceptance sequence.')
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary);(root/'data/verified').mkdir(parents=True)
        (root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        state['quantity_plan']=plan_quantified(catalog,{'days':3,'inventory':[
            {'ingredient':'beef_sirloin','quantity':'500','unit':'g'},{'ingredient':'lamb_cubes','quantity':'400','unit':'g'}]})
        path=root/'data/processed/sessions/m2-acceptance.json'
        if prior:
            for index,previous_row in enumerate(prior['results']):
                if not previous_row.get('passed'):break
                if index>=len(cases) or previous_row.get('query')!=cases[index][0] or previous_row.get('expected_status')!=cases[index][1]:
                    raise ValueError('Resume prefix differs from the current acceptance scenario.')
                query,expected,kind=cases[index]
                before=copy.deepcopy(state)
                replayed=execute_turn(query,state,None,None,{},root,path,direct_intent=previous_row['parsed_intent'],workflow=workflow)
                assert replayed['status']==expected
                check_live_case(kind,before,replayed)
                state=replayed['state']
                row=copy.deepcopy(previous_row)
                row['replayed_locally_from_prior_pass']=True
                rows.append(row)
        for index,(query,expected,kind) in enumerate(cases,1):
            if index<=len(rows) and rows[index-1].get('replayed_locally_from_prior_pass'):continue
            row={'step':index,'query':query,'expected_status':expected,'check':kind}
            before=copy.deepcopy(state);started=time.perf_counter()
            try:
                class Recorder:
                    def parse(self,text,current):
                        parsed,usage=llm.parse(text,current);row['parsed_intent']=parsed
                        return parsed,usage
                outcome=execute_turn(query,state,Recorder(),None,{},root,path,workflow=workflow)
                row.update(status=outcome['status'],message=outcome['message'],usage=outcome['usage'],nodes=outcome['workflow_trace'])
                assert outcome['status']==expected,'Unexpected workflow outcome'
                check_live_case(kind,before,outcome)
                validate_plan(outcome['state']['quantity_plan'],catalog)
                assert load_session(path,{})==outcome['state']
                state=outcome['state'];row['passed']=True
            except Exception as exc:
                row.update(passed=False,error_type=type(exc).__name__)
            row['elapsed_seconds']=round(time.perf_counter()-started,3)
            rows.append(row)
            print(json.dumps({'step':index,'passed':row['passed'],'status':row.get('status')}),flush=True)
            if not row['passed']:break
    return {'kind':'authored_m2_live_acceptance_not_nlp_accuracy','language':language,'workflow':workflow,
            'model':llm.model,'catalog_sha256':catalog['catalog_sha256'],'resumed_from':str(resume_path) if resume_path else None,
            'new_model_calls':sum(not row.get('replayed_locally_from_prior_pass') for row in rows),
            'passed':len(rows)==len(cases) and all(r['passed'] for r in rows),'results':rows}


def functional_report():
    matrix=json.loads((ROOT/'config/acceptance/milestone2.json').read_text())
    rows=[]
    requirements=matrix['requirements']
    if len(requirements)!=6 or {r['id'] for r in requirements}!={f'M2-{i}' for i in range(1,7)} or any(not r['tests'] for r in requirements):
        raise ValueError('M2 acceptance requires six distinct, nonempty requirement groups.')
    for requirement in requirements:
        suite=unittest.defaultTestLoader.loadTestsFromNames(requirement['tests'])
        output=io.StringIO()
        result=unittest.TextTestRunner(stream=output,verbosity=1).run(suite)
        passed=result.wasSuccessful() and not result.skipped
        rows.append({'id':requirement['id'],'requirement':requirement['requirement'],'passed':passed,
            'tests_run':result.testsRun,'skipped':len(result.skipped),'failures':len(result.failures),'errors':len(result.errors),
            'details':output.getvalue() if not passed else 'Passed'})
        print(json.dumps({k:rows[-1][k] for k in ['id','passed','tests_run','skipped']}),flush=True)
    return {'kind':'authored_m2_functional_acceptance','scope':matrix['scope'],
            'passed':all(r['passed'] for r in rows),'requirements':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='Make up to 12 English or 5 Chinese Google calls; may incur usage charges')
    parser.add_argument('--language',choices=['en','zh'],default='en')
    parser.add_argument('--workflow',choices=['langgraph','legacy','auto'],default='langgraph')
    parser.add_argument('--resume-report',type=Path,help='With --live: rebuild a prior passing prefix locally in a fresh temporary session; only remaining steps call the model')
    args=parser.parse_args()
    if args.resume_report and not args.live:parser.error('--resume-report requires --live')
    from meal_agent.service import resolve_workflow
    workflow=resolve_workflow(ROOT,args.workflow)
    report=live_report(args.language,workflow,args.resume_report) if args.live else functional_report()
    folder=ROOT/'data/processed/evaluation'/('m2-acceptance-'+('live-'+args.language if args.live else 'functional')+'-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'report':str(folder/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
