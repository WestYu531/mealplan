"""Exercise current tools with frozen intent outputs; no new model accuracy claim."""
import argparse,copy,json,shutil,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.intent import empty_intent,empty_quantity,retain_explicit_target_units
from meal_agent.western_chat_ui import fresh_state
from meal_agent.service import execute_turn
from meal_agent.quantified import load_active_catalog
from evaluate_product_acceptance import check_plan
from evaluate_independent import extract_checks

def evaluate(root,source,out):
 if Path(out).exists():raise ValueError('Preserve the previous regression result.')
 contract=json.loads((root/'config/evaluation/independent-v1.json').read_text());rows=[]
 with patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Paid model requests blocked')):
  for case in contract['intent']:
   cached=json.loads((Path(source)/'intent-cases'/(case['id']+'.json')).read_text())
   if 'parsed' not in cached:rows.append(dict(id=case['id'],passed=False,error='No original parsed output'));continue
   with tempfile.TemporaryDirectory(prefix='mealplan-cached-regression-') as tmp:
    isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');(isolated/'data/verified').mkdir(parents=True)
    for name in ['western_catalog.json','meal_prep_library.json']:shutil.copy2(root/'data/verified'/name,isolated/'data/verified'/name)
    (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1');state=fresh_state();session=isolated/'data/processed/case.json'
    try:
     if case['seed']=='planned':
      items=[dict(ingredient=k,quantity=g,unit='g',state=s,basis_confirmed=True,operation='set',replaces=None) for k,g,s in [('chicken_breast','700','raw'),('broccoli','600','raw'),('pasta','300','dry')]]
      q={**empty_quantity(),'inventory_mode':'set','items':items,'complete_lunch':True,'allow_portion_adjustment':True,'target_scope':'per_meal','target_updates':[dict(nutrient='protein_g',bound='min',value='20',unit='g'),dict(nutrient='energy_kcal',bound='max',value='1000',unit='kcal')]}
      seed={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
      initial=execute_turn('Explicit non-model seed',state,None,None,{},isolated,session,direct_intent=seed,workflow='langgraph');assert initial['status']=='planned';state=initial['state']
     before=copy.deepcopy(state);parsed=retain_explicit_target_units(cached['parsed'],case['text'])
     outcome=execute_turn(case['text'],state,None,None,{},isolated,session,direct_intent=parsed,workflow='langgraph');checks=extract_checks(case,parsed,outcome,before)
     plan=outcome['state'].get('quantity_plan')
     if plan:check_plan(plan,load_active_catalog(isolated,plan))
     rows.append(dict(id=case['id'],passed=all(x['passed'] for x in checks),checks=checks,status=outcome['status'],plan_arithmetic_valid=True,original_strict_passed=cached['passed']))
    except Exception as exc:rows.append(dict(id=case['id'],passed=False,error_type=type(exc).__name__,error=str(exc)))
   print(json.dumps({'case':case['id'],'passed':rows[-1]['passed'],'error':rows[-1].get('error_type')}),flush=True)
 report=dict(scope='Current-tool development regression using 40 previously observed frozen parser outputs plus the current unit guard. NOT new live or held-out model accuracy. Strict parser-slot failures are retained.',cases=len(rows),strict_passed=sum(x['passed'] for x in rows),exceptions=sum('error' in x for x in rows),arithmetic_valid_cases=sum(x.get('plan_arithmetic_valid',False) for x in rows),paid_calls=0,results=rows)
 Path(out).write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=evaluate(ROOT,a.source,a.output);print(json.dumps({k:v for k,v in r.items() if k!='results'}))
