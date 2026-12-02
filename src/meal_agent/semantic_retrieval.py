"""Pinned local dense retrieval and RRF; no cloud requests or capability promotion."""
import json
import os
from pathlib import Path
import tempfile
import time
import zlib

import numpy as np

from .corpus_retrieval import (open_index, metadata, filter_options, query_expression,
    search as lexical_search, digest)
from .data_coverage import file_digest
from .retrieval import canonical


def validate_policy(policy):
    if (policy.get('schema_version') != 'mealplan-semantic-1'
            or policy.get('model_id') != 'minishlab/potion-base-8M'
            or policy.get('model_revision') != 'bf8b056651a2c21b8d2565580b8569da283cab23'
            or policy.get('dimension') != 256 or policy.get('max_tokens') != 384
            or policy.get('normalize') is not True or policy.get('storage_dtype') != 'float32'
            or policy.get('candidate_pool_per_method') != 20 or policy.get('rrf_k') != 60):
        raise ValueError('Unreviewed semantic model, representation or fusion policy.')
    for key in ['description_char_limit', 'method_char_limit', 'batch_size']:
        if type(policy.get(key)) is not int or policy[key] <= 0:
            raise ValueError('Invalid document/batch limits.')
    return policy


def model_files(model_path, policy):
    model_path = Path(model_path)
    expected = policy['model_files_sha256']
    if set(expected) != {'config.json', 'model.safetensors', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'README.md'}:
        raise ValueError('Missing pinned model/tokenizer evidence.')
    observed = {name: file_digest(model_path / name) for name in expected}
    if observed != expected:
        raise ValueError('Local model/tokenizer differs from the pinned revision.')
    return observed


def load_model(model_path, policy):
    model_files(model_path, policy)
    from model2vec import StaticModel
    return StaticModel.from_pretrained(Path(model_path), normalize=True, max_length=policy['max_tokens'])


def representation(row, policy):
    title, ingredients, category, description, method = row
    return '\n'.join(['Title: ' + title, 'Ingredients: ' + ingredients.replace('\n', ', '),
        'Category: ' + category, 'Description: ' + description[:policy['description_char_limit']],
        'Method: ' + method[:policy['method_char_limit']]])


def normalized_vectors(values, dimension):
    values = np.asarray(values, dtype=np.float32)
    if values.ndim != 2 or values.shape[1] != dimension or not np.isfinite(values).all():
        raise ValueError('Embedding output shape or finite-value check failed.')
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    return np.divide(values, norms, out=np.zeros_like(values), where=norms > 0), norms[:, 0] > 0


