"""Add reference estimates to unresolved inputs, preserving the entire prior release."""
import argparse,gzip,json,sys
from collections import Counter
from datetime import datetime,timezone
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.package_food_standards import PackageFoods
from meal_agent.count_standards import decimal_text
from meal_agent.volume_standards import identity
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
FIELD='package_food_estimate';SUMMARY='package_major_ingredient_nutrition_reference_estimate'
FILES=['config/package_food_standards_v1.json','config/package_food_standard_table_v1.json','scripts/build_package_food_standards.py','scripts/apply_package_food_standards.py','scripts/validate_package_food_standards.py','scripts/check_package_food_standards.py','scripts/run_package_food_standards.py','src/meal_agent/package_food_standards.py','src/meal_agent/nutrition_expansion.py','src/meal_agent/volume_standards.py','src/meal_agent/count_standards.py','src/meal_agent/source_standardization.py']

def existing_nutrients(l):
 if l.get('nutrition_expansion_estimate',{}).get('nutrition_estimate'):return l['nutrition_expansion_estimate']['nutrition_estimate']
 r=l.get('volume_mass_reference_estimate',{})
 return r.get('nutrition_estimate') if r.get('status')=='reference_nutrition_estimate_available' else l.get('nutrition_estimate_from_count')
def summarize(recipe):
 totals={k:Fraction(0) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']};included=[];missing=[];other=[]
 for i,l in enumerate(recipe['normalized_ingredients']):
  nutrients=l.get(FIELD,{}).get('nutrition_estimate') or existing_nutrients(l)
  if nutrients:
   included.append(i)
   for k in totals:totals[k]+=Fraction(nutrients[k])
  elif l['role'] in {'core','high_impact'}:missing.append(i)
  else:other.append(i)
 complete=bool(included) and not missing and any(l['role']=='core' for l in recipe['normalized_ingredients'])
 return {'status':'all_major_reference_estimates_available' if complete else 'partial_reference_estimates','all_core_and_high_impact_mapped':complete,'included_ingredient_indices':included,'unresolved_major_ingredient_indices':missing,'unmapped_other_ingredient_indices':other,'estimated_nutrients_for_mapped_inputs':{k:decimal_text(v) for k,v in totals.items()},'scope':'Reference estimates for mapped recipe inputs only, including labeled project defaults; not validated finished-dish nutrition. Unknown inputs are not assumed zero.'}

def run(output=None,input_dir=None):
 definition=ROOT/'config/package_food_standards_v1.json';tablepath=ROOT/'config/package_food_standard_table_v1.json';table=json.loads(tablepath.read_text());w=PackageFoods(table)
 assert digest(definition)==table['definition_sha256'];assert digest(ROOT/table['source_archive'])==table['source_sha256']
 source=(input_dir/Path(table['input_dataset']).name) if input_dir else ROOT/table['input_dataset'];assert digest(source)==table['expected_input_sha256'];manifest=json.loads((source.parent/'manifest.json').read_text());assert digest(source)==manifest['outputs_sha256'][source.name]
 assert json.loads((source.parent/'validation.json').read_text())['all_old_source_fields_and_estimates_preserved']
 out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('package-standardized-%Y%m%dT%H%M%S%fZ')
 if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Use a new m5-data output directory')
 protected={p:digest(ROOT/p) for p in ['data/verified/western_catalog.json','data/verified/meal_prep_library.json']};out.mkdir(parents=True)
 for name in FILES:
  target=out/'implementation-snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((ROOT/name).read_bytes())
 counts=Counter();rules=Counter();reasons=Counter();missingfoods=Counter();single=Counter();hist=Counter();examples={}
 with gzip.open(source,'rt') as f,compressed_text(out/'source-recipe-batches-package-standardized.jsonl.gz') as dst:
  for raw in f:
   recipe=json.loads(raw);counts['recipes_processed']+=1;n=0
   old=recipe['expanded_major_ingredient_nutrition_reference_estimate'];before=old['all_core_and_high_impact_mapped']
   old_keys={identity(recipe['normalized_ingredients'][i]['food_text']) or recipe['normalized_ingredients'][i]['food_text'] for i in old['unresolved_major_ingredient_indices']}
   for i,l in enumerate(recipe['normalized_ingredients']):
    counts['ingredient_lines']+=1
    if existing_nutrients(l):continue
    result=w.convert(l)
    if result['status']=='reference_nutrition_estimate_available':
     l[FIELD]=result;n+=1;counts['new_nutrient_mapped_lines']+=1;counts['new_'+l['kind']+'_lines']+=1;rules[result['standard_id']]+=1
     counts['new_major_ingredient_lines']+=l['role'] in {'core','high_impact'}
     counts['standard_package_count_estimates']+=result.get('basis')=='food_specific_standard_package_count_estimate'
     counts['project_count_convention_lines']+=result.get('count_default_evidence',{}).get('source_kind')=='project_food_package_convention' and not result.get('source_explicit_weight_override',False)
     counts['explicit_count_weight_overrides']+=result.get('source_explicit_weight_override',False)
     bucket=examples.setdefault(result['standard_id'],[])
     if len(bucket)<2:bucket.append({'recipe_id':recipe['recipe_id'],'raw_line':l['raw_line'],'estimate':result})
    elif l['role'] in {'core','high_impact'}:
     reasons[result.get('reason',result['status'])]+=1
   summary=summarize(recipe);recipe[SUMMARY]=summary;recipe['package_food_standardization']={'table_sha256':table['catalog_sha256'],'estimated_new_lines':n,'previous_release_fields_preserved':True}
   after=summary['all_core_and_high_impact_mapped'];assert after or not before
   counts['recipes_with_new_estimates']+=n>0;counts['previous_all_major_reference_estimates']+=before;counts['all_major_reference_estimates_after']+=after
   counts['newly_complete_major_reference_estimates']+=after and not before
   if after and not before:
    counts['newly_complete_with_default_package_counts']+=any(l.get(FIELD,{}).get('basis')=='food_specific_standard_package_count_estimate' for l in recipe['normalized_ingredients'])
   if after and not before:counts['newly_complete_from_previous_'+('single_missing_mapping' if len(old_keys)==1 else 'multiple_missing_mappings')]+=1
   keys={identity(recipe['normalized_ingredients'][i]['food_text']) or ('unparsed:'+recipe['normalized_ingredients'][i]['food_text']) for i in summary['unresolved_major_ingredient_indices']};hist[len(keys)]+=1
   for k in keys:missingfoods[k]+=1
   if len(keys)==1:single[next(iter(keys))]+=1
   assert recipe['batch_nutrients'] is None and recipe['final_planning_qualified'] is False
   dst.write(json.dumps(recipe,ensure_ascii=False,sort_keys=True)+'\n')
   if counts['recipes_processed']%50000==0:print(json.dumps(dict(counts)),flush=True)
 assert counts['recipes_processed']==342806 and counts['previous_all_major_reference_estimates']==3118
 assert counts['all_major_reference_estimates_after']==3118+counts['newly_complete_major_reference_estimates']
 assert all(digest(ROOT/p)==h for p,h in protected.items())
 report={'schema_version':'package-food-reference-1','counts':dict(counts),'new_rules':len(table['rules']),'conversions_by_rule':dict(rules.most_common()),'unresolved_reasons':dict(reasons.most_common()),'remaining_missing_mapping_histogram':dict(sorted(hist.items())),'top_remaining_missing_foods':missingfoods.most_common(60),'top_remaining_single_mapping_completion_potential':single.most_common(40),'input_dataset':str(source.resolve().relative_to(ROOT.resolve())),'input_sha256':digest(source),'catalog_sha256':table['catalog_sha256'],'implementation_sha256':{n:digest(ROOT/n) for n in FILES},'protected_active_hashes':protected,'qualified_new_recipes':0,'activated_recipes':0,'model_calls':0,'limits':['Newly complete means reference coverage, not recipe quality/cuisine/near-duplicate approval.','Generic food defaults and nominal package-as-sold assumptions are explicit estimates, not source facts.','Whole batch_nutrients and final qualification remain unchanged; partial input totals omit unresolved ingredients.','Old source facts, prior estimates and active catalogs are preserved.']}
 (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
 (out/'report.md').write_text('# Incremental nutrition reference coverage\n\n| Check | Count |\n|---|---:|\n'+'\n'.join(f'| {k} | {v:,} |' for k,v in counts.items())+'\n\n'+'\n'.join('- '+x for x in report['limits'])+'\n')
 (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
 print(json.dumps({'output':str(out),'counts':dict(counts)}),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);p.add_argument('--input-dir',type=Path);a=p.parse_args();run(a.output_dir,a.input_dir)
