"""Audit must not turn incomplete source metadata into certified food data."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.data_audit import exact_servings, extract_source, parse_ingredient, recipe_objects


class DataAuditTests(unittest.TestCase):
    def test_explicit_mass_and_mixed_fraction(self):
        self.assertEqual(parse_ingredient("1 1/2 kg raw carrots")["grams"], "1500")
        self.assertEqual(parse_ingredient("100 grams chicken")["grams"], "100")
        self.assertEqual(parse_ingredient("1 lb beef")["grams"], "45359237/100000")

    def test_volume_count_packages_and_qualifiers_never_become_grams(self):
        for text in ["1 cup rice", "2 chicken breasts", "1 (14 ounce) can beans", "1/2-1 teaspoon salt", "4 -5 potatoes", "salt to taste", "100 g chicken or tofu", "100 g salt, to taste", "100 g flour, plus extra", "1 fluid ounce milk", "0 g rice", "1/0 kg rice", "1½ kg potatoes", "1 ½ kg potatoes"]:
            with self.subTest(text=text):
                self.assertIsNone(parse_ingredient(text)["grams"])
        self.assertEqual(parse_ingredient("1/2 cup rice")["kind"], "volume")

    def test_serving_ranges_and_non_serving_yields_stay_unknown(self):
        self.assertEqual(exact_servings("4 serving(s)"), "4")
        self.assertEqual(exact_servings(["4 servings", "4"]), "4")
        self.assertEqual(exact_servings("3 Cups, 6 serving(s)"), "6")
        for value in ["3-4 serving(s)", "2 cups", "1 loaf", "", None, "0 servings", ["4", "6 servings"], ["4", "4-6 servings"], "2 Cups, 6-8 serving(s)"]:
            with self.subTest(value=value):
                self.assertIsNone(exact_servings(value))

    def page(self, **changes):
        recipe = {"@type": "Recipe", "name": "Chicken Rice", "recipeIngredient": ["150 g raw chicken", "1 cup dry rice"], "recipeYield": "2 servings", "recipeInstructions": [{"text": "Cook."}]}
        recipe.update(changes)
        return '<script type="application/ld+json">' + json.dumps({"@graph": [recipe]}) + '</script>'

    def test_recovery_does_not_zip_lists_or_approve_nutrition(self):
        record = {"title": "Chicken Rice", "source_recipe_id": 123, "ingredient_names": ["chicken"]}
        result = extract_source(self.page(), record, "https://www.food.com/recipe/chicken-rice-123")
        self.assertEqual(result["status"], "source_ingredient_lines_recovered")
        self.assertTrue(result["ingredient_count_changed"])
        self.assertEqual(len(result["ingredient_lines"]), 2)
        self.assertFalse(result["all_lines_explicit_mass"])
        self.assertFalse(result["precise_calculation_ready"])
        self.assertEqual(result["human_review_status"], "not_reviewed")

    def test_wrong_recipe_or_title_not_accepted(self):
        record = {"title": "Chicken Rice", "source_recipe_id": 123, "ingredient_names": []}
        self.assertEqual(extract_source(self.page(), record, "https://www.food.com/recipe/rice-1234")["status"], "identity_mismatch")
        self.assertEqual(extract_source(self.page(name="Other recipe"), record, "https://www.food.com/recipe/rice-123")["status"], "title_or_recipe_node_needs_review")

    def test_graph_array_and_malformed_scripts(self):
        self.assertEqual(len(recipe_objects(self.page())), 1)
        self.assertEqual(recipe_objects('<script type="application/ld+json">not JSON</script>'), [])
        self.assertEqual(recipe_objects('<script type="application/ld+json">[{"@type":["Recipe"],"name":"A"}]</script>')[0]["name"], "A")


if __name__ == "__main__":
    unittest.main()