def build_semantic(index_path, destination, model_path, policy, progress=None):
    validate_policy(policy)
    index_path, destination = Path(index_path).resolve(), Path(destination).resolve()
    if destination.exists(): raise FileExistsError('Use a new semantic-index directory.')
    initial_hash = file_digest(index_path)
    initial_policy_hash = digest(policy)
    model = load_model(model_path, policy)
    connection = open_index(index_path)
    started = time.monotonic()
    try:
        build = metadata(connection)
        count = build['recipe_count']
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.semantic-build-', dir=destination.parent) as temporary:
            stage = Path(temporary)
            vectors = np.lib.format.open_memmap(stage / 'vectors.npy', mode='w+', dtype=np.float32, shape=(count, policy['dimension']))
            row_ids = np.zeros(count, dtype=np.int64)
            lunch_flags = np.zeros(count, dtype=bool)
            valid = np.zeros(count, dtype=bool)
            cursor = connection.execute('SELECT rowid,title,ingredient_text,category,description,instruction_text,lunch_candidate FROM recipes ORDER BY rowid')
            position = 0
            while rows := cursor.fetchmany(policy['batch_size']):
                text = [representation(row[1:6], policy) for row in rows]
                embedded, nonzero = normalized_vectors(model.encode(text, normalize=True, max_length=policy['max_tokens']), policy['dimension'])
                end = position + len(rows)
                vectors[position:end] = embedded
                row_ids[position:end] = [r[0] for r in rows]
                lunch_flags[position:end] = [r[6] for r in rows]
                valid[position:end] = nonzero
                position = end
                if progress and position % 32768 < policy['batch_size']: progress(f'Encoded {position:,} recipes.')
            if position != count or not np.all(np.diff(row_ids) > 0):
                raise ValueError('Semantic population/order differs from lexical corpus.')
            vectors.flush()
            del vectors
            np.save(stage / 'row_ids.npy', row_ids, allow_pickle=False)
            np.save(stage / 'lunch_flags.npy', lunch_flags, allow_pickle=False)
            np.save(stage / 'valid_vectors.npy', valid, allow_pickle=False)
            if file_digest(index_path) != initial_hash or digest(policy) != initial_policy_hash:
                raise ValueError('Lexical index/policy changed during vector construction.')
            import importlib.metadata as packages
            report = {'schema_version': 'mealplan-semantic-index-1', 'policy': policy, 'policy_sha256': digest(policy),
                'lexical_index_sha256': initial_hash, 'corpus_input_sha256': build['corpus_input_sha256'],
                'lexical_policy_sha256': build['policy_sha256'], 'aliases_sha256': build['aliases_sha256'],
                'recipe_count': count, 'dimension': policy['dimension'], 'zero_vector_count': int((~valid).sum()),
                'model_files_sha256': model_files(model_path, policy),
                'output_sha256': {p.name: file_digest(p) for p in stage.glob('*.npy')},
                'packages': {k: packages.version(k) for k in ['model2vec', 'model2vec-rs', 'numpy', 'tokenizers', 'safetensors']},
                'elapsed_seconds': round(time.monotonic() - started, 3), 'cloud_model_calls': 0,
                'representation_scope': 'Title, declared ingredients, category, bounded description/method; static mean embeddings with 384-token cap.'}
            (stage / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
            os.rename(stage, destination)
        return report
    finally:
        connection.close()


def exact_topk(vectors, row_ids, query_vector, eligible_positions, limit):
    if type(limit) is not int or limit < 1: raise ValueError('Top-k must be positive.')
    query = np.asarray(query_vector, dtype=np.float32)
    if query.shape != (vectors.shape[1],) or not np.isfinite(query).all() or np.linalg.norm(query) == 0:
        raise ValueError('The query has no finite nonzero embedding; no fallback was applied.')
    positions = np.asarray(eligible_positions, dtype=np.int64)
    if not len(positions): return []
    query = query / np.linalg.norm(query)
    scores = vectors @ query
    selected_scores = scores[positions]
    size = min(limit, len(positions))
    threshold = np.partition(selected_scores, len(selected_scores) - size)[len(selected_scores) - size]
    # Include the full score tie before stable ID ordering; argpartition alone is nondeterministic on ties.
    pool = positions[selected_scores >= threshold]
    order = np.lexsort((row_ids[pool], -scores[pool]))[:size]
    return [(int(row_ids[p]), float(np.clip(scores[p], -1, 1))) for p in pool[order]]


def eligibility(connection, row_ids, lunch_flags, valid_vectors, build, query='', **options):
    inventory, required, excluded, where, params = filter_options(build, query, **options)
    lunch_only = options.get('lunch_only', True)
    # The common case uses the exact persisted population flags without scanning wide recipe payloads.
    if not any([options.get('max_minutes') is not None, required, excluded, options.get('category') is not None]):
        mask = valid_vectors & (lunch_flags if lunch_only else True)
        return np.flatnonzero(mask), inventory, required, excluded
    rows = connection.execute('SELECT r.rowid FROM recipes r' + (' WHERE ' + ' AND '.join(where) if where else '') + ' ORDER BY r.rowid', params)
    ids = np.fromiter((r[0] for r in rows), dtype=np.int64)
    positions = np.searchsorted(row_ids, ids)
    if len(positions) and (np.any(positions >= len(row_ids)) or not np.array_equal(row_ids[positions], ids)):
        raise ValueError('Eligible source IDs are absent from the semantic index.')
    return positions[valid_vectors[positions]], inventory, required, excluded


def rrf(rankings, k=60):
    if type(k) is not int or k < 1: raise ValueError('RRF constant must be positive.')
    scores = {}
    sources = {}
    for method, identifiers in rankings.items():
        if len(identifiers) != len(set(identifiers)): raise ValueError('Duplicate document in a rank list.')
        for rank, identifier in enumerate(identifiers, 1):
            scores[identifier] = scores.get(identifier, 0.0) + 1 / (k + rank)
            sources.setdefault(identifier, {})[method] = rank
    return [(identifier, scores[identifier], sources[identifier]) for identifier in sorted(scores, key=lambda key: (-scores[key], key))]


class SemanticRetriever:
    def __init__(self, index_path, semantic_path, model_path):
        started = time.monotonic()
        self.connection = open_index(index_path)
        try:
            self.build = metadata(self.connection)
            semantic_path = Path(semantic_path)
            self.manifest = json.loads((semantic_path / 'manifest.json').read_text())
            self.policy = validate_policy(self.manifest['policy'])
            if (self.manifest.get('schema_version') != 'mealplan-semantic-index-1'
                    or self.manifest['policy_sha256'] != digest(self.policy)
                    or self.manifest['lexical_index_sha256'] != file_digest(index_path)
                    or self.manifest['corpus_input_sha256'] != self.build['corpus_input_sha256']
                    or self.manifest['aliases_sha256'] != self.build['aliases_sha256']
                    or self.manifest['lexical_policy_sha256'] != self.build['policy_sha256']):
                raise ValueError('Semantic and lexical releases do not match.')
            if set(self.manifest['output_sha256']) != {'vectors.npy', 'row_ids.npy', 'lunch_flags.npy', 'valid_vectors.npy'}:
                raise ValueError('Semantic array manifest is incomplete.')
            for name, expected in self.manifest['output_sha256'].items():
                if file_digest(semantic_path / name) != expected: raise ValueError('Semantic array checksum mismatch: ' + name)
            self.vectors = np.load(semantic_path / 'vectors.npy', mmap_mode='r', allow_pickle=False)
            self.row_ids = np.load(semantic_path / 'row_ids.npy', allow_pickle=False)
            self.lunch_flags = np.load(semantic_path / 'lunch_flags.npy', allow_pickle=False)
            self.valid = np.load(semantic_path / 'valid_vectors.npy', allow_pickle=False)
            count = self.build['recipe_count']
            if (self.vectors.shape != (count, self.policy['dimension']) or self.vectors.dtype != np.float32
                    or self.row_ids.shape != (count,) or self.row_ids.dtype != np.int64
                    or not np.all(np.diff(self.row_ids) > 0)
                    or self.lunch_flags.shape != (count,) or self.lunch_flags.dtype != bool
                    or self.valid.shape != (count,) or self.valid.dtype != bool):
                raise ValueError('Semantic shape/order metadata is inconsistent.')
            import importlib.metadata as packages
            for package, expected in self.manifest['packages'].items():
                if packages.version(package) != expected:
                    raise ValueError('Semantic runtime version changed: ' + package + '; use requirements-semantic-lock.txt or rebuild the vector release.')
            self.model = load_model(model_path, self.policy)
            self.startup_seconds = round(time.monotonic() - started, 6)
        except Exception:
            self.connection.close()
            raise

    def close(self):
        self.connection.close()

    def search(self, query='', *, method='semantic', limit=5, **options):
        if method in ['bm25', 'ingredients']:
            return lexical_search(self.connection, query, method=method, limit=limit, **options)
        if method not in ['semantic', 'hybrid']: raise ValueError('Unknown retrieval method.')
        started = time.monotonic()
        positions, inventory, required, excluded = eligibility(self.connection, self.row_ids, self.lunch_flags,
            self.valid, self.build, query, limit=limit, **options)
        text = canonical(query.strip(), self.build['aliases']) if query.strip() else ', '.join(inventory)
        _, query_tokens = query_expression(text, self.build['policy'], self.build['aliases'])
        vector = self.model.encode([text], normalize=True, max_length=self.policy['max_tokens'])[0]
        pool_size = self.policy['candidate_pool_per_method'] if method == 'hybrid' else limit
        dense = exact_topk(self.vectors, self.row_ids, vector, positions, pool_size)
        evidence = {}
        if method == 'hybrid':
            lexical = lexical_search(self.connection, query, method='bm25', limit=pool_size, **options)
            def numeric_id(recipe_id):
                row = self.connection.execute('SELECT rowid FROM recipes WHERE recipe_id=?', (recipe_id,)).fetchone()
                return row[0]
            fused = rrf({'bm25': [numeric_id(r['recipe_id']) for r in lexical['results']], 'semantic': [key for key, _ in dense]}, self.policy['rrf_k'])
            ranked = [(key, score) for key, score, _ in fused[:limit]]
            evidence = {key: ranks for key, _, ranks in fused}
        else:
            ranked = dense
        result = []
        for key, score in ranked:
            row = self.connection.execute('SELECT payload FROM recipes WHERE rowid=?', (key,)).fetchone()
            record = json.loads(zlib.decompress(row[0]))
            names = set(record['canonical_ingredient_names'])
            record.update(rank=len(result) + 1, score=score, matched_inventory_ingredients=[x for x in inventory if x in names],
                missing_inventory_ingredient_types=sorted(names - set(inventory)), unused_inventory_ingredients=[x for x in inventory if x not in names])
            if method == 'hybrid': record['fusion_source_ranks'] = evidence[key]
            result.append(record)
        return {'method': method, 'query': query, 'query_tokens': query_tokens, 'inventory_ingredients': inventory,
            'filters': {'lunch_only': options.get('lunch_only', True), 'max_reported_minutes': options.get('max_minutes'),
                'required_exact_ingredients': required, 'excluded_source_text_terms': excluded, 'source_category': options.get('category')},
            'indexed_population': self.build['recipe_count'], 'eligible_lunch_population': self.build['lunch_candidate_count'],
            'eligible_vector_count': len(positions), 'corpus_input_sha256': self.build['corpus_input_sha256'],
            'model_id': self.policy['model_id'], 'model_revision': self.policy['model_revision'],
            'semantic_policy_sha256': self.manifest['policy_sha256'],
            'score_type': 'cosine_higher_is_better' if method == 'semantic' else 'reciprocal_rank_fusion_higher_is_better',
            'results': result, 'cloud_model_calls': 0, 'query_embedding_calls': 1,
            'elapsed_seconds': round(time.monotonic() - started, 6), 'startup_excluded_seconds': self.startup_seconds,
            'limits': self.build['policy']['limits'] + self.policy['limits']}
