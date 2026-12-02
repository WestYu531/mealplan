"""Versioned M5 source-backed additions and explicitly bound document reviews.

No original source quantities are inferred. No cooking trial is synthesized.
Existing formulations, food profiles, handling policy and old plans are retained.
"""
import copy
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlparse

from .catalog_expansion import digest, source_evidence, reference
from .meal_prep_data import formulation, library_digest, validate_library
from .quantified import catalog_digest, validate_catalog, number, load_active_catalog
from .recipe_dataset import QUANTITY_ORIGIN
from .storage import save_session


def build_release(base, library, spec, snapshots, original_snapshots):
    validate_catalog(base)
    validate_library(library, base)
    count = spec['expected_counts']
    if (spec.get('schema_version') != 'm5-data-release-1' or spec.get('release_id') != 'm5-coverage-v1'
            or base['catalog_sha256'] != spec['base_catalog_sha256']
            or library['library_sha256'] != spec['base_library_sha256'] or 'm5_release' in base
            or spec.get('quantity_origin') != QUANTITY_ORIGIN
            or spec['guidance_review'].get('policy_changed') is not False):
        raise ValueError('M5 requires the exact approved pre-M5 catalog/library and disclosed authored quantities.')
    if (len(base['recipes']) != count['base_recipes']
            or sum(r['role'] == 'protein_dish' for r in base['recipes']) != count['base_mains']
            or len(spec['recipes']) != count['added_mains'] or len(base['foods']) != count['foods']
            or len(base['lunch_composition']['staples']) != count['staples']
            or sum(r['role'] == 'protein_dish' and r['eligible_for_m4'] for r in library['reviews']) != count['prep_mains_before']):
        raise ValueError('M5 release counts differ from the approved contract.')
    sources = {}
    for source in spec['sources']:
        evidence = source_evidence(snapshots[source['key']])
        if (source['key'] in sources or digest(evidence) != source['evidence_sha256']
                or evidence['source_recipe_id'] != source['source_recipe_id']
                or evidence['source_title'] != source['title'] or evidence['final_url'] != source['url']
                or urlparse(source['url']).hostname != 'www.food.com'
                or source['source_license'] != 'not_verified_source_text_not_redistributed'):
            raise ValueError('M5 source identity or pinned ingredient/method evidence changed.')
        sources[source['key']] = source
    catalog = copy.deepcopy(base)
    by_id = {r['id']: r for r in base['recipes']}
    forms = {digest(r['ingredients']) for r in base['recipes']}
    used_sources = []
    for raw in spec['recipes']:
        row = copy.deepcopy(raw)
        if (row['id'] in by_id or row['role'] != 'protein_dish' or row['base_servings'] != 1
                or row.get('kitchen_tested') is not False or row['quantity_origin'] != QUANTITY_ORIGIN
                or row['group'] not in ['lamb', 'fish'] or len(row['adaptation_notes']) < 3
                or not row['ingredients'] or len(row['steps']) < 3 or not row['title']):
            raise ValueError('Invalid or undisclosed M5 main formulation.')
        if any(k not in catalog['foods'] or not 0 < number(g) <= 2000 for k, g in row['ingredients'].items()):
            raise ValueError('M5 contains an unknown food or invalid input grams.')
        if not any(catalog['foods'][k]['group'] == row['group'] for k in row['ingredients']):
            raise ValueError('M5 main lacks its declared protein.')
        if any('turkey' in k.lower() for k in row['ingredients']) or 'turkey' in row['title'].lower():
            raise ValueError('Turkey is outside the project data scope.')
        if digest(row['ingredients']) in forms:
            raise ValueError('Duplicate M5 formulation under a new title.')
        forms.add(digest(row['ingredients']))
        if row['safety']['source_url'] != base['safety_source']:
            raise ValueError('M5 cooking guidance lacks the retained source.')
        required = (71, 74) if row['group'] == 'lamb' else (63, 63)
        if (row['safety']['official_minimum_celsius'], row['safety']['project_target_celsius']) != required:
            raise ValueError('Unreviewed M5 cooking endpoint.')
        source = sources[row.pop('source_key')]
        used_sources.append(source['key'])
        row['reference'] = {**reference(source), 'formulation_path': 'config/m5_data_release_v1/release.json'}
        row['declared_allergens'] = sorted({a for k in row['ingredients'] for a in catalog['foods'][k]['declared_allergens']})
        # The planner recomputes nutrition; no webpage nutrient analysis is imported.
        catalog['recipes'].append(row)
        by_id[row['id']] = row
    if len(set(used_sources)) != len(used_sources) or set(used_sources) != set(sources):
        raise ValueError('Each added M5 main requires its own reviewed source.')
    catalog['m5_release'] = {'release_id': spec['release_id'], 'base_catalog_sha256': base['catalog_sha256'],
        'spec_sha256': digest(spec), 'added_main_ids': [r['id'] for r in spec['recipes']],
        'original_source_quantities_converted': False, 'new_food_profiles': False,
        'kitchen_tested': False}
    catalog['catalog_sha256'] = catalog_digest(catalog)
    validate_catalog(catalog)
    prep = copy.deepcopy(library)
    reviews = {r['id']: r for r in prep['reviews']}
    touched = set()
    for decision in spec['existing_prep_reviews']:
        key = decision['id']
        if key in touched or key not in reviews or reviews[key]['eligible_for_m4']:
            raise ValueError('Review overrides require distinct pending existing recipes.')
        touched.add(key)
        recipe = by_id[key]
        if (decision['decision'] != 'enable_document_screened_candidate'
                or decision.get('kitchen_tested') is not False
                or decision['formulation_sha256'] != formulation(recipe)
                or decision['source_key'] != recipe['reference']['key']
                or decision['source_snapshot_sha256'] != recipe['reference']['sha256']
                or digest_original(original_snapshots[decision['source_key']]) != decision['source_snapshot_sha256']):
            raise ValueError('M5 prep decision is not bound to the unchanged recipe and original snapshot.')
        update_review(reviews[key], decision, recipe)
    for decision in spec['new_prep_reviews']:
        key = decision['id']
        if (key in reviews or key not in {r['id'] for r in spec['recipes']}
                or decision['formulation_sha256'] != formulation(by_id[key])):
            raise ValueError('Missing, duplicated or stale M5 new-formulation review.')
        row = {'id': key, 'storage_rule_sources': ['FS_STEPS', 'FS_STORAGE', 'FS_LEFTOVERS'],
            'quality_rule_sources': ['NCHFP_QUALITY']}
        update_review(row, decision, by_id[key])
        prep['reviews'].append(row)
        reviews[key] = row
    if set(reviews) != set(by_id) | {s['id'] for s in catalog['lunch_composition']['staples']}:
        raise ValueError('M5 review coverage is incomplete.')
    prep.update(catalog_sha256=catalog['catalog_sha256'], reviewed_on=spec['reviewed_on'],
        m5_review={'spec_sha256': digest(spec), 'base_library_sha256': library['library_sha256'],
            'guidance_review': copy.deepcopy(spec['guidance_review']), 'review_type': 'assistant_document_screening_not_kitchen_trial'})
    prep['library_sha256'] = library_digest(prep)
    validate_library(prep, catalog)
    if sum(r['role'] == 'protein_dish' and r['eligible_for_m4'] for r in prep['reviews']) != count['prep_mains_after']:
        raise ValueError('Unexpected M5 preparation-main count.')
    return catalog, prep


