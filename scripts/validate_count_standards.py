"""Reconcile applied count weights with original batches and source standards."""
import argparse
from collections import Counter
from decimal import Decimal,localcontext
from fractions import Fraction
import gzip
from itertools import zip_longest
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.count_standards import CountWeights
from audit_recipenlg import digest


def validate(folder):
    report=json.loads((folder/'report.json').read_text())
    source=ROOT/report['input_dataset']
    assert digest(source)==report['input_sha256']
    for name,expected in report['implementation_sha256'].items():
        assert digest(ROOT/name)==expected,name
    for name,expected in report['protected_active_hashes'].items():
        assert digest(ROOT/name)==expected,name
    table=json.loads((ROOT/'config/count_weight_standards.json').read_text())
    weights=CountWeights(table)
    counts=Counter()
    standards=Counter()
    unresolved=Counter()
    nutrition_checks=0
    equation_checks=0
    with gzip.open(source,'rt',encoding='utf-8') as original,gzip.open(folder/'source-recipe-batches-count-standardized.jsonl.gz','rt',encoding='utf-8') as applied:
        for old_text,new_text in zip_longest(original,applied):
            assert old_text is not None and new_text is not None
            old=json.loads(old_text);new=json.loads(new_text)
            assert old['recipe_id']==new['recipe_id']
            assert len(old['normalized_ingredients'])==len(new['normalized_ingredients'])
            counts['recipes_processed']+=1
            n=core_n=0
            before=[];after=[]
            for left,right in zip(old['normalized_ingredients'],new['normalized_ingredients']):
                counts['ingredient_lines']+=1
                expected=weights.convert(left)
                result=right.get('count_standard_estimate')
                if expected['status']=='count_weight_estimate_available':
                    assert result==expected
                    assert right['edible_mass_g_estimate']==result['grams_estimate']
                    assert right['nutrition_estimate_from_count']==result['nutrition_estimate']
                    n+=1;core_n+=left['role']=='core'
                    counts['count_lines_converted']+=1
                    counts['core_count_lines_converted']+=left['role']=='core'
                    counts['count_lines_with_reference_nutrition_estimate']+=result['nutrition_estimate'] is not None
                    counts['source_weight_overrides']+=not result['weight_is_estimate']
                    counts['project_convention_count_lines']+=result['portion_evidence']['source_kind']=='project_count_convention'
                    standards[result['standard_id']]+=1
                    rule=weights.rules[result['standard_id']]
                    assert result['standard_catalog_sha256']==table['catalog_sha256']
                    if result['weight_is_estimate']:
                        per_item=Fraction(result['portion_evidence']['grams_per_count_rational'])
                        size=result['requested_size']
                        if result['count_measure']==rule['measure']:
                            if size and size not in rule['weights_by_size']:
                                per_item*=Fraction(table['fallback_size_multipliers'].get(size,'1'))
                        elif size:
                            per_item*=Fraction(table['fallback_size_multipliers'].get(size,'1'))
                        assert Fraction(result['grams_rational'])==Fraction(result['count_rational'])*per_item
                        equation_checks+=1
                    if result['nutrition_estimate'] is not None:
                        for key,value in result['nutrition_estimate'].items():
                            exact=Fraction(result['grams_rational'])*Fraction(rule['reference_nutrients']['per_100g'][key])/100
                            with localcontext() as context:
                                context.prec=32
                                expected_value=Decimal(exact.numerator)/Decimal(exact.denominator)
                                assert abs(Decimal(value)-expected_value)<=Decimal('0.000001')
                            nutrition_checks+=1
                    for field in ['count_standard_estimate','edible_mass_g_estimate','nutrition_estimate_from_count']:
                        right.pop(field)
                elif expected['status']=='unresolved':
                    assert result==expected
                    counts['count_lines_unresolved']+=1
                    unresolved[result['reason']]+=1
                    right.pop('count_standard_estimate')
                else:
                    assert result is None
                assert left==right,'Original ingredient facts were changed'
                if left['role']=='core':
                    before.append(left['source_input_mass_g_rational'] is not None)
                    after.append(left['source_input_mass_g_rational'] is not None or expected['status']=='count_weight_estimate_available')
            b=bool(before) and all(before);a=bool(after) and all(after)
            counts['recipes_with_count_estimates']+=n>0
            counts['recipes_with_core_count_estimates']+=core_n>0
            counts['recipes_all_core_direct_input_mass_before']+=b
            counts['recipes_all_core_input_mass_or_count_estimate_after']+=a
            counts['recipes_newly_complete_core_input_weight_evidence']+=a and not b
            metadata=new.pop('count_standardization')
            assert metadata['catalog_sha256']==table['catalog_sha256'] and metadata['estimated_count_lines']==n
            assert metadata['all_core_input_weight_evidence_available']==a
            assert new==old,'Original recipe/source/qualified fields were changed'
    assert dict(counts)==report['counts']
    assert dict(standards)==report['conversions_by_standard']
    assert dict(unresolved)==report['unresolved_reasons']
    result={'all_original_recipe_and_ingredient_facts_preserved':True,'counts_reconciled':True,
            'all_conversions_replay_against_same_standard_table':True,'count_weight_equations_checked':equation_checks,
            'reference_nutrient_equations_checked':nutrition_checks,'source_and_active_catalog_hashes_unchanged':True,
            'original_qualified_status_and_unresolved_whole_batch_nutrition_preserved':True,
            'qualified_new_recipes':0,'validator_sha256':digest(Path(__file__)),
            'limits':'Reference/item estimates and arithmetic verified; individual food weights, cooking yield and full recipe nutrition remain estimates or pending.'}
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    (folder/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(folder)):digest(p) for p in folder.rglob('*') if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report_directory',type=Path)
    validate(p.parse_args().report_directory.resolve())
