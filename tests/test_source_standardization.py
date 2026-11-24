"""Independent weight oracles and rejection boundaries for source estimates."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.source_standardization import (build_aliases, classify_role,
    nutrient_profile, standardize_line, standardize_recipe)


def food(description, portions=None, missing_protein=False):
    values = [(1008, 200, "kcal"), (1003, 10, "g"), (1004, 5, "g"), (1005, 20, "g")]
    return {"description": description, "foodPortions": portions or [],
            "foodNutrients": [{"nutrient": {"id": k, "unitName": u}, "amount": v}
                              for k, v, u in values if not (k == 1003 and missing_protein)]}


def portion(identifier, modifier, grams, amount=1):
    return {"id": identifier, "modifier": modifier, "gramWeight": grams, "amount": amount}


class SourceStandardizationTests(unittest.TestCase):
    def setUp(self):
        self.foods = {
            ("test", 1): food("Oil, olive", [portion(11, "tablespoon", 13.5)]),
            ("test", 2): food("Garlic, raw", [portion(21, "clove", 3), portion(22, "cloves", 9, 3)]),
            ("test", 3): food("Onions, raw", [portion(31, "medium", 110)]),
            ("test", 4): food("Carrots, raw", [portion(41, "cup, chopped", 128)]),
            ("test", 5): food("Spices, cinnamon, ground", [portion(51, "tsp", 2.6)]),
        }
        data = [(1, ["olive oil"], "as_sold"), (2, ["garlic"], "raw"), (3, ["onion", "onions"], "raw"),
                (4, ["carrot", "carrots"], "raw"), (5, ["ground cinnamon"], "dry")]
        self.rules = [{"source": "test", "fdc_id": k, "expected_description": self.foods[("test", k)]["description"], "aliases": names, "state": state} for k, names, state in data]
        self.aliases = build_aliases(self.rules, self.foods)

    def line(self, text):
        return standardize_line(text, self.aliases, self.foods)

    def test_food_specific_portion_and_independent_nutrition_oracle(self):
        result = self.line("2 tablespoons olive oil")
        self.assertEqual(result["grams_estimate"], "27")
        self.assertEqual(result["nutrition_estimate"]["energy_kcal"], "54")
        self.assertEqual(result["conversion_evidence"]["portion_id"], 11)
        self.assertFalse(result["production_ready"])

    def test_duplicate_agreeing_portions_are_usable_but_conflicts_are_not(self):
        self.assertEqual(self.line("2 garlic cloves, minced")["grams_estimate"], "6")
        self.foods[("test", 2)]["foodPortions"][1]["gramWeight"] = 12
        self.assertIsNone(self.line("2 garlic cloves")["grams_estimate"])

    def test_unspecified_size_is_not_medium(self):
        self.assertIsNone(self.line("1 onion")["grams_estimate"])
        self.assertEqual(self.line("1 medium onion, chopped")["grams_estimate"], "110")

    def test_preparation_must_match_portion(self):
        self.assertEqual(self.line("1 cup chopped carrots")["grams_estimate"], "128")
        self.assertIsNone(self.line("1 cup diced carrots")["grams_estimate"])
        self.assertEqual(self.line("1 teaspoon ground cinnamon")["grams_estimate"], "2.6")

    def test_mass_conversion_is_independent_of_density(self):
        self.assertEqual(self.line("1 lb carrots")["grams_estimate"], "453.59237")
        self.assertEqual(self.line("1/2 kg carrots")["grams_estimate"], "500")

    def test_states_alternatives_and_qualifiers_block(self):
        for text in ["100 g carrots, cooked", "100 g carrots, frozen", "100 g carrots, canned", "100 g carrots or onions", "100 g carrots (optional)", "100 g carrots, plus more", "100 g carrots, to taste"]:
            with self.subTest(text=text):
                self.assertIsNone(self.line(text)["grams_estimate"])

    def test_no_fuzzy_food_oil_or_brand_substitution(self):
        for text in ["1 tablespoon vegetable oil", "1 teaspoon Dijon mustard", "100 g cooked carrots", "1 cup baby carrots"]:
            with self.subTest(text=text):
                self.assertEqual(self.line(text)["status"], "unresolved")

    def test_missing_macro_not_zero_filled(self):
        self.foods[("test", 4)] = food("Carrots, raw", missing_protein=True)
        result = self.line("100 g carrots")
        self.assertIn("source_macros_missing", result["blockers"])
        self.assertNotIn("protein_g", result["per_100g"])
        self.assertIsNone(result["nutrition_estimate"])

    def test_source_identity_and_alias_conflicts_raise(self):
        rules = copy.deepcopy(self.rules)
        rules[0]["expected_description"] = "Other food"
        with self.assertRaises(ValueError):
            build_aliases(rules, self.foods)
        rules = copy.deepcopy(self.rules)
        rules[0]["aliases"].append("garlic")
        with self.assertRaises(ValueError):
            build_aliases(rules, self.foods)

    def test_partial_recipe_has_no_complete_nutrition_or_promotion(self):
        source = {"ingredient_lines": ["100 g carrots", "salt to taste"], "final_url": "https://example.org/recipe/1",
                  "checked_at_utc": "2026-11-23", "page_sha256": "a", "exact_servings": "2"}
        recipe = standardize_recipe({"recipe_id": "1", "title": "Carrot Soup", "source": source}, self.aliases, self.foods)
        self.assertEqual(recipe["resolved_ingredients"], 1)
        self.assertIsNone(recipe["recipe_nutrition"])
        self.assertFalse(recipe["production_ready"])
        source["ingredient_lines"] = ["100 g carrots"]
        recipe = standardize_recipe({"recipe_id": "2", "title": "Lamb and Lentil Soup", "source": source}, self.aliases, self.foods)
        self.assertIn("lentil", recipe["title_ingredient_review_hints"])
        self.assertIn("lamb", recipe["title_ingredient_review_hints"])
        self.assertIsNone(recipe["recipe_nutrition"])

    def test_non_lunch_review_gate_does_not_exclude_main_with_sauce(self):
        self.assertEqual(classify_role("Chocolate Mint Whipped Cream"), "component_or_non_lunch_needs_review")
        self.assertEqual(classify_role("Pork Loin in a Garlic Chili Sauce"), "meal_candidate_needs_review")


if __name__ == "__main__":
    unittest.main()
