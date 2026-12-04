"""Compile whole, source-preserving recipe versions from frozen evidence.

No paid or local inference. Outputs are release candidates until the independent
validator and sampled quality review complete. Original recipes are immutable.
"""
import argparse,copy,csv,gzip,hashlib,json,sys,time,zipfile
from collections import Counter
from datetime import datetime,timezone
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from apply_bulk_food_mappings import load_proposals,key
from meal_agent.count_standards import CountWeights,decimal_text
from meal_agent.volume_standards import VolumeNutrition,identity
from meal_agent.nutrition_expansion import ExpandedNutrition
from meal_agent.package_food_standards import PackageFoods
from meal_agent.cached_profile_transfer import CachedProfileTransfer
from meal_agent.planning_quantity_normalization import PlanningRecovery
from meal_agent.source_quantity_choices_v2 import interpretation
from meal_agent.local_food_estimates import apply_estimate,compatible
from meal_agent.project_reference_defaults import proposal as default_proposal,PROTEINS
from meal_agent.preparation_reference_transfer import PreparationTransfer
from meal_agent.recipe_source_pool import additional_gathered
from meal_agent.minor_material_prescription import prescribe
from meal_agent.reference_identity_audit import defect
from meal_agent.project_food_registry import ProjectFoodRegistry,food_key
from meal_agent.typed_reference_conversion import TypedConversion
from meal_agent.typed_food_references import typed_defect
from meal_agent.source_standardization import nutrient_profile
from meal_agent.planning_release_audit import blockers,exact_composition_key
from recover_recipe_evidence import compressed_text
from audit_recipenlg import digest

