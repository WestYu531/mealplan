"""Screen every reference-complete record; preserve sources and report exclusions.

Output is a candidate review set, not a claim of 100,000 qualified recipes.
No API or model calls are made. A validated bulk-reference run is required.
"""
import argparse, gzip, json, random, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from meal_agent.planning_release_audit import blockers, exact_composition_key, selected_reference

def run(folder):
    folder = folder.resolve()
    source = folder/'source-recipe-batches-bulk-reference.jsonl.gz'
    manifest = json.loads((folder/'manifest.json').read_text())
    assert digest(source) == manifest['outputs_sha256'][source.name]
    validation = json.loads((folder/'validation.json').read_text())
    report = json.loads((folder/'report.json').read_text())
    assert validation['recipes_compared'] == report['counts']['recipes_processed']
    out = ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('planning-release-screen-%Y%m%dT%H%M%S%fZ')
    out.mkdir(); counts = Counter(); reasons = Counter(); seen = {}; sample = []; rng = random.Random(20261202)
    with gzip.open(source, 'rt') as src, compressed_text(out/'screened-planning-candidates.jsonl.gz') as dst, compressed_text(out/'excluded-candidates.jsonl.gz') as excluded:
        for raw in src:
            r = json.loads(raw); counts['input_recipes'] += 1
            if not r['bulk_main_ingredient_reference_summary']['all_core_and_high_impact_mapped']: continue
            counts['main_reference_complete'] += 1
            flags = blockers(r); fp = exact_composition_key(r)
            if fp in seen: flags.append('duplicate_ingredient_and_method_content')
            if flags:
                counts['excluded_from_review_set'] += 1; reasons.update(flags)
                excluded.write(json.dumps(dict(recipe_id=r['recipe_id'], title=r['title'], reasons=flags, duplicate_of=seen.get(fp)), ensure_ascii=False)+'\n'); continue
            seen[fp] = r['recipe_id']; counts['screened_candidates_not_final_qualified'] += 1
            dst.write(raw)
            item = dict(recipe_id=r['recipe_id'], title=r['title'], source_url=r['source_url'], instructions=r['instructions_original'],
                        ingredients=[dict(raw_line=l['raw_line'], role=l['role'], selected_reference=selected_reference(l)) for l in r['normalized_ingredients']],
                        review_status='not_reviewed', verdict=None, reviewer_notes=None)
            n = counts['screened_candidates_not_final_qualified']
            if len(sample)<200: sample.append(item)
            else:
                j=rng.randrange(n)
                if j<200: sample[j]=item
    assert counts['main_reference_complete'] == validation['reference_complete_after']
    (out/'quality-review-sample.json').write_text(json.dumps(sample, ensure_ascii=False, indent=2)+'\n')
    files = ['scripts/audit_planning_release_candidates.py','scripts/check_planning_release_audit.py','src/meal_agent/planning_release_audit.py']
    hashes = {}
    for name in files:
        p=out/'implementation-snapshot'/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes((ROOT/name).read_bytes()); hashes[name]=digest(p)
    result=dict(schema_version='planning-release-screen-1', counts=dict(counts), exclusion_reasons=dict(reasons.most_common()),
                input_dataset=str(source.relative_to(ROOT)), input_sha256=digest(source), implementation_sha256=hashes,
                partial_annotation_input=report['preview_partial_annotations'], sample_seed=20261202, sample_size=len(sample),
                newly_qualified_recipes=0, model_calls=0,
                limits=['Screened candidates require completed quality evaluation; no automatic final qualification.',
                        'Exact composition/method duplicates are removed; near-duplicate and cuisine review remain outstanding.',
                        'Screening is applied to inherited and new estimates. It is not proof that all semantic matches are correct.',
                        'Source quantities, author text, prior dataset and active app catalog are unchanged.'])
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}},indent=2)+'\n')
    print(json.dumps(dict(output=str(out), **result)),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('folder',type=Path); run(p.parse_args().folder)
