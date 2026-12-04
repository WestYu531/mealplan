"""Verify recovered packets against pinned raw CSV and every mapped quantity.

Checks are offline; a passing result is not semantic or cuisine certification.
"""
import argparse,csv,gzip,json,sys
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from meal_agent.recipe_recovery import Recovery
from meal_agent.recipenlg_audit import string_list,recipe_identity
from meal_agent.source_quantity_choices import interpretation
from meal_agent.planning_release_audit import blockers,selected_reference
from meal_agent.count_standards import decimal_text
from apply_bulk_food_mappings import summarize,SUMMARY,FIELD

def validate(folder):
    folder=folder.resolve();report=json.loads((folder/'report.json').read_text());source=ROOT/report['input_dataset'];manifest=json.loads((folder/'manifest.json').read_text())
    assert digest(source)==report['input_sha256']
    for name,h in report['implementation_sha256'].items():assert digest(ROOT/name)==h,name
    for name,h in report['cached_response_sha256'].items():assert digest(ROOT/name)==h,name
    mapped=folder/'quantity-choice-reference-candidates.jsonl.gz';assert digest(mapped)==manifest['outputs_sha256'][mapped.name]
    source_report=json.loads((source.parent/'report.json').read_text())
    policy=json.loads((ROOT/'config/recipe_recovery_policy.json').read_text());old=json.loads((ROOT/policy['previous_audit']/'report.json').read_text());sp=old['source_policy']
    raw=ROOT/'data/raw/m5-data/recipenlg'/sp['revision']/sp['filename'];assert digest(raw)==source_report['source_sha256']
    parser=Recovery(policy,json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    count=lines=equations=ranges=0;wanted={}
    with gzip.open(source,'rt') as left,gzip.open(mapped,'rt') as right:
        for a,b in zip_longest(left,right):
            assert a is not None and b is not None
            src=json.loads(a);r=json.loads(b);count+=1
            assert r[SUMMARY]==summarize(r)
            if r[SUMMARY]['all_core_and_high_impact_mapped']:assert r['release_screen_blockers']==blockers(r)
            for name in [SUMMARY,'normalized_ingredients','overlaps_previously_materialized_source_id','release_screen_blockers']:r.pop(name)
            assert r==src and r['final_planning_qualified'] is False
            wanted[r['original_csv_record']]=(r['recipe_id'],r['title'],r['source_url'],r['ingredients_original'],r['instructions_original'])
            full=json.loads(b)
            for original,c,l in zip(src['ingredients_original'],src['quantity_interpretations'],full['normalized_ingredients'],strict=True):
                assert c==interpretation(original,parser);lines+=1
                assert l['source_quantity_choice']['original_raw_line']==original
                for k,v in c['interpreted_quantity'].items():assert l[k]==v
                if c['quantity_is_project_estimate']:
                    interval=c['source_range'];lo=Fraction(interval['minimum_rational']);hi=Fraction(interval['maximum_rational']);assert Fraction(interval['chosen_rational'])==(lo+hi)/2;ranges+=1
                    for field in ['count_standard_estimate','volume_mass_reference_estimate','nutrition_expansion_estimate','package_food_estimate',FIELD]:
                        if field in l:assert l[field]['weight_is_estimate'] is True and l[field]['source_quantity_is_project_estimate'] is True
                if c['source_quantity_is_approximate']:
                    for field in ['count_standard_estimate','volume_mass_reference_estimate','nutrition_expansion_estimate','package_food_estimate',FIELD]:
                        if field in l:assert l[field]['weight_is_estimate'] is True and l[field]['source_quantity_is_approximate'] is True
                ref=selected_reference(l)
                if ref and ref.get('reference_nutrients'):
                    grams=Fraction(ref.get('grams_rational',ref.get('grams_estimate_rational')));assert grams>0
                    for k,v in ref['reference_nutrients']['per_100g'].items():assert ref['nutrition_estimate'][k]==decimal_text(grams*Fraction(v)/100);equations+=1
    csv.field_size_limit(10000000)
    with raw.open(encoding='utf-8-sig',newline='') as handle:
        for n,r in enumerate(csv.DictReader(handle),1):
            if n not in wanted:continue
            assert wanted.pop(n)==(recipe_identity(r['link']),r['title'],r['link'],string_list(r['ingredients']),string_list(r['directions']))
    assert not wanted and count==report['counts']['recipes_processed']
    result=dict(recipes_verified_against_pinned_source=count,ingredient_interpretations_replayed=lines,source_range_midpoints_checked=ranges,nutrient_equations_checked=equations,original_source_facts_preserved=True,estimated_range_masses_never_labeled_exact=True,model_calls=0,newly_qualified_recipes=0)
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n');manifest['outputs_sha256']['validation.json']=digest(folder/'validation.json');(folder/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(result),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);validate(p.parse_args().folder)
