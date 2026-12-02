"""Reproduce the complete retrieval corpus and EDA without modifying live planning data."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.corpus_analysis import raw_profile, analyze_clean, report_markdown, write_source_provenance
from meal_agent.data_coverage import file_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/raw/diet-data-check/recipes.parquet')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    source = args.input.resolve()
    parent = ROOT / 'data/processed/corpus-v2'
    destination = (args.output_dir or parent / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')).resolve()
    if parent.resolve() not in destination.parents or destination.exists():
        parser.error('Choose a NEW subfolder of data/processed/corpus-v2; source and earlier outputs are protected.')
    if not source.is_file():
        parser.error('Source Parquet not found.')
    tracked = [source, ROOT / 'config/ingredient_aliases.json', ROOT / 'config/data_policy.json',
        ROOT / 'config/corpus_analysis_policy.json', ROOT / 'src/meal_agent/data_prep.py',
        ROOT / 'src/meal_agent/corpus_analysis.py', ROOT / 'scripts/prepare_recipes.py', Path(__file__).resolve()]
    fingerprints = {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p): file_digest(p) for p in tracked}
    policy = json.loads((ROOT / 'config/corpus_analysis_policy.json').read_text())
    parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.building-', dir=parent) as temporary:
        stage = Path(temporary)
        print('1/3 Rebuilding the full normalized corpus with the existing conservative rules.', flush=True)
        with (stage / 'cleaning.log').open('w') as handle:
            subprocess.run([sys.executable, str(ROOT / 'scripts/prepare_recipes.py'), '--input', str(source), '--output-dir', str(stage / 'clean')],
                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
        cleaning = json.loads((stage / 'clean/quality_report.json').read_text())
        source_key = str(source.relative_to(ROOT)) if source.is_relative_to(ROOT) else str(source)
        if not cleaning['full_source_scanned'] or cleaning['source_sha256'] != fingerprints[source_key]:
            raise ValueError('Incomplete scan or changed source; outputs will not be published.')
        print('2/3 Scanning original field completeness.', flush=True)
        raw = raw_profile(source)
        provenance = write_source_provenance(source, stage / 'source-provenance.parquet')
        print('3/3 Analyzing distributions, exact-label tiers, time anomalies and feature correlations.', flush=True)
        analysis = analyze_clean(stage / 'clean/recipes_clean.parquet', policy)
        if raw['rows'] != cleaning['source_total_rows'] or analysis['rows'] != cleaning['counts']['clean_recipes']:
            raise ValueError('Raw/clean report counts disagree.')
        if analysis['tier_counts'].get('lunch_candidate', 0) != cleaning['counts']['lunch_candidates']:
            raise ValueError('Lunch-candidate counts disagree.')
        if fingerprints != {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p): file_digest(p) for p in tracked}:
            raise ValueError('Source, implementation or policy changed during the run; outputs not published.')
        report = {'schema_version': policy['schema_version'], 'generated_at_utc': datetime.now(timezone.utc).isoformat(),
            'scope': 'Full observed input population; descriptive quality audit, not source validation, culinary certification or independent model evaluation.',
            'source_provenance': provenance, 'policy': policy, 'input_fingerprints': fingerprints, 'cleaning': cleaning, 'raw': raw, 'analysis': analysis,
            'scale_reference_met': analysis['rows'] >= policy['minimum_scale_reference'],
            'model_calls': 0, 'live_catalog_changed': False, 'elapsed_seconds': round(time.monotonic() - started, 2)}
        (stage / 'analysis.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        (stage / 'analysis.md').write_text(report_markdown(report))
        (stage / 'manual-review-sample.json').write_text(json.dumps(analysis['review_samples'], ensure_ascii=False, indent=2) + '\n')
        manifest = {'input_fingerprints': fingerprints,
            'output_sha256': {str(p.relative_to(stage)): file_digest(p) for p in stage.rglob('*') if p.is_file()},
            'python': sys.version, 'command': 'scripts/prepare_corpus.py', 'model_calls': 0}
        import pyarrow, numpy
        manifest['packages'] = {'pyarrow': pyarrow.__version__, 'numpy': numpy.__version__}
        (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
        os.replace(stage, destination)
    print(json.dumps({'output': str(destination), 'counts': cleaning['counts'], 'rejected': cleaning['rejected_rows_by_reason'],
        'scale_reference_met': report['scale_reference_met'], 'model_calls': 0, 'live_catalog_changed': False}))


if __name__ == '__main__':
    main()
