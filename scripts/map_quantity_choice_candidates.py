"""Apply frozen food references to source-derived quantity interpretations.

This stage has no API calls and never counts a partial recipe as qualified.
"""
import argparse,copy,gzip,json,sys,zipfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from apply_bulk_food_mappings import load_proposals,key,summarize,SUMMARY,FIELD
from meal_agent.count_standards import CountWeights
from meal_agent.volume_standards import VolumeNutrition
from meal_agent.nutrition_expansion import ExpandedNutrition
from meal_agent.package_food_standards import PackageFoods
from meal_agent.bulk_food_validation import convert
from meal_agent.planning_release_audit import blockers

def run(folder,job):
    folder=folder.resolve();job=job.resolve();source=folder/'recovered-source-candidates.jsonl.gz'
    assert digest(source)==json.loads((folder/'manifest.json').read_text())['outputs_sha256'][source.name]
    proposals,jr,state,receipts,statuses=load_proposals(job,allow_partial=True)
    weights=CountWeights.load(ROOT);converters=[VolumeNutrition.load(ROOT),ExpandedNutrition.load(ROOT),PackageFoods.load(ROOT)]
    cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/cfg['source_archive'];assert digest(archive)==jr['source_usda_sha256']
    with zipfile.ZipFile(archive) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
    base_ids=set()
    base=ROOT/'data/processed/m5-data/recipe-batches-20261202T224207324302Z/source-recipe-batches.jsonl.gz'
    for raw in gzip.open(base,'rt'):base_ids.add(json.loads(raw)['recipe_id'])
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('quantity-choice-references-%Y%m%dT%H%M%S%fZ');out.mkdir()
    (out/'annotation-state-snapshot.json').write_text(json.dumps(state,indent=2)+'\n')
    counts=Counter();failures=Counter();examples=[]
    with gzip.open(source,'rt') as src,compressed_text(out/'quantity-choice-reference-candidates.jsonl.gz') as dst:
        for raw in src:
            r=json.loads(raw);counts['recipes_processed']+=1;lines=[]
            for choice in r['quantity_interpretations']:
                l=copy.deepcopy(choice['interpreted_quantity']);l['source_quantity_choice']=dict(original_raw_line=choice['original_raw_line'],project_choices=choice['project_choices'],source_range=choice['source_range'],quantity_is_project_estimate=choice['quantity_is_project_estimate'],source_quantity_is_approximate=choice['source_quantity_is_approximate'])
                c=weights.convert(l)
                if c['status']=='count_weight_estimate_available':l['count_standard_estimate']=c;l['nutrition_estimate_from_count']=c['nutrition_estimate']
                else:
                    for converter,field in zip(converters,['volume_mass_reference_estimate','nutrition_expansion_estimate','package_food_estimate']):
                        c=converter.convert(l)
                        if c['status']=='reference_nutrition_estimate_available':l[field]=c;break
                    else:
                        p=proposals.get(key(l))
                        if p:
                            c=convert(l,p,foods[p['fdc_id']])
                            if c['status']=='reference_nutrition_estimate_available':l[FIELD]=c
                # All weights derived from a source range remain estimates,
                # including a direct mass supplied by the interpretation.
                for field in ['count_standard_estimate','volume_mass_reference_estimate','nutrition_expansion_estimate','package_food_estimate',FIELD]:
                    if field in l:
                        l[field]['source_quantity_is_project_estimate']=choice['quantity_is_project_estimate']
                        if choice['quantity_is_project_estimate']:
                            l[field]['weight_is_estimate']=True;l[field]['source_range_rational']=choice['source_range'];l[field]['basis']='source_range_midpoint_project_estimate'
                        if choice['source_quantity_is_approximate']:
                            l[field]['weight_is_estimate']=True;l[field]['source_quantity_is_approximate']=True
                            if not choice['quantity_is_project_estimate']:l[field]['basis']='source_approximate_quantity_reference_estimate'
                lines.append(l)
            r['normalized_ingredients']=lines;r[SUMMARY]=summarize(r);r['overlaps_previously_materialized_source_id']=r['recipe_id'] in base_ids
            counts['overlaps_existing_batch_ids']+=r['overlaps_previously_materialized_source_id']
            if r[SUMMARY]['all_core_and_high_impact_mapped']:
                counts['reference_complete_candidates']+=1
                flags=blockers(r);r['release_screen_blockers']=flags
                if flags:failures.update(flags)
                else:
                    counts['screened_reference_complete_not_final_qualified']+=1
                    counts['screened_new_source_ids_not_in_previous_batches']+=not r['overlaps_previously_materialized_source_id']
                    if len(examples)<20:examples.append(dict(recipe_id=r['recipe_id'],title=r['title'],source_url=r['source_url']))
            else:
                r['release_screen_blockers']=['main_reference_incomplete']
            dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    assert counts['recipes_processed']==json.loads((folder/'report.json').read_text())['counts']['new_whole_recipe_quantity_ready_candidates']
    files=['scripts/map_quantity_choice_candidates.py','src/meal_agent/source_quantity_choices.py','src/meal_agent/planning_release_audit.py','src/meal_agent/bulk_food_validation.py','scripts/apply_bulk_food_mappings.py','config/count_weight_standards.json','config/volume_weight_standards.json','config/nutrition_expansion_table_v1.json','config/package_food_standard_table_v1.json']
    hashes={}
    for name in files:
        p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes());hashes[name]=digest(p)
    result=dict(schema_version='source-quantity-reference-map-1',counts=dict(counts),screen_exclusions=dict(failures),input_dataset=str(source.relative_to(ROOT)),input_sha256=digest(source),cached_response_sha256=receipts,implementation_sha256=hashes,
                completed_annotation_cases=len(state['completed_case_ids']),model_calls=0,newly_qualified_recipes=0,
                limits=['Not additive to the original candidate count: overlapping recipe IDs are explicitly counted.',
                        'Source facts and numerical project choices are separate; midpoint mass is always an estimate.',
                        'Reference completeness and automated screening do not replace quality evaluation or final qualification.'])
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}},indent=2)+'\n')
    print(json.dumps(dict(output=str(out),counts=dict(counts))),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);p.add_argument('job',type=Path);a=p.parse_args();run(a.folder,a.job)
