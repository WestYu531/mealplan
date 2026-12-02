"""Read-only M5 coverage audit; candidate counts are not menu feasibility or accuracy.

Uses the actual planner's component generator. No LLM, source fetching, activation,
stock/session changes, inferred weights or claims of kitchen validation.
"""
import csv
import hashlib
import html
import json
from pathlib import Path
import re

from .quantified import validate_catalog, validate_request, variants
from .meal_prep_data import validate_library
from .western_data_quality import classify_ingredient


def file_digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def build_coverage(catalog, library, policy):
    validate_catalog(catalog)
    validate_library(library, catalog)
    if policy.get('schema_version') != 'm5-coverage-policy-1':
        raise ValueError('Unsupported coverage policy.')
    if any(type(policy.get(k)) is not int or policy[k] < 1 for k in ['minimum_mains_per_protein_group', 'minimum_mains_per_exact_protein_food', 'minimum_prep_mains_per_protein_group', 'candidate_limit_per_bucket']):
        raise ValueError('Coverage targets and shortlist limit must be positive integers.')
    recipes = catalog['recipes']
    staples = catalog['lunch_composition']['staples']
    mains = [r for r in recipes if r['role'] == 'protein_dish']
    sides = [r for r in recipes if r['role'] == 'vegetable_side']
    reviews = {r['id']: r for r in library['reviews']}
    prep_ids = {k for k, r in reviews.items() if r['eligible_for_m4']}
    dairy = sorted(k for k, f in catalog['foods'].items() if 'milk' in f['declared_allergens'])
    scenarios = [
        ('base', {}),
        ('no_milk_ingredients', {'excluded': dairy}),
        ('protein_35g_base', {'targets': {'protein_g': {'min': '35'}}}),
        ('energy_400_750_protein_35g_base', {'targets': {'energy_kcal': {'min': '400', 'max': '750'}, 'protein_g': {'min': '35'}}}),
        ('energy_400_750_protein_35g_adjustable', {'targets': {'energy_kcal': {'min': '400', 'max': '750'}, 'protein_g': {'min': '35'}}, 'allow_portion_adjustment': True}),
        ('no_milk_energy_400_750_protein_35g_base', {'excluded': dairy, 'targets': {'energy_kcal': {'min': '400', 'max': '750'}, 'protein_g': {'min': '35'}}}),
    ]
    scenario_results = []
    base_food_mains = {k: set() for k in catalog['foods']}
    prep_food_mains = {k: set() for k in catalog['foods']}
    for name, extra in scenarios:
        request = validate_request({'days': 1, 'complete_lunch': True, **extra}, catalog)
        options = variants(catalog, request)
        ordinary = [m for items in options.values() for m in items]
        prep = [m for m in ordinary if all(c['recipe_id'] in prep_ids for c in m['components'])]
        def by_group(meals):
            return {g: len({m['recipe_id'] for m in meals if next(r['group'] for r in mains if r['id'] == m['recipe_id']) == g}) for g in policy['protein_groups']}
        scenario_results.append({'id': name, 'request': request,
            'ordinary_main_count': len(options), 'ordinary_combination_count': len(ordinary),
            'prep_component_eligible_main_count': len({m['recipe_id'] for m in prep}),
            'prep_component_eligible_combination_count': len(prep),
            'ordinary_mains_by_group': by_group(ordinary), 'prep_mains_by_group': by_group(prep),
            'ordinary_main_ids': sorted(options), 'prep_main_ids': sorted({m['recipe_id'] for m in prep})})
        if name == 'base':
            for meals, destination in [(ordinary, base_food_mains), (prep, prep_food_mains)]:
                for meal in meals:
                    for food in meal['ingredients_g']:
                        destination[food].add(meal['recipe_id'])
    food_rows = []
    for key, food in sorted(catalog['foods'].items()):
        main_ids = [r['id'] for r in mains if key in r['ingredients']]
        side_ids = [r['id'] for r in sides if key in r['ingredients']]
        staple_ids = [r['id'] for r in staples if key in r['ingredients_g']]
        food_rows.append({'food_id': key, 'label': food['label'], 'group': food['group'],
            'weight_basis': food['weight_basis'], 'fdc_id': food['fdc_id'],
            'source_url': food['source_url'], 'main_ids': main_ids, 'side_ids': side_ids,
            'staple_ids': staple_ids, 'direct_main_count': len(main_ids),
            'prep_direct_main_count': len(set(main_ids) & prep_ids),
            'complete_lunch_main_count': len(base_food_mains[key]),
            'prep_complete_lunch_main_count': len(prep_food_mains[key])})
    group_rows = []
    gaps = []
    for g in policy['protein_groups']:
        ids = [r['id'] for r in mains if r['group'] == g]
        enabled = sorted(set(ids) & prep_ids)
        group_rows.append({'group': g, 'main_count': len(ids), 'prep_main_count': len(enabled),
            'main_ids': ids, 'prep_main_ids': enabled})
        if len(ids) < policy['minimum_mains_per_protein_group']:
            gaps.append({'priority': 'P1', 'kind': 'protein_group_recipe_gap', 'id': g, 'count': len(ids)})
        if len(enabled) < policy['minimum_prep_mains_per_protein_group']:
            gaps.append({'priority': 'P1', 'kind': 'prep_group_gap', 'id': g, 'count': len(enabled)})
    for food in food_rows:
        if food['group'] in policy['protein_groups']:
            if food['direct_main_count'] < policy['minimum_mains_per_exact_protein_food']:
                gaps.append({'priority': 'P1', 'kind': 'exact_food_recipe_gap', 'id': food['food_id'], 'count': food['direct_main_count']})
            if food['direct_main_count'] and not food['prep_direct_main_count']:
                gaps.append({'priority': 'P1', 'kind': 'exact_food_no_prep_main', 'id': food['food_id'], 'count': 0})
    probes = []
    for text in policy['input_probes']:
        result = classify_ingredient(text, catalog['ingredient_lexicon'], catalog['foods'])
        probes.append({'input': text, **result})
    recipe_rows = [{'id': r['id'], 'title': r['title'], 'role': r['role'], 'group': r['group'],
        'food_ids': sorted(r['ingredients']), 'source_url': r['reference']['url'],
        'prep_enabled': r['id'] in prep_ids, 'prep_reason': reviews[r['id']]['reason'],
        'kitchen_tested': reviews[r['id']]['kitchen_tested']} for r in recipes]
    gap_groups = {g['id'] for g in gaps if g['kind'] == 'prep_group_gap'}
    gap_foods = {g['id'] for g in gaps if g['kind'] == 'exact_food_no_prep_main'}
    pending = [{**r, 'priority': 'P1' if r['group'] in gap_groups or set(r['food_ids']) & gap_foods else 'P2'} for r in recipe_rows if r['role'] == 'protein_dish' and not r['prep_enabled']]
    return {'schema_version': 'm5-coverage-report-1',
        'scope': 'Validated active catalog coverage; authored offline probes, not held-out NLP accuracy, live URL checks or kitchen tests.',
        'catalog_sha256': catalog['catalog_sha256'], 'library_sha256': library['library_sha256'],
        'counts': {'recipes': len(recipes), 'mains': len(mains), 'vegetable_sides': len(sides), 'staples': len(staples), 'foods': len(catalog['foods']),
            'prep_mains': sum(r['id'] in prep_ids for r in mains), 'prep_sides': sum(r['id'] in prep_ids for r in sides),
            'prep_staples': sum(r['id'] in prep_ids for r in staples), 'kitchen_tested_records': sum(r['kitchen_tested'] for r in library['reviews'])},
        'policy': policy, 'protein_groups': group_rows, 'foods': food_rows, 'recipes': recipe_rows,
        'scenarios': scenario_results, 'input_probes': probes, 'gaps': gaps,
        'pending_prep_review': pending,
        'limits': ['Combination counts include alternative sides/staples; they are not unique recipes.',
            'Prep counts only check component eligibility, exclusions and nutrient bounds; equipment, dates, storage and full five-day feasibility are not evaluated.',
            'Targets are functional test inputs, not personal dietary recommendations. Ingredient exclusion is not cross-contact certification.',
            'Raw-food mentions are dictionary probes, not a live LLM intent evaluation. Unknown does not prove the LLM cannot parse the phrase.',
            'A candidate existing does not guarantee selection; soft inventory priority differs from a required-food constraint.']}


