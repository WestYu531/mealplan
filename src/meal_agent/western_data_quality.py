"""Offline release audit: ingredient identity, provenance, math and pairing gaps.

A passing audit permits ingredient-input arithmetic. It never certifies cooked
nutrition, a balanced lunch, live link availability, or a kitchen-tested method.
"""
from collections import Counter
import hashlib
import json
import re
import unicodedata
from urllib.parse import urlparse

from .recipe_dataset import (MACROS, QUANTITY_ORIGIN, calculate_nutrition,
                             compile_dataset, content_digest, numeric, text)
from .source_standardization import nutrient_profile


def normalize_name(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value).casefold().strip())


def _identity_tokens(value):
    # Delimiters and adjective order carry no new food identity. Digits, ratios,
    # percentages and qualifiers remain meaningful; this is not fuzzy matching.
    tokens=re.findall(r'\d+(?:[./]\d+)?%?|[^\W\d_]+', normalize_name(value), re.UNICODE)
    plurals={'breasts':'breast','thighs':'thigh','carrots':'carrot','onions':'onion','tomatoes':'tomato',
        'peppers':'pepper','mushrooms':'mushroom','potatoes':'potato','beans':'bean','cloves':'clove','apples':'apple'}
    return [plurals.get(t,t) for t in tokens]


def classify_ingredient(name, lexicon, foods=None):
    """Exact identity is separate from confirmation of amount/unit/weight form."""
    key = normalize_name(name)
    if not key:
        return {'status': 'unknown', 'candidate_food_ids': []}
    tokens=_identity_tokens(key)
    if lexicon.get('supports_explicit_prepared_profiles'):
        is_category=any(key in map(normalize_name,c['aliases']) for c in lexicon['categories'])
        if not is_category:
            for identifier,entry in lexicon['foods'].items():
                if key in map(normalize_name,[identifier,*entry['aliases'],*(([(foods or {}).get(identifier,{}).get('label')] if (foods or {}).get(identifier,{}).get('label') else []))]):
                    return {'status':'exact','food_id':identifier,'state':entry['state'],'weight_basis':entry['weight_basis'],'basis_confirmation_required':True}
            meaningful=set(tokens)-{'some','a','an','the','i','have','of'}
            if meaningful and foods:
                from .food_lookup import lookup_foods
                candidates=lookup_foods(name,foods)
                if candidates:
                    return {'status':'clarification_required','candidate_food_ids':candidates,'question':'Choose the exact food and weighing form you have; no raw/cooked or bone-weight conversion is inferred.'}
    if any(term in tokens if term.isascii() else term in key
           for term in lexicon['unsupported_form_terms']):
        return {'status': 'unsupported_form', 'candidate_food_ids': [],
                'question': 'The data uses raw/dry/as-sold input weights. Do not convert a cooked weight without verified yield data.'}
    for category in lexicon['categories']:
        if (key in map(normalize_name, category['aliases'])
                or sorted(tokens) in [sorted(_identity_tokens(a)) for a in category['aliases']]):
            candidates=category['candidate_food_ids'][:]
            question=category['question']
            if foods and lexicon.get('supports_explicit_prepared_profiles'):
                from .food_lookup import lookup_foods
                candidates=list(dict.fromkeys([*candidates,*lookup_foods(name,foods)]))[:max(16,len(candidates))]
                question='Which exact '+category['id'].replace('_',' ')+' profile and weighing form do you have? Choose a matching version; no food substitution or weight conversion is inferred.'
            return {'status': 'clarification_required', 'category': category['id'],
                    'candidate_food_ids': candidates, 'question': question}
    for identifier, food in lexicon['foods'].items():
        if key in map(normalize_name, [identifier, *food['aliases']]):
            return {'status': 'exact', 'food_id': identifier, 'state': food['state'],
                    'weight_basis': food['weight_basis'], 'basis_confirmation_required': True}
    matches=[]
    for identifier,entry in lexicon['foods'].items():
        profile=(foods or {}).get(identifier,{})
        label=profile.get('label','')
        # These descriptors can be optional in a known alias only when the
        # selected source profile explicitly supports them. Bone-in, skin-on,
        # cooked, smoked, lean percentages and unknown modifiers are not erased.
        qualifiers={'boneless','skinless'} & set(_identity_tokens(label))
        states={'raw':{'raw','uncooked'},'dry':{'raw','dry','uncooked'},'as_sold':set()}[entry['state']]
        ignored=qualifiers|states|{'and'}
        signature=sorted(t for t in tokens if t not in ignored)
        variants=[*entry['aliases'],*([label] if label else [])]
        if signature and any(signature==sorted(t for t in _identity_tokens(v) if t not in ignored) for v in variants):
            matches.append(identifier)
    if len(matches)==1:
        identifier=matches[0];entry=lexicon['foods'][identifier]
        return {'status':'exact','food_id':identifier,'state':entry['state'],
            'weight_basis':entry['weight_basis'],'basis_confirmation_required':True}
    if matches:
        return {'status':'clarification_required','candidate_food_ids':matches,
            'question':'Which of these supported food profiles do you mean: '+', '.join(matches)+'?'}
    return {'status': 'unknown', 'candidate_food_ids': []}


