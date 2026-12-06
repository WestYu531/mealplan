"""Apply versioned volume/mass nutrient estimates without promoting recipes."""
import argparse,json,gzip,sys
from collections import Counter
from datetime import datetime,timezone
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.volume_standards import VolumeNutrition
from meal_agent.count_standards import decimal_text
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text

ADDED_LINE='volume_mass_reference_estimate'
ADDED_RECIPE='major_ingredient_nutrition_reference_estimate'
IMPLEMENTATION=['config/volume_standards_v1.json','config/volume_weight_standards.json','scripts/build_volume_standards.py','scripts/apply_volume_standards.py','scripts/validate_volume_standards.py','scripts/check_volume_standards.py','src/meal_agent/volume_standards.py','src/meal_agent/count_standards.py']

def summarize(recipe):
    totals={k:Fraction(0) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']}
    missing=[];excluded=[];included=[]
    for i,l in enumerate(recipe['normalized_ingredients']):
        new=l.get(ADDED_LINE,{})
        nutrients=new.get('nutrition_estimate') if new.get('status')=='reference_nutrition_estimate_available' else l.get('nutrition_estimate_from_count')
        if nutrients:
            for k in totals:totals[k]+=Fraction(nutrients[k])
            included.append(i)
        elif l['role'] in {'core','high_impact'}:missing.append(i)
        else:excluded.append(i)
    complete=bool(included) and not missing and any(l['role']=='core' for l in recipe['normalized_ingredients'])
    return {'status':'all_major_reference_estimates_available' if complete else 'partial_reference_estimates',
        'all_core_and_high_impact_mapped':complete,'included_ingredient_indices':included,
        'unresolved_major_ingredient_indices':missing,'unmapped_other_ingredient_indices':excluded,
        'estimated_nutrients_for_mapped_inputs':{k:decimal_text(v) for k,v in totals.items()},
        'scope':'Mapped ingredient inputs only. Not verified finished-dish nutrition; omitted ingredients are not assumed zero. Original servings remain unchanged; no recipe activation.'}

def run(output=None):
    table_path=ROOT/'config/volume_weight_standards.json';table=json.loads(table_path.read_text());w=VolumeNutrition(table)
    assert digest(ROOT/'config/volume_standards_v1.json')==table['definition_sha256']
    assert digest(ROOT/table['source_archive'])==table['source_sha256']
    source=ROOT/table['input_dataset'];prior=json.loads((source.parent/'manifest.json').read_text())
    assert digest(source)==prior['outputs_sha256'][source.name]
    assert json.loads((source.parent/'validation.json').read_text())['all_original_recipe_and_ingredient_facts_preserved']
    out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('volume-standardized-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Use a new version directory under data/processed/m5-data')
    protected={p:digest(ROOT/p) for p in ['data/verified/western_catalog.json','data/verified/meal_prep_library.json']}
    out.mkdir(parents=True)
    for name in IMPLEMENTATION:
        p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes())
    counts=Counter();reasons=Counter();foods=Counter();missing=Counter();examples={}
    with gzip.open(source,'rt') as src,compressed_text(out/'source-recipe-batches-volume-standardized.jsonl.gz') as dst:
        for raw in src:
            recipe=json.loads(raw);counts['recipes_processed']+=1;n=0
            for i,l in enumerate(recipe['normalized_ingredients']):
                counts['ingredient_lines']+=1;r=w.convert(l)
                if l['kind'] not in {'volume','mass'}:continue
                l[ADDED_LINE]=r
                if r['status']=='reference_nutrition_estimate_available':
                    n+=1;counts['new_nutrient_mapped_lines']+=1;foods[r['standard_id']]+=1
                    counts['volume_lines_converted' if l['kind']=='volume' else 'direct_mass_lines_nutrient_matched']+=1
                    counts['core_lines_newly_mapped']+=l['role']=='core'
                    counts['high_impact_lines_newly_mapped']+=l['role']=='high_impact'
                    counts['derived_volume_conversions']+=r['volume_convention_applied']
                    bucket=examples.setdefault(r['standard_id'],[])
                    if len(bucket)<2:bucket.append({'recipe_id':recipe['recipe_id'],'raw_line':l['raw_line'],'result':r})
                else:
                    reasons[r.get('reason',r['status'])]+=1
                    if l['role'] in {'core','high_impact'}:missing[l['food_text']]+=1
            recipe[ADDED_RECIPE]=summary=summarize(recipe)
            counts['recipes_with_new_estimates']+=n>0
            counts['recipes_all_major_nutrition_reference_estimates_available']+=summary['all_core_and_high_impact_mapped']
            counts['recipes_with_partial_nutrition_estimates']+=bool(summary['included_ingredient_indices']) and not summary['all_core_and_high_impact_mapped']
            assert recipe['batch_nutrients'] is None and recipe['final_planning_qualified'] is False
            dst.write(json.dumps(recipe,ensure_ascii=False,sort_keys=True)+'\n')
            if counts['recipes_processed']%50000==0:print(json.dumps(dict(counts)),flush=True)
    assert counts['recipes_processed']==342806
    assert protected=={p:digest(ROOT/p) for p in protected}
    report={'schema_version':'volume-standardized-batches-1','counts':dict(counts),'conversions_by_standard':dict(foods.most_common()),'unresolved_reasons':dict(reasons.most_common()),'top_unresolved_major_volume_or_mass_foods':missing.most_common(100),'input_dataset':str(source.relative_to(ROOT)),'input_sha256':digest(source),'catalog_sha256':table['catalog_sha256'],'source_usda_sha256':table['source_sha256'],'implementation_sha256':{p:digest(ROOT/p) for p in IMPLEMENTATION},'protected_active_hashes':protected,'qualified_new_recipes':0,'activated_recipes':0,'model_calls':0}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    (out/'report.md').write_text('# Food-specific volume and nutrition estimates\n\n| Check | Count |\n|---|---:|\n'+'\n'.join(f'| {k} | {v:,} |' for k,v in counts.items())+'\n\nReference estimates only. Complete major-input coverage does not certify finished-dish nutrition, Western meal relevance or production quality. Active planner catalogs are unchanged.\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
    print(json.dumps({'output':str(out),'counts':dict(counts)}),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);run(p.parse_args().output_dir)
