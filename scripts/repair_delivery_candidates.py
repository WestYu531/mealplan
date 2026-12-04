"""Deterministic whole-pool corrections from source text and pinned USDA.
Unknown composite products are quarantined rather than nutrition-filled.
"""
import argparse,copy,gzip,hashlib,json,re,sys,zipfile
from fractions import Fraction
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.typed_reference_conversion import TypedConversion
from meal_agent.typed_food_references import plain,words
from meal_agent.planning_quantity_normalization import PlanningRecovery
from meal_agent.source_quantity_choices_v2 import interpretation
from meal_agent.count_standards import CountWeights,decimal_text
from meal_agent.bulk_food_validation import VOLUME
from meal_agent.source_standardization import nutrient_profile
from run_local_food_completion import atomic,sha
from recover_recipe_evidence import compressed_text

def run(source):
 source=source.resolve();base=ROOT/'data/processed/m5-data';out=base/datetime.now(timezone.utc).strftime('planning-repaired-build-%Y%m%dT%H%M%S%fZ');out.mkdir()
 cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
 with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 parser=PlanningRecovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()));conv=TypedConversion(foods);conv.bind_counts(CountWeights.load(ROOT));counts=Counter();changes=Counter();rejects=Counter()
 files=[Path(__file__),ROOT/'src/meal_agent/typed_reference_conversion.py',ROOT/'src/meal_agent/typed_food_references.py'];lock={str(p.relative_to(ROOT)):sha(p) for p in files}
 # Only remove independently confirmed unrepairable cases; food-type corrections below are global.
 audit=json.loads((source/'selection-8e13454022c1/semantic-review/report.json').read_text());bad={x['recipe_id']:x for x in audit['results'] if x['decision']!='pass'}
 with compressed_text(out/'recipe-candidates.jsonl.gz') as dst:
  for row in gzip.open(source/'recipe-candidates.jsonl.gz','rt'):
   r=json.loads(row);counts['source_versions_examined']+=1;failed=None;modified=False
   if re.search(r'\b(dog|puppy|canine|cat food|crispy treats)\b',r['title'],re.I):rejects['outside_human_meal_scope']+=1;continue
   for x in r['ingredients']:
    old=x['nutrition_reference']
    if old is None:continue
    raw=x['original_text'];text=plain(x['project_food_text']);head=re.split(r'[,;(]|\benough\b|\bmake sure\b|\bwithout\b',text)[0];fid=old['fdc_id'];reason=None;force=None;normalized=raw
    normalized=re.sub(r'(?<=\d)-(?=\d+/\d)', ' ',normalized)
    normalized=re.sub(r'(?<=\d)-(?=(?:ounce|oz|pound|lb|gram|g)\b)',' ',normalized,flags=re.I)
    if normalized!=raw:reason='source_hyphenated_measure_normalization'
    if re.search(r'\bsweet potatoes?\b',head):fid=168484 if re.search(r'mashed|boiled|cooked',text) else 168482;reason='sweet_potato_not_white_potato'
    elif re.search(r'\bmilk\b.*\b2\s*%',head) and not re.search(r'evaporated|condensed',head):fid=171267;reason='fluid_two_percent_milk_not_evaporated'
    elif re.search(r'\bstewed tomatoes?\b',head):fid=170052;reason='stewed_tomato_reference'
    elif re.search(r'\b(?:can|canned)\b',text) and 'tomato' in text and re.search(r'\braw\b',old['description'],re.I):fid=170051;reason='canned_tomato_not_raw'
    elif re.search(r'\bRitz\b',raw,re.I):fid=173258;reason='named_butter_cracker_reference'
    elif re.search(r'\bRice Chex\b',raw,re.I):failed='no_matching_rice_chex_reference';break
    elif re.search(r'\b(?:red|yellow|orange) (?:bell )?peppers?\b',head) and (x['source_measure_kind'] in {'count','count_or_unit_unspecified'} or re.search(r'bell|chopped|sliced|strips',text)):
     fid=170108;reason='whole_bell_pepper_not_ground_spice'
    elif re.search(r'hash[ -]?brown',head):fid=170043;reason='plain_frozen_hash_brown_product'
    elif re.search(r'ramen',head):fid=171615 if 'chicken' in text else 171177;reason='dry_ramen_not_chicken_meat'
    elif re.search(r'black[ -]?eyed peas?|blackeyes',head):fid=173760;reason='cowpeas_not_green_peas'
    elif re.search(r'catsup|ketchup',head):fid=168556;reason='ketchup_not_raw_tomato'
    elif re.search(r'green chil(?:e|i|ie)s?',head):fid=168577;reason='canned_chili_not_green_beans_or_tomato'
    elif re.search(r'\b(?:brown )?gravy mix\b',head) and x['source_measure_kind'] in {'count','count_or_unit_unspecified'}:
     fid=171588;force=Fraction(x['source_quantity_rational'])*28;reason='project_gravy_packet_28g_not_one_pound'
    elif 'heavy cream' in head or 'whipping cream' in head:fid=170859;reason='fluid_cream_density_not_whipped_yield'
    elif re.search(r'\b(?:brown|jasmine|white|long[ -]grain)?\s*rice\b',head) and not re.search(r'cereal|flour|wine|vinegar|pudding|noodle|mix|wild',head):
     if 'rice' not in old['description'].casefold() or re.search(r'flour|glutinous|wild',old['description'],re.I):fid=169703 if 'brown' in head else 169756;reason='plain_rice_not_flour_wild_or_glutinous'
    elif re.search(r'chicken (?:broth|stock)',head):fid=174536;reason='broth_not_canned_chicken_meat'
    elif re.search(r'\bKaro\b',raw,re.I):fid=168836 if 'dark' in text else 168837;reason='corn_syrup_not_sugar_free'
    elif 'potato' in head and re.search(r'boiled|cooked',text) and 'skin, without' in old['description'] and 'flesh' not in old['description']:fid=170438;reason='potato_flesh_not_isolated_skin'
    elif re.search(r'napa cabbage',head):fid=169979;reason='napa_cabbage_type'
    elif re.search(r'precooked black beans',head):fid=173735;reason='precooked_bean_state'
    elif re.search(r'\bpeanut butter\b',head):fid=174266;reason='peanut_butter_not_parenthetical_excluded_oil'
    elif re.search(r'^vegetable oil|^cooking oil|^salad oil',head) and 'oil' not in old['description'].casefold():fid=171411;reason='ingredient_head_oil_not_chicken_instruction'
    elif re.search(r'\bcrackers?\b',head) and old['description'].casefold().startswith('onion'):fid=172746;reason='cracker_product_not_onion'
    elif re.search(r'lemon[ -]pepper seasoning',head):
     x['nutrition_reference']=None;x['role']='ordinary';x['omission_note']='Ordinary seasoning blend retained in original text; not included in major-input subtotal.';modified=True;changes['ordinary_seasoning_blend']+=1;continue
    if re.search(r'^sauce$|^fresh sweet onion salsa$|patak|^milk or semi.sweet chocolate|\b3.step\b',head):failed='ambiguous_product_or_section_heading';break
    if re.search(r'\bdoz\b|\bdozen\b',raw,re.I):reason='dozen_multiplier'
    if reason is None:continue
    choice=interpretation(normalized,parser);l=copy.deepcopy(choice['interpreted_quantity'])
    # Existing disclosed range/alternative quantities stay unchanged unless a
    # source hyphenated measure was actually corrected.
    if normalized==raw:
     l.update(quantity_rational=x['source_quantity_rational'],unit=x['source_unit'],kind=x['source_measure_kind'],quantity_clue=x['source_quantity_rational'] is not None)
    if re.search(r'\bdoz\b|\bdozen\b',raw,re.I) and l['quantity_rational'] is not None:l['quantity_rational']=str(Fraction(l['quantity_rational'])*12);l['food_text']=re.sub(r'\bdoz\.?|\bdozen\b','',l['food_text'])
    if reason=='ingredient_head_oil_not_chicken_instruction':l['food_text']='vegetable oil'
    if reason=='peanut_butter_not_parenthetical_excluded_oil':l['food_text']='peanut butter'
    if reason=='plain_frozen_hash_brown_product':l['food_text']='frozen hash brown potatoes'
    if reason=='canned_chili_not_green_beans_or_tomato':l['food_text']='canned green chili peppers'
    if reason=='cowpeas_not_green_peas':l['food_text']='black-eyed peas'+(', drained' if 'drained' in text else '')
    if reason=='potato_flesh_not_isolated_skin':l['food_text']='boiled potatoes'
    if reason=='sweet_potato_not_white_potato':l['food_text']='sweet potato'+(' mashed' if 'mashed' in text else '')
    if reason=='named_butter_cracker_reference':l['food_text']='ritz crackers, crushed' if 'crushed' in text else 'ritz crackers'
    if reason=='cracker_product_not_onion':l['food_text']='crackers, crushed'
    try:c=conv.convert(l,foods[fid])
    except (ValueError,KeyError,ZeroDivisionError):c=None
    if reason=='dry_ramen_not_chicken_meat' and l['kind'] in {'count','count_or_unit_unspecified'}:force=Fraction(l['quantity_rational'])*85
    if reason=='named_butter_cracker_reference' and l['kind']=='volume':force=Fraction(l['quantity_rational'])*VOLUME[l['unit']]/VOLUME['cup']*(100 if 'crushed' in text else 60)
    if force is not None:c=dict(grams_rational=str(force),basis='explicit_project_product_measure_'+reason,weight_is_estimate=True,assumptions=['Project household convention: brown-gravy packet 28 g; dry ramen packet 85 g; Ritz crackers 100 g/cup crushed or 60 g/cup whole. Apply only the relevant food/unit convention. Original unspecified package size/volume density is not asserted.'])
    if c is None:failed='correction_missing_source_quantity_or_compatible_portion';break
    f=foods[fid];profile=nutrient_profile(f);g=Fraction(c['grams_rational']);ref=dict(old,fdc_id=fid,description=f['description'],food_category=f.get('foodCategory',{}).get('description'),source_url=f'https://fdc.nal.usda.gov/food-details/{fid}/nutrients',per_100g=profile['per_100g'],estimated_edible_grams_rational=str(g),estimated_edible_grams=decimal_text(g),nutrients={k:decimal_text(g*Fraction(v)/100) for k,v in profile['per_100g'].items()},weight_basis=c['basis'],weight_is_estimate=c.get('weight_is_estimate',True),assumptions=c.get('assumptions',[])+['Whole-pool source-backed correction: '+reason+'. USDA variant is a disclosed reference proxy, not an author measurement.'],usda_portion=c.get('source_portion'),model_case_id=None,project_rule_version='source-backed-delivery-repair-1')
    if old['fdc_id']==fid and old['estimated_edible_grams_rational']==str(g):continue
    x['nutrition_reference']=ref;modified=True;changes[reason]+=1
    if normalized!=raw or reason=='dozen_multiplier':
     x.update(source_quantity_rational=l['quantity_rational'],source_unit=l['unit'],source_measure_kind=l['kind']);x['quantity_interpretation']['choices'].append('Normalize source hyphenated measure/dozen before conversion; preserve original text.')
   if failed:rejects[failed]+=1;continue
   if r['recipe_id'] in bad and not modified:rejects['unresolved_sample_failure_quarantined']+=1;continue
   if modified:
    total={k:sum((Fraction(i['nutrition_reference']['nutrients'][k]) for i in r['ingredients'] if i['nutrition_reference']),Fraction(0)) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']};g=sum((Fraction(i['nutrition_reference']['estimated_edible_grams_rational']) for i in r['ingredients'] if i['nutrition_reference']),Fraction(0));roles=set()
    for ingredient in r['ingredients']:
     ref=ingredient['nutrition_reference']
     if not ref:continue
     cat=(ref['food_category'] or '').lower();d=ref['description'].lower()
     if any(w in cat for w in ['beef','pork','poultry','finfish','lamb','legume','egg','sausage']):roles.add('protein')
     if any(w in cat for w in ['cereal','pasta','baked']) or any(w in d for w in ['potato','rice,','pasta,','noodles,']):roles.add('starch')
     if 'vegetable' in cat:roles.add('vegetable')
    r['meal_component_roles']=sorted(roles)
    r.update(estimated_batch_input_nutrients={k:decimal_text(v) for k,v in total.items()},estimated_batch_input_mass_g=decimal_text(g),project_600_kcal_portion_scale_rational=str(Fraction(600)/total['energy_kcal']));counts['recipes_corrected']+=1
   dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n');counts['whole_recipe_candidates_written']+=1
 assert all(sha(ROOT/p)==h for p,h in lock.items())
 report=dict(status='repaired_candidates_pending_release',counts=dict(counts),corrections=dict(changes),quarantines=dict(rejects),parent_build=str(source.relative_to(ROOT)),parent_sha256=sha(source/'recipe-candidates.jsonl.gz'),implementation_sha256=lock,implementation_unchanged_during_run=True,paid_calls=0)
 atomic(out/'report.json',report);atomic(out/'implementation-lock.json',lock)
 import shutil
 shutil.copytree(source/'implementation-snapshot',out/'implementation-snapshot');(out/'implementation-snapshot/scripts/repair_delivery_candidates.py').write_bytes(Path(__file__).read_bytes())
 for p in files[1:]:dest=out/'implementation-snapshot'/p.relative_to(ROOT);dest.write_bytes(p.read_bytes())
 atomic(out/'manifest.json',{'recipe_candidates_sha256':sha(out/'recipe-candidates.jsonl.gz')});atomic(base/'latest-delivery-build.json',{'path':str(out.relative_to(ROOT))});print(json.dumps(dict(output=str(out),**report)),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);a=p.parse_args();run(a.source)