def validate_lexicon(lexicon, food_specs):
    if lexicon.get('schema_version') != 'mealplan-ingredient-lexicon-1' or set(lexicon['foods']) != set(food_specs):
        raise ValueError('Lexicon must cover exactly the declared food profiles')
    names = {}
    for identifier, entry in lexicon['foods'].items():
        if (not entry['aliases'] or entry['canonical_name'] != entry['aliases'][0]
                or entry['state'] != food_specs[identifier]['state']
                or entry['weight_basis'] != food_specs[identifier]['weight_basis']
                or entry['basis_confirmation_required'] is not True or not entry['method_mention_terms']):
            raise ValueError('Missing or inconsistent ingredient identity: ' + identifier)
        # IDs are machine keys. A human category may share a key such as
        # "salmon"; category clarification deliberately takes precedence.
        for alias in entry['aliases']:
            key = normalize_name(alias)
            if not key or key in names and names[key] != identifier or key in food_specs and key != identifier:
                raise ValueError('Ambiguous exact alias: ' + alias)
            names[key] = identifier
    seen = set()
    for category in lexicon['categories']:
        if category['id'] in seen or not category['aliases'] or not category['question'] or category['requires_clarification'] is not True:
            raise ValueError('Invalid clarification category')
        seen.add(category['id'])
        if not set(category['candidate_food_ids']) <= set(food_specs):
            raise ValueError('Category contains an unknown food')
        for alias in category['aliases']:
            key = normalize_name(alias)
            if not key or key in names:
                raise ValueError('Category/exact alias collision: ' + alias)
            names[key] = 'category:' + category['id']
    return lexicon


def pairing_traits(recipe, foods, policy):
    ingredients = recipe['ingredients_g']
    staples = [key for key, minimum in policy['staple_minimum_input_g'].items()
               if numeric(ingredients.get(key, 0)) >= numeric(minimum, positive=True)]
    veg = sum((numeric(ingredients.get(key, 0)) for key in policy['non_starchy_vegetable_ids']), numeric(0))
    main = recipe['role'] == 'protein_dish'
    vegetables = veg >= numeric(policy['minimum_non_starchy_vegetable_input_g'], positive=True)
    missing = ([] if main else ['protein_main']) + ([] if staples else ['staple']) + ([] if vegetables else ['vegetable_side'])
    return {'has_protein_main': main, 'staple_food_ids': staples,
            'non_starchy_vegetable_input_g': text(veg), 'meets_project_vegetable_presence_rule': vegetables,
            'missing_components': missing, 'component_roles_present': not missing,
            'certified_complete_lunch': False, 'rule_id': policy['policy_id']}


