"""Actual parser -> planner checks for rule edits, stock retention and global scope.

Run after the first-pass evaluation. Explicit grammar rules are application tools,
not raw-model accuracy. All writes are under an isolated temporary root.
"""
import argparse,copy,json,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.model_provider import intent_parser
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.service import execute_turn
from meal_agent.western_chat_ui import fresh_state
from meal_agent.quantified import load_active_catalog,validate_plan
from evaluate_product_acceptance import check_plan


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
 if out.exists():raise SystemExit('Use a new output directory to retain first outcomes.')
 out.mkdir(parents=True);checks=[]
 with tempfile.TemporaryDirectory(prefix='mealplan-presence-') as folder:
  root=Path(folder);shutil.copytree(ROOT/'config',root/'config');(root/'data/verified').mkdir(parents=True)
  shutil.copy2(ROOT/'data/verified/western_catalog.json',root/'data/verified/western_catalog.json')
  (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
  path=root/'data/processed/sessions/presence.json';parser=intent_parser(root)
  known=load_active_catalog(root)
  q={**empty_quantity(),'inventory_mode':'set','items':[dict(ingredient=known['foods'][k]['label'],quantity=g,unit='g',state=form,basis_confirmed=True,operation='set',replaces=None)
       for k,g,form in [('cod','500','raw'),('broccoli','600','raw'),('olive_oil','100','as_sold')]]}
  direct={**empty_intent('plan'),'planning_mode':'quantified','days':3,'ingredient_context':'inventory','quantity':q}
  state=execute_turn('Confirmed example.',fresh_state(),parser,None,{},root,path,direct_intent=direct,workflow='langgraph')['state']
  if not state.get('quantity_plan'):raise AssertionError('Seed did not produce a plan: '+str(state.get('quantity_pending')))
  for text in ['Use cod in at least one lunch.','Only fish mains are allowed.',
               'Please omit onions from my lunches.','Remove the requirement to use cod; keep the other conditions.']:
   stock=copy.deepcopy(state['quantity_plan']['request']['inventory'])
   result=execute_turn(text,state,parser,None,{},root,path,workflow='langgraph');state=result['state']
   plan=state['quantity_plan'];catalog=load_active_catalog(root,plan);detail=check_plan(plan,catalog)
   if result['status']!='planned':raise AssertionError('Expected a planned result: '+str(result['message']))
   assert plan['request']['inventory']==stock
   if text.startswith('Use'):assert 'cod' in plan['request']['required_ingredients'] and any('cod' in m['ingredients_g'] for m in plan['meals'])
   if text.startswith('Only'):
    assert plan['request']['protein_groups']==['fish']
    by={r['id']:r for r in catalog['recipes']};assert all(by[m['recipe_id']]['group']=='fish' for m in plan['meals'])
   if text.startswith('Please'):assert 'onion' in plan['request']['excluded']
   if text.startswith('Remove'):assert 'cod' not in plan['request']['required_ingredients'] and any(i['ingredient']=='cod' for i in plan['request']['inventory'])
   row=dict(text=text,passed=True,status=result['status'],stock_unchanged=True,arithmetic=detail,usage=result.get('usage'))
   checks.append(row);print(json.dumps({k:row[k] for k in ['text','passed','status']}),flush=True)
  before=copy.deepcopy(state['quantity_plan'])
  result=execute_turn('Replace lunch day 2 with chicken.',state,parser,None,{},root,path,workflow='langgraph')
  assert result['state']['quantity_plan']==before,'A one-day swap silently overrode the whole-menu fish restriction.'
  checks.append(dict(text='Conflicting chicken swap while only fish allowed',passed=True,menu_unchanged=True,status=result['status']))
 result=dict(passed=True,checks=checks,user_sessions_touched=False,paid_api_calls=0)
 (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,checks=len(checks))),flush=True)


if __name__=='__main__':main()
