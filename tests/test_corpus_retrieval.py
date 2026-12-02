"""Lexical index attribution, filtering, parameter handling and corpus release checks."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
from meal_agent.corpus_retrieval import build_index, open_index, search
from meal_agent.data_coverage import file_digest
from meal_agent.data_prep import normalize_recipe, load_rules
from meal_agent.retrieval import load_aliases
from prepare_recipes import make_schema


def fixture(folder):
    import pyarrow as pa
    import pyarrow.parquet as pq
    folder = Path(folder)
    (folder / 'clean').mkdir(parents=True)
    aliases, rules = load_rules(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/data_policy.json')
    examples = [
        (1, 'Lemon Chicken and Broccoli', ['chicken breasts', 'broccoli', 'lemon'], ['Cook the chicken and broccoli.'], 20, 'Chicken'),
        (2, 'Peanut Chicken', ['chicken breast', 'peanut butter'], ['Cook the chicken.'], 15, 'Chicken'),
        (3, 'Chicken Broth Soup', ['chicken broth', 'broccoli'], ['Simmer.'], None, 'Chicken'),
        (4, 'Chocolate Broccoli Cake', ['broccoli', 'flour'], ['Bake.'], 30, 'Dessert'),
        (5, 'Chicken in Sauce', ['chicken breast'], ['Serve with peanuts.'], 0, 'Chicken'),
    ]
    records = []
    source = []
    for identifier, title, names, steps, minutes, category in examples:
        row = {'RecipeId': identifier, 'Name': title, 'RecipeCategory': category, 'RecipeIngredientParts': names,
            'RecipeInstructions': steps, 'TotalTime': f'PT{minutes}M' if minutes is not None else None}
        records.append(normalize_recipe(row, aliases, rules)[0])
        source.append({'source_recipe_id': identifier, 'source_title': title, 'author_id': identifier * 10,
            'author_name': 'Author ' + str(identifier), 'date_published_source': '2020-01-01'})
    pq.write_table(pa.Table.from_pylist(records, schema=make_schema(pa)), folder / 'clean/recipes_clean.parquet')
    pq.write_table(pa.Table.from_pylist(source), folder / 'source-provenance.parquet')
    (folder / 'analysis.json').write_text(json.dumps({'cleaning': {'counts': {'clean_recipes': 5, 'lunch_candidates': 4}}}))
    manifest = {'output_sha256': {str(p.relative_to(folder)): file_digest(p) for p in folder.rglob('*') if p.is_file()}}
    (folder / 'manifest.json').write_text(json.dumps(manifest))
    return folder


class CorpusRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.corpus = fixture(cls.root / 'corpus')
        cls.index = cls.root / 'index.sqlite'
        cls.aliases = load_aliases(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/retrieval_aliases.json')
        cls.policy = json.loads((ROOT / 'config/corpus_retrieval_policy.json').read_text())
        cls.report = build_index(cls.corpus, cls.index, cls.aliases, cls.policy)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def query(self, query='chicken broccoli', **kwargs):
        connection = open_index(self.index)
        try:
            return search(connection, query, **kwargs)
        finally:
            connection.close()

    def test_full_population_and_rich_attribution_not_precise_calculation(self):
        result = self.query()
        self.assertEqual(result['indexed_population'], 5)
        first = result['results'][0]
        self.assertEqual(first['recipe_id'], 'foodcom:1')
        self.assertEqual(first['source_attribution']['author_name'], 'Author 1')
        self.assertEqual(first['instructions'], ['Cook the chicken and broccoli.'])
        self.assertFalse(first['precise_calculation_ready'])
        self.assertFalse(first['nutrition_verified'])
        self.assertEqual(first['source_url_status'], 'constructed_from_id_not_checked')

    def test_time_filters_reject_unknown_and_zero(self):
        result = self.query('chicken', max_minutes=20)
        self.assertTrue(result['results'])
        self.assertTrue(all(0 < r['total_minutes'] <= 20 for r in result['results']))
        self.assertNotIn('foodcom:3', [r['recipe_id'] for r in result['results']])
        self.assertNotIn('foodcom:5', [r['recipe_id'] for r in result['results']])

    def test_lunch_filter_is_identical_for_both_baselines(self):
        for method in ['bm25', 'ingredients']:
            filtered = self.query('broccoli', method=method, ingredients=['broccoli'])
            broad = self.query('broccoli', method=method, ingredients=['broccoli'], lunch_only=False)
            self.assertNotIn('foodcom:4', [r['recipe_id'] for r in filtered['results']])
            self.assertIn('foodcom:4', [r['recipe_id'] for r in broad['results']])

    def test_required_exact_ingredients_do_not_substitute_broth_for_meat(self):
        result = self.query(required=['chicken breast'])
        self.assertTrue(result['results'])
        self.assertNotIn('foodcom:3', [r['recipe_id'] for r in result['results']])
        self.assertEqual(self.query(required=['imaginary food'])['results'], [])

    def test_exclusions_cover_ingredients_and_instruction_text(self):
        for method in ['bm25', 'ingredients']:
            result = self.query('chicken', ingredients=['chicken breast'], method=method, excluded=['peanut'])
            self.assertNotIn('foodcom:2', [r['recipe_id'] for r in result['results']])
            self.assertNotIn('foodcom:5', [r['recipe_id'] for r in result['results']])

    def test_aliases_and_exact_match_inventory_preserve_food_form(self):
        result = self.query(method='ingredients', ingredients=['鸡胸肉', '西兰花'])
        self.assertEqual(result['results'][0]['recipe_id'], 'foodcom:1')
        self.assertEqual(result['results'][0]['matched_inventory_ingredients'], ['chicken breast', 'broccoli'])
        result = self.query(method='ingredients', ingredients=['chicken breast'])
        self.assertNotIn('foodcom:3', [r['recipe_id'] for r in result['results']])

    def test_query_syntax_is_literal_and_bad_inputs_fail_explicitly(self):
        self.query('chicken OR " ) DROP TABLE recipes; --')
        self.assertEqual(self.query()['indexed_population'], 5)
        for kwargs in [{'limit': 0}, {'limit': True}, {'method': 'semantic'}, {'max_minutes': float('nan')}, {'ingredients': 'chicken'}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.query(**kwargs)
        with self.assertRaises(ValueError): self.query('the and please')

    def test_manifest_mismatch_blocks_new_build_and_existing_file_is_retained(self):
        with self.assertRaises(FileExistsError):
            build_index(self.corpus, self.index, self.aliases, self.policy)
        with tempfile.TemporaryDirectory() as temp:
            corpus = fixture(Path(temp) / 'corpus')
            (corpus / 'analysis.json').write_text('{}')
            target = Path(temp) / 'broken.sqlite'
            with self.assertRaisesRegex(ValueError, 'manifest'):
                build_index(corpus, target, self.aliases, self.policy)
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
