"""M5 regressions for misleading coverage counts and unsafe candidate promotion."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from prep_fixture import fixture
from meal_agent.data_coverage import build_coverage, candidate_match, screen_mother
from meal_agent.meal_prep_data import library_digest


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.library, _ = fixture()
        cls.policy = json.loads((ROOT / 'config/m5_coverage_policy.json').read_text())
        cls.report = build_coverage(cls.catalog, cls.library, cls.policy)

    def test_prep_counts_exclude_pending_cod_and_unsupported_components(self):
        report = self.report
        self.assertEqual(report['counts']['mains'], 34)
        self.assertEqual(report['counts']['prep_mains'], 15)
        cod = next(r for r in report['foods'] if r['food_id'] == 'cod')
        self.assertEqual(cod['direct_main_count'], 3)
        self.assertEqual(cod['prep_direct_main_count'], 0)
        self.assertEqual(cod['prep_complete_lunch_main_count'], 0)
        self.assertTrue(any(g['id'] == 'cod' and g['kind'] == 'exact_food_no_prep_main' for g in report['gaps']))

    def test_combinations_are_not_counted_as_distinct_recipes(self):
        base = self.report['scenarios'][0]
        self.assertEqual(base['ordinary_main_count'], 34)
        self.assertGreater(base['ordinary_combination_count'], base['ordinary_main_count'])
        self.assertEqual(base['ordinary_main_count'], len(base['ordinary_main_ids']))
        self.assertEqual(base['prep_component_eligible_main_count'], 15)

    def test_exclusion_applies_to_entire_lunch_not_just_main(self):
        # B01 contains yogurt in the fixture; excludes all milk-derived inputs.
        scenario = next(s for s in self.report['scenarios'] if s['id'] == 'no_milk_ingredients')
        self.assertNotIn('western:B01', scenario['ordinary_main_ids'])
        self.assertLess(scenario['ordinary_main_count'], 34)
        self.assertTrue(scenario['request']['excluded'])

    def test_dictionary_probe_does_not_silently_map_chicken_legs(self):
        row = next(r for r in self.report['input_probes'] if r['input'] == 'chicken legs')
        self.assertEqual(row['status'], 'unknown')
        self.assertNotIn('food_id', row)
        chicken = next(r for r in self.report['input_probes'] if r['input'] == 'chicken')
        self.assertEqual(chicken['status'], 'clarification_required')

    def test_audit_does_not_mutate_live_inputs(self):
        before = json.dumps([self.catalog, self.library], sort_keys=True)
        build_coverage(self.catalog, self.library, self.policy)
        self.assertEqual(before, json.dumps([self.catalog, self.library], sort_keys=True))

    def test_stale_review_binding_blocks_report_instead_of_counting(self):
        library = copy.deepcopy(self.library)
        library['reviews'][0]['formulation_sha256'] = '0' * 64
        library['library_sha256'] = library_digest(library)
        with self.assertRaisesRegex(ValueError, 'formulation changed'):
            build_coverage(self.catalog, library, self.policy)

    def test_discovery_requires_ingredient_evidence_and_excludes_turkey(self):
        buckets = {'cod': ['cod'], 'egg_main': ['frittata']}
        row = {'Name': 'Cod skillet', 'RecipeIngredientParts': ['chicken', 'oil', 'salt'], 'RecipeInstructions': ['Cook.']}
        self.assertEqual(candidate_match(row, buckets), [])
        row.update(Name='Cod and turkey skillet', RecipeIngredientParts=['cod', 'turkey', 'salt'])
        self.assertEqual(candidate_match(row, buckets), [])
        row.update(Name='Teriyaki Cod', RecipeIngredientParts=['cod', 'soy sauce', 'oil'])
        self.assertEqual(candidate_match(row, buckets), [])
        row.update(Name='Egg frittata', RecipeIngredientParts=['eggs', 'spinach', 'oil'])
        self.assertEqual(candidate_match(row, buckets), ['egg_main'])

    def test_nested_parquet_schema_dedup_limits_and_no_production_promotion(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        rows = [{'RecipeId': i, 'Name': 'Simple cod', 'RecipeIngredientParts': ['cod', 'oil', 'salt'],
            'RecipeServings': 2.0, 'RecipeInstructions': ['Cook.'], 'TotalTime': 'PT20M'} for i in [1, 1, 2, 3]]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'recipes.parquet'
            pq.write_table(pa.Table.from_pylist(rows), path)
            policy = {**self.policy, 'discovery_buckets': {'cod': ['cod']}, 'candidate_limit_per_bucket': 1}
            result = screen_mother(path, policy, {2})
        self.assertEqual(result['raw_population'], 4)
        self.assertEqual(result['candidate_counts']['cod'], 2)
        self.assertEqual(len(result['shortlist']['cod']), 1)
        row = result['shortlist']['cod'][0]
        self.assertFalse(row['production_ready'])
        self.assertFalse(row['exact_food_mapping_confirmed'])
        self.assertEqual(row['source_url_status'], 'constructed_not_verified')


if __name__ == '__main__':
    unittest.main()
