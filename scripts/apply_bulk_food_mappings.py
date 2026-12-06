"""Apply cached, source-constrained proposals after independent attribute guards.

A reference-complete record is still not automatically a final qualified recipe.
The model never supplies macro values or source weights; original facts stay intact.
"""
import argparse,gzip,json,sys,time,zipfile
from pathlib import Path
from fractions import Fraction
from collections import Counter
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.bulk_food_validation import convert
from meal_agent.volume_standards import identity
from meal_agent.count_standards import decimal_text
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from run_100k_annotation_job import validate_reply
SOURCE='data/processed/m5-data/package-standardized-20261203T041735261685Z/source-recipe-batches-package-standardized.jsonl.gz'
FIELD='bulk_source_constrained_reference';SUMMARY='bulk_main_ingredient_reference_summary'
FILES=['scripts/apply_bulk_food_mappings.py','scripts/validate_bulk_food_mappings.py','scripts/check_bulk_food_validation.py','src/meal_agent/bulk_food_validation.py','scripts/run_100k_annotation_job.py','src/meal_agent/volume_standards.py','src/meal_agent/count_standards.py','src/meal_agent/source_standardization.py']

def previous_nutrition(line):
 for k in ['package_food_estimate','nutrition_expansion_estimate','volume_mass_reference_estimate']:
  r=line.get(k,{})
  if r.get('status')=='reference_nutrition_estimate_available':return r['nutrition_estimate']
 return line.get('nutrition_estimate_from_count')