def coverage_markdown(report):
    lines = ['# M5.1 — Active data coverage', '', report['scope'], '',
        f"Catalog: `{report['catalog_sha256']}`", f"Prep library: `{report['library_sha256']}`", '',
        '## Counts', '', '| Item | Count |', '|---|---:|']
    lines += [f'| {k} | {v} |' for k, v in report['counts'].items()]
    lines += ['', '## Protein coverage', '', '| Group | Ordinary mains | Prep mains |', '|---|---:|---:|']
    lines += [f"| {r['group']} | {r['main_count']} | {r['prep_main_count']} |" for r in report['protein_groups']]
    lines += ['', '## Exact protein foods', '', '| Food | Direct mains | Prep direct mains |', '|---|---:|---:|']
    lines += [f"| {r['food_id']} | {r['direct_main_count']} | {r['prep_direct_main_count']} |" for r in report['foods'] if r['group'] in report['policy']['protein_groups']]
    lines += ['', '## Whole-lunch candidate probes', '', '| Scenario | Ordinary mains | Ordinary combinations | Prep-eligible mains | Prep-eligible combinations |', '|---|---:|---:|---:|---:|']
    lines += [f"| {r['id']} | {r['ordinary_main_count']} | {r['ordinary_combination_count']} | {r['prep_component_eligible_main_count']} | {r['prep_component_eligible_combination_count']} |" for r in report['scenarios']]
    lines += ['', '## Dictionary probes', '', '| Input | Dictionary result | Food / candidates |', '|---|---|---|']
    lines += [f"| {r['input']} | {r['status']} | {r.get('food_id') or ', '.join(r.get('candidate_food_ids', [])) or 'none'} |" for r in report['input_probes']]
    lines += ['', '## Priority gaps', '']
    lines += [f"- {r['priority']}: {r['kind']} / {r['id']} (current count: {r['count']})." for r in report['gaps']] or ['No gap against the declared minima.']
    lines += ['', '## Existing mains awaiting preparation review', '', '| ID | Recipe | Reason |', '|---|---|---|']
    lines += [f"| {r['id']} | {r['title']} | {r['prep_reason']} |" for r in report['pending_prep_review']]
    lines += ['', '## Interpretation limits', ''] + ['- ' + s for s in report['limits']]
    return '\n'.join(lines) + '\n'


