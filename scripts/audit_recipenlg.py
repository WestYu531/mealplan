"""Full RecipeNLG scan with source-ID joins and conservative quantity evidence.

Usage: python scripts/audit_recipenlg.py [--output-dir NEW_DIRECTORY]
No active recipes or stored plans are changed. No LLM is called.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import heapq
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from meal_agent.recipenlg_audit import string_list, title_key, recipe_identity, explicit_servings, QuantityScreen, joined_servings

TURKEY = re.compile(r'\bturkey\b', re.I)
MEAL = re.compile(r'\b(?:chicken|beef|pork|lamb|salmon|cod|tuna|tilapia|trout|haddock|halibut|mackerel|sardines?|shrimp|prawns?|tofu|lentils?|chickpeas?|beans?|pasta|rice|casserole|stew|soup|salad|frittata|omelet|meatballs?|broccoli|zucchini|cauliflower|spinach)\b', re.I)
NON_MEAL = re.compile(r'\b(?:cookies?|cakes?|brownies?|cupcakes?|muffins?|pudding|dessert|ice cream|smoothie|cocktail|lemonade|frosting|icing|fudge|candy|candies|cheesecake)\b', re.I)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def integer(value):
    try:
        number = float(value)
        return int(number) if number > 0 and number.is_integer() else None
    except (ValueError, TypeError, OverflowError):
        return None


def load_references(root, folder):
    """Index source evidence, not joined ingredient quantities or verified yields."""
    import pyarrow.parquet as pq
    index = {}
    counts = Counter()
    files = []
    db = sqlite3.connect(folder/'reference-evidence.sqlite')
    db.execute('CREATE TABLE refs(source_key TEXT, title_key TEXT, servings INTEGER, source TEXT, source_row INTEGER)')
    def add(key, title, servings, tag, row):
        if not key:
            return
        item = (title_key(title), servings, tag)
        values = index.setdefault(key, [])
        if item not in values:
            values.append(item)
            db.execute('INSERT INTO refs VALUES(?,?,?,?,?)', (key, item[0], servings, tag, row))
        counts[tag] += 1
    source = root/'data/processed/corpus-v2/20261202T042149926430Z/clean/recipes_clean.parquet'
    columns = ['recipe_id','title','servings']
    n = 0
    for batch in pq.ParquetFile(source).iter_batches(batch_size=32768, columns=columns):
        for row in batch.to_pylist():
            n += 1
            add(row['recipe_id'], row['title'], integer(row['servings']), 'foodcom_clean', n)
    files.append({'path':str(source.relative_to(root)), 'sha256':digest(source)})
    policy = json.loads((root/'config/allrecipes_audit_policy.json').read_text())
    source = root/'data/raw/m5-data/allrecipes'/policy['revision']/'recipe.csv'
    if digest(source) != policy['expected_sha256']:
        raise ValueError('Existing Allrecipes source does not match its policy')
    with source.open(encoding='utf-8-sig', newline='') as f:
        for n, row in enumerate(csv.DictReader(f), 1):
            add(recipe_identity(row['url']), row['title'], integer(row['servings']), 'allrecipes_existing', n)
    files.append({'path':str(source.relative_to(root)), 'sha256':digest(source)})
    # Optional fixed-version Culinary input, acquired in the earlier source audit.
    source = root/'data/raw/m5-data/culinary-zenodo-15169428/dataset.csv'
    if source.exists():
        if digest(source) != 'c6f0c2e51c103e7ba44ef14bc9711f964cba2b8e16cb9998f45d4035421ee4df':
            raise ValueError('Culinary source checksum differs from the audited Zenodo v1')
        import ast
        with source.open(encoding='latin-1', newline='') as f:
            for n, row in enumerate(csv.DictReader(f, delimiter=';'), 1):
                if None in row or any(v is None for v in row.values()):
                    continue
                value = row['Servings']
                try:
                    items = ast.literal_eval(value)
                    if isinstance(items, list) and items:
                        value = items[0]
                except (ValueError, SyntaxError):
                    pass
                add(recipe_identity(row['URL']), row['Name'], integer(value), 'culinary_zenodo', n)
        files.append({'path':str(source.relative_to(root)), 'sha256':digest(source)})
    db.commit()
    db.close()
    return index, {'rows_by_source':dict(counts), 'unique_source_keys':len(index), 'files':files}


def run(root=ROOT, output=None):
    policy_path = root/'config/recipenlg_source_policy.json'
    policy = json.loads(policy_path.read_text())
    source = root/'data/raw/m5-data/recipenlg'/policy['revision']/policy['filename']
    if not source.exists():
        raise ValueError('Run scripts/download_recipenlg.py first')
    if source.stat().st_size != policy['expected_bytes'] or digest(source) != policy['expected_sha256']:
        raise ValueError('RecipeNLG full-file hash or size differs from policy')
    out = output or root/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('recipenlg-full-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (root/'data/processed/m5-data').resolve() not in out.resolve().parents:
        raise ValueError('Choose a new output directory under data/processed/m5-data')
    protected = [root/'data/verified/western_catalog.json', root/'data/verified/meal_prep_library.json']
    before = {str(p.relative_to(root)):digest(p) for p in protected}
    out.mkdir(parents=True)
    references, reference_report = load_references(root, out)
    parser_policy = json.loads((root/'config/allrecipes_audit_policy.json').read_text())
    screen_policy = json.loads((root/'config/main_ingredient_candidate_policy.json').read_text())
    parser = QuantityScreen(parser_policy, screen_policy)
    counts = Counter()
    source_counts = Counter()
    domains = Counter()
    join_counts = Counter()
    unknown_hosts = Counter()
    content_seen = sqlite3.connect(out/'identity-index.sqlite')
    content_seen.execute('PRAGMA journal_mode=OFF')
    content_seen.execute('PRAGMA synchronous=OFF')
    content_seen.execute('CREATE TABLE source_ids(source_key TEXT PRIMARY KEY, content_hash BLOB, original_row INTEGER) WITHOUT ROWID')
    content_seen.execute('CREATE TABLE contents(content_hash BLOB PRIMARY KEY, original_row INTEGER) WITHOUT ROWID')
    packet = []
    sample_size = policy['review_sample_size']
    examples = {}
    csv.field_size_limit(10000000)
    with source.open(encoding='utf-8-sig', newline='') as handle, gzip.open(out/'quantity-and-yield-candidates.jsonl.gz', 'wt', encoding='utf-8') as candidates:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        if not columns or not set(policy['required_columns']) <= set(columns):
            raise ValueError('Required source fields are absent')
        for n, row in enumerate(reader, 1):
            counts['raw_rows'] += 1
            if None in row or any(v is None for v in row.values()):
                counts['malformed_columns'] += 1
                continue
            title = row['title'].strip()
            ingredients = string_list(row['ingredients'])
            steps = string_list(row['directions'])
            counts['title_present'] += bool(title)
            counts['valid_nonempty_ingredient_list'] += bool(ingredients)
            counts['valid_nonempty_steps'] += bool(steps)
            source_counts[row['source']] += 1
            key = recipe_identity(row['link'])
            counts['valid_source_identity'] += key is not None
            if not key:
                counts['missing_or_invalid_source_identity'] += 1
                continue
            raw_url = row['link'] if '://' in row['link'] else 'https://' + row['link']
            host = (urlsplit(raw_url).hostname or '').lower().removeprefix('www.')
            domains[host] += 1
            if not key.startswith(('foodcom:', 'allrecipes:')):
                unknown_hosts[host] += 1
            if not title or not ingredients or not steps:
                counts['blocked_missing_recipe_text'] += 1
                continue
            text = '\n'.join([title, *ingredients, '|STEPS|', *steps])
            fingerprint = hashlib.sha256(' '.join(text.casefold().split()).encode()).digest()
            inserted = content_seen.execute('INSERT OR IGNORE INTO source_ids VALUES(?,?,?)', (key,fingerprint,n)).rowcount
            if not inserted:
                counts['duplicate_source_id_rows'] += 1
                previous = content_seen.execute('SELECT content_hash FROM source_ids WHERE source_key=?',(key,)).fetchone()[0]
                counts['duplicate_source_id_different_content'] += previous != fingerprint
                continue
            counts['unique_source_ids_with_recipe_text'] += 1
            inserted = content_seen.execute('INSERT OR IGNORE INTO contents VALUES(?,?)',(fingerprint,n)).rowcount
            if not inserted:
                counts['exact_normalized_content_duplicate_rows'] += 1
                continue
            counts['unique_source_and_exact_content'] += 1
            if row['source'] != policy['priority_source']:
                counts['nonpriority_source_not_quantity_screened'] += 1
                continue
            counts['gathered_unique_records'] += 1
            explicit = explicit_servings(steps)
            joined = joined_servings(key, title, references)
            join_counts['id_matches'] += joined['id_matched']
            join_counts['id_matches_foodcom'] += joined['id_matched'] and key.startswith('foodcom:')
            join_counts['id_matches_allrecipes'] += joined['id_matched'] and key.startswith('allrecipes:')
            join_counts['matching_title_and_unique_reference_servings'] += joined['title_and_servings_agree']
            join_counts['reference_servings_conflict'] += joined['reference_conflict']
            counts['explicit_servings_in_steps'] += explicit['servings'] is not None
            conflict = explicit['conflict'] or joined['reference_conflict'] or (explicit['servings'] is not None and joined['servings'] is not None and explicit['servings'] != joined['servings'])
            counts['serving_evidence_conflicts'] += conflict
            servings = None if conflict else explicit['servings'] or joined['servings']
            counts['serving_evidence_available'] += servings is not None
            turkey = bool(TURKEY.search(title + ' ' + ' '.join(ingredients)))
            counts['turkey_excluded'] += turkey
            meal_hint = bool(MEAL.search(title + ' ' + ' '.join(ingredients))) and not NON_MEAL.search(title)
            counts['broad_meal_hint_no_turkey'] += bool(meal_hint and not turkey)
            amount = parser.recipe(ingredients)
            base = not turkey
            clues = base and amount['core_quantity_clues']
            counts['core_quantity_clues_no_turkey'] += clues
            clues_yield = clues and servings is not None
            counts['core_quantity_and_serving_evidence'] += clues_yield
            meal_candidate = bool(clues_yield and meal_hint)
            counts['meal_hint_quantity_and_serving_candidates'] += meal_candidate
            explicit_units = meal_candidate and amount['core_explicit_units']
            counts['meal_candidates_all_core_units_recognized'] += explicit_units
            counts['meal_candidates_core_mass_or_package'] += meal_candidate and amount['core_mass_or_package']
            counts['meal_candidates_unknown_high_impact'] += meal_candidate and amount['unknown_high_impact']
            counts['meal_candidates_core_units_and_no_unknown_high_impact'] += explicit_units and not amount['unknown_high_impact']
            item = {'source_key':key, 'original_csv_record':n, 'title':title, 'source_url':row['link'],
                    'source':row['source'], 'servings_evidence_value':servings,
                    'explicit_servings':explicit, 'reference_join':joined,
                    'serving_conflict':conflict, 'meal_hint':bool(meal_hint), 'turkey_excluded':turkey,
                    'quantity_screen':amount, 'meal_quantity_and_serving_candidate':meal_candidate,
                    'source_content_sha256':fingerprint.hex(), 'precise_calculation_ready':False,
                    'needs_ingredient_version_check':bool(joined['id_matched']),
                    'ingredients_original':ingredients, 'steps_original':steps}
            score = int(hashlib.sha256(f"{policy['sample_seed']}|{key}".encode()).hexdigest(),16)
            entry = (-score,key,item)
            if len(packet) < sample_size:
                heapq.heappush(packet,entry)
            elif score < -packet[0][0]:
                heapq.heapreplace(packet,entry)
            if meal_candidate:
                candidates.write(json.dumps(item,ensure_ascii=False,sort_keys=True)+'\n')
            for label, condition in [('joined_yield',joined['title_and_servings_agree']),('explicit_yield',explicit['servings'] is not None),('serving_conflict',conflict),('missing_yield',servings is None),('meal_candidate',meal_candidate)]:
                if condition and len(examples.setdefault(label,[])) < 5:
                    examples[label].append(item)
            if n % 50000 == 0:
                content_seen.commit()
                progress={'raw_rows':n, 'gathered_unique':counts['gathered_unique_records'], 'meal_quantity_yield_candidates':counts['meal_hint_quantity_and_serving_candidates']}
                (out/'progress.json').write_text(json.dumps(progress,sort_keys=True)+'\n')
                print(json.dumps(progress),flush=True)
    content_seen.commit()
    db_source_count = content_seen.execute('SELECT COUNT(*) FROM source_ids').fetchone()[0]
    db_content_count = content_seen.execute('SELECT COUNT(*) FROM contents').fetchone()[0]
    assert db_source_count == counts['unique_source_ids_with_recipe_text']
    assert db_content_count == counts['unique_source_and_exact_content']
    content_seen.close()
    assert before == {str(p.relative_to(root)):digest(p) for p in protected}
    report={'schema_version':policy['schema_version'], 'goal':policy['qualified_recipe_goal'],
            'source_policy':policy, 'source_sha256':policy['expected_sha256'], 'source_columns':columns,
            'counts':dict(counts), 'source_values_raw':dict(source_counts), 'source_domains_raw':dict(domains.most_common()),
            'reference_join_counts_gathered':dict(join_counts), 'reference_inputs':reference_report,
            'qualified_recipes_produced':0, 'activated_recipes':0, 'model_calls':0,
            'active_catalog_and_prep_unchanged':True,
            'deduplication':'First complete record per canonical source key; then exact casefolded whitespace-normalized title/ingredient/step fingerprint across sources. Differing source variants flagged. No near-duplicate certification.',
            'sample_rule':f"{sample_size} smallest SHA256({policy['sample_seed']}|source_key) among deduplicated Gathered records, no outcome filtering.",
            'implementation_sha256':{name:digest(root/name) for name in ['scripts/audit_recipenlg.py','src/meal_agent/recipenlg_audit.py','src/meal_agent/allrecipes_audit.py','src/meal_agent/calculability_audit.py']},
            'policy_sha256':{name:digest(root/'config'/name) for name in ['recipenlg_source_policy.json','allrecipes_audit_policy.json','main_ingredient_candidate_policy.json']},
            'limits':['Counts are source/quantity/serving evidence candidates, not high-quality planning recipes.',
                      'Source-ID/title agreement does not prove recipe versions or ingredient formulations match; no joined yield is certified.',
                      'No mass conversions, food-profile mappings, nutrient calculations or LLM completion were performed.',
                      'Meal keywords are broad hints, not human-reviewed lunch or Western cuisine labels.',
                      'Original source URLs are preserved but their accessibility was not tested.',
                      'The full file is a fixed third-party mirror; identity against the official archive remains unverified.',
                      'Only Gathered records receive quantity/yield screening; Recipes1M remains separately counted.',
                      'No full-corpus human review or independent quality-accuracy estimate has been completed.']}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    ordered=[item for _,_,item in sorted(packet,key=lambda x:(-x[0],x[1]))]
    (out/'review-sample-1000.json').write_text(json.dumps(ordered,ensure_ascii=False,indent=2)+'\n')
    (out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    lines=['# Full RecipeNLG feasibility audit','',f"Goal: {policy['qualified_recipe_goal']:,} qualified planning recipes. This run produces evidence candidates, not a catalog release.",'','## Full counts','','| Check | Count |','|---|---:|']
    lines += [f'| {k} | {v:,} |' for k,v in counts.items()]
    lines += ['','## Reference joins','','| Check | Count |','|---|---:|']+[f'| {k} | {v:,} |' for k,v in join_counts.items()]
    lines += ['','## Limits','']+['- '+x for x in report['limits']]
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    (out/'manifest.json').write_text(json.dumps({'source_sha256':policy['expected_sha256'],'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.name not in ['manifest.json','progress.json']}},indent=2)+'\n')
    print(json.dumps({'report':str(out/'report.md'),'counts':dict(counts),'joins':dict(join_counts),'qualified':0}),flush=True)
    return out,report


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--output-dir',type=Path)
    args=arg.parse_args()
    run(output=args.output_dir)