def summarize(recipe):
 totals={k:Fraction(0) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']};included=[];missing=[];other=[]
 for i,l in enumerate(recipe['normalized_ingredients']):
  r=l.get(FIELD,{});n=r.get('nutrition_estimate') if r.get('status')=='reference_nutrition_estimate_available' else previous_nutrition(l)
  if n:
   included.append(i)
   for k,v in n.items():totals[k]+=Fraction(v)
  elif l['role'] in {'core','high_impact'}:missing.append(i)
  else:other.append(i)
 return {'all_core_and_high_impact_mapped':bool(included) and not missing and any(l['role']=='core' for l in recipe['normalized_ingredients']),'included_indices':included,'unresolved_major_indices':missing,'unmapped_ordinary_indices':other,'estimated_nutrients_for_mapped_inputs':{k:decimal_text(v) for k,v in totals.items()},'scope':'Estimated mapped inputs, not measured finished-meal nutrition. Omitted inputs are not assumed zero.'}
def key(line):return (identity(line['food_text']) or 'unparsed:'+line['food_text'].casefold(),line['kind'],line['unit'] if line['kind'] in {'count','count_or_unit_unspecified'} else None)
def load_proposals(job,allow_partial=False,state_snapshot=None):
 job=job.resolve()
 report=json.loads((job/'report.json').read_text());inp=job/'job-input.json';assert digest(inp)==report['input_file_sha256'];data=json.loads(inp.read_text());cases={c['case_id']:c for c in data['cases']};catalog={f['fdc_id']:f for f in data['catalog']}
 for attempt in range(5):
  try:state=json.loads((state_snapshot or job/'annotation-results/state.json').read_text());break
  except json.JSONDecodeError:
   if attempt==4:raise
   time.sleep(.05)
 if not allow_partial and len(state['completed_case_ids'])!=len(cases):raise ValueError('Annotation pass is not complete; --allow-partial is a forecast, not a release')
 proposals={};receipts={};audit=Counter()
 for b in state['batches']:
  path=job/'annotation-results'/f"batch-{b['batch_index']:05d}.json"
  if b['status'] not in ['recorded_not_approved','response_needs_review']:continue
  assert digest(path)==b['response_sha256'];receipts[str(path.relative_to(ROOT))]=digest(path);r=json.loads(path.read_text())
  if r['status']=='recorded_not_approved':rows=r['validated_proposals']
  else:
   try:
    parsed=json.loads(r['response_text'])
    if isinstance(parsed,dict):parsed=parsed.get('results',parsed.get('mappings',[]))
    rows=[]
    for item in parsed:
     if not isinstance(item,dict) or item.get('case_id') not in b['case_ids']:continue
     good,bad=validate_reply([item],[cases[item['case_id']]],catalog);rows+=good
   except Exception:rows=[]
  for p in rows:
   audit[p['status']]+=1
   if p['status'] in {'exact_reference','declared_default'}:proposals[key(cases[p['case_id']]) if 'food_text' in cases[p['case_id']] else (cases[p['case_id']]['mapping_key'],cases[p['case_id']]['kind'],cases[p['case_id']]['unit'])]=p
 return proposals,report,state,receipts,dict(audit)
def run(job,output=None,allow_partial=False):
 job=job.resolve()
 proposals,job_report,state,receipts,audit=load_proposals(job,allow_partial)
 source=ROOT/SOURCE;assert digest(source)==job_report['input_dataset_sha256'];m=json.loads((source.parent/'manifest.json').read_text());assert digest(source)==m['outputs_sha256'][source.name]
 cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/cfg['source_archive'];assert digest(archive)==job_report['source_usda_sha256']
 with zipfile.ZipFile(archive) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('bulk-reference-%Y%m%dT%H%M%S%fZ')
 if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Use a new m5-data directory')
 out.mkdir(parents=True);protected={name:digest(ROOT/name) for name in ['data/verified/western_catalog.json','data/verified/meal_prep_library.json']}
 for name in FILES:
  p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes())
 (out/'annotation-state-snapshot.json').write_text(json.dumps(state,indent=2)+'\n');(out/'validated-proposal-snapshot.json').write_text(json.dumps(list(proposals.values()),ensure_ascii=False,indent=2)+'\n')
 counts=Counter();reasons=Counter();fdcs=Counter();missingkeys=Counter();single=Counter();hist=Counter();examples=[]
 with gzip.open(source,'rt') as src,compressed_text(out/'source-recipe-batches-bulk-reference.jsonl.gz') as dst:
  for raw in src:
   r=json.loads(raw);counts['recipes_processed']+=1;new=0;before=r['package_major_ingredient_nutrition_reference_estimate']['all_core_and_high_impact_mapped']
   for i,l in enumerate(r['normalized_ingredients']):
    if previous_nutrition(l):continue
    p=proposals.get(key(l))
    if p is None:continue
    result=convert(l,p,foods[p['fdc_id']])
    if result['status']=='reference_nutrition_estimate_available':l[FIELD]=result;new+=1;counts['new_mapped_input_lines']+=1;counts['new_'+l['kind']+'_lines']+=1;fdcs[p['fdc_id']]+=1
    else:reasons[result['reason']]+=1
   s=summarize(r);r[SUMMARY]=s;after=s['all_core_and_high_impact_mapped'];assert after or not before
   counts['previous_reference_complete']+=before;counts['reference_complete_after']+=after;counts['newly_reference_complete']+=after and not before;counts['recipes_with_new_estimates']+=new>0
   keys={key(r['normalized_ingredients'][i])[0] for i in s['unresolved_major_indices']};hist[len(keys)]+=1
   for k in keys:missingkeys[k]+=1
   if len(keys)==1:single[next(iter(keys))]+=1
   if after and not before and len(examples)<20:examples.append({'recipe_id':r['recipe_id'],'title':r['title'],'source_url':r['source_url']})
   assert r['final_planning_qualified'] is False and r['batch_nutrients'] is None;dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
   if counts['recipes_processed']%100000==0:print(json.dumps(dict(counts)),flush=True)
 assert counts['recipes_processed']==342806 and counts['previous_reference_complete']==5225
 assert all(digest(ROOT/n)==h for n,h in protected.items())
 report={'schema_version':'cached-bulk-food-reference-1','counts':dict(counts),'preview_partial_annotations':allow_partial,'annotation_job':str(job.relative_to(ROOT)),'annotation_job_input_sha256':job_report['input_file_sha256'],'annotation_case_count':job_report['ingredient_kind_cases'],'completed_annotation_cases':len(state['completed_case_ids']),'model_proposal_statuses':audit,'proposal_cases_available':len(proposals),'attribute_or_dimension_rejections':dict(reasons.most_common()),'source_reference_food_counts':dict(fdcs.most_common()),'remaining_gap_histogram':dict(sorted(hist.items())),'top_single_remaining_gaps':single.most_common(50),'top_remaining_gaps':missingkeys.most_common(50),'input_dataset':SOURCE,'input_sha256':digest(source),'source_usda_sha256':cfg['source_sha256'],'cached_response_sha256':receipts,'implementation_sha256':{n:digest(ROOT/n) for n in FILES},'protected_active_hashes':protected,'newly_qualified_recipes':0,'model_calls_by_this_stage':0,'limits':['Only automatic reference coverage is measured; no qualified-recipe promotion.','All model IDs/portions are source-constrained and incompatible explicit attributes are rejected.','Original author facts, prior estimates, batch nutrition and active catalogs remain immutable.','Partial-annotation previews must not be called a final release.']}
 (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n');print(json.dumps({'output':str(out),'counts':dict(counts)}),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('--output-dir',type=Path);p.add_argument('--allow-partial',action='store_true');a=p.parse_args();run(a.job,a.output_dir,a.allow_partial)
