"""Offline quality/evaluation acceptance only; no installation or data rebuild."""
import copy,json,sys,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_discovery import search
from meal_agent.planning_repository import digest
from meal_agent.quantified import load_active_catalog,plan_quantified,replace_quantified,validate_plan
from meal_agent.quantified_storage import save_quantified,load_quantified
from evaluate_product_acceptance import check_plan
from evaluate_runtime_integration import operations,form_journey
from evaluate_product_readiness import recovery


def evaluate(root,out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True);checks=[]
 with patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Paid model calls blocked in offline acceptance')):
  for req,kind in [({'query':'chicken','max_minutes':20},'unsupported_time'),({'query':'chicken or beef'},'ambiguous_alternative')]:
   try:search(root,req)
   except ValueError:checks.append(dict(case=kind,passed=True))
   else:raise AssertionError('Unsupported/ambiguous condition was silently applied.')
  for req,kind in [({'query':'chicken','required':['moonroot_xyz']},'unknown_required_food'),({'query':'chicken','required':['chicken'],'excluded':['chicken']},'required_excluded_conflict')]:
   result=search(root,req);assert not result['results'];assert result['result_status']=='limited_matches';checks.append(dict(case=kind,passed=True))
  rare=search(root,{'query':'lamb garlic mint'});assert not rare['results'];checks.append(dict(case='unsupported_coverage_not_filled_with_unrelated_lamb',passed=True))
  duck=search(root,{'query':'duck orange'});assert duck['reviewed_formulation_supplements']>=1
  adapted=[r for r in duck['results'] if r['quantity_basis']=='project_authored_formulation'];assert adapted and all(r['source_attribution']['corpus']=='MealPlan reviewed formulations' for r in adapted)
  checks.append(dict(case='reviewed_duck_supplement_has_explicit_provenance',passed=True))
  with tempfile.TemporaryDirectory(prefix='mealplan-quality-local-') as tmp:
   isolated=Path(tmp);shutil.copytree(root/'data/verified',isolated/'data/verified');(isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
   c=load_active_catalog(isolated);req={'days':3,'inventory':[{'ingredient':'duck_meat','quantity':'600','unit':'g'}],'required_ingredients':['duck_meat'],'protein_groups':['duck'],'complete_lunch':True}
   plan=plan_quantified(c,req);check_plan(plan,c);assert all('duck_meat' in m['ingredients_g'] for m in plan['meals']);assert c['runtime_candidate_search']['reviewed_supplements']==3
   checks.append(dict(case='three_distinct_duck_mains_with_exact_stock_accounting',passed=True))
   name,_=save_quantified(isolated,plan,c);restored=load_quantified(isolated,name);assert restored==plan
   active=load_active_catalog(isolated,restored);validate_plan(restored,active)
   before=copy.deepcopy(active);swapped=replace_quantified(active,restored,1,protein_groups=['legume']);assert swapped['status']=='no_alternative' and active==before and swapped['plan']==plan
   checks.append(dict(case='reviewed_menu_restore_and_failed_swap_preserve_snapshot',passed=True))
  contract=json.loads((root/'config/evaluation/two-packages-v1.json').read_text());frozen=json.loads((out/'final-regression/after.json').read_text());per_query=[]
  for q,old in zip(contract['queries'],frozen):
   req={k:v for k,v in q.items() if k!='id'};req.update(method='bm25',limit=5);new=search(root,req)
   assert [r['recipe_id'] for r in old['response']['results']]==[r['recipe_id'] for r in new['results']]
   per_query.append(dict(id=q['id'],same_order=True))
  # These operations use the installed local assets only. They do not rebuild
  # data, set up an environment, start a VM, or call the model.
  op=operations(root);ui=form_journey(root);recover=recovery(root)
 report=dict(passed=True,quality_controls=checks,installed_runtime_operations=op,ui_journey=ui,recovery=recover,frozen_query_replays=per_query,paid_calls=0,reproduction_work_performed=False,
   production_code_sha256={str(p.relative_to(root)):digest(p) for p in sorted((root/'src/meal_agent').glob('*.py'))})
 (out/'product-acceptance.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 out=ROOT/'data/processed/two-work-packages-v1';r=evaluate(ROOT,out);print(json.dumps(dict(passed=r['passed'],quality_controls=len(r['quality_controls']),runtime_operations=len(r['installed_runtime_operations']),recovery_checks=len(r['recovery']['checks']),query_replays=len(r['frozen_query_replays']),paid_calls=0)))
