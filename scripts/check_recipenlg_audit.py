"""Boundary checks for RecipeNLG source joins and yield extraction (offline)."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from meal_agent.recipenlg_audit import recipe_identity, explicit_servings, joined_servings, title_key, QuantityScreen, string_list


class EvidenceChecks(unittest.TestCase):
    def test_known_source_aliases_preserve_numeric_id(self):
        for url in ['www.food.com/recipe/chicken-12345', 'http://www.recipezaar.com/recipe/12345', 'https://www.geniuskitchen.com/recipe/chicken-12345']:
            self.assertEqual(recipe_identity(url), 'foodcom:12345')
        self.assertEqual(recipe_identity('https://www.allrecipes.com/recipe/12345/chicken/'), 'allrecipes:12345')

    def test_query_ids_are_not_collapsed_or_credentials_accepted(self):
        self.assertNotEqual(recipe_identity('www.cookbooks.com/Recipe-Details.aspx?id=12'), recipe_identity('www.cookbooks.com/Recipe-Details.aspx?id=13'))
        self.assertIsNone(recipe_identity('https://user:secret@food.com/recipe/123'))

    def test_batch_count_is_not_a_person_yield(self):
        for text in ['Makes 12 cookies.', 'Bake for 4 minutes.', 'Cut 4 chicken breasts.', 'Serves 4 to 6.', 'Serves 4-6.', 'Serves 4.0']:
            self.assertIsNone(explicit_servings([text])['servings'])

    def test_explicit_yields_and_conflicting_yields(self):
        self.assertEqual(explicit_servings(['Serves 4.'])['servings'], 4)
        self.assertEqual(explicit_servings(['Makes 4 servings.'])['servings'], 4)
        self.assertEqual(explicit_servings(['Yields 6 portions.'])['servings'], 6)
        self.assertTrue(explicit_servings(['Serves 4.', 'Serves 6.'])['conflict'])

    def test_id_without_title_agreement_does_not_supply_servings(self):
        evidence = {'foodcom:1':[(title_key('Chicken Soup'), 4, 'foodcom')]}
        self.assertIsNone(joined_servings('foodcom:1','Chicken Cake',evidence)['servings'])
        self.assertEqual(joined_servings('foodcom:1','Chicken Soup',evidence)['servings'],4)
        evidence['foodcom:1'].append((title_key('Chicken Soup'),6,'other'))
        self.assertIsNone(joined_servings('foodcom:1','Chicken Soup',evidence)['servings'])

    def test_nontext_ingredient_is_not_silently_accepted(self):
        self.assertIsNone(string_list("['chicken', 4]"))

    def test_quantity_clues_are_not_mass_and_oil_is_not_zero(self):
        parser = QuantityScreen(json.loads((ROOT/'config/allrecipes_audit_policy.json').read_text()), json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
        self.assertTrue(parser.recipe(['2 pounds chicken breast','salt to taste'])['core_explicit_units'])
        count = parser.recipe(['2 chicken breasts','salt to taste'])
        self.assertTrue(count['core_quantity_clues'])
        self.assertFalse(count['core_explicit_units'])
        self.assertTrue(parser.recipe(['2 pounds chicken breast','olive oil as needed'])['unknown_high_impact'])


if __name__ == '__main__':
    unittest.main()
