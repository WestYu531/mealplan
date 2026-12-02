"""Regressions for misleading population summaries, missingness and EDA samples."""
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
from meal_agent.corpus_analysis import missing_raw, distribution, correlations, analyze_clean, raw_profile, write_source_provenance
from meal_agent.data_prep import SOURCE_COLUMNS, load_rules, normalize_recipe
from prepare_recipes import make_schema


class CorpusAnalysisTests(unittest.TestCase):
    def test_zero_is_observed_and_blank_or_nonfinite_is_missing(self):
        self.assertFalse(missing_raw(0))
        self.assertFalse(missing_raw(0.0))
        for value in [None, '', '  ', [], [None, ''], math.nan, math.inf]:
            self.assertTrue(missing_raw(value), repr(value))
        self.assertFalse(missing_raw(['salt']))

    def test_distribution_excludes_nonfinite_and_reports_all_histogram_rows(self):
        result = distribution([0, 5, 10, 100, math.nan, math.inf], [0, 10, 30])
        self.assertEqual(result['finite_n'], 4)
        self.assertEqual(result['median'], 7.5)
        self.assertEqual(sum(x['count'] for x in result['histogram']), 4)
        self.assertEqual(result['histogram'][2]['count'], 1)  # 10 belongs to [10,30).
        self.assertIsNone(distribution([math.nan])['median'])

    def test_pairwise_missingness_keeps_observation_alignment(self):
        result = correlations({'a': [1, 2, 3, 4, math.nan], 'b': [2, math.nan, 6, 8, 10], 'constant': [1] * 5})
        pair = next(r for r in result if r['left'] == 'a' and r['right'] == 'b')
        self.assertEqual(pair['paired_n'], 3)
        self.assertAlmostEqual(pair['pearson_r'], 1)
        self.assertTrue(all(r['pearson_r'] is None for r in result if r['right'] == 'constant'))
        with self.assertRaises(ValueError):
            correlations({'a': [1, 2], 'b': [1]})

    def test_authorship_is_retained_and_duplicate_ids_are_explicit(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        rows = [
            {'RecipeId': 1.0, 'Name': 'Recipe A', 'AuthorId': 10.0, 'AuthorName': 'Author A', 'DatePublished': '2020-01-01'},
            {'RecipeId': 1.0, 'Name': 'Recipe B', 'AuthorId': 11.0, 'AuthorName': 'Author B', 'DatePublished': None},
        ]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pq.write_table(pa.Table.from_pylist(rows), root / 'raw.parquet')
            result = write_source_provenance(root / 'raw.parquet', root / 'authors.parquet')
            saved = pq.read_table(root / 'authors.parquet').to_pylist()
        self.assertEqual(result['rows'], 2)
        self.assertEqual(result['duplicate_source_ids'], 1)
        self.assertEqual([r['author_name'] for r in saved], ['Author A', 'Author B'])
        self.assertEqual([r['raw_row_index'] for r in saved], [0, 1])
        self.assertEqual(result['publication_date_missing'], 1)

    def test_raw_and_retained_populations_and_manual_status_stay_distinct(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        policy = json.loads((ROOT / 'config/corpus_analysis_policy.json').read_text())
        aliases, rules = load_rules(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/data_policy.json')
        raw = [{key: None for key in SOURCE_COLUMNS} for _ in range(3)]
        for i, row in enumerate(raw):
            row.update(RecipeId=i + 1, Name='Recipe ' + str(i), RecipeCategory='Chicken' if i < 2 else 'Dessert',
                RecipeIngredientParts=['chicken', 'salt', 'salt'], RecipeInstructions=['Cook carefully.'],
                RecipeIngredientQuantities=['1'], TotalTime='PT30M', PrepTime='PT10M', CookTime='PT20M',
                Calories=0.0, ProteinContent=10.0, FatContent=3.0, CarbohydrateContent=0.0)
        records = [normalize_recipe(row, aliases, rules)[0] for row in raw]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            pq.write_table(pa.Table.from_pylist(raw), path / 'raw.parquet')
            pq.write_table(pa.Table.from_pylist(records, schema=make_schema(pa)), path / 'clean.parquet')
            original = raw_profile(path / 'raw.parquet')
            result = analyze_clean(path / 'clean.parquet', policy)
        self.assertEqual(original['missing_by_field']['RecipeServings']['count'], 3)
        self.assertEqual(original['missing_by_field']['Calories']['count'], 0)
        self.assertEqual(result['tier_counts'], {'lunch_candidate': 2, 'other_retrieval': 1})
        # Recipe frequency must not double count repeated salt within a recipe.
        self.assertEqual(dict(result['top_ingredients_by_recipe_frequency'])['salt'], 3)
        self.assertEqual(result['quality_flags']['quantity_ingredient_count_mismatch'], 3)
        for samples in result['review_samples'].values():
            self.assertTrue(all(r['manual_review']['status'] == 'not_reviewed' for r in samples))
        self.assertEqual(result['time_consistency_flags'].get('total_less_than_prep_or_cook', 0), 0)


if __name__ == '__main__':
    unittest.main()
