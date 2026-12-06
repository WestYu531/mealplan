"""Four-method actual-corpus development comparison; relevance labels stay unreviewed."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import statistics
import sys

os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.semantic_retrieval import SemanticRetriever
from meal_agent.data_coverage import file_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    parser.add_argument('--semantic-index', type=Path, default=ROOT / 'indexes/corpus-v1/semantic-potion8m-v1')
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    out = (args.output_dir or ROOT / 'data/processed/retrieval-v1' / datetime.now(timezone.utc).strftime('four-method-%Y%m%dT%H%M%S%fZ')).resolve()
    if (ROOT / 'data/processed/retrieval-v1').resolve() not in out.parents or out.exists():
        parser.error('Choose a NEW report under data/processed/retrieval-v1.')
    policy = json.loads((ROOT / 'config/corpus_semantic_policy.json').read_text())
    model = args.model_dir or ROOT / 'indexes/corpus-v1/models/potion-base-8M' / policy['model_revision']
    config = ROOT / 'config/corpus_retrieval_dev_queries.json'
    registry = json.loads(config.read_text())
    retriever = SemanticRetriever(args.index, args.semantic_index, model)
    methods = ['ingredients', 'bm25', 'semantic', 'hybrid']
    times = {m: [] for m in methods}
    cases = []
    pooled = {}
    try:
        for case in registry['queries']:
            options = {k: case[k] for k in ['max_minutes', 'required', 'excluded', 'lunch_only', 'category'] if k in case}
            outputs = {}
            for method in methods:
                result = retriever.search(case['query'], method=method, ingredients=case['ingredients'], limit=5, **options)
                times[method].append(result['elapsed_seconds'])
                problems = []
                rows = result['results']
                if case.get('expect_empty') and rows: problems.append('Impossible required ingredient returned candidates.')
                if not case.get('expect_empty') and not rows: problems.append('Common-food development probe unexpectedly empty.')
                if len({r['recipe_id'] for r in rows}) != len(rows): problems.append('Duplicate recipe IDs in ranking.')
                for row in rows:
                    if row['precise_calculation_ready'] is not False or row['nutrition_verified'] is not False or row['meal_prep_reviewed'] is not False:
                        problems.append('Calculation or preparation qualification was invented.')
                    if not math.isfinite(row['score']): problems.append('Nonfinite ranking score.')
                    if options.get('lunch_only', True) and not row['lunch_candidate']: problems.append('Lunch filter failed.')
                    if options.get('max_minutes') is not None and not (row['total_minutes'] is not None and 0 < row['total_minutes'] <= options['max_minutes']): problems.append('Source time filter failed.')
                    if not set(result['filters']['required_exact_ingredients']) <= set(row['canonical_ingredient_names']): problems.append('Required ingredient failed.')
                    if options.get('category') and row['category'] != options['category']: problems.append('Category filter failed.')
                    if not row.get('source_attribution') or row['source_url_status'] != 'constructed_from_id_not_checked': problems.append('Provenance/status missing.')
                    if method == 'hybrid':
                        expected = sum(1 / (policy['rrf_k'] + rank) for rank in row['fusion_source_ranks'].values())
                        if abs(expected - row['score']) > 1e-12: problems.append('RRF arithmetic failed.')
                    key = (case['id'], row['recipe_id'])
                    pooled.setdefault(key, {'query_id': case['id'], 'query': case['query'], 'recipe_id': row['recipe_id'],
                        'title': row['title'], 'source_url': row['source_url'], 'author': row['source_attribution']['author_name'],
                        'retrieved_by': {}, 'relevance_grade': None, 'manual_review_status': 'not_reviewed', 'reviewer': '', 'notes': ''})['retrieved_by'][method] = row['rank']
                outputs[method] = {'passed': not problems, 'problems': problems, 'response': result}
            sets = {m: {r['recipe_id'] for r in outputs[m]['response']['results']} for m in methods}
            overlaps = {}
            for i, left in enumerate(methods):
                for right in methods[i + 1:]:
                    union = sets[left] | sets[right]
                    overlaps[left + '__' + right] = len(sets[left] & sets[right]) / len(union) if union else None
            cases.append({'id': case['id'], 'input': case, 'methods': outputs, 'rank_set_overlap_at_5': overlaps})
            print(case['id'], {m: {'count': len(o['response']['results']), 'passed': o['passed']} for m, o in outputs.items()}, flush=True)
        report = {'scope': 'Actual-corpus development smoke and ranking inspection; not held-out relevance accuracy.',
            'passed': all(o['passed'] for c in cases for o in c['methods'].values()),
            'indexed_population': retriever.build['recipe_count'], 'model_id': policy['model_id'], 'model_revision': policy['model_revision'],
            'query_count': len(cases), 'method_runs': len(cases) * len(methods), 'cloud_model_calls': 0,
            'local_query_embedding_calls': 2 * len(cases), 'startup_seconds': retriever.startup_seconds,
            'corpus_input_sha256': retriever.build['corpus_input_sha256'], 'lexical_index_sha256': file_digest(args.index),
            'semantic_manifest_sha256': file_digest(args.semantic_index / 'manifest.json'), 'queries_sha256': file_digest(config),
            'implementation_sha256': {name: file_digest(ROOT / 'src/meal_agent' / name) for name in ['corpus_retrieval.py', 'semantic_retrieval.py']},
            'observed_query_timings': {m: {'n': len(v), 'median_seconds': statistics.median(v), 'max_seconds': max(v)} for m, v in times.items()},
            'cases': cases, 'relevance_judgments_completed': 0,
            'limits': ['Static embeddings do not reliably represent negation or exact food requirements.',
                'Rank overlap is not a relevance metric; no accuracy or method superiority is claimed.',
                'One-pass timings mix cache effects and exclude startup integrity checks/model loading.',
                'The same development queries were used to check earlier lexical code; they are not independent tests.']}
    finally:
        retriever.close()
    out.mkdir(parents=True)
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (out / 'manual-judgments.json').write_text(json.dumps(list(pooled.values()), ensure_ascii=False, indent=2) + '\n')
    lines = ['# Four-method development comparison', '', report['scope'], '',
        f"Population: {report['indexed_population']:,}; {report['query_count']} queries, {report['method_runs']} runs. Mechanical checks: {report['passed']}.",
        f"Model startup and integrity checks: {report['startup_seconds']} s (excluded from query timing).", '',
        '| Method | Observations | Median seconds | Maximum seconds |', '|---|---:|---:|---:|']
    lines += [f"| {m} | {v['n']} | {v['median_seconds']:.6f} | {v['max_seconds']:.6f} |" for m, v in report['observed_query_timings'].items()]
    for case in cases:
        lines += ['', '## ' + case['id'], '', '| Method | Top results |', '|---|---|']
        lines += ['| ' + m + ' | ' + '; '.join(r['title'].replace('|', '/') + ' (' + r['recipe_id'] + ')' for r in case['methods'][m]['response']['results']) + ' |' for m in methods]
    lines += ['', '## Interpretation limits', ''] + ['- ' + s for s in report['limits']]
    (out / 'report.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'passed': report['passed'], 'query_count': len(cases), 'method_runs': report['method_runs'],
        'observed_query_timings': report['observed_query_timings'], 'report': str(out / 'report.md')}))
    return 0 if report['passed'] else 2


if __name__ == '__main__': raise SystemExit(main())
