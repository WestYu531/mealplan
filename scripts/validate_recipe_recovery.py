"""Reconcile recovery output packets and protect source/active-data provenance."""
import argparse
from collections import Counter
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from audit_recipenlg import digest


def validate(folder):
    report=json.loads((folder/'report.json').read_text())
    counts=report['counts']
    def verified_version(name,expected):
        current=ROOT/name
        candidate=current if current.exists() and digest(current)==expected else folder/'implementation-snapshot'/name
        assert candidate.exists() and digest(candidate)==expected,name
        return candidate
    policy=json.loads(verified_version('config/recipe_recovery_policy.json',report['policy_sha256']).read_text())
    for name,expected in report['implementation_sha256'].items():
        verified_version(name,expected)
    for name,expected in report.get('dependency_policy_sha256',{}).items():
        verified_version('config/'+name,expected)
    for name,expected in report['protected_active_hashes'].items():
        assert digest(ROOT/name)==expected,name
    previous=ROOT/policy['previous_audit']
    assert digest(previous/'report.json')==report['previous_audit_report_sha256']
    source_policy=json.loads((previous/'report.json').read_text())['source_policy']
    source=ROOT/'data/raw/m5-data/recipenlg'/source_policy['revision']/source_policy['filename']
    assert digest(source)==report['source_sha256']
    observed=Counter()
    source_counts={}
    statuses=Counter()
    broad_keys=set()
    mapping_keys=set()
    seen=set()
    with gzip.open(folder/'per-recipe-recovery.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            key=r['source_key']
            assert key not in seen
            seen.add(key)
            assert r['precise_calculation_ready'] is False
            observed['deduplicated_complete_records']+=1
            observed['unit_alias_normalized_lines']+=r['unit_alias_lines']
            observed['recipes_with_unit_alias_normalization']+=r['unit_alias_lines']>0
            observed['source_id_reference_matches']+=bool(r['reference_statuses'])
            observed['ordered_identity_and_numeric_quantity_matches']+=bool(set(r['reference_statuses']) & {'ordered_identity_and_numeric_quantities_agree','partial_names_and_full_quantity_sequence_agree'})
            if 'partial_reference_name_recovery_and_full_quantity_matches' in counts:
                observed['partial_reference_name_recovery_and_full_quantity_matches']+='partial_names_and_full_quantity_sequence_agree' in r['reference_statuses']
            statuses.update(r['reference_statuses'])
            c=source_counts.setdefault(r['source'],Counter())
            c['deduplicated_complete_records']+=1
            if r['broad_candidate']:
                broad_keys.add(key)
                observed['meal_quantity_provisional_yield_candidates']+=1
                c['meal_quantity_provisional_yield_candidates']+=1
            if r['eligible_for_mass_mapping']:
                assert r['servings_after_comparison'] is not None and not r['legacy_amounts_unverified']
                mapping_keys.add(key)
                observed['eligible_to_attempt_mass_and_profile_mapping']+=1
                c['eligible_to_attempt_mass_and_profile_mapping']+=1
                observed['mapping_candidates_all_core_units_recognized']+=r['core_units_recognized']
                c['mapping_candidates_all_core_units_recognized']+=r['core_units_recognized']
                observed['mapping_candidates_no_unknown_high_impact']+=not r['unknown_high_impact']
    for key,value in observed.items():
        assert counts[key]==value,(key,value,counts[key])
    assert dict(statuses)==report['reference_comparison_statuses']
    for source_name,c in source_counts.items():
        for key,value in c.items():
            assert value==report['counts_by_source'][source_name][key]
    packet_keys=set()
    explicit_mass_checks=0
    with gzip.open(folder/'normalized-candidates.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            assert r['source_key'] not in packet_keys
            packet_keys.add(r['source_key'])
            assert r['broad_candidate'] or r['eligible_for_mass_mapping']
            assert r['form_and_recipe_version_review_required']
            assert len(r['ingredients_original'])==len(r['normalized_ingredients'])
            for original,item in zip(r['ingredients_original'],r['normalized_ingredients']):
                assert original==item['raw_line'] and item['edible_mass_g'] is None and item['nutrient_profile_id'] is None
                if item['source_input_mass_g_rational'] is not None:
                    assert item['quantity_clue'] and item['kind']=='mass'
                    assert Fraction(item['source_input_mass_g_rational'])==Fraction(item['quantity_rational'])*Fraction(policy['mass_grams'][item['unit']])
                    explicit_mass_checks+=1
                if item['kind']=='volume' or item['unit_ambiguous']:
                    assert item['source_input_mass_g_rational'] is None
    assert packet_keys==broad_keys|mapping_keys
    assert set(json.loads((folder/'candidate-source-keys.json').read_text()))==packet_keys
    assert len(packet_keys)==report['candidate_source_key_count']
    sample=json.loads((folder/'review-sample-1000.json').read_text())
    assert len(sample)==1000==len({x['source_key'] for x in sample})
    scores=[hashlib.sha256(('6120|'+x['source_key']).encode()).hexdigest() for x in sample]
    assert scores==sorted(scores)
    result={'decision_row_counts_and_source_id_uniqueness_match':True,'reference_statuses_match':True,
            'candidate_packet_identity_union_matches':True,'original_lines_preserved':True,
            'edible_mass_and_nutrients_not_invented':True,'source_input_mass_equations_checked':explicit_mass_checks,
            'deterministic_review_sample_hash_order_matches':True,'source_implementation_policy_and_active_hashes_match':True,
            'qualified_new_recipes':0,'validator_sha256':digest(Path(__file__)),
            'limits':'No independent full reparse or human accuracy review. These remain pre-mapping evidence records.'}
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    (folder/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.name not in ['manifest.json','progress.json']}},indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report_directory',type=Path)
    validate(parser.parse_args().report_directory.resolve())
