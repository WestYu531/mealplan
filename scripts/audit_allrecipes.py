"""Download a pinned CSV snapshot, audit coverage and inspect a fixed 1000-source sample."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.allrecipes_audit import LineAuditor, analyze_recipe, digest_row, number, source_url
from meal_agent.data_coverage import file_digest
from meal_agent.quantified import load_active_catalog


def obtain(root, policy):
    directory = root / 'data/raw/m5-data/allrecipes' / policy['revision']; directory.mkdir(parents=True, exist_ok=True)
    path = directory / policy['filename']
    url = f"https://huggingface.co/datasets/{policy['repository']}/resolve/{policy['revision']}/{policy['filename']}"
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=directory, suffix='.partial', delete=False) as handle:
            temporary = Path(handle.name)
            try:
                with urllib.request.urlopen(url, timeout=60) as response:
                    while block := response.read(1024 * 1024): handle.write(block)
                handle.flush()
                if file_digest(temporary) != policy['expected_sha256'] or temporary.stat().st_size != policy['expected_bytes']:
                    raise ValueError('Downloaded snapshot differs from the pinned file.')
            except BaseException:
                temporary.unlink(missing_ok=True); raise
        temporary.rename(path)
    if file_digest(path) != policy['expected_sha256'] or path.stat().st_size != policy['expected_bytes']:
        raise ValueError('Existing CSV differs from the pinned file; nothing was overwritten.')
    return path


def source_key(row):
    url = source_url(row.get('url'))
    if url is None: return None
    found = re.search(r'/recipe/(\d+)(?:/|$)', url)
    return 'allrecipes:' + found[1] if found else url


def group_rows(rows):
    groups = {}; invalid = 0
    for index, row in enumerate(rows, 1):
        key = source_key(row)
        if key is None: invalid += 1; continue
        group = groups.setdefault(key, {'variants': [], 'row_indices': []})
        group['variants'].append(row); group['row_indices'].append(index)
    return groups, invalid


def run(root=ROOT, output=None):
    policy_path = root / 'config/allrecipes_audit_policy.json'
    policy = json.loads(policy_path.read_text())
    source = obtain(root, policy)
    folder = output or root / 'data/processed/m5-data' / datetime.now(timezone.utc).strftime('allrecipes-%Y%m%dT%H%M%S%fZ')
    if (root / 'data/processed/m5-data').resolve() not in folder.resolve().parents or folder.exists():
        raise ValueError('Choose a new folder under data/processed/m5-data.')
    protected = [root / 'data/verified/western_catalog.json', root / 'data/verified/meal_prep_library.json']
    before = {str(p): file_digest(p) for p in protected}
    parser = LineAuditor(policy, load_active_catalog(root)['foods'])
    with source.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle); fields = reader.fieldnames; rows = list(reader)
    if not fields or not set(policy['required_fields']) <= set(fields): raise ValueError('Required CSV columns are missing.')
    if any(None in row or any(value is None for value in row.values()) for row in rows): raise ValueError('CSV row width does not match headers.')
    groups, invalid = group_rows(rows); categories = Counter(row['category'] for row in rows)
    full = {'title_present': sum(bool(r['title'].strip()) for r in rows),
        'ingredients_present': sum(bool(r['ingredients'].strip()) for r in rows),
        'directions_present': sum(bool(r['directions'].strip()) for r in rows),
        'positive_integer_servings': sum(number(r['servings'], integer=True) is not None for r in rows),
        'reported_four_macro_fields_valid': sum(all(number(r[k]) is not None for k in ['calories', 'protein_g', 'fat_g', 'carbohydrates_g']) for r in rows)}
    compare_fields = ['title', 'ingredients', 'servings', 'instructions_list', 'calories', 'protein_g', 'fat_g', 'carbohydrates_g']
    conflicts = {key: len({digest_row({k: r[k] for k in compare_fields}) for r in group['variants']}) > 1 for key, group in groups.items()}
    ordered = sorted(groups, key=lambda key: hashlib.sha256(f"{policy['sample_seed']}|{key}".encode()).hexdigest())[:policy['sample_size']]
    if len(ordered) != policy['sample_size']: raise ValueError('Not enough unique sources for the fixed sample.')
    sample = []; totals = Counter(); line_counts = Counter(); gates = Counter(); examples = {}
    for key in ordered:
        variants = groups[key]['variants']; row = min(variants, key=digest_row)
        detail = analyze_recipe(row, parser, conflicts[key]); detail['source_key'] = key
        detail['raw_source_record'] = {k: row[k] for k in policy['required_fields']}
        detail['source_original_row_indices'] = groups[key]['row_indices']
        sample.append(detail)
        for field in ['all_lines_have_food_text', 'method_text_available', 'instruction_list_valid', 'directions_present', 'reported_four_macro_fields_valid',
                'at_least_one_recognized_unit', 'all_lines_have_recognized_units', 'all_lines_mass_or_package_mass',
                'all_lines_explicit_mass_only', 'any_vague_or_optional', 'any_alternative', 'any_volume',
                'any_count_or_unit_unspecified', 'all_exact_full_profiles', 'duplicate_source_conflict']:
            totals[field] += int(detail[field])
        totals['positive_integer_servings'] += int(detail['servings'] is not None)
        totals['planning_category_hint'] += int(row['category'] in policy['planning_category_hints'])
        totals['turkey_title'] += int(bool(re.search(r'\bturkey\b', row['title'], re.I)))
        line_counts.update(detail['line_kind_counts'])
        structural = bool(detail['title'] and detail['source_url'] and detail['ingredient_line_count'] and detail['all_lines_have_food_text'] and detail['method_text_available'] and detail['servings'] and not detail['duplicate_source_conflict'])
        mass = structural and detail['all_lines_explicit_mass_only'] and not detail['any_vague_or_optional'] and not detail['any_alternative']
        gates['structurally_complete_source'] += int(structural)
        gates['structural_and_all_explicit_mass_without_vague_or_alternative'] += int(mass)
        gates['above_and_all_exact_full_profiles'] += int(mass and detail['all_exact_full_profiles'])
        for item in detail['ingredient_analysis']:
            bucket = item['kind']
            examples.setdefault(bucket, [])
            if len(examples[bucket]) < 3:
                examples[bucket].append({'source_key': key, 'source_url': detail['source_url'], 'raw_line': item['raw_line'],
                    'parsed_kind': bucket, 'recognized_unit': item['recognized_unit'], 'edible_grams_verified': False})
    assert before == {str(p): file_digest(p) for p in protected}
    assert file_digest(source) == policy['expected_sha256']
    report = {'scope': policy['scope'], 'source': {k: policy[k] for k in ['repository', 'revision', 'filename', 'expected_sha256', 'expected_bytes', 'source_page']},
        'full_raw_rows': len(rows), 'columns': fields, 'raw_field_coverage': full, 'categories': dict(categories),
        'raw_planning_category_hints': sum(r['category'] in policy['planning_category_hints'] for r in rows),
        'unique_source_keys': len(groups), 'duplicate_extra_rows': sum(len(g['variants'])-1 for g in groups.values()),
        'invalid_source_url_rows': invalid, 'duplicate_keys_with_critical_field_conflicts': sum(conflicts.values()),
        'sample_population': 'Unique valid source recipe IDs/URLs, with hash-minimum raw-row representative; conflicting variants flagged.',
        'sample_size': len(sample), 'sample_seed': policy['sample_seed'], 'sample_rule': policy['sample_rule'],
        'sample_counts': dict(totals), 'sample_ingredient_line_counts': dict(line_counts),
        'sequential_sample_gates': dict(gates), 'unit_examples': examples,
        'samples_sha256': digest_row(sample), 'policy_sha256': file_digest(policy_path),
        'implementation_sha256': {name: file_digest(root / name) for name in ['scripts/audit_allrecipes.py', 'src/meal_agent/allrecipes_audit.py', 'src/meal_agent/calculability_audit.py']},
        'profile_catalog_sha256': before[str(protected[0])], 'source_nutrition_basis': policy['nutrient_basis'],
        'precise_calculation_qualified': 0, 'human_reviews_completed': 0, 'activated_recipes': 0, 'model_calls': 0,
        'active_catalog_and_prep_unchanged': True, 'limits': [
            'Empty structured instruction lists may use the unchanged directions paragraph; step boundaries are not invented.',
            'Ingredient semicolons are treated as separators from this publisher format; pairing/completeness is not source-verified.',
            'Recognized units measure extractable syntax, not accuracy of edible grams or food identity.',
            'Package mass is gross/source-label evidence; drained/bone/skin losses and volume density are not inferred.',
            'Numeric count or absent unit cannot be silently converted to edible grams.',
            'Existing catalog aliases are review candidates only, not exact source-profile qualifications.',
            'Reported nutrients are not independently verified; their serving basis stays unknown.',
            'Category hints do not certify Western style or lunch suitability.',
            'Fixed development sample is not held-out model evaluation or an estimate of final usable recipe count.']}
    folder.mkdir(parents=True)
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    (folder / 'sample-1000.json').write_text(json.dumps(sample, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    lines = ['# Allrecipes source feasibility audit', '', report['scope'], '',
        f"Pinned source: {policy['repository']} @ {policy['revision']}; SHA256 {policy['expected_sha256']}.",
        f"Raw rows: {len(rows):,}; unique source keys: {len(groups):,}; extra duplicate rows: {report['duplicate_extra_rows']:,}.",
        '', '## Full-file field coverage', '', '| Field check | Rows | Denominator |', '|---|---:|---:|']
    lines += [f'| {k} | {v} | {len(rows)} |' for k,v in full.items()]
    lines += ['', '## Fixed sample of unique source records', '', '| Check | Records | Denominator |', '|---|---:|---:|']
    lines += [f'| {k} | {v} | {len(sample)} |' for k,v in totals.items()]
    lines += ['', '## Sequential sample gates', '', '| Gate | Records |', '|---|---:|']
    lines += [f'| {k} | {v} |' for k,v in gates.items()]
    lines += ['', '## Limits', ''] + ['- '+x for x in report['limits']]
    lines += ['', 'No source recipe, nutrition or source link has been certified by this run. Current planning data is unchanged.']
    (folder / 'report.md').write_text('\n'.join(lines)+'\n')
    (folder / 'manifest.json').write_text(json.dumps({'output_sha256': {p.name: file_digest(p) for p in folder.iterdir()},
        'source_sha256': policy['expected_sha256'], 'policy_sha256': report['policy_sha256'], 'source_revision': policy['revision']},indent=2)+'\n')
    return folder, report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path);args=parser.parse_args()
    folder,report=run(output=args.output_dir)
    print(json.dumps({'report':str(folder/'report.md'),'raw_rows':report['full_raw_rows'],'unique_sources':report['unique_source_keys'],
        'sample_size':report['sample_size'],'sample_counts':report['sample_counts'],'sample_gates':report['sequential_sample_gates'],'activated':0}))

if __name__=='__main__':main()
