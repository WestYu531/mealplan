"""Run the offline M1 data gate and export human/machine review reports."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from build_western_recipe_dataset import load_inputs
from meal_agent.western_data_quality import audit_western_data


def audit_project(root=ROOT, dataset_path=None):
    root = Path(root)
    config = root / 'config/western_recipes_en_v1'
    spec, foods, sources, references, snapshots, archives = load_inputs(root)
    options = {name: json.loads((config / (name + '.json')).read_text())
               for name in ['ingredient_lexicon', 'planning_policy', 'staple_components', 'data_contract']}
    path = Path(dataset_path) if dataset_path else root / 'data/processed/western-recipes-en-v1/dataset.json'
    dataset = json.loads(path.read_text())
    result = audit_western_data(dataset, spec, foods, sources, references, snapshots,
        options['ingredient_lexicon'], options['planning_policy'], options['staple_components'],
        options['data_contract'], {k: v['sha256'] for k, v in archives.items()})
    result['input_fingerprints'] = {
        'config_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(config.glob('*.json'))},
        'usda_archive_sha256': {k: v['sha256'] for k, v in archives.items()},
        'dataset_file_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'audit_module_sha256': hashlib.sha256((ROOT / 'src/meal_agent/western_data_quality.py').read_bytes()).hexdigest()}
    return result, options


def report_markdown(report):
    s = report['summary']
    lines = ['# Western data quality — Milestone 1', '',
             'Activation gate: **' + ('PASS' if report['activation_allowed'] else 'BLOCKED') + '**', '',
             report['verification_scope'], '', '## Counts', '', '| Check | Result |', '|---|---:|']
    lines += [f'| {key} | {value} |' for key, value in s.items()]
    lines += ['', '## Meaning of a pass', '',
        'Calculation-ready means source identities, declared edible input grams and macro arithmetic passed the offline checks. It does not mean original-source gram amounts, kitchen validation or a nutritionally complete lunch.',
        'Every recipe uses explicitly project-authored quantities. Original Wikibooks pages document inspiration, project specifications document adapted quantities, and FDC records document per-100g nutrient profiles.',
        'Pairing thresholds are engineering choices for component presence: at least 40 g dry pasta/barley or 100 g peeled raw potato counts as a staple; at least 100 g of listed non-starchy vegetables counts as a vegetable component. These are not personal intake recommendations.',
        'Method keyword checks only flag possible omissions. They cannot prove that every method uses all ingredients correctly or detect every unlisted ingredient.', '',
        '## Recipe readiness and pairing gaps', '',
        '| ID | Recipe | Calculation-ready | Staple present | Non-starchy vegetable g | Missing components | Original reference |', '|---|---|---|---|---:|---|---|']
    for row in report['recipe_readiness']:
        lines += [f"| {row['id']} | {row['title']} | {row['calculation_ready']} | {', '.join(row.get('staple_food_ids', [])) or 'no'} | {row.get('non_starchy_vegetable_input_g', '?')} | {', '.join(row.get('missing_components', [])) or 'none by project rules'} | [Source]({row['recipe_source_url']}) |"]
    lines += ['', '## Ingredient dictionary', '', '| Food ID | Canonical name | Form | Weight basis | USDA reference |', '|---|---|---|---|---|']
    lines += [f"| {f['food_id']} | {f.get('canonical_name', '?')} | {f.get('state', '?')} | {f.get('weight_basis', '?')} | [FDC {f['fdc_id']}]({f['source_url']}) |" for f in report['food_dictionary']]
    lines += ['', '## Issues and review queue', '']
    lines += [f"- {i['severity']} · {i['scope']}/{i['id']} · {i['code']}: {i['message']}" for i in report['issues']] or ['No issues.']
    lines += ['', '## Remaining boundaries', '',
        '- No live URL availability or permission check is performed by this offline command.',
        '- All 40 formulations still need kitchen review; no complete-lunch or dietitian certification is implied.',
        '- New staple components are data-only. Automatic main/staple/side composition belongs to M3.',
        '- The exact/category lexicon is ready for M2; the existing chat still uses its previous alias handling.',
        '- Existing Chinese data, live catalogs and saved plans are not rewritten by this audit.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, help='Optional compiled dataset to audit; no live catalog is written')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'data/processed/western-quality-v1')
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()
    out = args.output_dir.resolve()
    protected = [ROOT, ROOT / 'data', ROOT / 'data/processed', ROOT / 'data/raw', ROOT / 'data/verified',
                 ROOT / 'config', ROOT / 'src', ROOT / 'scripts', ROOT / 'tests',
                 ROOT / 'data/processed/test-recipes-v1', ROOT / 'data/processed/western-recipes-en-v1']
    if any(out == p.resolve() or p != ROOT and p != ROOT / 'data' and p != ROOT / 'data/processed' and p.resolve() in out.parents for p in protected):
        parser.error('Choose a separate quality-report folder; source, recipe and live catalog folders are protected')
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        parser.error('Report folder exists; use --overwrite or a new --output-dir')
    try:
        report, options = audit_project(dataset_path=args.dataset)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        # Missing/broken release inputs must produce a visible failure, never a
        # partial PASS report or changes to any live catalog.
        out.mkdir(parents=True, exist_ok=True)
        failure = {'activation_allowed': False, 'input_error': str(exc)}
        (out / 'input-error.json').write_text(json.dumps(failure, indent=2) + '\n')
        for name in ['quality_report.json', 'quality_report.md', 'planning_readiness.json',
                     'staple_components.json', 'ingredient_lexicon.json', 'review_queue.csv', 'ingredient_dictionary.csv']:
            (out / name).unlink(missing_ok=True)
        print(json.dumps(failure))
        return 2
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.western-quality-', dir=out) as temporary:
        stage = Path(temporary)
        outputs = {'quality_report.json': report,
                   'planning_readiness.json': {'dataset_sha256': report['dataset_sha256'], 'release_activation_allowed': report['activation_allowed'],
                       'pairing_policy': options['planning_policy'], 'recipes': report['recipe_readiness']},
                   'ingredient_lexicon.json': options['ingredient_lexicon'],
                   'staple_components.json': {'dataset_sha256': report['dataset_sha256'], 'integration_status': options['staple_components']['integration_status'],
                       'components': report['staple_components']}}
        for name, value in outputs.items():
            (stage / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
        (stage / 'quality_report.md').write_text(report_markdown(report))
        with (stage / 'ingredient_dictionary.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, ['food_id', 'canonical_name', 'aliases', 'state', 'weight_basis', 'fdc_id', 'source_url', 'calculation_ready'])
            writer.writeheader()
            for row in report['food_dictionary']:
                writer.writerow({key: '; '.join(row[key]) if key == 'aliases' else row.get(key) for key in writer.fieldnames})
        with (stage / 'review_queue.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, ['severity', 'scope', 'id', 'code', 'message'])
            writer.writeheader()
            writer.writerows(report['issues'])
            writer.writerows({'severity': 'review', 'scope': 'recipe', 'id': row['id'], 'code': 'kitchen_review_pending',
                             'message': 'Human kitchen review is pending; automated method checks are not validation.'} for row in report['recipe_readiness'])
        for file in stage.iterdir():
            os.replace(file, out / file.name)
    (out / 'input-error.json').unlink(missing_ok=True)
    print(json.dumps({'activation_allowed': report['activation_allowed'], 'output': str(out), **report['summary']}))
    return 0 if report['activation_allowed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
