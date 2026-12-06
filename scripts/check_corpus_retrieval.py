"""Run actual-corpus development checks and log rank overlap/observed timings.

No annotated relevance metric or independent evaluation is claimed. Both lexical
baselines use identical corpus, filters, limit and declared aliases.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.corpus_retrieval import open_index, metadata, search
from meal_agent.data_coverage import file_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    out = (args.output_dir or ROOT / 'data/processed/retrieval-v1' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')).resolve()
    if (ROOT / 'data/processed/retrieval-v1').resolve() not in out.parents or out.exists():
        parser.error('Use a new report folder under data/processed/retrieval-v1.')
    config = ROOT / 'config/corpus_retrieval_dev_queries.json'
    registry = json.loads(config.read_text())
    connection = open_index(args.index)
    cases = []
    times = {'bm25': [], 'ingredients': []}
    judgments = {}
    try:
        build = metadata(connection)
        for case in registry['queries']:
            outputs = {}
            filters = {k: case[k] for k in ['max_minutes', 'required', 'excluded', 'lunch_only', 'category'] if k in case}
            for method in ['bm25', 'ingredients']:
                result = search(connection, case['query'], ingredients=case['ingredients'], method=method, limit=5, **filters)
                times[method].append(result['elapsed_seconds'])
                problems = []
                rows = result['results']
                if case.get('expect_empty') and rows: problems.append('Expected no candidates.')
                if not case.get('expect_empty') and not rows: problems.append('Expected at least one candidate for a common-food development probe.')
                for row in rows:
                    if row['precise_calculation_ready'] is not False or row['nutrition_verified'] is not False or row['meal_prep_reviewed'] is not False:
                        problems.append('Unverified corpus result was promoted to calculation/preparation.')
                    if row['source_url_status'] != 'constructed_from_id_not_checked' or 'source_attribution' not in row:
                        problems.append('Source attribution or link status missing.')
                    if filters.get('lunch_only', True) and not row['lunch_candidate']:
                        problems.append('Lunch filter violated.')
                    if 'max_minutes' in filters and not (row['total_minutes'] is not None and 0 < row['total_minutes'] <= filters['max_minutes']):
                        problems.append('Reported-time filter violated.')
                    if not set(result['filters']['required_exact_ingredients']) <= set(row['canonical_ingredient_names']):
                        problems.append('Required exact ingredient missing.')
                    if filters.get('category') and row['category'] != filters['category']:
                        problems.append('Category filter violated.')
                    judgments.setdefault(row['recipe_id'], {'recipe_id': row['recipe_id'], 'title': row['title'],
                        'source_url': row['source_url'], 'author': row['source_attribution']['author_name'],
                        'source_url_status': row['source_url_status'], 'retrieved_for': [],
                        'manual_review_status': 'not_reviewed', 'relevance_grades': {}, 'reviewer': '', 'notes': ''})['retrieved_for'].append({'query_id': case['id'], 'method': method, 'rank': row['rank']})
                outputs[method] = {'passed': not problems, 'problems': problems, 'response': result}
            a, b = [set(r['recipe_id'] for r in outputs[m]['response']['results']) for m in ['bm25', 'ingredients']]
            cases.append({'id': case['id'], 'query': case,
                'rank_set_jaccard_at_5': len(a & b) / len(a | b) if a | b else None,
                'methods': outputs})
            print(case['id'], {k: {'count': len(v['response']['results']), 'passed': v['passed']} for k, v in outputs.items()}, flush=True)
    finally:
        connection.close()
    report = {'scope': registry['scope'], 'passed': all(r['passed'] for case in cases for r in case['methods'].values()),
        'model_calls': 0, 'index_sha256': file_digest(args.index), 'queries_sha256': file_digest(config),
        'implementation_sha256': file_digest(ROOT / 'src/meal_agent/corpus_retrieval.py'),
        'indexed_population': build['recipe_count'], 'corpus_input_sha256': build['corpus_input_sha256'],
        'query_count': len(cases), 'method_runs': 2 * len(cases), 'cases': cases,
        'observed_timings': {k: {'n': len(v), 'median_seconds': statistics.median(v), 'max_seconds': max(v)} for k, v in times.items()},
        'limits': ['Queries are development probes, not held-out tests.',
            'Rank overlap is not a quality metric; relevance labels remain unreviewed.',
            'Observed one-pass local timings include mixed cache effects, not a production latency benchmark.',
            'Semantic and semantic-hybrid retrieval are not implemented by these two lexical baselines.']}
    out.mkdir(parents=True)
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (out / 'manual-judgment-template.json').write_text(json.dumps(list(judgments.values()), ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'passed': report['passed'], 'queries': report['query_count'], 'method_runs': report['method_runs'], 'observed_timings': report['observed_timings'], 'report': str(out / 'report.json')}))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
