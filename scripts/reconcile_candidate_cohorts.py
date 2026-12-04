"""Reconcile the historical 83,942 source-ID candidates against current batches.

All counts are evidence coverage, never production qualification. No LLM calls.
"""
import argparse,gzip,json,sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from meal_agent.batch_evidence import batch_blocker
from meal_agent.volume_standards import identity
from recover_recipe_evidence import compressed_text
AUDIT='data/processed/m5-data/recipenlg-full-20261202T220343730387Z'
RECOVERY='data/processed/m5-data/recipe-recovery-20261202T223205990844Z'
VOLUME='data/processed/m5-data/volume-standardized-20261203T030704670431Z'

def run(output=None):
    inputs=[AUDIT+'/prior-candidate-evidence.json',AUDIT+'/quantity-and-yield-candidates.jsonl.gz',AUDIT+'/validation.json',RECOVERY+'/per-recipe-recovery.jsonl.gz',VOLUME+'/source-recipe-batches-volume-standardized.jsonl.gz',VOLUME+'/validation.json',VOLUME+'/report.json','config/recipe_batch_policy.json']
    hashes={p:digest(ROOT/p) for p in inputs}
    prior=set(json.loads((ROOT/inputs[0]).read_text())['source_keys']);nlg=set()
    with gzip.open(ROOT/inputs[1],'rt') as f:
        for raw in f:nlg.add(json.loads(raw)['source_key'])
    cohort=prior|nlg
    expected=json.loads((ROOT/AUDIT/'validation.json').read_text())['candidate_union']
    assert (len(prior),len(nlg),len(prior&nlg),len(cohort))==(expected['previous_relaxed_candidates'],expected['recipenlg_candidates'],expected['source_id_overlap'],expected['union'])
    out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('cohort-reconciliation-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Use a new processed/m5-data directory')
    out.mkdir(parents=True);rows={k:{'source_key':k,'historical_recipenlg_candidate':k in nlg,'historical_other_source_candidate':k in prior,'recovery_record_present':False,'current_batch_present':False} for k in sorted(cohort)}
    policy=json.loads((ROOT/'config/recipe_batch_policy.json').read_text())
    with gzip.open(ROOT/RECOVERY/'per-recipe-recovery.jsonl.gz','rt') as f:
        for raw in f:
            r=json.loads(raw);key=r['source_key']
            if key in rows:rows[key].update(recovery_record_present=True,current_batch_blocker=batch_blocker(r,policy),reference_statuses=r['reference_statuses'],original_csv_record=r['original_csv_record'],servings_after_comparison=r['servings_after_comparison'])
    c=Counter();missing=Counter();single=Counter();bundles=Counter();all_missing_hist=Counter();old_hist=Counter();examples={};seen=set()
    with gzip.open(ROOT/VOLUME/'source-recipe-batches-volume-standardized.jsonl.gz','rt') as f:
        for raw in f:
            r=json.loads(raw);key=r['recipe_id'];assert key not in seen;seen.add(key)
            s=r['major_ingredient_nutrition_reference_estimate'];deficits=[]
            for i in s['unresolved_major_ingredient_indices']:
                l=r['normalized_ingredients'][i];result=l.get('volume_mass_reference_estimate') or l.get('count_standard_estimate') or {}
                deficits.append({'ingredient_index':i,'raw_line':l['raw_line'],'food_text':l['food_text'],'kind':l['kind'],'role':l['role'],'reason':result.get('reason','profile_or_edible_mass_not_mapped'),'mapping_key':identity(l['food_text']) or ('unparsed:'+l['food_text'].casefold().strip())})
            signatures=tuple(sorted({d['mapping_key'] for d in deficits}));assert all(signatures)
            c['current_batches_examined']+=1;all_missing_hist[len(signatures)]+=1
            if s['all_core_and_high_impact_mapped']:c['current_all_major_reference_estimates_available']+=1
            for sig in signatures:missing[sig]+=1
            if len(signatures)==1:single[signatures[0]]+=1
            if 1<=len(signatures)<=3:bundles[signatures]+=1
            if key in rows:
                old_hist[len(signatures)]+=1
                rows[key].update(current_batch_present=True,title=r['title'],all_major_reference_estimates_available=s['all_core_and_high_impact_mapped'],all_core_input_weight_evidence_available=r['count_standardization']['all_core_input_weight_evidence_available'],missing_distinct_food_mappings=len(signatures),unresolved_major_ingredients=deficits)
                if deficits:
                    bucket=examples.setdefault(str(min(len(signatures),4)),[])
                    if len(bucket)<3:bucket.append({'source_key':key,'title':r['title'],'missing':deficits})
    assert c['current_batches_examined']==342806 and c['current_all_major_reference_estimates_available']==865
    states=Counter()
    with compressed_text(out/'historical-cohort-status.jsonl.gz') as f:
        for r in rows.values():
            if r['current_batch_present']:
                state='all_major_reference_estimates_available' if r['all_major_reference_estimates_available'] else 'current_batch_needs_mapping'
                assert r['recovery_record_present'] and r['current_batch_blocker'] is None
            elif r['recovery_record_present']:
                assert r['current_batch_blocker'] is not None
                state='blocked_'+r['current_batch_blocker']
            else:state='not_in_recipenlg_deduplicated_recovery'
            r['reconciliation_status']=state;states[state]+=1;f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    assert sum(states.values())==len(cohort)
    for p,h in hashes.items():assert digest(ROOT/p)==h
    report={'schema_version':'candidate-cohort-reconciliation-1','historical_union':{'other_source_candidates':len(prior),'recipenlg_candidates':len(nlg),'source_id_overlap':len(prior&nlg),'unique_union':len(cohort)},'historical_status_counts':dict(states),'current_counts':dict(c),'current_missing_distinct_mappings_histogram':dict(sorted(all_missing_hist.items())),'historical_materialized_missing_distinct_mappings_histogram':dict(sorted(old_hist.items())),'top_single_mapping_completion_potential':single.most_common(40),'top_complete_missing_bundles':[{'mapping_keys':list(k),'recipes_with_exactly_this_missing_set':v} for k,v in bundles.most_common(40)],'top_missing_mappings_by_affected_recipe':missing.most_common(50),'input_sha256':hashes,'implementation_sha256':digest(Path(__file__)),'qualified_new_recipes':0,'model_calls':0,'limits':['Matching source IDs does not certify identical recipe versions across source mirrors.','Not in deduplicated recovery means absent or excluded by source/content deduplication; this audit does not falsely label all of them invalid.','Completion potential assumes every occurrence can legitimately be mapped; no mass, form or nutrient inference is created by the ranking.','Counts are before Western meal suitability, near-duplicate and independent accuracy review.']}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    lines=['# Historical candidate reconciliation','','## Historical source-ID union','','| Check | Count |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in report['historical_union'].items()]
    lines+=['','## Where those candidates are now','','| Status | Count |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in states.items()]
    lines+=['','## Current dataset: missing distinct food mappings','','| Missing mappings | Recipes |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in sorted(all_missing_hist.items())]
    lines+=['','## Single-mapping completion potential','','| Exact normalized food | Recipes |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in single.most_common(20)]
    lines+=['','Potential is a prioritization aid, not a completed nutrient mapping or qualified recipe count.','','## Limits','']+['- '+x for x in report['limits']]
    (out/'report.md').write_text('\n'.join(lines)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n')
    print(json.dumps({'output':str(out),'historical_status_counts':dict(states),'current_counts':dict(c),'top_single_mapping_completion_potential':single.most_common(10)}),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);run(p.parse_args().output_dir)
