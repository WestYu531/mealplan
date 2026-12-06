"""Build four local ten-record audit packets; no human judgments are invented."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.corpus_retrieval import open_index, metadata


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def build_packets(corpus_run, index, raw_path, output):
    import pyarrow.parquet as pq
    if output.exists(): raise ValueError('Choose a new output directory; earlier reviews are retained.')
    sample_path = corpus_run / 'manual-review-sample.json'
    allocation_path = corpus_run / 'review-allocation-template.json'
    manifest = json.loads((corpus_run / 'manifest.json').read_text())
    if digest(sample_path) != manifest['output_sha256']['manual-review-sample.json']:
        raise ValueError('Audit sample no longer matches the cleaning manifest.')
    samples = json.loads(sample_path.read_text()); allocation = json.loads(allocation_path.read_text())
    by_id = {r['recipe_id']: (tier, r) for tier, rows in samples.items() for r in rows}
    assigned = [r['recipe_id'] for rows in allocation['slots'].values() for r in rows]
    if (len(by_id) != 40 or set(samples) != {'lunch_candidate', 'other_retrieval'}
            or any(len(rows) != 20 for rows in samples.values()) or len(allocation['slots']) != 4
            or len(assigned) != len(set(assigned)) or set(assigned) != set(by_id)):
        raise ValueError('Expected forty distinct samples assigned exactly once to four slots.')
    records = {}
    with open_index(index) as connection:
        build = metadata(connection)
        if any(manifest['output_sha256'].get(name) != sha for name, sha in build['corpus_input_sha256'].items()):
            raise ValueError('Index is not bound to this cleaned corpus.')
        for key in assigned:
            row = connection.execute('SELECT payload FROM recipes WHERE recipe_id=?', (key,)).fetchone()
            if row is None: raise ValueError('Sample is absent from the index: ' + key)
            record = json.loads(zlib.decompress(row[0]))
            tier, sample = by_id[key]
            if record['title'] != sample['title'] or record['source_url'] != sample['source_url']:
                raise ValueError('Sample and indexed identity disagree: ' + key)
            if bool(record['lunch_candidate']) != (tier == 'lunch_candidate'):
                raise ValueError('Sample and indexed candidate tier disagree: ' + key)
            records[key] = record
    # Preserve the original quantities/parts independently; do not zip unequal arrays.
    source_fingerprints = manifest['input_fingerprints']
    expected_raw = source_fingerprints.get('data/raw/diet-data-check/recipes.parquet')
    if not expected_raw or digest(raw_path) != expected_raw: raise ValueError('Raw source fingerprint differs from the cleaning input.')
    raw = {}; wanted = {int(r['source_recipe_id']) for r in records.values()}
    columns = ['RecipeId', 'Name', 'RecipeIngredientParts', 'RecipeIngredientQuantities', 'RecipeInstructions', 'RecipeServings']
    import pyarrow as pa
    import pyarrow.compute as pc
    wanted_array = pa.array(sorted(wanted), type=pa.int64())
    for batch in pq.ParquetFile(raw_path).iter_batches(batch_size=4096, columns=columns):
        matched = batch.filter(pc.is_in(batch.column('RecipeId'), value_set=wanted_array))
        for row in matched.to_pylist():
            key = int(row['RecipeId'])
            if key in raw: raise ValueError('Duplicate sampled source ID in raw data.')
            raw[key] = row
    if set(raw) != wanted: raise ValueError('Some sampled source records were not found.')
    packets = {}
    for slot, assignments in allocation['slots'].items():
        if len(assignments) != 10 or sum(r['tier'] == 'lunch_candidate' for r in assignments) != 5:
            raise ValueError('Each slot must contain five lunch and five other retrieval records.')
        rows = []
        for item in assignments:
            key = item['recipe_id']; tier, sample = by_id[key]; record = records[key]
            if item['tier'] != tier: raise ValueError('Allocation tier mismatch.')
            rows.append({'recipe_id': key, 'sample_tier': tier, 'cleaned_record': record,
                'original_source_fields': raw[int(record['source_recipe_id'])],
                'manual_review': {'status': 'not_reviewed', 'reviewer': '', 'source_page_checked': None,
                    'is_food_recipe': None, 'is_lunch_candidate': None, 'ingredient_method_consistency': None,
                    'western_style': None, 'notes': '', 'evidence': ''}})
        packets[slot] = rows
    output.mkdir(parents=True)
    guide = '''Development data audit — not held-out evaluation or a corpus-wide accuracy estimate.
Each unnamed slot has 10 records: 5 lunch candidates and 5 other retained recipes.
Fill reviewer names yourselves. Read full ingredients and steps; compare original
raw fields against cleaned fields. Open the original link when needed. Do not mark
a link checked merely because it is printed. Mark unknown if evidence is missing.
Food recipe: is this an actual edible recipe rather than instructions for a mix,
craft or non-food item? Lunch candidate: could it reasonably be a lunch main/meal,
not just a condiment/dessert? Consistency: do named foods and steps agree, and did
normalization omit or invent important ingredients? Western style: record your
judgment and evidence; do not infer it from the sampling tier or author name.
Quantities and ingredient parts remain separate: unequal lists must not be zipped.
Do not promote a reviewed search record to precise calculation or freezer safety.
Edit the matching JSON's manual_review fields; retain the source fields unchanged.
Use status reviewed only after recording reviewer/evidence and all judgments;
boolean fields may remain null for unknown, with an explanation in notes.
All four packets start unreviewed. No network request or model judgment is made.
'''
    (output / 'READ-ME.txt').write_text(guide)
    for slot, rows in packets.items():
        (output / (slot + '.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        lines = [guide, '\nAssigned slot: ' + slot]
        for n, row in enumerate(rows, 1):
            r = row['cleaned_record']
            lines += [f"\n{'='*60}\n{n}. {r['title']} [{row['recipe_id']}]", 'Sample tier: ' + row['sample_tier'],
                'Source (not checked): ' + r['source_url'], 'Category: ' + str(r['category']),
                'Data flags: ' + ', '.join(r['quality_flags']), '\nCleaned ingredients:', *['- ' + s for s in r['ingredient_names']],
                '\nCleaned source steps:', *[f'{i}. {s}' for i, s in enumerate(r['instructions'], 1)],
                '\nOriginal source fields (not converted or paired):', json.dumps(row['original_source_fields'], ensure_ascii=False, indent=2),
                '\nReviewer: ____   Source page checked: yes / no / unknown',
                'Food recipe: yes / no / unknown; Lunch candidate: yes / no / unknown',
                'Ingredient-method consistency: yes / no / unknown; Western style: yes / no / unknown',
                'Evidence / notes: ____   Review status: NOT REVIEWED']
        (output / (slot + '.txt')).write_text('\n'.join(lines) + '\n')
    report = {'kind': 'prepared_development_audit_packets_not_completed_reviews', 'records': 40, 'slots': 4,
        'records_per_slot': 10, 'reviewed_count': 0, 'model_calls': 0, 'network_requests': 0,
        'source_sample_sha256': digest(sample_path), 'allocation_sha256': digest(allocation_path),
        'raw_input_sha256': expected_raw, 'indexed_corpus_fingerprints': build['corpus_input_sha256'],
        'output_sha256': {p.name: digest(p) for p in sorted(output.iterdir())}}
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus-run', type=Path, required=True)
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    parser.add_argument('--raw', type=Path, default=ROOT / 'data/raw/diet-data-check/recipes.parquet')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    output = args.output_dir or ROOT / 'data/processed/corpus-v2' / datetime.now(timezone.utc).strftime('review-packets-%Y%m%dT%H%M%SZ')
    report = build_packets(args.corpus_run, args.index, args.raw, output)
    print(json.dumps({'packets': str(output), 'records': report['records'], 'reviewed_count': 0, 'model_calls': 0}))

if __name__ == '__main__': main()
