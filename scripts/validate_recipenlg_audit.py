"""Independently reconcile a finished RecipeNLG audit with its full CSV/packets."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def validate(folder):
    report = json.loads((folder/'report.json').read_text())
    counts = report['counts']
    policy = report['source_policy']
    source = ROOT/'data/raw/m5-data/recipenlg'/policy['revision']/policy['filename']
    assert digest(source) == policy['expected_sha256']
    csv.field_size_limit(10000000)
    raw = Counter()
    with source.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            raw[row['source']] += 1
    assert sum(raw.values()) == counts['raw_rows']
    assert dict(raw) == report['source_values_raw']
    keys = set()
    units = high_unknown = both = 0
    with gzip.open(folder/'quantity-and-yield-candidates.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            record = json.loads(line)
            assert record['meal_quantity_and_serving_candidate'] and not record['precise_calculation_ready']
            assert record['source_key'] not in keys
            keys.add(record['source_key'])
            units += record['quantity_screen']['core_explicit_units']
            high_unknown += record['quantity_screen']['unknown_high_impact']
            both += record['quantity_screen']['core_explicit_units'] and not record['quantity_screen']['unknown_high_impact']
    assert len(keys) == counts['meal_hint_quantity_and_serving_candidates']
    assert (units, high_unknown, both) == (counts['meal_candidates_all_core_units_recognized'],counts['meal_candidates_unknown_high_impact'],counts['meal_candidates_core_units_and_no_unknown_high_impact'])
    sample = json.loads((folder/'review-sample-1000.json').read_text())
    assert len(sample) == policy['review_sample_size'] == len({x['source_key'] for x in sample})
    scores = [hashlib.sha256(f"{policy['sample_seed']}|{x['source_key']}".encode()).hexdigest() for x in sample]
    assert scores == sorted(scores)
    for name, expected in report['implementation_sha256'].items():
        assert digest(ROOT/name) == expected, name
    for name, expected in report['policy_sha256'].items():
        assert digest(ROOT/'config'/name) == expected, name
    for source_ref in report['reference_inputs']['files']:
        assert digest(ROOT/source_ref['path']) == source_ref['sha256'], source_ref['path']
    db = sqlite3.connect(f"file:{folder/'identity-index.sqlite'}?mode=ro",uri=True)
    assert db.execute('SELECT COUNT(*) FROM source_ids').fetchone()[0] == counts['unique_source_ids_with_recipe_text']
    assert db.execute('SELECT COUNT(*) FROM contents').fetchone()[0] == counts['unique_source_and_exact_content']
    db.close()
    result = {'full_source_sha256_matches':True,'full_csv_row_and_source_counts_independently_match':True,
              'candidate_packet_counts_and_source_id_uniqueness_match':True,'review_sample_unique_and_hash_ordered':True,
              'implementation_policy_and_reference_hashes_match':True,'identity_index_counts_match':True,
              'source_counts':dict(raw),'qualified_new_recipes':0,
              'limits':'No full second quantity-screen pass or fresh-clone run. No ingredient-version, mass, nutrition or human quality certification.'}
    prior = folder/'prior-candidate-evidence.json'
    if prior.exists():
        evidence = json.loads(prior.read_text())
        previous = set(evidence['source_keys'])
        assert len(previous) == evidence['unique_source_keys']
        result['candidate_union'] = {'previous_relaxed_candidates':len(previous),'recipenlg_candidates':len(keys),
            'source_id_overlap':len(previous & keys),'union':len(previous | keys),
            'scope':'Source-ID-deduplicated evidence candidates only; meal classification policies differ. Not a qualified planning dataset.'}
    (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    (folder/'manifest.json').write_text(json.dumps({'source_sha256':policy['expected_sha256'],
        'outputs_sha256':{p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.name not in ('manifest.json','progress.json')}},indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report_directory',type=Path)
    args = parser.parse_args()
    validate(args.report_directory.resolve())
