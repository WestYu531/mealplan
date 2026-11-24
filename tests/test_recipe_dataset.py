"""Independent arithmetic oracles and gates for the 40-recipe fixture release."""
import copy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.recipe_dataset import (QUOTA, calculate_nutrition, compile_dataset,
                                      content_digest, inventory_balance, numeric)


class RecipeDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = ROOT / "config/test_recipes_v1"
        cls.spec_template = json.loads((directory / "recipes.json").read_text())
        cls.food_template = json.loads((directory / "foods.json").read_text())
        cls.source_template = json.loads((directory / "sources.json").read_text())
        cls.quantity_cases = json.loads((directory / "quantity_cases.json").read_text())["cases"]

    def setUp(self):
        self.spec = copy.deepcopy(self.spec_template)
        self.food_specs = copy.deepcopy(self.food_template)
        self.source_specs = copy.deepcopy(self.source_template)
        self.references = {}
        for entry in self.food_specs.values():
            self.references[(entry["source"], entry["fdc_id"])] = {
                "description": entry["expected_description"],
                "foodNutrients": [{"nutrient": {"id": k, "unitName": unit}, "amount": value}
                                  for k, unit, value in [(1008, "kcal", 200), (1003, "g", 10), (1004, "g", 5), (1005, "g", 20)]]}
        self.snapshots = {}
        for source in self.source_specs["sources"]:
            raw = "# Synthetic unit-test source " + source["key"]
            source["sha256"] = hashlib.sha256(raw.encode()).hexdigest()
            self.snapshots[source["key"]] = raw

    def build(self):
        return compile_dataset(self.spec, self.food_specs, self.source_specs, self.references, self.snapshots)

    def test_independent_macro_oracle_and_serving_basis(self):
        foods = {
            "a": {"per_100g": {"energy_kcal": "200", "protein_g": "10", "fat_g": "5", "carbohydrate_g": "20"}},
            "oil": {"per_100g": {"energy_kcal": "884", "protein_g": "0", "fat_g": "100", "carbohydrate_g": "0"}},
        }
        result = calculate_nutrition({"a": "50", "oil": "10"}, foods)
        self.assertEqual(result, {"energy_kcal": "188.4", "protein_g": "5", "fat_g": "12.5", "carbohydrate_g": "10"})
        self.assertEqual(calculate_nutrition({"a": "50", "oil": "10"}, foods, servings=2)["energy_kcal"], "94.2")

    def test_exact_quotas_species_roles_and_disclosure(self):
        result = self.build()
        self.assertEqual(len(result["recipes"]), 40)
        self.assertEqual(result["quota"], QUOTA)
        recipes = {r["id"]: r for r in result["recipes"]}
        self.assertEqual(sum("salmon" in r["ingredients_g"] for r in result["recipes"]), 3)
        self.assertEqual(sum("cod" in r["ingredients_g"] for r in result["recipes"]), 3)
        self.assertEqual(sum(r["role"] == "vegetable_side" for r in result["recipes"]), 6)
        self.assertTrue(all(not r["is_complete_lunch"] and r["use_status"] == "functional_testing_only" for r in result["recipes"]))
        self.assertTrue(all(r["reference"]["sha256"] and r["adaptation_notes"] for r in result["recipes"]))
        self.assertEqual(recipes["F05"]["ingredients_g"]["cod"], "170")
        self.assertFalse(result["source_recipe_nutrition_used"])
        self.assertFalse(result["held_out_model_accuracy_benchmark"])
        self.assertEqual(result["dataset_sha256"], content_digest(result))

    def test_shared_stock_oracle(self):
        result = self.build()
        stock = {"garlic": "10", "canola_oil": "10"}
        before = copy.deepcopy(stock)
        balance = {r["ingredient"]: r for r in inventory_balance(result, [{"recipe_id": "C01", "servings": "1"}, {"recipe_id": "V01", "servings": "1"}], stock)}
        self.assertEqual(balance["garlic"]["required_g"], "13")
        self.assertEqual(balance["garlic"]["purchase_g"], "3")
        self.assertEqual(balance["canola_oil"]["purchase_g"], "2")
        self.assertEqual(stock, before)

    def test_eight_authored_accounting_expectations(self):
        result = self.build()
        for case in self.quantity_cases:
            with self.subTest(case=case["id"]):
                rows = {r["ingredient"]: r for r in inventory_balance(result, case["selections"], case["inventory_g"])}
                for food, expected in case["expected_rows"].items():
                    for key, value in expected.items():
                        self.assertEqual(Decimal(rows[food][key]), Decimal(value))

    def test_allergens_include_butter_and_actual_shoyu(self):
        recipes = {r["id"]: r for r in self.build()["recipes"]}
        self.assertEqual(recipes["S02"]["declared_allergens"], ["crustacean_shellfish", "milk"])
        self.assertEqual(recipes["V02"]["declared_allergens"], ["soy", "wheat"])
        self.assertIn("peanut", recipes["C03"]["declared_allergens"])
        self.assertIn("egg", recipes["P05"]["declared_allergens"])

    def test_missing_negative_or_wrong_unit_macros_reject_instead_of_fill(self):
        key = (self.food_specs["lamb_cubes"]["source"], self.food_specs["lamb_cubes"]["fdc_id"])
        original = copy.deepcopy(self.references[key])
        for change in ["negative", "missing", "wrong_unit"]:
            self.references[key] = copy.deepcopy(original)
            items = self.references[key]["foodNutrients"]
            if change == "negative":
                items[-1]["amount"] = -0.251
            elif change == "missing":
                items.pop()
            else:
                items[-1]["nutrient"]["unitName"] = "mg"
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.build()

    def test_changed_food_identity_and_source_snapshot_reject(self):
        key = (self.food_specs["cod"]["source"], self.food_specs["cod"]["fdc_id"])
        self.references[key]["description"] = "Different fish"
        with self.assertRaises(ValueError):
            self.build()
        self.references[key]["description"] = self.food_specs["cod"]["expected_description"]
        self.snapshots[self.spec["recipes"][0]["reference_key"]] += " changed"
        with self.assertRaises(ValueError):
            self.build()

    def test_vegetable_side_cannot_hide_meat(self):
        recipe = next(r for r in self.spec["recipes"] if r["id"] == "V01")
        recipe["ingredients_g"]["pork_ground"] = "50"
        with self.assertRaises(ValueError):
            self.build()

    def test_duplicate_formulation_and_turkey_are_rejected(self):
        original = copy.deepcopy(self.spec)
        self.spec["recipes"][1]["ingredients_g"] = copy.deepcopy(self.spec["recipes"][0]["ingredients_g"])
        with self.assertRaises(ValueError):
            self.build()
        self.spec = original
        self.spec["recipes"][0]["group"] = "turkey"
        with self.assertRaises(ValueError):
            self.build()

    def test_invalid_amounts_and_unknown_foods_reject(self):
        for value in [True, None, "NaN", "Infinity", "-1", "0"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                numeric(value, positive=True)
        self.spec["recipes"][0]["ingredients_g"]["unknown"] = "10"
        with self.assertRaises(ValueError):
            self.build()

    def test_poultry_fish_and_egg_mixtures_have_explicit_safety_endpoints(self):
        recipes = {r["id"]: r for r in self.build()["recipes"]}
        for name in ["C01", "D01", "P05", "B05"]:
            self.assertEqual(recipes[name]["safety"]["project_target_celsius"], 74)
        self.assertEqual(recipes["F05"]["safety"]["project_target_celsius"], 63)
        self.assertIsNone(recipes["S02"]["safety"]["project_target_celsius"])
        self.assertIn("不透明", recipes["S02"]["safety"]["instruction"])

    def test_build_is_deterministic_and_does_not_mutate_authored_specs(self):
        before = copy.deepcopy(self.spec)
        first, second = self.build(), self.build()
        self.assertEqual(first["dataset_sha256"], second["dataset_sha256"])
        self.assertEqual(self.spec, before)


if __name__ == "__main__":
    unittest.main()
