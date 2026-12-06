"""Audit gates must not fabricate units, identity or ingredient pairings."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
from meal_agent.calculability_audit import Auditor
from meal_agent.data_coverage import file_digest

POLICY = json.loads((ROOT / 'config/calculability_audit_policy.json').read_text())
FOODS = {'test_food': {'label': 'Chicken, breast, boneless, skinless, raw', 'aliases': ['chicken breast'], 'state': 'raw', 'fdc_id': 1}}


def source(**changes):
    return {'RecipeId': 1.0, 'Name': 'Test chicken', 'RecipeCategory': 'Chicken', 'RecipeIngredientParts': [FOODS['test_food']['label']],
        'RecipeIngredientQuantities': ['200 g'], 'RecipeServings': 2, 'RecipeInstructions': ['Cook the chicken.'], **changes}


class CalculabilityAuditTests(unittest.TestCase):
    def test_mass_units_and_fraction_parsing_are_explicit(self):
        a = Auditor(FOODS, POLICY)
        for quantity, grams in [('1 kg', '1000'), ('1 lb', '453.59237'), ('1 oz', '28.349523125'),
                ('1 1/2 g', '1.5'), ('1½ g', '1.5'), ('1⁄4 g', '0.25')]:
            with self.subTest(quantity=quantity): self.assertEqual(a.quantity(quantity)['grams'], grams)
        for quantity in ['1', '1 cup', '1 clove', '1 fl oz']:
            self.assertIsNone(a.quantity(quantity)['grams'])
        for quantity in ['1-2 g', '1 or 2 g', 'to taste', '1/0 g', '0 g', '-1 g', 'NaN g', '1 (14 oz) can']:
            self.assertEqual(a.quantity(quantity)['kind'], 'unresolved')

    def test_standardization_candidate_is_never_activated(self):
        original = source(); before = copy.deepcopy(original)
        row = Auditor(FOODS, POLICY).classify(original)
        self.assertEqual(row['status'], 'standardization_candidate')
        self.assertFalse(row['precise_calculation_ready'])
        self.assertEqual(original, before)

    def test_unitless_volume_count_and_generic_profile_need_review(self):
        for change, reason in [({'RecipeIngredientQuantities': ['200']}, 'quantity_unit_missing'),
                ({'RecipeIngredientQuantities': ['1 cup']}, 'volume_requires_food_specific_mass'),
                ({'RecipeIngredientQuantities': ['1 piece']}, 'count_requires_edible_mass'),
                ({'RecipeIngredientParts': ['chicken breast']}, 'food_profile_not_exact')]:
            with self.subTest(change=change):
                row = Auditor(FOODS, POLICY).classify(source(**change))
                self.assertEqual(row['status'], 'needs_source_review'); self.assertIn(reason, row['reason_codes'])

    def test_missing_misaligned_or_invalid_fields_are_not_silently_repaired(self):
        for change, reason in [({'RecipeIngredientParts': ['chicken', 'salt']}, 'ingredient_quantity_count_mismatch'),
                ({'RecipeIngredientParts': ['']}, 'blank_ingredient'),
                ({'RecipeIngredientQuantities': [None]}, 'missing_quantity'),
                ({'RecipeIngredientQuantities': ['1-2 g']}, 'unresolved_quantity'),
                ({'RecipeServings': 0}, 'invalid_servings'), ({'RecipeInstructions': []}, 'missing_instructions')]:
            row = Auditor(FOODS, POLICY).classify(source(**change))
            self.assertEqual(row['status'], 'not_supported_by_current_rules'); self.assertIn(reason, row['reason_codes'])
        row = Auditor(FOODS, POLICY).classify(source(RecipeIngredientParts=['chicken', 'salt'], RecipeIngredientQuantities=['200']))
        self.assertEqual(row['primary_reason'], 'ingredient_quantity_count_mismatch')
        self.assertIn('quantity_unit_missing', row['reason_codes'])

    def test_sampling_is_order_independent_and_reasons_are_overlapping(self):
        forward = Auditor(FOODS, POLICY); backward = Auditor(FOODS, POLICY)
        records = [source(RecipeId=i, RecipeIngredientQuantities=['200']) for i in range(1, 61)]
        for record in records: forward.classify(record)
        for record in reversed(records): backward.classify(record)
        left, right = forward.report(), backward.report()
        self.assertEqual(left['samples'], right['samples'])
        self.assertEqual(left['statuses'], right['statuses'])
        self.assertEqual(sum(left['statuses'].values()), 60)
        self.assertEqual(len(left['samples']['status:needs_source_review']), POLICY['samples_per_status'])
        again = Auditor(FOODS, POLICY)
        for record in records: again.classify(record)
        self.assertEqual(left['canonical_record_stream_sha256'], again.report()['canonical_record_stream_sha256'])

    def test_retained_raw_join_and_manifest_guard(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from audit_calculability import run
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root / 'data/verified').mkdir(parents=True)
            for name in ['western_catalog.json', 'meal_prep_library.json']:
                (root / 'data/verified' / name).write_text('{}')
            (root / 'src/meal_agent').mkdir(parents=True)
            for name in ['calculability_audit.py', 'data_prep.py']: (root / 'src/meal_agent' / name).write_text('# fixture')
            (root / 'requirements-data.txt').write_text('pyarrow==17.0.0')
            raw = root / 'raw.parquet'; corpus = root / 'corpus'; (corpus / 'clean').mkdir(parents=True)
            pq.write_table(pa.Table.from_pylist([source(), source(RecipeId=2)]), raw)
            clean = corpus / 'clean/recipes_clean.parquet'
            pq.write_table(pa.Table.from_pylist([{'source_recipe_id': 1, 'lunch_candidate': True}]), clean)
            (corpus / 'manifest.json').write_text(json.dumps({'output_sha256': {'clean/recipes_clean.parquet': file_digest(clean)},
                'input_fingerprints': {'data/raw/recipes.parquet': file_digest(raw)}}))
            policy = root / 'policy.json'; policy.write_text(json.dumps(POLICY))
            with patch('audit_calculability.load_active_catalog', return_value={'foods': FOODS, 'catalog_sha256': 'fixture'}):
                first = run(raw, corpus, root / 'data/processed/m5-data/one', policy, root, batch_size=1)
                second = run(raw, corpus, root / 'data/processed/m5-data/two', policy, root, batch_size=2)
                self.assertEqual(first['statuses']['standardization_candidate'], 1)
                self.assertEqual(first['raw_rows_outside_retained_corpus'], 1)
                self.assertEqual(first['canonical_record_stream_sha256'], second['canonical_record_stream_sha256'])
                raw.write_bytes(b'changed source')
                with self.assertRaisesRegex(ValueError, 'Raw source differs'):
                    run(raw, corpus, root / 'data/processed/m5-data/invalid', policy, root)
                self.assertFalse((root / 'data/processed/m5-data/invalid').exists())

if __name__ == '__main__': unittest.main()
