"""Rebuild and validate the versioned M5 data release; optional paired activation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
from check_western_data import audit_project
from build_western_recipe_dataset import load_inputs
from meal_agent.western_catalog import adapt_western_dataset
from meal_agent.complete_lunch import enable_composition
from meal_agent.catalog_expansion import load_expansion_inputs, expand_catalog
from meal_agent.meal_prep_data import build_library
from meal_agent.m5_release import build_release, publish_release
from meal_agent.data_coverage import build_coverage, coverage_markdown


def base_release(root):
    report, options = audit_project(root)
    if not report['activation_allowed']:
        raise ValueError('Original data gate blocks M5; current live data retained.')
    dataset = json.loads((root / 'data/processed/western-recipes-en-v1/dataset.json').read_text())
    if dataset['dataset_sha256'] != report['dataset_sha256']:
        raise ValueError('Dataset changed after original gate.')
    catalog = enable_composition(adapt_western_dataset(dataset), options['planning_policy'], report['staple_components'])
    catalog = expand_catalog(catalog, *load_expansion_inputs(root))
    folder = root / 'config/meal_prep_v1'
    library = build_library(catalog, json.loads((folder / 'guidance.json').read_text()), json.loads((folder / 'recipe_reviews.json').read_text()))
    *_, originals, _archives = load_inputs(root)
    return catalog, library, originals


def fetch_missing(root, spec):
    from audit_recipe_sources import read_url, AGENT
    from meal_agent.data_audit import extract_source, recipe_objects, normalized_text
    folder = root / 'data/raw/m5-data'
    missing = [s for s in spec['sources'] if not (folder / 'sources' / s['local_file']).exists()]
    if not missing:
        return
    folder.joinpath('sources').mkdir(parents=True, exist_ok=True)
    body, _, _ = read_url('https://www.food.com/robots.txt')
    (folder / 'robots.txt').write_text(body)
    robots = RobotFileParser()
    robots.parse(body.splitlines())
    for source in missing:
        if Path(source['local_file']).name != source['local_file']:
            raise ValueError('Invalid source-cache filename.')
        url = source['url']
        if not robots.can_fetch(AGENT, url):
            raise ValueError('Source is robots-disallowed; do not bypass.')
        page, final, status = read_url(url)
        record = extract_source(page, {'source_recipe_id': source['source_recipe_id'], 'title': source['title'], 'ingredient_names': []}, final)
        node = next(n for n in recipe_objects(page) if normalized_text(n.get('name')) == normalized_text(source['title']))
        record.update(source_recipe_id=source['source_recipe_id'], instructions_source=node.get('recipeInstructions'),
            requested_url=url, final_url=final, http_status=status, checked_at_utc=datetime.now(timezone.utc).isoformat(),
            page_sha256=hashlib.sha256(page.encode()).hexdigest())
        (folder / 'sources' / source['local_file']).write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')


def probe(catalog, library, spec, root):
    from decimal import Decimal
    from meal_agent.quantified import validate_request, make_plan, validate_plan, MACROS
    from meal_agent.complete_lunch import meal_options
    from meal_agent.meal_prep import plan_meal_prep, validate_prep_plan
    cases = []
    request = validate_request({'days': 1, 'complete_lunch': True}, catalog)
    for raw in spec['recipes']:
        recipe = next(r for r in catalog['recipes'] if r['id'] == raw['id'])
        options = list(meal_options(recipe, '1', catalog, request))
        if not options:
            raise ValueError('New main has no complete lunch: ' + recipe['id'])
        for meal in options:
            for macro in MACROS:
                expected = sum((Decimal(g) * Decimal(catalog['foods'][k]['per_100g'][macro]) / 100 for k, g in meal['ingredients_g'].items()), Decimal(0))
                if expected != Decimal(meal['nutrition'][macro]):
                    raise ValueError('Independent M5 macro calculation failed.')
        plan = make_plan([{**options[0], 'day': 1}], request, catalog)
        validate_plan(plan, catalog)
        cases.append({'new_main': recipe['id'], 'complete_lunch_options': len(options), 'independent_arithmetic': True})
    template = json.loads((root / 'config/examples/meal_prep_request.json').read_text())
    template['lunch']['targets'] = {}
    for food in ['chicken_breast', 'beef_sirloin', 'cod', 'lamb_ground', 'shrimp']:
        request = json.loads(json.dumps(template))
        request['lunch']['required_ingredients'] = [food]
        plan = plan_meal_prep(catalog, library, request)
        if plan['status'] != 'estimated':
            raise ValueError('M5 five-day required-food probe failed for ' + food + ': ' + plan['status'])
        validate_prep_plan(plan, catalog, library)
        if not any(food in m['ingredients_g'] for m in plan['meals']):
            raise ValueError('Required food missing from M5 prep plan.')
        for macro in MACROS:
            expected = sum((Decimal(g) * Decimal(catalog['foods'][k]['per_100g'][macro]) / 100 for m in plan['meals'] for k, g in m['ingredients_g'].items()), Decimal(0))
            if expected != Decimal(plan['total_nutrition'][macro]):
                raise ValueError('M5 week macro arithmetic failed.')
        batch_totals = {}
        for batch in plan['batches']:
            for key, amount in batch['total_ingredients_g'].items():
                batch_totals[key] = batch_totals.get(key, Decimal(0)) + Decimal(amount)
        if batch_totals != {r['ingredient']: Decimal(r['required_g']) for r in plan['ingredient_balance']}:
            raise ValueError('M5 preparation groups and shopping requirements differ.')
        cases.append({'five_day_required_food': food, 'passed': True, 'independent_arithmetic': True,
            'main_ids': [m['recipe_id'] for m in plan['meals']]})
    return {'passed': True, 'model_calls': 0, 'cases': cases,
        'scope': 'Authored source-backed functional probes, not kitchen or held-out NLP evaluation.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch-sources', action='store_true')
    parser.add_argument('--activate', action='store_true')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    out = (args.output_dir or ROOT / 'data/processed/m5-data' / datetime.now(timezone.utc).strftime('release-%Y%m%dT%H%M%S%fZ')).resolve()
    if (ROOT / 'data/processed/m5-data').resolve() not in out.parents or out.exists():
        parser.error('Use a NEW subfolder under data/processed/m5-data.')
    spec_path = ROOT / 'config/m5_data_release_v1/release.json'
    spec_body = spec_path.read_bytes()
    spec = json.loads(spec_body)
    if args.fetch_sources:
        fetch_missing(ROOT, spec)
    base, prior_library, originals = base_release(ROOT)
    snapshots = {s['key']: json.loads((ROOT / 'data/raw/m5-data/sources' / s['local_file']).read_text()) for s in spec['sources']}
    catalog, library = build_release(base, prior_library, spec, snapshots, originals)
    policy = json.loads((ROOT / 'config/m5_coverage_policy.json').read_text())
    before = build_coverage(base, prior_library, policy)
    after = build_coverage(catalog, library, policy)
    probes = probe(catalog, library, spec, ROOT)
    if spec_path.read_bytes() != spec_body:
        raise ValueError('M5 specification changed during build; do not publish.')
    out.mkdir(parents=True)
    outputs = {'catalog-preview.json': catalog, 'prep-library-preview.json': library, 'coverage-before.json': before,
        'coverage-after.json': after, 'integration.json': probes}
    for name, value in outputs.items():
        (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    (out / 'coverage-after.md').write_text(coverage_markdown(after))
    result = {'passed': True, 'activated': False, 'catalog_sha256': catalog['catalog_sha256'],
        'library_sha256': library['library_sha256'], 'before': before['counts'], 'after': after['counts'],
        'original_data_gate_passed': True, 'source_evidence_pinned': True, 'integration_cases_passed': len(probes['cases']),
        'kitchen_tested': 0, 'model_calls': 0, 'report_dir': str(out)}
    if args.activate:
        publish_release(ROOT, catalog, library, spec)
        result['activated'] = True
    (out / 'release-report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
