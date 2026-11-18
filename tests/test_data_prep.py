"""Check the data boundaries that affect downstream planning correctness."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.data_prep import duration_minutes, load_rules, normalize_ingredient, normalize_recipe


class RecipeDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aliases, cls.policy = load_rules(ROOT / "config/ingredient_aliases.json", ROOT / "config/data_policy.json")

    def row(self, **changes):
        row = {"RecipeId": 101.0, "Name": "Tomato Chicken", "Description": "Lunch", "RecipeCategory": "Chicken", "Keywords": ["Lunch/Snacks"], "RecipeIngredientParts": ["chicken breast", "tomatoes"], "RecipeIngredientQuantities": ["1", "2"], "RecipeInstructions": ["Cook chicken.", "Add tomatoes."], "RecipeServings": 2, "TotalTime": "PT30M", "Calories": 300, "ProteinContent": 25, "FatContent": 10, "CarbohydrateContent": 20}
        return row | changes

    def normalize(self, **changes):
        return normalize_recipe(self.row(**changes), self.aliases, self.policy)

    def test_missing_or_misaligned_quantities_are_not_repaired(self):
        record, _ = self.normalize(RecipeIngredientQuantities=["100", None, "3"])
        self.assertEqual(record["ingredient_quantities_raw"], ["100", None, "3"])
        self.assertIn("quantity_ingredient_count_mismatch", record["quality_flags"])
        self.assertIn("quantity_value_missing", record["quality_flags"])
        self.assertFalse(record["precise_calculation_ready"])

    def test_complete_numeric_quantities_do_not_imply_known_units(self):
        record, _ = self.normalize()
        self.assertIn("quantity_units_not_available", record["quality_flags"])
        self.assertFalse(record["precise_calculation_ready"])

    def test_nutrition_is_not_divided_by_servings(self):
        record, _ = self.normalize()
        self.assertEqual(record["calories_kcal_source"], 300)
        self.assertEqual(record["servings"], 2)
        self.assertIn("unverified", record["nutrition_basis"])

    def test_missing_and_invalid_values_remain_unknown(self):
        record, _ = self.normalize(RecipeServings=0, ProteinContent=float("nan"), Calories=-1, TotalTime="unknown")
        self.assertIsNone(record["servings"])
        self.assertIsNone(record["protein_g_source"])
        self.assertIsNone(record["calories_kcal_source"])
        self.assertIsNone(record["total_minutes"])

    def test_non_food_is_removed_but_dessert_is_only_excluded_from_lunch(self):
        self.assertEqual(self.normalize(RecipeCategory="Household Cleaner")[1], "non_food_category")
        record, reason = self.normalize(RecipeCategory="Dessert")
        self.assertIsNone(reason)
        self.assertFalse(record["lunch_candidate"])
        self.assertIn("dessert", record["lunch_exclusion_labels"])

    def test_savory_pie_is_not_mistaken_for_sweet_pie(self):
        record, _ = self.normalize(RecipeCategory="Savory Pies", Keywords=["Meat"])
        self.assertTrue(record["lunch_candidate"])

    def test_nonempty_source_is_required(self):
        for changes, reason in [({"Name": " "}, "missing_title"), ({"RecipeIngredientParts": [None, " "]}, "missing_ingredients"), ({"RecipeInstructions": []}, "missing_instructions"), ({"RecipeId": 1.5}, "invalid_recipe_id")]:
            with self.subTest(changes=changes):
                self.assertEqual(self.normalize(**changes)[1], reason)

    def test_aliases_do_not_erase_preparation_or_substitution(self):
        self.assertEqual(normalize_ingredient(" Scallions ", self.aliases), "green onion")
        self.assertEqual(normalize_ingredient("tomatoes", self.aliases), "tomato")
        self.assertNotEqual(normalize_ingredient("raw rice", self.aliases), normalize_ingredient("cooked rice", self.aliases))
        self.assertNotEqual(normalize_ingredient("egg substitute", self.aliases), normalize_ingredient("eggs", self.aliases))

    def test_fingerprint_preserves_different_portions_and_quantities(self):
        a, _ = self.normalize()
        b, _ = self.normalize(RecipeIngredientQuantities=["2", "2"])
        c, _ = self.normalize(Name="Another title")
        self.assertNotEqual(a["content_fingerprint"], b["content_fingerprint"])
        self.assertEqual(a["content_fingerprint"], c["content_fingerprint"])

    def test_source_link_is_not_claimed_to_be_verified(self):
        record, _ = self.normalize()
        self.assertEqual(record["source_url_status"], "constructed_from_id_not_checked")

    def test_durations_include_waiting_and_unknown_is_not_zero(self):
        self.assertEqual(duration_minutes("PT4H25M"), 265)
        self.assertEqual(duration_minutes("P1DT2H"), 1560)
        self.assertEqual(duration_minutes("PT90S"), 1.5)
        self.assertIsNone(duration_minutes(None))
        self.assertIsNone(duration_minutes("P"))


if __name__ == "__main__":
    unittest.main()
