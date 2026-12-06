"""Audit every retained recipe against original source fields; never activate data."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.calculability_audit import Auditor
from meal_agent.data_coverage import file_digest
from meal_agent.data_prep import positive_integer
from meal_agent.quantified import load_active_catalog


def run(raw_path, corpus_run, output, policy_path, root=ROOT, batch_size=4096):
    import pyarrow as pa
    import pyarrow.parquet as pq
    parent = root / 'data/processed/m5-data'
    if parent.resolve() not in output.resolve().parents or output.exists():
        raise ValueError('Choose a NEW output folder under data/processed/m5-data.')
    raw_path = raw_path.resolve(); clean = corpus_run / 'clean/recipes_clean.parquet'
    manifest_path = corpus_run / 'manifest.json'; manifest = json.loads(manifest_path.read_text())
    tracked = [raw_path, clean, manifest_path, policy_path, root / 'data/verified/western_catalog.json',
        root / 'data/verified/meal_prep_library.json', root / 'src/meal_agent/calculability_audit.py', Path(__file__).resolve(),
        root / 'src/meal_agent/data_prep.py', root / 'requirements-data.txt']
    before = {str(p): file_digest(p) for p in tracked}
    if before[str(clean)] != manifest['output_sha256']['clean/recipes_clean.parquet']:
        raise ValueError('Retained corpus differs from its cleaning manifest.')
    raw_key = next((k for k in manifest['input_fingerprints'] if k.endswith('recipes.parquet')), None)
    if raw_key is None or before[str(raw_path)] != manifest['input_fingerprints'][raw_key]:
        raise ValueError('Raw source differs from the cleaning input.')
    policy = json.loads(policy_path.read_text()); catalog = load_active_catalog(root)
    retained = set(); tiers = {}
    for batch in pq.ParquetFile(clean).iter_batches(columns=['source_recipe_id', 'lunch_candidate']):
        for row in batch.to_pylist():
            key = row['source_recipe_id']; tiers[key] = row['lunch_candidate']
            if key in retained: raise ValueError('Duplicate retained source ID.')
            retained.add(key)
    auditor = Auditor(catalog['foods'], policy); seen = set(); raw_count = 0
    schema = pa.schema([('recipe_id', pa.string()), ('status', pa.string()), ('primary_reason', pa.string()),
        ('reason_codes', pa.list_(pa.string())), ('ingredient_count', pa.int32()), ('quantity_count', pa.int32()),
        ('explicit_mass_count', pa.int32()), ('unit_missing_count', pa.int32()), ('unmapped_food_count', pa.int32()),
        ('servings', pa.int64()), ('lunch_candidate', pa.bool_()), ('precise_calculation_ready', pa.bool_())])
    columns = ['RecipeId', 'Name', 'RecipeCategory', 'RecipeIngredientParts', 'RecipeIngredientQuantities', 'RecipeServings', 'RecipeInstructions']
    parent.mkdir(parents=True, exist_ok=True); started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.calculability-', dir=parent) as directory:
        stage = Path(directory)
        with pq.ParquetWriter(stage / 'audit-records.parquet', schema, compression='zstd') as writer:
            for batch in pq.ParquetFile(raw_path).iter_batches(batch_size=batch_size, columns=columns):
                rows = []
                for row in batch.to_pylist():
                    raw_count += 1; key = positive_integer(row.get('RecipeId'))
                    if key not in retained: continue
                    if key in seen: raise ValueError('Duplicate retained source ID in original data.')
                    row['_retained_lunch_candidate'] = tiers[key]
                    seen.add(key); rows.append(auditor.classify(row))
                if rows: writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                if raw_count % (batch_size * 20) == 0: print(f'Audited {len(seen):,} retained records from {raw_count:,} raw rows.', flush=True)
        if seen != retained: raise ValueError('Not all retained records matched exactly one original row.')
        report = auditor.report()
        if sum(report['statuses'].values()) != len(retained): raise ValueError('Status partition does not cover retained records.')
        if before != {str(p): file_digest(p) for p in tracked}: raise ValueError('Inputs or live catalogs changed during audit.')
        report.update(scope='Full retained-population calculability audit; candidates are not source-reviewed or calculation-qualified.',
            generated_at_utc=datetime.now(timezone.utc).isoformat(), raw_rows_scanned=raw_count,
            raw_rows_outside_retained_corpus=raw_count-len(seen), catalog_sha256=catalog['catalog_sha256'],
            full_profile_count=len(catalog['foods']), food_profile_mapping_rule=policy['food_mapping_rule'],
            policy=policy, input_sha256=before, python=platform.python_version(), pyarrow=pa.__version__,
            elapsed_seconds=round(time.monotonic()-started, 3), live_catalog_unchanged=True,
            samples_are_development_audit_not_heldout=True)
        (stage / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        (stage / 'review-samples.json').write_text(json.dumps(report['samples'], ensure_ascii=False, indent=2) + '\n')
        reproducible = {k: report[k] for k in ['retained_records_audited', 'statuses', 'reason_counts_overlapping',
            'primary_reason_counts_exclusive', 'status_by_retrieval_tier', 'quantity_kind_counts', 'sequential_stage_survivors',
            'canonical_record_stream_sha256', 'samples']}
        (stage / 'deterministic-summary.json').write_text(json.dumps(reproducible, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
        lines = ['# Full-corpus calculability audit', '', report['scope'], '',
            f"Raw rows: {raw_count:,}; retained audited: {len(seen):,}; excluded from retained corpus: {raw_count-len(seen):,}.",
            '', '| Classification | Records |', '|---|---:|']
        lines += [f'| {k} | {v:,} |' for k, v in report['statuses'].items()]
        lines += ['', '## Overlapping blockers', '', '| Reason | Records |', '|---|---:|']
        lines += [f'| {k} | {v:,} |' for k, v in report['reason_counts_overlapping'].items()]
        lines += ['', 'A record can have several blockers; those counts must not be added as a partition.',
            '', '## Sequential gate survivors', '', '| Gate (all earlier gates also passed) | Records |', '|---|---:|']
        lines += [f'| {k} | {v:,} |' for k, v in report['sequential_stage_survivors'].items()]
        lines += ['', '## Interpretation', '',
            '- Numeric quantities without units are unknown mass, even when both lists have equal length.',
            '- Unequal original lists are never zipped. Volume/count units need documented food-specific edible mass.',
            '- Full profile labels are matched exactly; general aliases do not prove raw/dry, fat, bone or skin identity.',
            '- Structurally complete instructions do not certify ingredient-method consistency or cooking safety.',
            '- Standardization candidates still need source pairing/formulation review and existing catalog gates.',
            '- All rows remain precise_calculation_ready=false. No recipe or user plan was activated or changed.',
            '- Structural review pools include multiple cuisines and non-lunch records; they are not a ready-to-use Western menu pool.',
            '- A zero candidate result is a finding under this explicit policy/profile snapshot, not proof the source recipe can never be repaired.',
            '- Stable hash-ranked samples cover existing status/primary-reason strata; unavailable strata have no invented samples.',
            '- Raw/clean/policy/implementation hashes and canonical output hash support rerun comparison.',
            '', 'Mass conversion reference: ' + policy['mass_conversion_source'],
            '', 'Canonical record stream SHA256: `' + report['canonical_record_stream_sha256'] + '`']
        (stage / 'report.md').write_text('\n'.join(lines) + '\n')
        files = {p.name: file_digest(p) for p in stage.iterdir()}
        (stage / 'manifest.json').write_text(json.dumps({'input_sha256': before, 'output_sha256': files,
            'command': 'scripts/audit_calculability.py', 'batch_size': batch_size, 'model_calls': 0}, indent=2) + '\n')
        stage.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=ROOT / 'data/raw/diet-data-check/recipes.parquet')
    parser.add_argument('--corpus-run', type=Path, required=True)
    parser.add_argument('--policy', type=Path, default=ROOT / 'config/calculability_audit_policy.json')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    output = args.output_dir or ROOT / 'data/processed/m5-data' / datetime.now(timezone.utc).strftime('calculability-%Y%m%dT%H%M%S%fZ')
    report = run(args.raw, args.corpus_run, output, args.policy)
    print(json.dumps({'report': str(output / 'report.md'), 'audited': report['retained_records_audited'],
        'statuses': report['statuses'], 'model_calls': 0, 'activated_recipes': 0}))

if __name__ == '__main__': main()
