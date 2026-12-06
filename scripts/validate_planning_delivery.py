"""Independent all-row source, nutrient arithmetic and release-size validation.

A successful structural audit is separate from sampled semantic quality review.
No output is labeled a final release by this validator alone.
"""
import argparse,csv,gzip,hashlib,json,math,sys,zipfile,random,heapq
from collections import Counter
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.recipenlg_audit import string_list,recipe_identity
from meal_agent.source_standardization import nutrient_profile

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def run(build):
 report=json.loads((build/'report.json').read_text());source=build/'recipe-candidates.jsonl.gz';cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
 with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 units=json.loads((ROOT/'config/recipe_recovery_policy.json').read_text())['mass_grams']
 todo={};ids=set();versions=set();comps=set();errors=Counter();counts=Counter();samples=[];randomizer=random.Random(20261203);nutrients=['energy_kcal','protein_g','fat_g','carbohydrate_g']
 def check(condition,key):
  if not condition:errors[key]+=1
 for raw in gzip.open(source,'rt'):
  r=json.loads(raw);counts['recipes_checked']+=1;rid=r['recipe_id'];check(rid not in ids,'duplicate_source_id');ids.add(rid);check(r['project_version_id'] not in versions,'duplicate_version_id');versions.add(r['project_version_id']);check(r['exact_composition_sha256'] not in comps,'exact_duplicate_composition');comps.add(r['exact_composition_sha256'])
  check(r['source_url'].startswith(('https://','http://')),'source_url_not_clickable');check(bool(r['instructions_original']),'missing_instructions');check(r['source']=='Gathered','wrong_source_partition');check(r['all_material_inputs_mapped'] is True,'incomplete_major_inputs');check([x['original_text'] for x in r['ingredients']]==r['ingredients_original'],'original_ingredient_array_changed')
  expected_sha=hashlib.sha256(json.dumps([r['title'],r['ingredients_original'],r['instructions_original']],ensure_ascii=False,separators=(',',':')).encode()).hexdigest();check(expected_sha==r['source_text_sha256'],'source_text_sha_mismatch');todo[r['original_csv_record']]=(rid,expected_sha)
  totals={k:Fraction(0) for k in nutrients};mass=Fraction(0)
  for x in r['ingredients']:
   ref=x['nutrition_reference']
   if ref is None:check(x['role'] in {'ordinary','metadata'} and bool(x.get('omission_note')),'unmapped_non_ordinary_input');continue
   check(ref['fdc_id'] in foods,'foreign_fdc_id');f=foods.get(ref['fdc_id'])
   if not f:continue
   profile=nutrient_profile(f)['per_100g'];check(ref['per_100g']==profile,'nutrients_not_from_pinned_usda');g=Fraction(ref['estimated_edible_grams_rational']);mass+=g;check(g>0,'nonpositive_input_weight');check(ref['source_author_facts_replaced'] is False,'project_estimate_claimed_as_author_fact')
   for k in nutrients:
    calculated=g*Fraction(profile[k])/100;given=Fraction(ref['nutrients'][k]);check(abs(calculated-given)<=Fraction(1,1000000),'ingredient_nutrient_equation');totals[k]+=given;counts['nutrient_equations_checked']+=1
   if x['source_measure_kind']=='mass' and not x['quantity_interpretation']['quantity_is_project_estimate']:
    # Source mass is checked against the frozen unit table, unless an explicit
    # edible-yield estimate or weighing-form adaptation was disclosed.
    expected=Fraction(x['source_quantity_rational'])*Fraction(units[x['source_unit']]);check(g<=expected*Fraction(10001,10000),'explicit_source_mass_increased')
   counts['ingredient_references_checked']+=1
  for k in nutrients:check(abs(totals[k]-Fraction(r['estimated_batch_input_nutrients'][k]))<=Fraction(1,1000000),'batch_nutrient_equation')
  check(abs(mass-Fraction(r['estimated_batch_input_mass_g']))<=Fraction(1,1000000),'batch_mass_equation')
  scale=Fraction(r['project_600_kcal_portion_scale_rational']);check(abs(scale*totals['energy_kcal']-600)<Fraction(1,10000),'portion_scaling_equation')
  sample_score=int(hashlib.sha256(('quality-sample-20261203|'+rid).encode()).hexdigest(),16)
  if len(samples)<500:heapq.heappush(samples,(-sample_score,rid,r))
  elif sample_score < -samples[0][0]:heapq.heapreplace(samples,(-sample_score,rid,r))
 csv.field_size_limit(10000000);raw_path=ROOT/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv'
 for n,row in enumerate(csv.DictReader(raw_path.open(encoding='utf-8-sig',newline='')),1):
  if n not in todo:continue
  rid,sha=todo.pop(n);actual=hashlib.sha256(json.dumps([row['title'],string_list(row['ingredients']),string_list(row['directions'])],ensure_ascii=False,separators=(',',':')).encode()).hexdigest();check(recipe_identity(row['link'])==rid,'raw_recipe_identity_mismatch');check(actual==sha,'original_source_facts_changed');counts['raw_source_records_verified']+=1
 check(not todo,'source_rows_not_found');check(counts['recipes_checked']==report['counts']['whole_recipe_candidates_written'],'compiler_count_mismatch')
 (build/'semantic-review-sample.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in sorted((x[2] for x in samples),key=lambda x:x['recipe_id'])))
 result={'status':'passed_structural_checks' if not errors else 'failed','counts':dict(counts),'errors':dict(errors),'at_least_100000_candidates':counts['recipes_checked']>=100000,'candidate_sha256':digest(source),'sample_size':len(samples),'sample_seed':20261203,'sample_method':'lowest_sha256_quality_sample_20261203_and_source_id_stable_under_curation','semantic_review_status':'pending','final_release_qualified':False,'limits':['Full source identity and nutrient arithmetic checks do not establish culinary proxy accuracy.','Live availability of every original external webpage has not been checked.']}
 (build/'independent-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True);return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);a=p.parse_args();run(a.build)
