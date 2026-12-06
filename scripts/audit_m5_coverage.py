"""Generate M5 coverage and optional mother-corpus discovery; never activate data."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.data_coverage import build_coverage, coverage_markdown, file_digest, screen_mother, write_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--screen-mother', action='store_true')
    args = parser.parse_args()
    # Limit output to a dedicated generated-report subtree, never source/live data.
    destination = (args.output_dir or ROOT / 'data/processed/m5-data' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')).resolve()
    allowed = (ROOT / 'data/processed/m5-data').resolve()
    if allowed not in destination.parents:
        parser.error('Output must be a NEW subfolder of data/processed/m5-data.')
    if destination.exists():
        parser.error('Output exists; choose a new folder to retain previous evidence.')
    policy_path = ROOT / 'config/m5_coverage_policy.json'
    inputs = [policy_path, ROOT / 'data/verified/western_catalog.json', ROOT / 'data/verified/meal_prep_library.json', ROOT / 'src/meal_agent/data_coverage.py']
    fingerprints = {str(p.relative_to(ROOT)): file_digest(p) for p in inputs}
    policy = json.loads(policy_path.read_text())
    catalog, library = load_prep_library(ROOT)
    report = build_coverage(catalog, library, policy)
    report['generated_at_utc'] = datetime.now(timezone.utc).isoformat()
    report['input_fingerprints'] = {str(p.relative_to(ROOT)): file_digest(p) for p in [policy_path, ROOT / 'data/verified/western_catalog.json', ROOT / 'data/verified/meal_prep_library.json', ROOT / 'src/meal_agent/data_coverage.py']}
    discovery = None
    if args.screen_mother:
        release = json.loads((ROOT / 'config/catalog_expansion_v2/release.json').read_text())
        excluded = {int(s['source_recipe_id']) for s in release['sources']}
        discovery = screen_mother(ROOT / 'data/raw/diet-data-check/recipes.parquet', policy, excluded)
    if fingerprints != {str(p.relative_to(ROOT)): file_digest(p) for p in inputs}:
        raise ValueError('Audit inputs changed during execution; discard this run.')
    destination.mkdir(parents=True)
    (destination / 'coverage.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (destination / 'coverage.md').write_text(coverage_markdown(report))
    for name, rows in [('foods', report['foods']), ('recipes', report['recipes']), ('gaps', report['gaps'])]:
        write_csv(destination / (name + '.csv'), rows)
    write_csv(destination / 'kitchen-review-template.csv', [{'recipe_id': r['id'], 'title': r['title'], 'tester': '', 'date': '', 'formulation_version': catalog['catalog_sha256'], 'followed_exact_formulation': '', 'equipment': '', 'portion_count': '', 'active_minutes': '', 'elapsed_minutes': '', 'method_issues': '', 'portion_feedback': '', 'reheated_texture': '', 'status': 'not_tested', 'notes': ''} for r in report['recipes']])
    if discovery:
        (destination / 'discovery.json').write_text(json.dumps(discovery, ensure_ascii=False, indent=2) + '\n')
        write_csv(destination / 'candidate-shortlist.csv', [{'bucket': k, **row} for k, rows in discovery['shortlist'].items() for row in rows])
    print(json.dumps({'report': str(destination / 'coverage.md'), 'counts': report['counts'], 'gaps': report['gaps'], 'discovery_counts': discovery['candidate_counts'] if discovery else None, 'model_calls': 0, 'activated': False}))


if __name__ == '__main__':
    main()
