"""Apply the versioned item defaults directly to materialized source batches."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.count_standards import CountWeights
from recover_recipe_evidence import compressed_text
from audit_recipenlg import digest


def run(output=None):
    definition_path=ROOT/'config/count_standards_v1.json'
    definition=json.loads(definition_path.read_text())
    table_path=ROOT/'config/count_weight_standards.json'
    table=json.loads(table_path.read_text())
    assert digest(definition_path)==table['definition_sha256']
    assert digest(ROOT/definition['source_archive'])==table['source_sha256']
    weights=CountWeights(table)
    source_dir=ROOT/definition['input_batches']
    source=source_dir/'source-recipe-batches.jsonl.gz'
    source_report=json.loads((source_dir/'report.json').read_text())
    source_manifest=json.loads((source_dir/'manifest.json').read_text())
    assert digest(source)==source_manifest['outputs_sha256']['source-recipe-batches.jsonl.gz']
    validation=json.loads((source_dir/'validation.json').read_text())
    assert validation['all_materialized_recipes_match_original_source_records']
    out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('count-standardized-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:
        raise ValueError('Choose a new output directory under data/processed/m5-data')
    protected={name:digest(ROOT/name) for name in ['data/verified/western_catalog.json','data/verified/meal_prep_library.json']}
    out.mkdir(parents=True)
    snapshot_names=['config/count_standards_v1.json','config/count_weight_standards.json','scripts/apply_count_standards.py','scripts/build_count_standards.py','src/meal_agent/count_standards.py']
    for name in snapshot_names:
        saved=out/'implementation-snapshot'/name
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes((ROOT/name).read_bytes())
    counts=Counter()
    standard_counts=Counter()
    reasons=Counter()
    examples={}
    with gzip.open(source,'rt',encoding='utf-8') as handle, compressed_text(out/'source-recipe-batches-count-standardized.jsonl.gz') as destination:
        for raw in handle:
            recipe=json.loads(raw)
            counts['recipes_processed']+=1
            core_before=[]
            core_after=[]
            resolved=0
            core_resolved=0
            for i,line in enumerate(recipe['normalized_ingredients']):
                counts['ingredient_lines']+=1
                had_input_mass=line['source_input_mass_g_rational'] is not None
                if line['role']=='core':
                    core_before.append(had_input_mass)
                result=weights.convert(line)
                converted=result['status']=='count_weight_estimate_available'
                if converted:
                    resolved+=1
                    core_resolved+=line['role']=='core'
                    counts['count_lines_converted']+=1
                    counts['core_count_lines_converted']+=line['role']=='core'
                    counts['count_lines_with_reference_nutrition_estimate']+=result['nutrition_estimate'] is not None
                    counts['source_weight_overrides']+=not result['weight_is_estimate']
                    counts['project_convention_count_lines']+=result['portion_evidence']['source_kind']=='project_count_convention'
                    standard_counts[result['standard_id']]+=1
                    line['count_standard_estimate']=result
                    line['edible_mass_g_estimate']=result['grams_estimate']
                    line['nutrition_estimate_from_count']=result['nutrition_estimate']
                    # Confirmed edible grams/profile identity are not changed.
                    assert line['edible_mass_g'] is None and line['nutrient_profile_id'] is None
                    bucket=examples.setdefault(result['standard_id'],[])
                    if len(bucket)<3:
                        bucket.append({'recipe_id':recipe['recipe_id'],'ingredient_index':i,'source_line':line['raw_line'],'estimate':result})
                elif result['status']=='unresolved':
                    counts['count_lines_unresolved']+=1
                    reasons[result['reason']]+=1
                    line['count_standard_estimate']=result
                if line['role']=='core':
                    core_after.append(had_input_mass or converted)
            before=bool(core_before) and all(core_before)
            after=bool(core_after) and all(core_after)
            counts['recipes_with_count_estimates']+=resolved>0
            counts['recipes_with_core_count_estimates']+=core_resolved>0
            counts['recipes_all_core_direct_input_mass_before']+=before
            counts['recipes_all_core_input_mass_or_count_estimate_after']+=after
            counts['recipes_newly_complete_core_input_weight_evidence']+=after and not before
            recipe['count_standardization']={'status':'applied','catalog_sha256':table['catalog_sha256'],
                'estimated_count_lines':resolved,'all_core_input_weight_evidence_available':after,
                'assumption_policy':'USDA/project standard item weights used automatically; original counts retained.'}
            assert recipe['final_planning_qualified'] is False and recipe['batch_nutrients'] is None
            destination.write(json.dumps(recipe,ensure_ascii=False,sort_keys=True)+'\n')
            if counts['recipes_processed']%50000==0:
                print(json.dumps({'recipes_processed':counts['recipes_processed'],'count_lines_converted':counts['count_lines_converted']}),flush=True)
    assert counts['recipes_processed']==source_report['counts']['materialized_unique_batches']
    assert protected=={name:digest(ROOT/name) for name in protected}
    report={'schema_version':'count-standardized-batches-1','counts':dict(counts),
            'conversions_by_standard':dict(standard_counts.most_common()),'unresolved_reasons':dict(reasons.most_common()),
            'input_dataset':str(source.relative_to(ROOT)),'input_sha256':digest(source),
            'standard_catalog_sha256':table['catalog_sha256'],'standard_table_file_sha256':digest(table_path),
            'source_usda_sha256':table['source_sha256'],'standards_count':len(table['standards']),
            'implementation_sha256':{name:digest(ROOT/name) for name in snapshot_names},
            'protected_active_hashes':protected,'qualified_new_recipes':0,'activated_recipes':0,'model_calls':0,
            'limits':['Count values are explicit standardized estimates, not weighed ingredients.',
                      'Whole-batch nutrients remain unset until other major ingredient weights/profiles are resolved.',
                      'Direct input mass or a count equivalent does not certify bone/peel/edible yield or full recipe nutrition.',
                      'Unknown food types, incompatible preparation states, packages and ambiguous explicit weights remain unresolved.',
                      'No old source record, current planner catalog or stored plan was replaced.']}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    rows=['# Uniform count-weight application','','Versioned standard estimates applied directly; raw counts and confirmed-mass fields preserved.','','| Check | Count |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in counts.items()]
    rows+=['','## Limits','']+['- '+x for x in report['limits']]
    (out/'report.md').write_text('\n'.join(rows)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name!='manifest.json'}},indent=2)+'\n')
    print(json.dumps({'report':str(out/'report.md'),'counts':dict(counts),'standards':len(table['standards']),'qualified_new_recipes':0}),flush=True)
    return out,report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir',type=Path)
    run(p.parse_args().output_dir)