def digest_original(body):
    import hashlib
    return hashlib.sha256(body.encode()).hexdigest()


def update_review(row, decision, recipe):
    if not decision['method_assessment'] or not decision['quality_limitations'] or not decision['required_equipment']:
        raise ValueError('A review needs method, equipment and explicit quality limitations.')
    row.update(title=recipe['title'], role=recipe['role'], formulation_sha256=formulation(recipe),
        eligible_for_m4=True, status='project_screened_candidate', required_equipment=decision['required_equipment'][:],
        assessment_origin='project_authored_document_review_not_source_author_endorsement',
        reason='M5 assistant document screening, not a cooking trial. ' + decision['method_assessment'] + ' Quality limitation: ' + decision['quality_limitations'],
        freezer_quality='not_kitchen_tested', batch_capacity='unknown_use_individual_portion_runs', kitchen_tested=False)


def publish_release(root, catalog, library, spec):
    """Validate both previews; archive the old pair; restore pointers on failure."""
    root = Path(root)
    validate_catalog(catalog)
    validate_library(library, catalog)
    paths = [root / 'data/verified/western_catalog.json', root / 'data/verified/meal_prep_library.json']
    previous = {p: p.read_bytes() for p in paths}
    old_catalog, old_library = [json.loads(previous[p]) for p in paths]
    validate_catalog(old_catalog)
    validate_library(old_library, old_catalog)
    if (old_catalog['catalog_sha256'], old_library['library_sha256']) not in [
            (spec['base_catalog_sha256'], spec['base_library_sha256']),
            (catalog['catalog_sha256'], library['library_sha256'])]:
        raise ValueError('Active release changed; refusing to overwrite another version.')
    for folder, key, value in [('catalog-archive', 'catalog_sha256', old_catalog), ('meal-prep-archive', 'library_sha256', old_library)]:
        archive = root / 'data/verified' / folder / (value[key] + '.json')
        if archive.exists() and json.loads(archive.read_text()) != value:
            raise ValueError('Conflicting saved release archive; active data retained.')
        if not archive.exists():
            save_session(archive, value)
    if any(p.read_bytes() != previous[p] for p in paths):
        raise ValueError('Active files changed during publication; no overwrite performed.')
    try:
        save_session(paths[0], catalog)
        save_session(paths[1], library)
    except Exception:
        for p in paths:
            with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as handle:
                handle.write(previous[p])
                name = handle.name
            os.replace(name, p)
        raise
