"""Materialize source-recipe batches; unknown original yield stays unknown.

One source recipe remains one record. This does not qualify the batches for
nutritional planning until edible mass and nutrient profiles have been checked.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import csv
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.batch_evidence import batch_blocker
from meal_agent.recipe_recovery import Recovery
from meal_agent.recipenlg_audit import explicit_servings,recipe_identity,string_list
from recover_recipe_evidence import compressed_text
from audit_recipenlg import digest


def run(output=None):
    policy_path=ROOT/'config/recipe_batch_policy.json'
    policy=json.loads(policy_path.read_text())
    prior=ROOT/policy['recovery_run']
    recovery_report=json.loads((prior/'report.json').read_text())
    validation=json.loads((prior/'validation.json').read_text())
    assert validation['candidate_packet_identity_union_matches']
    recovery_policy_path=ROOT/'config/recipe_recovery_policy.json'
    assert digest(recovery_policy_path)==recovery_report['policy_sha256']
    recovery=Recovery(json.loads(recovery_policy_path.read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    previous=json.loads((ROOT/json.loads(recovery_policy_path.read_text())['previous_audit']/'report.json').read_text())
    source_policy=previous['source_policy']
    source=ROOT/'data/raw/m5-data/recipenlg'/source_policy['revision']/source_policy['filename']
    assert digest(source)==recovery_report['source_sha256']
    out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('recipe-batches-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:
        raise ValueError('Choose a new output under data/processed/m5-data')
    protected={name:digest(ROOT/name) for name in ['data/verified/western_catalog.json','data/verified/meal_prep_library.json']}
    out.mkdir(parents=True)
    chosen={}
    keys=set()
    counts=Counter()
    blockers=Counter()
    with gzip.open(prior/'per-recipe-recovery.jsonl.gz','rt',encoding='utf-8') as handle:
        for line in handle:
            record=json.loads(line)
            counts['deduplicated_recovery_records_examined']+=1
            reason=batch_blocker(record,policy)
            if reason:
                blockers[reason]+=1
            else:
                assert record['source_key'] not in keys
                keys.add(record['source_key'])
                chosen[record['original_csv_record']]=record
    counts['selected_batch_composition_candidates']=len(chosen)
    source_counts=Counter()
    csv.field_size_limit(10000000)
    with source.open(encoding='utf-8-sig',newline='') as handle,compressed_text(out/'source-recipe-batches.jsonl.gz') as batches:
        for n,row in enumerate(csv.DictReader(handle),1):
            if n not in chosen:
                continue
            decision=chosen.pop(n)
            assert recipe_identity(row['link'])==decision['source_key']
            ingredients=string_list(row['ingredients'])
            steps=string_list(row['directions'])
            assert ingredients and steps
            normalized=recovery.recipe(ingredients)
            assert normalized['core_quantity_clues']
            native=explicit_servings(steps)
            original_yield=native['servings'] if not native['conflict'] else None
            counts['materialized_unique_batches']+=1
            counts['batches_without_explicit_original_servings']+=original_yield is None
            counts['batches_with_all_core_units_recognized']+=normalized['core_units_recognized']
            counts['batches_with_only_direct_core_input_mass']+=normalized['core_explicit_input_mass']
            counts['batches_with_unknown_high_impact_components']+=normalized['unknown_high_impact']
            source_counts[row['source']]+=1
            item={'recipe_id':decision['source_key'],'original_csv_record':n,'source':row['source'],
                  'source_url':row['link'],'source_snapshot_sha256':recovery_report['source_sha256'],
                  'title':row['title'],'ingredients_original':ingredients,'normalized_ingredients':normalized['parsed_lines'],
                  'instructions_original':steps,'original_servings':original_yield,'original_serving_evidence':native,
                  'nutrient_basis':'source_recipe_batch_inputs','batch_nutrients':None,
                  'planned_portion_fraction':None,'planned_portion_nutrients':None,
                  'source_reference_statuses':decision['reference_statuses'],
                  'core_units_recognized':normalized['core_units_recognized'],
                  'unknown_high_impact_components':normalized['unknown_high_impact'],
                  'high_impact_omission_scope':'major_ingredient_subtotal_only' if normalized['unknown_high_impact'] else None,
                  'western_cuisine_and_meal_role_review':'pending','mass_and_profile_mapping':'pending',
                  'final_planning_qualified':False}
            batches.write(json.dumps(item,ensure_ascii=False,sort_keys=True)+'\n')
            if counts['materialized_unique_batches']%50000==0:
                print(json.dumps({'materialized_batches':counts['materialized_unique_batches']}),flush=True)
    assert not chosen and counts['materialized_unique_batches']==counts['selected_batch_composition_candidates']
    assert counts['deduplicated_recovery_records_examined']==sum(blockers.values())+counts['selected_batch_composition_candidates']
    assert protected=={name:digest(ROOT/name) for name in protected}
    report={'schema_version':policy['schema_version'],'counts':dict(counts),'blockers':dict(blockers),
            'source_counts':dict(source_counts),'policy':policy,'source_sha256':recovery_report['source_sha256'],
            'recovery_report_sha256':digest(prior/'report.json'),'recovery_validation_sha256':digest(prior/'validation.json'),
            'policy_sha256':digest(policy_path),'qualified_new_recipes':0,'activated_recipes':0,'model_calls':0,
            'protected_active_hashes':protected,
            'implementation_sha256':{name:digest(ROOT/name) for name in ['scripts/build_recipe_batch_candidates.py','src/meal_agent/batch_evidence.py','src/meal_agent/recipe_recovery.py','src/meal_agent/recipenlg_audit.py']},
            'limits':['Source batches are materialized candidates, not high-quality planning recipes.',
                      'No original serving count is fabricated; planning portions have not been assigned.',
                      'No edible-mass conversion, USDA mapping, nutrient calculation or cuisine certification is completed.',
                      'Portion sizes, chunks and combinations do not increase recipe counts.',
                      'Unknown high-impact quantities cannot support a complete-meal calorie claim.']}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    lines=['# Source-batch candidate materialization','','Original author yield is optional for batch composition; mass and nutrient qualification remain required.','','| Check | Count |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in counts.items()]
    lines+=['','## Limits','']+['- '+x for x in report['limits']]
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
    print(json.dumps({'report':str(out/'report.md'),'counts':dict(counts),'qualified_new_recipes':0}),flush=True)
    return out,report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path)
    run(parser.parse_args().output_dir)