def candidate_match(row, buckets):
    """Conservative title AND ingredient-name matching, never an exact USDA mapping."""
    title = html.unescape(row['Name'] or '')
    ingredients = [str(x) for x in (row['RecipeIngredientParts'] or [])]
    if not row['RecipeInstructions'] or not 3 <= len(ingredients) <= 14:
        return []
    text = title.lower()
    joined = ' '.join(ingredients).lower()
    if re.search(r'\b(turkey|dessert|cookie|cake|dog food|baby food|marinade|stock|broth|spread|dip|sushi|sashimi|teriyaki|szechuan|sichuan|stir.fry|chinese|japanese|korean|thai|porridge)\b', text):
        return []
    if any(term in joined for term in ['soy sauce', 'fish sauce', 'hoisin', 'miso', 'sake', 'five spice']):
        return []
    def has(term, value):
        return re.search(r'\b' + re.escape(term) + r'\b', value) is not None
    matches = []
    for key, terms in buckets.items():
        # Frittata/omelette is a dish name; the ingredient evidence must be egg.
        ingredient_terms = ['egg', 'eggs'] if key == 'egg_main' else terms
        if any(has(t, text) for t in terms) and any(has(t, joined) for t in ingredient_terms):
            matches.append(key)
    return matches


def screen_mother(path, policy, existing_source_ids=()):
    import pyarrow.parquet as pq
    reader = pq.ParquetFile(path)
    columns = ['RecipeId', 'Name', 'RecipeIngredientParts', 'RecipeServings', 'RecipeInstructions', 'TotalTime']
    if not set(columns) <= set(reader.schema_arrow.names):
        raise ValueError('Mother corpus schema is missing required columns.')
    buckets = {key: [] for key in policy['discovery_buckets']}
    counts = {key: 0 for key in buckets}
    seen = set()
    before = file_digest(path)
    for batch in reader.iter_batches(batch_size=4096, columns=columns):
        for row in batch.to_pylist():
            identifier = int(row['RecipeId'])
            if identifier in seen or identifier in existing_source_ids:
                continue
            seen.add(identifier)
            for key in candidate_match(row, policy['discovery_buckets']):
                counts[key] += 1
                title = html.unescape(row['Name'])
                # Transparent convenience heuristic, not source accuracy or prep suitability.
                score = (len(row['RecipeIngredientParts']), len(row['RecipeInstructions']), identifier)
                record = {'source_recipe_id': identifier, 'title': title,
                    'ingredient_names': row['RecipeIngredientParts'], 'servings_raw': row['RecipeServings'],
                    'total_time_raw': row['TotalTime'], 'ingredient_count': len(row['RecipeIngredientParts']),
                    'source_url': 'https://www.food.com/recipe/' + str(identifier),
                    'source_url_status': 'constructed_not_verified', 'review_status': 'discovery_only',
                    'exact_food_mapping_confirmed': False, 'production_ready': False,
                    'required_checks': ['Western-main suitability', 'original source identity and permissions', 'exact food form', 'project grams and servings', 'USDA mapping', 'method completeness', 'separate preparation review']}
                buckets[key].append((score, record))
                buckets[key].sort(key=lambda x: x[0])
                del buckets[key][policy['candidate_limit_per_bucket']:]
    if file_digest(path) != before:
        raise ValueError('Mother corpus changed during discovery; discard this run.')
    return {'schema_version': 'm5-discovery-1', 'raw_population': reader.metadata.num_rows,
        'input_sha256': before, 'ranking': 'ingredient count, instruction count, source recipe ID; heuristic only',
        'filter': '3-14 ingredient names, nonempty steps, title AND ingredient evidence; excludes obvious non-main titles, turkey and selected East Asian dish/condiment terms. This is not a cuisine classifier.',
        'excluded_existing_source_ids': sorted(existing_source_ids), 'candidate_counts': counts,
        'shortlist': {k: [r for _, r in rows] for k, rows in buckets.items()},
        'scope': 'Local candidate discovery only. No source URL, Western style, exact food, nutritional or preparation claim is verified.'}


def write_csv(path, rows):
    if not rows:
        return
    with Path(path).open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})
