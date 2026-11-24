"""Synthetic nutrient/source inputs; no downloaded files or model credentials."""
import hashlib
import json
from pathlib import Path
from meal_agent.recipe_dataset import compile_dataset
from meal_agent.western_catalog import adapt_western_dataset


def catalog_fixture():
    folder = Path(__file__).resolve().parents[1] / 'config/western_recipes_en_v1'
    spec, foods, sources = [json.loads((folder / f).read_text()) for f in ['recipes.json', 'foods.json', 'sources.json']]
    refs = {(f['source'], f['fdc_id']): {'description': f['expected_description'],
            'foodNutrients': [{'nutrient': {'id': k, 'unitName': unit}, 'amount': value}
                             for k, unit, value in [(1008, 'kcal', 200), (1003, 'g', 10), (1004, 'g', 5), (1005, 'g', 20)]]}
            for f in foods.values()}
    snapshots = {}
    for source in sources['sources']:
        body = 'Synthetic source fixture: ' + source['key']
        snapshots[source['key']] = body
        source['sha256'] = hashlib.sha256(body.encode()).hexdigest()
    return adapt_western_dataset(compile_dataset(spec, foods, sources, refs, snapshots))
