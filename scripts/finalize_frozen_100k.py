"""Release only validated source recipes; no further food-annotation worker.
Uses frozen candidate data and budget-capped Google semantic sample review.
"""
import argparse,json,sys,hashlib,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from meal_agent.typed_food_references import typed_defect
from run_local_food_completion import atomic,sha
from select_planning_delivery import run as select
from validate_planning_delivery import run as validate
from review_delivery_sample_google import run as review
from package_planning_delivery import run as package
from rebuild_delivery_from_annotations import rebuild
BASE=ROOT/'data/processed/m5-data'
def run(build):
 build=build.resolve();report=json.loads((build/'report.json').read_text())
 assert report['implementation_unchanged_during_run']
 assert report['counts']['whole_recipe_candidates_written']>=100000
 exclusions=json.loads((build/'release-quality-exclusions.json').read_text()) if (build/'release-quality-exclusions.json').exists() else {'recipe_ids':[],'food_pairs':[]};exclusions['selection_policy']='product-state-guards-4';state=BASE/'100k-delivery-pipeline-state.json';diagnostics=[]
 def status(phase,**kw):
  value=dict(status=phase,target_source_recipes=100000,build=str(build.relative_to(ROOT)),**kw);atomic(state,value);print(json.dumps(value),flush=True)
 output=ROOT/'data/delivery/mealplan-100k-v1'
 for attempt in range(12):
  ex=build/f'final-review-exclusions-{attempt:02d}.json';atomic(ex,exclusions)
  expected=build/('selection-'+hashlib.sha256(json.dumps(exclusions,sort_keys=True).encode()).hexdigest()[:12])
  status('selecting_100000_source_recipes',attempt=attempt)
  selection=expected if expected.exists() else select(build,exclusions=ex)
  if not json.loads((selection/'report.json').read_text())['target_met']:raise RuntimeError('Not enough recipes after quality exclusions; preserve all artifacts and expand the existing source pool')
  status('validating_selected_source_and_nutrient_equations',selection=str(selection.relative_to(ROOT)))
  v=json.loads((selection/'independent-validation.json').read_text()) if (selection/'independent-validation.json').exists() else validate(selection)
  assert v['status']=='passed_structural_checks' and v['counts']['recipes_checked']==100000
  status('reviewing_source_grounded_semantic_sample',sample_size=300,selection=str(selection.relative_to(ROOT)))
  r=review(selection,limit=300,batch_size=2);diagnostics.append(dict(attempt=attempt,selection=str(selection.relative_to(ROOT)),reviewed=r['reviewed'],passed=r['passed'],failed=r['failed'],uncertain=r['uncertain'],format_errors=r['format_errors']))
  atomic(build/'release-review-history.json',diagnostics)
  if r['format_errors']:raise RuntimeError('Semantic review incomplete; preserve reservations/cache. Do not discard recipes due to infrastructure failure.')
  bad=[x for x in r['results'] if x['decision']!='pass']
  if not bad:
   status('packaging_100000_source_recipes')
   package(selection,output)
   shutil.copyfile(build/'release-review-history.json',output/'release-review-history.json')
   controls=Path((BASE/'latest-google-review-controls.txt').read_text().strip());cr=json.loads((controls/'semantic-review/report.json').read_text());assert len(cr['results'])==8 and all(x['decision']==('fail' if i<4 else 'pass') for i,x in enumerate(cr['results']));shutil.copytree(controls,output/'semantic-review-controls')
   shutil.copyfile(BASE/'semantic-review-budget.json',output/'review-budget-ledger.json')
   parent=json.loads((build/'report.json').read_text()).get('parent_build')
   if parent:
    prior=ROOT/parent/'selection-8e13454022c1/semantic-review/report.json'
    if prior.exists():shutil.copyfile(prior,output/'diagnostic-review-before-systematic-repair.json')
   old=BASE/'planning-delivery-build-20261203T214636000520Z/selection-8e13454022c1/semantic-review/report.json'
   if old.exists():shutil.copyfile(old,output/'pre-repair-diagnostic-review.json')
   q=json.loads((output/'quality-report.json').read_text());q['reviewer_injected_error_controls']={'cases':8,'expected_decisions_matched':8,'injected_errors_detected':4,'unchanged_controls_passed':4};q['release_sample_curation_history']=diagnostics;q['review_sampling_limit']='Final retained/replacement sample is curated after discovered errors. The final pass count is not an unbiased population error-rate estimate.';atomic(output/'quality-report.json',q)
   status('checking_full_source_reconstruction',output=str(output.relative_to(ROOT)))
   raw=ROOT/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv'
   rebuilt=output/'reproduction-check.jsonl.gz';rebuild(output,raw,rebuilt)
   m=json.loads((output/'manifest.json').read_text());assert sha(rebuilt)==sha(output/'recipes.jsonl.gz')
   m.update(status='complete_100000_source_recipes_reproduction_passed',reproduction_byte_identical=True,files_sha256={str(p.relative_to(output)):sha(p) for p in output.rglob('*') if p.is_file() and p.name!='manifest.json'});atomic(output/'manifest.json',m)
   atomic(output/'reproduction-result.json',dict(status='passed',source_recipes=100000,byte_identical=True,sha256=sha(rebuilt)))
   m['files_sha256']['reproduction-result.json']=sha(output/'reproduction-result.json');atomic(output/'manifest.json',m)
   status('complete',delivered_source_recipes=100000,output=str(output.relative_to(ROOT)),reproduction_byte_identical=True);return output
  sample_rows={a['recipe_id']:a for a in map(json.loads,(selection/'semantic-review-sample.jsonl').open())}
  for x in bad:
   exclusions['recipe_ids'].append(x['recipe_id'])
   for pair in x['flagged_pairs']:
    # A source-dependent cooking instruction or quantity error does not imply
    # every occurrence of the same legitimate food/reference pair is wrong.
    matches=[i for i in sample_rows[x['recipe_id']]['ingredients'] if i['project_food_text']==pair['source'] and i['nutrition_reference'] and i['nutrition_reference']['fdc_id']==pair['fdc_id']]
    if x['reason']=='wrong_food' and any(typed_defect(dict(food_text=i['project_food_text'],raw_line=i['original_text'],unit=i['source_unit']),dict(description=i['nutrition_reference']['description'])) for i in matches):exclusions['food_pairs'].append([pair['source'],pair['fdc_id']])
  exclusions['recipe_ids']=sorted(set(exclusions['recipe_ids']));exclusions['food_pairs']=[list(x) for x in sorted(set(tuple(x) for x in exclusions['food_pairs']))]
  atomic(build/'release-quality-exclusions.json',exclusions)
  status('quarantining_failed_food_reference_pairs_globally',excluded_pairs=len(exclusions['food_pairs']),sample_records_flagged=len(bad))
 raise RuntimeError('Review rounds exhausted; not delivered')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);a=p.parse_args()
 try:run(a.build)
 except Exception as e:
  atomic(BASE/'100k-delivery-pipeline-state.json',dict(status='failed_not_delivered',error=str(e),target_source_recipes=100000));raise
