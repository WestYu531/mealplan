"""Re-score frozen live model outputs against the same graph, with paid calls blocked."""
import argparse,copy,json,shutil,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from evaluate_independent import preregister,extract_checks,CONTRACT
from acceptance_budget import atomic
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.western_chat_ui import fresh_state
from meal_agent.service import execute_turn
from meal_agent.quantified import load_active_catalog
from evaluate_product_acceptance import check_plan


def replay(root,folder):
    contract=json.loads(CONTRACT.read_text());preregister(root,folder,contract)
    destination=folder/'offline-replay.json'
    if destination.exists():raise ValueError('Keep existing replay evidence.')
    results=[]
    with patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Paid model calls forbidden during replay')):
        for case in contract['intent']:
            original=json.loads((folder/'intent-cases'/(case['id']+'.json')).read_text())
            if 'parsed' not in original:
                results.append({'id':case['id'],'replayable':False,'reason':'No valid frozen parser output'});continue
            with tempfile.TemporaryDirectory(prefix='mealplan-replay-') as tmp:
                isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');(isolated/'data/verified').mkdir(parents=True)
                for name in ['western_catalog.json','meal_prep_library.json']:shutil.copy(root/'data/verified'/name,isolated/'data/verified'/name)
                (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
                state=fresh_state();session=isolated/'data/processed/sessions/case.json'
                if case['seed']=='planned':
                    items=[{'ingredient':k,'quantity':g,'unit':'g','state':s,'basis_confirmed':True,'operation':'set','replaces':None} for k,g,s in [('chicken_breast','700','raw'),('broccoli','600','raw'),('pasta','300','dry')]]
                    q={**empty_quantity(),'inventory_mode':'set','items':items,'complete_lunch':True,'allow_portion_adjustment':True,'target_scope':'per_meal','target_updates':[{'nutrient':'protein_g','bound':'min','value':'20','unit':'g'},{'nutrient':'energy_kcal','bound':'max','value':'1000','unit':'kcal'}]}
                    seed={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
                    state=execute_turn('Explicit non-model seed',state,None,None,{},isolated,session,direct_intent=seed,workflow='langgraph')['state']
                before=copy.deepcopy(state)
                outcome=execute_turn(case['text'],state,None,None,{},isolated,session,direct_intent=original['parsed'],workflow='langgraph')
                checks=extract_checks(case,original['parsed'],outcome,before)
                plan=outcome['state'].get('quantity_plan')
                if plan:
                    check_plan(plan,load_active_catalog(isolated,plan));checks.append({'check':'independent nutrition and stock arithmetic','passed':True})
                expected=[(c['check'],c['passed']) for c in original['checks']];actual=[(c['check'],c['passed']) for c in checks]
                results.append({'id':case['id'],'replayable':True,'same_as_first_pass':expected==actual and outcome['status']==original['status'],
                    'status':outcome['status'],'quantity_changed':outcome.get('quantity_changed',False),
                    'pending':outcome['state'].get('quantity_pending'),'plan_request':plan['request'] if plan else None,
                    'menu':[{'day':m['day'],'recipe_id':m['recipe_id'],'nutrition':m['nutrition'],'ingredients_g':m['ingredients_g']} for m in plan['meals']] if plan else None})
    report={'passed':all(r.get('same_as_first_pass',False) for r in results),'cases':len(results),'actual_model_calls':0,'results':results}
    atomic(destination,report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();r=replay(ROOT,a.folder);print(json.dumps({k:r[k] for k in ['passed','cases','actual_model_calls']}));raise SystemExit(0 if r['passed'] else 2)
