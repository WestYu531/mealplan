"""Replay a frozen model-annotation snapshot and verify every applied record."""
import argparse,gzip,json,sys,zipfile
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from apply_bulk_food_mappings import FIELD,SUMMARY,key,load_proposals,previous_nutrition,summarize
from meal_agent.bulk_food_validation import convert
from meal_agent.count_standards import decimal_text

def validate(folder):
 report=json.loads((folder/'report.json').read_text());source=ROOT/report['input_dataset'];assert digest(source)==report['input_sha256']
 for name,h in report['implementation_sha256'].items():assert digest(ROOT/name)==h,name
 for name,h in report['protected_active_hashes'].items():assert digest(ROOT/name)==h,name
 for name,h in report['cached_response_sha256'].items():assert digest(ROOT/name)==h,name
 job=ROOT/report['annotation_job'];assert digest(job/'job-input.json')==report['annotation_job_input_sha256'];proposals,_,_,receipts,_=load_proposals(job,allow_partial=True,state_snapshot=folder/'annotation-state-snapshot.json');assert receipts==report['cached_response_sha256']
 cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());assert digest(ROOT/cfg['source_archive'])==report['source_usda_sha256']
 with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 n=after=before=mapped=equations=0
 with gzip.open(source,'rt') as old,gzip.open(folder/'source-recipe-batches-bulk-reference.jsonl.gz','rt') as new:
  for a,b in zip_longest(old,new):
   assert a is not None and b is not None;l=json.loads(a);r=json.loads(b);n+=1;assert r[SUMMARY]==summarize(r);after+=r[SUMMARY]['all_core_and_high_impact_mapped'];r.pop(SUMMARY);before+=l['package_major_ingredient_nutrition_reference_estimate']['all_core_and_high_impact_mapped']
   for left,right in zip(l['normalized_ingredients'],r['normalized_ingredients'],strict=True):
    result=right.pop(FIELD,None);p=proposals.get(key(left))
    if previous_nutrition(left) or p is None:assert result is None;continue
    expected=convert(left,p,foods[p['fdc_id']])
    if expected['status']=='reference_nutrition_estimate_available':
     assert result==expected;mapped+=1;g=Fraction(result['grams_rational']);assert g>0
     if left['kind']=='mass':assert g==Fraction(left['source_input_mass_g_rational'])
     if left['kind']=='package_mass':assert g==Fraction(left['package_gross_mass_g_rational'])
     assert result['grams_estimate']==decimal_text(g)
     for k,v in result['reference_nutrients']['per_100g'].items():assert result['nutrition_estimate'][k]==decimal_text(g*Fraction(v)/100);equations+=1
    else:assert result is None
   assert l==r
 c=report['counts'];assert n==c['recipes_processed'] and mapped==c['new_mapped_input_lines'] and before==c['previous_reference_complete'] and after==c['reference_complete_after']
 result={'recipes_compared':n,'new_reference_estimates_replayed':mapped,'nutrient_equations_checked':equations,'all_prior_fields_and_estimates_preserved':True,'frozen_response_snapshot_verified':True,'all_record_summaries_replayed':True,'previous_reference_complete':before,'reference_complete_after':after,'newly_qualified_recipes':0,'preview_only':report['preview_partial_annotations']}
 (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n');m=json.loads((folder/'manifest.json').read_text());m['outputs_sha256']['validation.json']=digest(folder/'validation.json');(folder/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(result),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);validate(p.parse_args().folder)