def audit_western_data(dataset, spec, food_specs, source_specs, references, snapshots,
                       lexicon, policy, staple_spec, contract, archive_hashes):
    issues, rows, components = [], [], []

    def issue(severity, scope, identifier, code, message):
        issues.append(dict(severity=severity, scope=scope, id=identifier, code=code, message=message))

    def check(scope, identifier, code, operation):
        try:
            operation()
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            issue('blocking', scope, identifier, code, str(exc))

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def release_checks():
        require(contract.get('schema_version') == 'mealplan-western-data-contract-1', 'Wrong data contract schema')
        require(dataset.get('schema_version') == 'mealplan-test-recipes-1' and dataset.get('language') == 'en', 'Wrong dataset schema or language')
        require(dataset.get('dataset_sha256') == content_digest(dataset), 'Dataset checksum mismatch')
        require(len(dataset['recipes']) == contract['expected_recipes'] and len(dataset['foods']) == contract['expected_foods'], 'Unexpected recipe/food counts')
        require(len({r['id'] for r in dataset['recipes']}) == len(dataset['recipes']), 'Duplicate recipe IDs')
        require(len({s['key'] for s in source_specs['sources']}) == len(source_specs['sources']), 'Duplicate source IDs')
        require(set(dataset['foods']) == set(food_specs), 'Compiled and authored food IDs differ')
        require(archive_hashes == contract['archive_sha256'], 'USDA archive checksums differ from the pinned releases')
    check('release', 'western-en-v1', 'release_integrity', release_checks)
    check('release', 'lexicon', 'lexicon_integrity', lambda: validate_lexicon(lexicon, food_specs))

    def policy_checks():
        require(staple_spec.get('schema_version') == 'mealplan-staple-components-1', 'Wrong staple component schema')
        require(policy['schema_version'] == 'mealplan-pairing-policy-1' and policy['certifies_balanced_lunch'] is False, 'Policy must not certify dietary adequacy')
        require(bool(policy['staple_minimum_input_g']), 'No declared staple rules')
        for key, value in policy['staple_minimum_input_g'].items():
            require(key in food_specs and numeric(value, positive=True) > 0, 'Invalid staple rule')
        require(len(set(policy['non_starchy_vegetable_ids'])) == len(policy['non_starchy_vegetable_ids']), 'Duplicate vegetable policy entries')
        require(all(k in food_specs and food_specs[k]['group'] == 'vegetable' and k not in policy['staple_minimum_input_g'] for k in policy['non_starchy_vegetable_ids']), 'Vegetable and staple classification conflict')
        numeric(policy['minimum_non_starchy_vegetable_input_g'], positive=True)
    check('release', 'pairing-policy', 'pairing_policy_integrity', policy_checks)

    for identifier, declared in food_specs.items():
        def food_checks():
            food = dataset['foods'][identifier]
            reference = references[(declared['source'], declared['fdc_id'])]
            require(reference['description'] == declared['expected_description'] == food['source_description'], 'FDC identity/description mismatch')
            require(food['fdc_id'] == declared['fdc_id'] and food['source'] == declared['source'], 'FDC record ID or archive mismatch')
            require(food['state'] in ['raw', 'dry', 'as_sold'] and food['state'] == declared['state'], 'Unconfirmed raw/dry/as-sold state')
            basis = {'raw': 'raw edible grams', 'dry': 'dry grams', 'as_sold': 'as-sold edible grams'}
            require(food['weight_basis'] == basis[food['state']] == declared['weight_basis'], 'Incompatible gram weight basis')
            profile = nutrient_profile(reference)
            require(not profile['missing_macros'], 'Missing/negative/incompatible source macro values')
            require(food['per_100g'] == profile['per_100g'] and food['nutrient_refs'] == profile['nutrient_refs'], 'Compiled macros differ from the exact USDA source')
            require(food['source_url'] == f"https://fdc.nal.usda.gov/food-details/{declared['fdc_id']}/nutrients", 'Food citation does not point to its FDC record')
            require(food['declared_allergens'] == declared['declared_allergens'], 'Allergen declaration changed')
        check('food', identifier, 'food_identity_and_macros', food_checks)

    sources = {s['key']: s for s in source_specs['sources']}
    originals = {r['id']: r for r in spec['recipes']}
    for recipe in dataset['recipes']:
        identifier = recipe.get('id', '<missing>')
        row = {'id': identifier, 'title': recipe.get('title', ''), 'role': recipe.get('role'), 'group': recipe.get('group'),
               'nutrition_basis': 'raw/dry/as-sold edible input; all listed oil/sauce included',
               'recipe_quantity_origin': recipe.get('quantity_origin'), 'method_review': 'keyword_coverage_only_not_kitchen_validation'}
        def recipe_checks():
            original = originals[identifier]
            require(recipe['base_servings'] == 1 and type(recipe['base_servings']) is int, 'The dish serving count must be explicitly 1')
            require(recipe['quantity_origin'] == QUANTITY_ORIGIN and recipe['adaptation_notes'], 'Missing project-authored gram disclosure')
            require(recipe['ingredients_g'] == original['ingredients_g'] and recipe['instructions'] == original['instructions'], 'Compiled formulation/method is stale')
            require(bool(recipe['ingredients_g']) and len(recipe['instructions']) >= 3, 'Incomplete ingredients or method')
            for key, amount in recipe['ingredients_g'].items():
                require(key in dataset['foods'], 'Unknown ingredient: ' + key)
                numeric(amount, positive=True)
            require(recipe['nutrition_per_base_serving'] == calculate_nutrition(recipe['ingredients_g'], dataset['foods'], recipe['base_servings']), 'Recipe macro arithmetic mismatch')
            require(recipe['declared_allergens'] == sorted({a for key in recipe['ingredients_g'] for a in dataset['foods'][key]['declared_allergens']}), 'Recipe allergen union mismatch')
            source = sources[recipe['reference_key']]
            ref = recipe['reference']
            raw = snapshots[source['key']]
            require(hashlib.sha256(raw.encode()).hexdigest() == source['sha256'] == ref['sha256'], 'Source snapshot hash mismatch')
            upstream = json.loads(raw)['recipe_data']
            require(upstream['title'] == source['title'] == ref['title'] and upstream['url'] == source['url'] == ref['url'], 'Source title/URL does not match its retained snapshot')
            for field in ['key', 'url', 'title', 'commit', 'raw_url', 'history_url', 'attribution', 'license', 'license_url']:
                require(ref[field] == source[field] and bool(ref[field]), 'Citation metadata mismatch: ' + field)
            require(urlparse(ref['url']).scheme == 'https' and urlparse(ref['url']).netloc == 'en.wikibooks.org', 'Unexpected original citation URL')
            require(ref['history_url'].startswith(ref['url'] + '?') and ref['license'] == 'CC-BY-SA-4.0', 'Missing contributor history/license')
            require(ref['commit'] == source_specs['commit'] and '/' + ref['commit'] + '/' in ref['raw_url'], 'Unpinned source snapshot URL')
            numeric(recipe['process_water_g'])
        check('recipe', identifier, 'recipe_units_math_and_provenance', recipe_checks)
        try:
            traits = pairing_traits(recipe, dataset['foods'], policy)
            row.update(traits)
            if traits['missing_components']:
                issue('pairing_gap', 'recipe', identifier, 'needs_pairing', ', '.join(traits['missing_components']))
            instructions = ' '.join(recipe['instructions']).casefold()
            missing = [key for key in recipe['ingredients_g'] if key in lexicon['foods'] and not any(
                re.search(r'\b' + re.escape(term.casefold()) + r'\b', instructions) for term in lexicon['foods'][key]['method_mention_terms'])]
            row['method_keywords_not_found'] = missing
            if missing:
                issue('review', 'recipe', identifier, 'method_mention_not_found', 'Check method usage manually: ' + ', '.join(missing))
        except (KeyError, TypeError, ValueError) as exc:
            issue('blocking', 'recipe', identifier, 'pairing_or_method_metadata', str(exc))
        row['recipe_source_url'] = recipe.get('reference', {}).get('url')
        row['project_specification'] = 'config/western_recipes_en_v1/recipes.json#' + identifier
        rows.append(row)

    def reproduce():
        rebuilt = compile_dataset(spec, food_specs, source_specs, references, snapshots)
        require(rebuilt == dataset, 'Dataset differs from a fresh build of authored specifications and retained sources')
    check('release', 'rebuild', 'reproducibility', reproduce)

    seen_components = set()
    for component in staple_spec['components']:
        identifier = component.get('id', '<missing>')
        def staple_checks():
            require(identifier not in seen_components, 'Duplicate staple component ID')
            seen_components.add(identifier)
            require(component['role'] == 'staple_component' and component['base_servings'] == 1, 'Invalid staple role/servings')
            require(component['quantity_origin'] == QUANTITY_ORIGIN and len(component['instructions']) >= 2, 'Undisclosed or incomplete staple formulation')
            require(set(component['ingredients_g']) <= set(policy['staple_minimum_input_g']), 'Unverified food in staple component')
            require(all(numeric(g, positive=True) >= numeric(policy['staple_minimum_input_g'][key]) for key, g in component['ingredients_g'].items()), 'Staple portion does not meet declared component rule')
            require(bool(component['ingredients_g']), 'Empty staple formulation')
            nutrition = calculate_nutrition(component['ingredients_g'], dataset['foods'])
            components.append({**component, 'nutrition_per_base_serving': nutrition,
                'declared_allergens': sorted({a for key in component['ingredients_g'] for a in dataset['foods'][key]['declared_allergens']}),
                'food_references': {key: {'fdc_id': dataset['foods'][key]['fdc_id'], 'url': dataset['foods'][key]['source_url'],
                    'state': dataset['foods'][key]['state'], 'weight_basis': dataset['foods'][key]['weight_basis']}
                    for key in component['ingredients_g']}, 'is_complete_lunch': False})
        check('component', identifier, 'staple_component_integrity', staple_checks)
    if {key for c in components for key in c['ingredients_g']} != set(policy['staple_minimum_input_g']):
        issue('blocking', 'release', 'staples', 'staple_coverage', 'Each staple rule needs a usable component')

    release_errors = any(i['severity'] == 'blocking' and i['scope'] == 'release' for i in issues)
    for row in rows:
        recipe = next(r for r in dataset['recipes'] if r.get('id') == row['id'])
        relevant = [i for i in issues if i['severity'] == 'blocking' and (
            i['scope'] == 'recipe' and i['id'] == row['id'] or i['scope'] == 'food' and i['id'] in recipe.get('ingredients_g', {}))]
        row['calculation_ready'] = not release_errors and not relevant
        row['standalone_lunch_certified'] = False
        row['eligible_staple_component_ids'] = [c['id'] for c in components] if 'staple' in row.get('missing_components', []) else []
    summary = {'recipes': len(rows), 'foods': len(dataset['foods']), 'ingredient_rows': sum(len(r.get('ingredients_g', {})) for r in dataset['recipes']),
               'main_dishes': sum(r['role'] == 'protein_dish' for r in rows), 'vegetable_sides': sum(r['role'] == 'vegetable_side' for r in rows),
               'calculation_ready_recipes': sum(r['calculation_ready'] for r in rows),
               'blocking_issues': sum(i['severity'] == 'blocking' for i in issues),
               'method_review_flags': sum(i['severity'] == 'review' for i in issues),
               'recipes_with_pairing_gaps': sum(bool(r.get('missing_components')) for r in rows),
               'mains_missing_staple': sum(r['role'] == 'protein_dish' and 'staple' in r.get('missing_components', []) for r in rows),
               'mains_missing_vegetable': sum(r['role'] == 'protein_dish' and 'vegetable_side' in r.get('missing_components', []) for r in rows),
               'staple_components': len(components), 'clarification_categories': len(lexicon['categories']),
               'kitchen_validated_recipes': 0, 'certified_complete_lunches': 0}
    food_dictionary = [{'food_id': key, **lexicon['foods'].get(key, {}),
        'fdc_id': food.get('fdc_id'), 'source_url': food.get('source_url'),
        'per_100g': food.get('per_100g'), 'nutrient_refs': food.get('nutrient_refs'),
        'calculation_ready': not release_errors and not any(i['severity'] == 'blocking' and i['scope'] == 'food' and i['id'] == key for i in issues)}
        for key, food in dataset['foods'].items()]
    return {'schema_version': 'mealplan-western-quality-1', 'dataset_sha256': dataset.get('dataset_sha256'),
            'activation_allowed': summary['blocking_issues'] == 0, 'summary': summary,
            'verification_scope': 'Offline snapshot identity, source hashes, input forms, macro arithmetic and project pairing rules; no live URL requests.',
            'limitations': contract['checks_do_not_establish'], 'issues': issues, 'recipe_readiness': rows,
            'staple_components': components, 'food_dictionary': food_dictionary}
