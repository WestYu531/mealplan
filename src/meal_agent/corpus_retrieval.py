"""Read-only large-corpus lexical retrieval; separate from precise planning tools."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
import zlib

from .data_coverage import file_digest
from .data_prep import normalized_text
from .retrieval import canonical

VERSION = 'mealplan-corpus-index-1'
COLUMNS = ['recipe_id', 'source_recipe_id', 'title', 'description', 'category', 'tags',
    'ingredient_names', 'instructions', 'total_minutes', 'servings', 'source_url',
    'source_url_status', 'quality_flags', 'lunch_candidate', 'precise_calculation_ready']


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_policy(policy):
    if (policy.get('schema_version') != 'mealplan-corpus-retrieval-1'
            or policy.get('fts_tokenizer') != 'porter unicode61 remove_diacritics 2'
            or policy.get('fts_columns') != ['title', 'ingredient_text', 'tag_text', 'description', 'instruction_text']
            or len(policy.get('bm25_weights', [])) != 5
            or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in policy['bm25_weights'])
            or not any(policy['bm25_weights']) or policy.get('capability_tier') != 'retrieval_only'
            or policy.get('source_links_verified') is not False):
        raise ValueError('Unsupported lexical policy or capability claim.')
    return policy


def build_index(corpus, target, aliases, policy, progress=None):
    """Build in a disposable file, validate external-content FTS, then publish once."""
    import pyarrow.parquet as pq
    corpus, target = Path(corpus).resolve(), Path(target).resolve()
    validate_policy(policy)
    if target.exists():
        raise FileExistsError('Index already exists; use a new path to retain old releases.')
    manifest = json.loads((corpus / 'manifest.json').read_text())
    source, provenance = corpus / 'clean/recipes_clean.parquet', corpus / 'source-provenance.parquet'
    inputs = {str(p.relative_to(corpus)): file_digest(p) for p in [source, provenance, corpus / 'analysis.json']}
    if any(manifest['output_sha256'].get(key) != value for key, value in inputs.items()):
        raise ValueError('Corpus files differ from the M2 manifest.')
    analysis = json.loads((corpus / 'analysis.json').read_text())
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.corpus-index-', suffix='.sqlite', dir=target.parent)
    os.close(fd)
    temporary = Path(name)
    connection = None
    started = time.monotonic()
    count = 0
    lunch_count = 0
    link_count = 0
    try:
        connection = sqlite3.connect(temporary)
        # Only a disposable build file uses these settings; no existing index is altered.
        connection.executescript('''
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE attribution(source_id INTEGER PRIMARY KEY, source_title TEXT,
                author_id INTEGER, author_name TEXT, date_published_source TEXT);
            CREATE TABLE recipes(rowid INTEGER PRIMARY KEY, recipe_id TEXT UNIQUE NOT NULL,
                title TEXT, ingredient_text TEXT, tag_text TEXT, description TEXT,
                instruction_text TEXT, category TEXT, lunch_candidate INTEGER,
                total_minutes REAL, ingredient_count INTEGER, payload BLOB NOT NULL);
            CREATE TABLE ingredients(name TEXT NOT NULL, recipe_rowid INTEGER NOT NULL,
                PRIMARY KEY(name, recipe_rowid)) WITHOUT ROWID;
            CREATE VIRTUAL TABLE recipe_fts USING fts5(title, ingredient_text, tag_text,
                description, instruction_text, content='recipes', content_rowid='rowid',
                tokenize='porter unicode61 remove_diacritics 2');
        ''')
        for batch in pq.ParquetFile(provenance).iter_batches(batch_size=4096):
            rows = [(r['source_recipe_id'], r['source_title'], r['author_id'], r['author_name'], r['date_published_source'])
                for r in batch.to_pylist() if r['source_recipe_id'] is not None]
            connection.executemany('INSERT INTO attribution VALUES (?,?,?,?,?)', rows)
        connection.commit()
        if progress: progress('Original author metadata loaded; indexing retained recipes.')
        for batch in pq.ParquetFile(source).iter_batches(batch_size=2048, columns=COLUMNS):
            recipes = []
            links = []
            for record in batch.to_pylist():
                if record['precise_calculation_ready'] is not False:
                    raise ValueError('Raw corpus cannot be promoted to precise calculations.')
                author = connection.execute('SELECT source_title,author_id,author_name,date_published_source FROM attribution WHERE source_id=?', (record['source_recipe_id'],)).fetchone()
                if author is None or author[0] != record['title']:
                    raise ValueError('Recipe lacks an unambiguous matching source attribution.')
                names = sorted({canonical(k, aliases) for k in record['ingredient_names']} - {''})
                count += 1
                lunch_count += record['lunch_candidate']
                record.update(source_attribution={'source_title': author[0], 'author_id': author[1],
                    'author_name': author[2], 'date_published_source': author[3]},
                    capability_tier='retrieval_only', canonical_ingredient_names=names,
                    ingredient_quantities_verified=False, nutrition_verified=False, meal_prep_reviewed=False)
                recipes.append((record['source_recipe_id'], record['recipe_id'], record['title'],
                    '\n'.join(names), '\n'.join(record['tags']), record['description'], '\n'.join(record['instructions']),
                    record['category'], int(record['lunch_candidate']), record['total_minutes'], len(names),
                    zlib.compress(json.dumps(record, ensure_ascii=False, allow_nan=False).encode())))
                links.extend((key, record['source_recipe_id']) for key in names)
            connection.executemany('INSERT INTO recipes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', recipes)
            connection.executemany('INSERT INTO ingredients VALUES (?,?)', links)
            link_count += len(links)
            connection.commit()
            if progress and count % 32768 < 2048: progress(f'Indexed {count:,} records.')
        if count != analysis['cleaning']['counts']['clean_recipes'] or lunch_count != analysis['cleaning']['counts']['lunch_candidates']:
            raise ValueError('Indexed populations differ from the M2 report.')
        if progress: progress('Building FTS5 postings and validating consistency.')
        connection.execute("INSERT INTO recipe_fts(recipe_fts) VALUES('rebuild')")
        weights = ','.join(str(float(x)) for x in policy['bm25_weights'])
        connection.execute("INSERT INTO recipe_fts(recipe_fts,rank) VALUES('rank',?)", ('bm25(' + weights + ')',))
        connection.execute("INSERT INTO recipe_fts(recipe_fts,rank) VALUES('integrity-check',1)")
        if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('SQLite quick_check failed.')
        connection.execute('DROP TABLE attribution')
        report = {'version': VERSION, 'recipe_count': count, 'lunch_candidate_count': lunch_count,
            'ingredient_links': link_count, 'corpus_input_sha256': inputs, 'aliases_sha256': digest(aliases),
            'policy_sha256': digest(policy), 'policy': policy, 'aliases': aliases,
            'fts_integrity_checked_against_content': True, 'sqlite_version': sqlite3.sqlite_version,
            'elapsed_seconds': round(time.monotonic() - started, 3), 'model_calls': 0}
        connection.execute('INSERT INTO metadata VALUES (?,?)', ('build', json.dumps(report, ensure_ascii=False)))
        connection.commit()
        connection.close()
        connection = None
        if inputs != {str(p.relative_to(corpus)): file_digest(p) for p in [source, provenance, corpus / 'analysis.json']}:
            raise ValueError('Corpus changed during indexing; earlier data retained.')
        # Hard-link publication refuses a path created concurrently; never replaces an index.
        os.link(temporary, target)
        return report
    finally:
        if connection is not None: connection.close()
        temporary.unlink(missing_ok=True)


def open_index(path):
    connection = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    connection.execute('PRAGMA query_only=ON')
    return connection


def metadata(connection):
    row = connection.execute("SELECT value FROM metadata WHERE key='build'").fetchone()
    if row is None: raise ValueError('Missing corpus-index metadata.')
    result = json.loads(row[0])
    if (result.get('version') != VERSION or result.get('aliases_sha256') != digest(result['aliases'])
            or result.get('policy_sha256') != digest(result['policy'])):
        raise ValueError('Index metadata version or rules are inconsistent.')
    validate_policy(result['policy'])
    return result


def tokens(text):
    return re.findall(r'[^\W_]+', normalized_text(text), flags=re.UNICODE)


def phrase(text):
    parts = tokens(text)
    if not parts: raise ValueError('An ingredient/filter term must contain letters or digits.')
    return '"' + ' '.join(parts) + '"'


def query_expression(text, policy, aliases):
    words = tokens(canonical(text, aliases))
    words = list(dict.fromkeys(k for k in words if k not in set(policy['stopwords'])))
    if not words or len(words) > policy['max_query_tokens']:
        raise ValueError('Enter 1–24 informative query tokens; use explicit options for filters.')
    return ' OR '.join('"' + word + '"' for word in words), words


def filter_options(build, query='', *, ingredients=None, limit=5, lunch_only=True, max_minutes=None, required=None, excluded=None, category=None):
    policy, aliases = build['policy'], build['aliases']
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= policy['max_results']:
        raise ValueError('Result count must be between 1 and 20.')
    if type(lunch_only) is not bool:
        raise ValueError('Lunch filter must be boolean.')
    if max_minutes is not None and (isinstance(max_minutes, bool) or not isinstance(max_minutes, (int, float)) or not math.isfinite(max_minutes) or max_minutes <= 0):
        raise ValueError('Time limit must be a finite positive number.')
    if not isinstance(query, str) or len(query) > 4000:
        raise ValueError('Query must be text of at most 4000 characters.')
    for values in [ingredients, required, excluded]:
        if values is not None and (not isinstance(values, list) or len(values) > 24 or any(not isinstance(x, str) or not x.strip() or len(x) > 200 for x in values)):
            raise ValueError('Ingredient/filter lists need at most 24 nonempty text names.')
    inventory = list(dict.fromkeys(canonical(x, aliases) for x in ingredients or []))
    required = list(dict.fromkeys(canonical(x, aliases) for x in required or []))
    excluded = list(dict.fromkeys(canonical(x, aliases) for x in excluded or []))
    where = []
    params = []
    if lunch_only: where.append('r.lunch_candidate=1')
    if max_minutes is not None:
        where.append('r.total_minutes>0 AND r.total_minutes<=?')
        params.append(max_minutes)
    if category is not None:
        if not isinstance(category, str) or not category.strip(): raise ValueError('Category must be nonempty text.')
        where.append('r.category=?')
        params.append(category)
    for value in required:
        where.append('EXISTS(SELECT 1 FROM ingredients i WHERE i.name=? AND i.recipe_rowid=r.rowid)')
        params.append(value)
    for value in excluded:
        where.append('r.rowid NOT IN (SELECT rowid FROM recipe_fts WHERE recipe_fts MATCH ?)')
        params.append(phrase(value))
    return inventory, required, excluded, where, params


def search(connection, query='', *, ingredients=None, method='bm25', limit=5,
           lunch_only=True, max_minutes=None, required=None, excluded=None, category=None):
    started = time.monotonic()
    build = metadata(connection)
    policy, aliases = build['policy'], build['aliases']
    if method not in ['bm25', 'ingredients']:
        raise ValueError('Only the BM25 and exact-ingredient lexical baselines are implemented.')
    inventory, required, excluded, where, params = filter_options(build, query, ingredients=ingredients, limit=limit, lunch_only=lunch_only, max_minutes=max_minutes, required=required, excluded=excluded, category=category)
    filters = (' AND ' + ' AND '.join(where)) if where else ''
    if method == 'bm25':
        text = query.strip() or ', '.join(inventory)
        expression, query_tokens = query_expression(text, policy, aliases)
        rows = connection.execute('''SELECT r.payload,recipe_fts.rank FROM recipe_fts
            JOIN recipes r ON r.rowid=recipe_fts.rowid WHERE recipe_fts MATCH ?''' + filters +
            ' ORDER BY recipe_fts.rank,r.rowid LIMIT ?', [expression, *params, limit]).fetchall()
        score_type = 'sqlite_fts5_bm25_lower_is_better'
    else:
        if not inventory: raise ValueError('Ingredient baseline needs an explicit ingredient list.')
        query_tokens = []
        slots = ','.join('?' for _ in inventory)
        rows = connection.execute('''SELECT r.payload,COUNT(*) AS matched FROM ingredients i
            JOIN recipes r ON r.rowid=i.recipe_rowid WHERE i.name IN (''' + slots + ')' + filters +
            ' GROUP BY r.rowid ORDER BY matched DESC,r.ingredient_count-matched,r.rowid LIMIT ?',
            [*inventory, *params, limit]).fetchall()
        score_type = 'matched_ingredient_types_higher_is_better_then_missing_types'
    result = []
    for payload, score in rows:
        record = json.loads(zlib.decompress(payload))
        names = set(record['canonical_ingredient_names'])
        record.update(rank=len(result) + 1, score=score,
            matched_inventory_ingredients=[x for x in inventory if x in names],
            missing_inventory_ingredient_types=sorted(names - set(inventory)),
            unused_inventory_ingredients=[x for x in inventory if x not in names])
        result.append(record)
    return {'method': method, 'query': query, 'query_tokens': query_tokens, 'inventory_ingredients': inventory,
        'filters': {'lunch_only': lunch_only, 'max_reported_minutes': max_minutes, 'required_exact_ingredients': required,
            'excluded_source_text_terms': excluded, 'source_category': category},
        'indexed_population': build['recipe_count'], 'eligible_lunch_population': build['lunch_candidate_count'],
        'corpus_input_sha256': build['corpus_input_sha256'], 'policy_sha256': build['policy_sha256'],
        'score_type': score_type, 'results': result, 'model_calls': 0,
        'elapsed_seconds': round(time.monotonic() - started, 6), 'limits': policy['limits']}