def atomic(p,v):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def run(out=None,limit=0):
 base=ROOT/'data/processed/m5-data';ptr=json.loads((base/'latest-planning-master.json').read_text());source=ROOT/ptr['cached_unit_transfer']/'recovered-master-candidates.jsonl.gz'
 semantic=ROOT/json.loads((base/'latest-semantic-food-candidates.json').read_text())['path']/'cases.json';entries=json.loads(semantic.read_text())
 local={};local_source=None
 if (base/'latest-local-food-job.json').exists():
  local_source=ROOT/json.loads((base/'latest-local-food-job.json').read_text())['path']/'accepted-proposals.json'
  if local_source.exists():local=json.loads(local_source.read_text())
 out=out or base/datetime.now(timezone.utc).strftime('planning-delivery-build-%Y%m%dT%H%M%S%fZ');out=out.resolve();out.mkdir(parents=True,exist_ok=False)
 if local_source and local_source.exists():(out/'frozen-local-proposals.json').write_bytes(local_source.read_bytes())
 frozen_files={str(Path(m.__file__).resolve().relative_to(ROOT)) for m in list(sys.modules.values()) if getattr(m,'__file__',None) and str(Path(m.__file__).resolve()).startswith(str(ROOT/'src')) and str(m.__file__).endswith('.py')}
 frozen_files.update(['scripts/compile_planning_delivery.py','scripts/apply_bulk_food_mappings.py','scripts/run_100k_annotation_job.py'])
 frozen_files.update(str(p.relative_to(ROOT)) for p in (ROOT/'config').glob('*.json'))
 frozen_hashes={}
 for name in sorted(frozen_files):
  data=(ROOT/name).read_bytes();frozen_hashes[name]=hashlib.sha256(data).hexdigest();p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
 atomic(out/'implementation-lock.json',frozen_hashes)
 cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/cfg['source_archive'];assert digest(archive)==cfg['source_sha256']
 with zipfile.ZipFile(archive) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 policy=json.loads((ROOT/'config/recipe_recovery_policy.json').read_text());parser=PlanningRecovery(policy,json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 count=CountWeights.load(ROOT);converters=[VolumeNutrition.load(ROOT),ExpandedNutrition.load(ROOT),PackageFoods.load(ROOT)]
 cloud,_,_,receipts,_=load_proposals(base/'100k-annotation-job-20261203T045416421997Z',allow_partial=False);transfer=CachedProfileTransfer(cloud,foods)
 defaults={}
 for e in entries:
  p=default_proposal(e,foods)
  if p:defaults[e['case']['mapping_key']]=p
 atomic(out/'frozen-rule-proposals.json',defaults)
 prep_transfer=PreparationTransfer(cloud,converters,entries,foods,local,defaults)
 registry=ProjectFoodRegistry(foods);typed=TypedConversion(foods);typed.bind_counts(count)
 container_profiles={}
 for converter in converters:
  for alias,rule in converter.aliases.items():
   if not defect(alias,foods[rule['fdc_id']]['description']):container_profiles.setdefault(food_key(alias),rule['fdc_id'])
 for k,p in cloud.items():
  if not defect(k[0],foods[p['fdc_id']]['description']):container_profiles.setdefault(food_key(k[0]),p['fdc_id'])
 for p in list(local.values())+list(defaults.values()):
  if not defect(p['source_compatible_variant'],foods[p['fdc_id']]['description']):container_profiles.setdefault(food_key(p['source_compatible_variant']),p['fdc_id'])
 counts=Counter();reasons=Counter();gaps=Counter();fdcs=Counter();kinds=Counter();seen=set();compositions=set();start=time.time()
 def reference(l,r):
  fid=r.get('fdc_id',r.get('reference_fdc_id'));f=foods.get(fid)
  if not f:return None
  if typed_defect(l,f):return None
  target,_=typed.types.choose(l)
  typed_authority=bool(target and target['fdcId']==fid)
  if target and not typed_authority:return None
  if l['quantity_clue'] and not r.get('typed_identity_validated'):
   recalculated=typed.convert(l,f)
   if recalculated is None:return None
   r=recalculated
  problem=compatible(l['food_text'],'',f,l['kind'],float(r.get('edible_yield_fraction',1)))
  if problem=='explicit_drained_state_not_supported' and 'cooked' in f['description'].casefold() and 'boiled' in f['description'].casefold() and 'liquid' not in f['description'].casefold():problem=None
  if problem=='prepared_food_category_not_requested' and 'miracle whip' in l['food_text'].casefold() and defect(l['food_text'],f['description']) is None:problem=None
  if not typed_authority and (problem or defect(l['food_text'],f['description'])):return None
  desc=f['description'].casefold()
  import re
  words=set(re.findall('[a-z]+',l['food_text'].casefold()));dw=set(re.findall('[a-z]+',desc))
  for special in ['bran','germ','protein','meatless','sweetened','dehydrated']:
   if not typed_authority and special in dw and special not in words:return None
  if not typed_authority and any(word in dw for word in ['mix','dinner','babyfood']) and not words&{'mix','dinner','babyfood','bisquick'}:return None
  if 'turkey' in desc or ('meatless' in desc and 'meatless' not in l['food_text']):return None
  g=r.get('grams_rational',r.get('grams_estimate_rational'))
  if g is None:return None
  try:g=Fraction(g)
  except (ValueError,TypeError):return None
  if not 0<g<=100000:return None
  if l['kind']=='package_mass' and 'drained' in desc and not r.get('edible_yield_fraction'):
   yield_fraction=Fraction('0.6' if any(w in desc for w in ['pineapple','mushroom','orange','tangerine']) else '0.65')
   g*=yield_fraction;r=dict(r,weight_is_estimate=True,basis='project_nominal_package_to_drained_input_estimate',assumptions=r.get('assumptions',[])+['Project package-to-edible fraction '+str(yield_fraction)+' applied; this is not an author measured drained weight.'])
  n=nutrient_profile(f)
  if n['missing_macros']:return None
  return dict(fdc_id=fid,description=f['description'],food_category=f.get('foodCategory',{}).get('description'),source_url=f'https://fdc.nal.usda.gov/food-details/{fid}/nutrients',estimated_edible_grams_rational=str(g),estimated_edible_grams=decimal_text(g),per_100g=n['per_100g'],nutrients={k:decimal_text(g*Fraction(v)/100) for k,v in n['per_100g'].items()},weight_basis=r.get('basis','source_backed_count_standard'),weight_is_estimate=r.get('weight_is_estimate',True),food_profile_is_reference_proxy=True,assumptions=r.get('assumptions',[]),model_case_id=r.get('model_case_id'),project_rule_version=r.get('project_rule_version'),usda_portion=r.get('source_portion',r.get('portion_evidence')),source_author_facts_replaced=False)
 @lru_cache(maxsize=150000)
 def resolve(raw):
  choice=interpretation(raw,parser);l=copy.deepcopy(choice['interpreted_quantity'])
  if l.get('project_food_alias'):l['food_text']=l['project_food_alias']
  result=None
  if l['role'] in {'ordinary','metadata'}:return choice,l,None
  if l['quantity_clue']:
   c=typed.convert(l)
   if c:result=reference(l,c)
  if result is None and l['quantity_clue']:
   c=registry.convert(l)
   if c:result=reference(l,c)
  if result is None and l['quantity_clue']:
   c=count.convert(l)
   if c.get('status')=='count_weight_estimate_available':result=reference(l,c)
   if result is None:
    for converter in converters:
     c=converter.convert(l)
     if c.get('status')=='reference_nutrition_estimate_available':result=reference(l,c)
     if result:break
   if result is None:
    c=transfer.convert(l,key(l)[0])
    if c:result=reference(l,c)
  if result is None:
   applied=prep_transfer.convert(l,parser)
   if applied:
    candidate_l,c=applied;result=reference(candidate_l,c)
    if result:l=candidate_l
  if result is None and l['quantity_rational'] is not None:
   for p in [local.get(identity(l['food_text'])),defaults.get(identity(l['food_text']))]:
    if not p:continue
    applied=None
    if l['kind'] in {'count','count_or_unit_unspecified'}:
     source_count=dict(p,unit='__require_source_portion__')
     applied=apply_estimate(l,source_count,foods[p['fdc_id']],parser)
    if applied is None:applied=apply_estimate(l,p,foods[p['fdc_id']],parser)
    if applied:
     candidate_l,c=applied;c['edible_yield_fraction']=p['edible_fraction_estimate'];result=reference(candidate_l,c)
     if result:l=candidate_l;break
  if result is None and l['quantity_clue']:
   f=registry.profile(l) or foods.get(container_profiles.get(food_key(l['food_text'])))
   if f:
    c=registry.container(l,f)
    if c:result=reference(l,c)
  return choice,l,result
 def process(r):
  rid=r['recipe_id'];counts['source_versions_examined']+=1
  if rid in seen:counts['duplicate_source_ids_skipped']+=1;return None
  if r.get('source')!='Gathered':reasons['non_gathered_source_deferred']+=1;return None
  seen.add(rid)
  minimal={k:r[k] for k in ['recipe_id','title','source_url','source','original_csv_record','source_snapshot_sha256','ingredients_original','instructions_original']}
  minimal['normalized_ingredients']=[]
  flags=blockers(minimal)
  if flags:reasons.update(flags);return None
  if len(r['ingredients_original'])<2:reasons['single_input_recipe_deferred']+=1;return None
  old={x['raw_line']:x for x in r.get('normalized_ingredients',[])};inputs=[];missing=[]
  for raw in r['ingredients_original']:
   choice,l,ref=resolve(raw)
   if ref is None and l['role'] in {'core','high_impact'} and l['quantity_clue'] and not choice['quantity_is_project_estimate']:
    prior=old.get(raw,{})
    if (prior.get('quantity_rational'),prior.get('unit'),prior.get('kind'))==(l['quantity_rational'],l['unit'],l['kind']):
     for name in ['bulk_source_constrained_reference','package_food_estimate','nutrition_expansion_estimate','volume_mass_reference_estimate','count_standard_estimate']:
      c=prior.get(name,{})
      if c.get('status') in {'reference_nutrition_estimate_available','count_weight_estimate_available'}:
       ref=reference(l,c)
       if ref:break
   rec=dict(original_text=raw,project_food_text=l['food_text'],role=l['role'],source_quantity_rational=l['quantity_rational'],source_unit=l['unit'],source_measure_kind=l['kind'],quantity_interpretation=dict(choices=choice['project_choices'],quantity_is_project_estimate=choice['quantity_is_project_estimate'],source_range=choice['source_range'],source_quantity_is_approximate=choice['source_quantity_is_approximate']),nutrition_reference=ref)
   if ref:
    if choice['quantity_is_project_estimate'] or choice['source_quantity_is_approximate']:
     rec['nutrition_reference']=dict(ref,weight_is_estimate=True,quantity_interpretation_is_estimate=True)
   elif l['role'] in {'core','high_impact'}:missing.append(l['food_text'])
   else:rec['omission_note']='Non-food section heading, excluded from ingredients.' if l['role']=='metadata' else 'Ordinary seasoning: retain source amount or to taste. Not counted in major-input nutrition subtotal; sodium and minor nutrients are not assumed zero.'
   inputs.append(rec);minimal['normalized_ingredients'].append(l)
  if missing:
   prescribed=prescribe(dict(ingredients=inputs,instructions_original=r['instructions_original']),resolve)
   if prescribed:
    counts['recipes_with_one_bounded_missing_quantity_prescription']+=1;missing=[]
  if missing:
   reasons['unresolved_material_ingredient']+=1;gaps.update(set(missing));return None
  material=[i for i in inputs if i['nutrition_reference'] and i['role'] in {'core','high_impact'}]
  if not material or not any(i['role']=='core' for i in material):reasons['no_material_food_input']+=1;return None
  total={k:sum((Fraction(i['nutrition_reference']['nutrients'][k]) for i in inputs if i['nutrition_reference']),Fraction(0)) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']}
  grams=sum(Fraction(i['nutrition_reference']['estimated_edible_grams_rational']) for i in inputs if i['nutrition_reference'])
  if not 20<=total['energy_kcal']<=100000 or not 20<=grams<=100000:reasons['implausible_batch_scale']+=1;return None
  comp=exact_composition_key(minimal)
  if comp in compositions:counts['exact_composition_duplicates_removed']+=1;return None
  compositions.add(comp)
  roles=set()
  for i in material:
   f=foods[i['nutrition_reference']['fdc_id']];cat=f.get('foodCategory',{}).get('description','').casefold();d=f['description'].casefold()
   if any(w in cat for w in ['beef','pork','poultry','finfish','lamb','legume','egg','sausage']):roles.add('protein')
   if any(w in cat for w in ['cereal','pasta','baked']) or any(w in d for w in ['potato','rice,','pasta,','noodles,']):roles.add('starch')
   if 'vegetable' in cat:roles.add('vegetable')
  if not roles:reasons['no_meal_component_role']+=1;return None
  text=' '.join(r['instructions_original']);letters=sum(x.isalpha() for x in text);latin=sum(x.isascii() and x.isalpha() for x in text)
  if letters==0 or latin/letters<.95:reasons['non_latin_instruction_text']+=1;return None
  url=r['source_url'];url=url if url.startswith(('http://','https://')) else 'https://'+url
  result={k:v for k,v in minimal.items() if k!='normalized_ingredients'}
  result.update(schema_version='planning-project-recipe-1',source_url=url,source_text_sha256=hashlib.sha256(json.dumps([r['title'],r['ingredients_original'],r['instructions_original']],ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),project_version_id=hashlib.sha256((rid+'|project-standard-1').encode()).hexdigest(),ingredients=inputs,estimated_batch_input_nutrients={k:decimal_text(v) for k,v in total.items()},estimated_batch_input_mass_g=decimal_text(grams),nutrition_basis='estimated_major_recipe_inputs_not_measured_finished_food',ordinary_seasonings_not_assumed_zero=True,meal_component_roles=sorted(roles),source_original_servings=r.get('original_servings'),source_serving_evidence=r.get('original_serving_evidence'),project_600_kcal_portion_scale_rational=str(Fraction(600)/total['energy_kcal']),portion_scale_is_project_choice_not_author_servings=True,exact_composition_sha256=comp,qualification_status='awaiting_independent_release_validation',source_language='English corpus; Latin-script heuristic checked',all_material_inputs_mapped=True)
  for i in inputs:
   if i['nutrition_reference']:fdcs[i['nutrition_reference']['fdc_id']]+=1;kinds[i['nutrition_reference']['weight_basis']]+=1
  counts['whole_recipe_candidates_written']+=1
  return result
 from itertools import chain
 v2=base/'source-quantity-choices-v2-20261203T192820280882Z/recovered-source-candidates.jsonl.gz'
 protected={str(p):digest(p) for p in [ROOT/'data/verified/western_catalog.json',ROOT/'data/verified/meal_prep_library.json']}
 with compressed_text(out/'recipe-candidates.jsonl.gz') as dst:
  for path in [source,v2]:
   for raw in gzip.open(path,'rt'):
    r=process(json.loads(raw))
    if r:dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    if counts['source_versions_examined']%10000==0:
     atomic(out/'status.json',dict(status='compiling',counts=dict(counts),elapsed_seconds=round(time.time()-start),top_missing_foods=gaps.most_common(30)));print(json.dumps(dict(counts)),flush=True)
    if limit and counts['source_versions_examined']>=limit:break
   if limit and counts['source_versions_examined']>=limit:break
  if not limit:
   for raw_record in additional_gathered(ROOT,seen):
    r=process(raw_record)
    if r:dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    if counts['source_versions_examined']%10000==0:
     atomic(out/'status.json',dict(status='compiling_additional_existing_raw_records',counts=dict(counts),elapsed_seconds=round(time.time()-start),top_missing_foods=gaps.most_common(30)));print(json.dumps(dict(counts)),flush=True)
 assert all(digest(Path(p))==h for p,h in protected.items())
 implementation_unchanged=all(digest(ROOT/f)==h for f,h in frozen_hashes.items())
 report=dict(status='compiled_candidates_not_release',counts=dict(counts),exclusions=dict(reasons),remaining_food_gaps=gaps.most_common(500),reference_food_counts=dict(fdcs),weight_bases=dict(kinds),deterministic_food_defaults=len(defaults),frozen_local_food_proposals=len(local),inputs={str(p.relative_to(ROOT)):digest(p) for p in [source,v2,semantic,archive]},implementation_sha256=frozen_hashes,implementation_unchanged_during_run=implementation_unchanged,elapsed_seconds=round(time.time()-start),paid_calls=0,new_final_qualified_recipes=0)
 atomic(out/'report.json',report);atomic(out/'status.json',report);atomic(base/'latest-delivery-build.json',{'path':str(out.relative_to(ROOT))});atomic(out/'manifest.json',{'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name!='manifest.json'}});print(json.dumps(dict(output=str(out),counts=dict(counts))),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);p.add_argument('--limit',type=int,default=0);a=p.parse_args();run(a.output_dir,a.limit)
