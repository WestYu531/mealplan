"""Combine verified candidate builds without inflating counts with overlap.

The output remains a review candidate set; it is not a qualified final release.
"""
import argparse,gzip,json,sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from meal_agent.planning_release_audit import blockers,exact_composition_key
from apply_bulk_food_mappings import SUMMARY

def run(screen,quantities):
    screen=screen.resolve();quantities=quantities.resolve()
    assert (quantities/'validation.json').is_file()
    s_report=json.loads((screen/'report.json').read_text())
    assert (ROOT/s_report['input_dataset']).parent.joinpath('validation.json').is_file()
    inputs=[screen/'screened-planning-candidates.jsonl.gz',quantities/'quantity-choice-reference-candidates.jsonl.gz']
    for p in inputs:assert digest(p)==json.loads((p.parent/'manifest.json').read_text())['outputs_sha256'][p.name]
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('combined-planning-candidates-%Y%m%dT%H%M%S%fZ');out.mkdir()
    ids=set();compositions=set();counts=Counter();excluded=Counter()
    with compressed_text(out/'planning-candidates.jsonl.gz') as dst:
        for p in inputs:
            for raw in gzip.open(p,'rt'):
                r=json.loads(raw)
                if not r[SUMMARY]['all_core_and_high_impact_mapped']:continue
                if blockers(r):continue
                counts['screened_rows_before_union']+=1
                if r['recipe_id'] in ids:excluded['repeated_source_recipe_id']+=1;continue
                fp=exact_composition_key(r)
                if fp in compositions:excluded['same_ingredients_and_methods']+=1;continue
                assert r['final_planning_qualified'] is False
                ids.add(r['recipe_id']);compositions.add(fp)
                counts['screened_unique_recipe_candidates']+=1
                counts['from_quantity_choices' if p==inputs[1] else 'from_bulk_reference_screen']+=1
                dst.write(raw)
    result=dict(schema_version='combined-planning-candidate-review-1',target_qualified_recipes=100000,counts=dict(counts),excluded_overlaps=dict(excluded),
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in inputs},model_calls=0,newly_qualified_recipes=0,
        implementation_sha256=digest(Path(__file__)),
        limits=['One source recipe is counted once; portions, chunks and interpreted variants never increase the count.',
                'This is a screened candidate set. Near-duplicate, cuisine and completed semantic quality evaluation remain outstanding.',
                'All source text and declared quantity/nutrient estimates remain separate; no final qualified release is claimed.'])
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n')
    print(json.dumps(dict(output=str(out),**result)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('screen',type=Path);p.add_argument('quantities',type=Path);a=p.parse_args();run(a.screen,a.quantities)
