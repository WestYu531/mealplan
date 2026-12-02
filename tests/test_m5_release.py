"""M5 source binding, truthful screening, paired publication and saved-plan retention."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from prep_fixture import fixture, seeded_plan, write_fixture
from meal_agent.catalog_expansion import digest, source_evidence
from meal_agent.m5_release import build_release, publish_release
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep import validate_prep_plan
from meal_agent.storage import save_session


def release_inputs():
    base, library, request = fixture()
    spec = json.loads((ROOT / 'config/m5_data_release_v1/release.json').read_text())
    spec['base_catalog_sha256'] = base['catalog_sha256']
    spec['base_library_sha256'] = library['library_sha256']
    snapshots = {}
    for source in spec['sources']:
        record = {'status': 'source_ingredient_lines_recovered', 'source_recipe_id': source['source_recipe_id'],
            'source_title': source['title'], 'final_url': source['url'], 'ingredient_lines': ['Synthetic ingredients'],
            'yield_raw': 'Synthetic unconverted yield', 'instructions_source': ['Synthetic source method']}
        source['evidence_sha256'] = digest(source_evidence(record))
        snapshots[source['key']] = record
    for decision in spec['existing_prep_reviews']:
        original = next(r for r in base['recipes'] if r['id'] == decision['id'])
        decision['source_snapshot_sha256'] = original['reference']['sha256']
    originals = {r['source_key']: 'Synthetic source fixture: ' + r['source_key'] for r in spec['existing_prep_reviews']}
    return base, library, spec, snapshots, originals, request


class M5ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.base, self.library, self.spec, self.snapshots, self.originals, self.request = release_inputs()

    def build(self):
        return build_release(self.base, self.library, self.spec, self.snapshots, self.originals)

    def test_additions_preserve_every_original_recipe_and_food_profile(self):
        original = copy.deepcopy(self.base)
        catalog, library = self.build()
        self.assertEqual(self.base, original)
        self.assertEqual(catalog['recipes'][:48], self.base['recipes'])
        self.assertEqual(catalog['foods'], self.base['foods'])
        self.assertEqual(len(catalog['recipes']), 50)
        self.assertEqual(sum(r['role'] == 'protein_dish' and r['eligible_for_m4'] for r in library['reviews']), 22)
        self.assertTrue(all(r['kitchen_tested'] is False for r in library['reviews']))
        self.assertEqual(library['guidance'], self.library['guidance'])

    def test_changed_source_method_or_wrong_recipe_identity_blocks_build(self):
        key = self.spec['sources'][0]['key']
        self.snapshots[key]['instructions_source'] = ['Changed source instructions']
        with self.assertRaisesRegex(ValueError, 'source identity'):
            self.build()

    def test_stale_existing_review_cannot_promote_a_changed_formulation(self):
        self.spec['existing_prep_reviews'][0]['formulation_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'unchanged recipe'):
            self.build()

    def test_original_snapshot_mismatch_blocks_prep_promotion(self):
        self.originals[self.spec['existing_prep_reviews'][0]['source_key']] += ' changed'
        with self.assertRaisesRegex(ValueError, 'unchanged recipe'):
            self.build()

    def test_unknown_food_and_undisclosed_quantities_are_not_filled(self):
        self.spec['recipes'][0]['ingredients']['unknown_lamb_mix'] = '20'
        with self.assertRaisesRegex(ValueError, 'unknown food'):
            self.build()

    def test_new_review_must_bind_exact_authored_method(self):
        self.spec['recipes'][0]['steps'].append('An unreviewed new step.')
        with self.assertRaisesRegex(ValueError, 'stale M5'):
            self.build()

    def test_coated_cod_remains_pending_and_quality_limits_are_explicit(self):
        _, library = self.build()
        reviews = {r['id']: r for r in library['reviews']}
        self.assertFalse(reviews['western:F06']['eligible_for_m4'])
        self.assertIn('Potato texture', reviews['western:L02']['reason'])
        self.assertEqual(reviews['western:S04']['required_equipment'], ['hob', 'grill_pan'])
        self.assertEqual(reviews['western:M502']['freezer_quality'], 'not_kitchen_tested')

    def test_paired_publication_failure_restores_original_bytes(self):
        catalog, library = self.build()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_fixture(root, self.base, self.library)
            paths = [root / 'data/verified' / name for name in ['western_catalog.json', 'meal_prep_library.json']]
            before = [p.read_bytes() for p in paths]
            def fail_second(path, value):
                if Path(path) == paths[1]:
                    raise OSError('Injected publication failure')
                return save_session(path, value)
            with patch('meal_agent.m5_release.save_session', side_effect=fail_second):
                with self.assertRaises(OSError):
                    publish_release(root, catalog, library, self.spec)
            self.assertEqual([p.read_bytes() for p in paths], before)

    def test_saved_plan_restores_old_catalog_and_prep_library_after_activation(self):
        catalog, library = self.build()
        old_plan = seeded_plan(self.base, self.library, self.request)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_fixture(root, self.base, self.library)
            publish_release(root, catalog, library, self.spec)
            active_catalog, active_library = load_prep_library(root)
            self.assertEqual(active_catalog, catalog)
            self.assertEqual(active_library, library)
            restored_catalog, restored_library = load_prep_library(root, old_plan)
            self.assertEqual(restored_catalog, self.base)
            self.assertEqual(restored_library, self.library)
            validate_prep_plan(old_plan, restored_catalog, restored_library)


if __name__ == '__main__':
    unittest.main()
