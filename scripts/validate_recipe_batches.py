"""Stream-check materialized batches against their pinned original CSV records."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.recipenlg_audit import string_list,recipe_identity,explicit_servings
from audit_recipenlg import digest


def validate(folder):
    report=json.loads((folder/'report.json').read_text())
    policy_path=ROOT/'config/recipe_batch_policy.json'
    assert digest(policy_path)==report['policy_sha256']
    for name,wanted in report['implementation_sha256'].items():
        assert digest(ROOT/name)==wanted,name
    for name,wanted in report['protected_active_hashes'].items():
        assert digest(ROOT/name)==wanted,name
    policy=json.loads(policy_path.read_text())
    prior=ROOT/policy['recovery_run']
    assert digest(prior/'report.json')==report['recovery_report_sha256']
    assert digest(prior/'validation.json')==report['recovery_validation_sha256']
    source_policy=json.loads((ROOT/'config/recipenlg_source_policy.json').read_text())
    source=ROOT/'data/raw/m5-data/recipenlg'/source_policy['revision']/source_policy['filename']
    assert digest(source)==report['source_sha256']
    mass_policy=json.loads((ROOT/'config/recipe_recovery_policy.json').read_text())['mass_grams']
    observed=Counter()
    source_counts=Counter()
    keys=set()
    mass_equations=0
    csv.field_size_limit(10000000)
    with source.open(encoding='utf-8-sig',newline='') as raw, gzip.open(folder/'source-recipe-batches.jsonl.gz','rt',encoding='utf-8') as batches:
        iterator=iter(batches)
        record=json.loads(next(iterator))
        previous_row=0
        for n,original in enumerate(csv.DictReader(raw),1):
            if record is None:
                break
            assert n<=record['original_csv_record']
            if n!=record['original_csv_record']:
                continue
            assert n>previous_row
            previous_row=n
            assert record['recipe_id']==recipe_identity(original['link'])
            assert record['recipe_id'] not in keys
            keys.add(record['recipe_id'])
            assert record['title']==original['title'] and record['source_url']==original['link']
            assert record['ingredients_original']==string_list(original['ingredients'])
            assert record['instructions_original']==string_list(original['directions'])
            native=explicit_servings(record['instructions_original'])
            assert record['original_servings']==(None if native['conflict'] else native['servings'])
            assert record['final_planning_qualified'] is False
            assert record['batch_nutrients'] is record['planned_portion_fraction'] is record['planned_portion_nutrients'] is None
            assert record['mass_and_profile_mapping']=='pending'
            observed['materialized_unique_batches']+=1
            observed['batches_without_explicit_original_servings']+=record['original_servings'] is None
            source_counts[record['source']]+=1
            parsed=record['normalized_ingredients']
            assert len(parsed)==len(record['ingredients_original'])
            for raw_line,line in zip(record['ingredients_original'],parsed):
                assert line['raw_line']==raw_line and line['edible_mass_g'] is line['nutrient_profile_id'] is None
                if line['source_input_mass_g_rational'] is not None:
                    assert line['kind']=='mass' and line['quantity_clue']
                    assert Fraction(line['source_input_mass_g_rational'])==Fraction(line['quantity_rational'])*Fraction(mass_policy[line['unit']])
                    mass_equations+=1
            core=[x for x in parsed if x['role']=='core']
            assert core and all(x['quantity_clue'] for x in core)
            observed['batches_with_all_core_units_recognized']+=all(x['unit'] for x in core)
            observed['batches_with_only_direct_core_input_mass']+=all(x['kind']=='mass' for x in core)
            observed['batches_with_unknown_high_impact_components']+=record['unknown_high_impact_components']
            record=json.loads(line) if (line:=next(iterator,None)) is not None else None
        assert record is None
    for name,value in observed.items():
        assert report['counts'][name]==value,(name,value)
    assert dict(source_counts)==report['source_counts']
    result={'all_materialized_recipes_match_original_source_records':True,'source_ids_unique':True,
            'row_order_strictly_increasing':True,'original_yields_not_invented':True,
            'no_nutrients_portions_or_edible_masses_invented':True,'counts_reconciled':dict(observed),
            'source_input_mass_equations_checked':mass_equations,'source_and_active_hashes_unchanged':True,
            'qualified_new_recipes':0,'validator_sha256':digest(Path(__file__)),
            'limits':'Source preservation and arithmetic checks only; no human cuisine/form review or nutritional accuracy certification.'}
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    (folder/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report_directory',type=Path)
    validate(parser.parse_args().report_directory.resolve())
