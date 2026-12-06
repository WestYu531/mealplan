"""Full replay, preservation checks and independent nutrient/weight equations."""
import argparse,gzip,json,sys
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.volume_standards import VolumeNutrition
from meal_agent.count_standards import decimal_text
from apply_volume_standards import ADDED_LINE,ADDED_RECIPE,summarize
from audit_recipenlg import digest

def validate(folder):
    report=json.loads((folder/'report.json').read_text());src=ROOT/report['input_dataset'];assert digest(src)==report['input_sha256']
    for name,sha in report['implementation_sha256'].items():assert digest(ROOT/name)==sha
    for name,sha in report['protected_active_hashes'].items():assert digest(ROOT/name)==sha
    table=json.loads((ROOT/'config/volume_weight_standards.json').read_text());w=VolumeNutrition(table);assert table['catalog_sha256']==report['catalog_sha256']
    assert digest(ROOT/table['source_archive'])==report['source_usda_sha256']
    n=equations=mapped=volumes=masses=complete=0
    with gzip.open(src,'rt') as old,gzip.open(folder/'source-recipe-batches-volume-standardized.jsonl.gz','rt') as new:
        for a,b in zip_longest(old,new):
            assert a is not None and b is not None
            left=json.loads(a);right=json.loads(b);n+=1
            assert right[ADDED_RECIPE]==summarize(right);complete+=right[ADDED_RECIPE]['all_core_and_high_impact_mapped']
            right.pop(ADDED_RECIPE)
            for l in right['normalized_ingredients']:
                r=l.pop(ADDED_LINE,None)
                if l['kind'] not in {'volume','mass'}:assert r is None;continue
                assert r==w.convert(l)
                if r['status']!='reference_nutrition_estimate_available':continue
                mapped+=1;volumes+=l['kind']=='volume';masses+=l['kind']=='mass'
                rule=w.match(l['food_text'])
                if l['kind']=='mass':grams=Fraction(l['source_input_mass_g_rational'])
                else:
                    evidence=r['portion_evidence'];p=rule['resolved_portions'][evidence['base_unit']]
                    grams=Fraction(l['quantity_rational'])*Fraction(p['reference_grams'])/Fraction(p['reference_amount'])*Fraction(table['volume_ml'][l['unit']])/Fraction(table['volume_ml'][evidence['base_unit']])
                assert grams==Fraction(r['grams_estimate_rational']);assert decimal_text(grams)==r['grams_estimate']
                for k,v in rule['reference_nutrients']['per_100g'].items():
                    assert decimal_text(grams*Fraction(v)/100)==r['nutrition_estimate'][k];equations+=1
            assert left==right
    c=report['counts'];assert n==c['recipes_processed'] and mapped==c['new_nutrient_mapped_lines'] and volumes==c['volume_lines_converted'] and masses==c['direct_mass_lines_nutrient_matched'] and complete==c['recipes_all_major_nutrition_reference_estimates_available']
    result={'recipes_compared':n,'mapped_lines_replayed':mapped,'independent_nutrient_equations_checked':equations,'all_original_facts_and_count_estimates_preserved':True,'active_catalogs_unchanged':True,'all_recipe_major_coverage_summaries_replayed':True,'qualified_new_recipes':0}
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    manifest=json.loads((folder/'manifest.json').read_text());manifest['outputs_sha256']['validation.json']=digest(folder/'validation.json');(folder/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(result));return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);validate(p.parse_args().folder)
