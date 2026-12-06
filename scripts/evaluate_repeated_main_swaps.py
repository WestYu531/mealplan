"""Real 100k-corpus swap regression in an isolated root; no model or user-state writes."""
import argparse,copy,json,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.quantified import load_active_catalog,validate_request,plan_quantified,replace_quantified
from evaluate_product_acceptance import check_plan


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
 if out.exists():raise SystemExit('Use a new directory to preserve prior outcomes.')
 out.mkdir(parents=True)
 with tempfile.TemporaryDirectory(prefix='mealplan-repeated-main-') as f:
  work=Path(f);(work/'data/verified').mkdir(parents=True);shutil.copy2(ROOT/'data/verified/western_catalog.json',work/'data/verified/western_catalog.json')
  (work/'indexes').mkdir();(work/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
  c=load_active_catalog(work)
  request=validate_request(dict(days=3,complete_lunch=True,inventory=[dict(ingredient=k,quantity=g,unit='g') for k,g in [('chicken_breast','600'),('beef_sirloin','600'),('potato','600'),('tomato','500'),('zucchini','500')]],targets={},excluded=[]),c)
  plan=plan_quantified(c,request);assert plan['status']=='estimated'
  def counts(p):
   by={r['id']:r for r in c['recipes']};groups=[by[m['recipe_id']]['group'] for m in p['meals']]
   return {g:groups.count(g) for g in set(groups)}
  rows=[dict(step='initial',groups=counts(plan),ids=[m['recipe_id'] for m in plan['meals']])]
  (out/'initial-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
  for i in range(6):
   by={r['id']:r for r in c['recipes']};day=next(m['day'] for m in plan['meals'] if by[m['recipe_id']]['group']=='beef')
   before=copy.deepcopy(plan);result=replace_quantified(c,plan,day)
   assert result['status']=='replaced',result.get('message',result['status'])
   plan=result['plan'];check_plan(plan,c)
   assert {'beef','chicken'}<=set(counts(plan)),counts(plan)
   assert plan['request']['inventory']==before['request']['inventory']
   assert all(next(m for m in plan['meals'] if m['day']==old['day'])==old for old in before['meals'] if old['day']!=day)
   row=dict(step=i+1,changed_day=day,groups=counts(plan),ids=[m['recipe_id'] for m in plan['meals']]);rows.append(row);print(json.dumps(row),flush=True)
  (out/'final-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
  result=dict(passed=True,swaps=6,rows=rows,inventory_preserved=True,other_days_unchanged=True,independent_arithmetic=True,real_user_sessions_touched=False,model_calls=0)
  (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
