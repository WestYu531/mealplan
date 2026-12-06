"""Regression checks for release screening, without model calls."""
import copy, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from meal_agent.planning_release_audit import blockers, exact_composition_key

class Tests(unittest.TestCase):
    def record(self, title='Chicken casserole'):
        return dict(title=title, source_url='https://example.org/recipe/1', ingredients_original=['100 g chicken'], instructions_original=['Cook the chicken until fully cooked and serve.'], normalized_ingredients=[])
    def test_scope(self):
        for title in ['Zucchini Bread', 'French Dressing', 'Chocolate Cake']:
            self.assertTrue(blockers(self.record(title)), title)
        self.assertEqual(blockers(self.record('Chicken with tomato sauce')), [])
    def test_package_mass_is_not_drained_mass(self):
        r = self.record(); r['normalized_ingredients'] = [dict(kind='package_mass', food_text='canned beets', bulk_source_constrained_reference=dict(status='reference_nutrition_estimate_available', reference_description='Beets, canned, drained solids'))]
        self.assertIn('package_total_mass_with_drained_solids_profile', blockers(r))
    def test_inherited_count_state_is_checked(self):
        r = self.record(); r['normalized_ingredients'] = [dict(kind='count', food_text='cooked chicken breasts', nutrition_estimate_from_count={'energy_kcal':'10'}, count_standard_estimate={'reference_description':'Chicken breast, raw'})]
        self.assertIn('cooked_input_with_raw_reference', blockers(r))
    def test_source_is_immutable(self):
        r = self.record(); before = copy.deepcopy(r); blockers(r); exact_composition_key(r); self.assertEqual(r, before)
    def test_title_and_url_do_not_defeat_dedup(self):
        a = self.record(); b = copy.deepcopy(a); b.update(title='Another title',source_url='https://example.org/recipe/2'); self.assertEqual(exact_composition_key(a), exact_composition_key(b))
if __name__ == '__main__': unittest.main()
