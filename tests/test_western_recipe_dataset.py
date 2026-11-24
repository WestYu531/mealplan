"""English Western fixtures: provenance, language, pantry and independent math."""
import copy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.recipe_dataset import QUOTA, compile_dataset, inventory_balance


class WesternRecipeDatasetTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "config/western_recipes_en_v1"
        self.spec = json.loads((folder / "recipes.json").read_text())
        self.foods = json.loads((folder / "foods.json").read_text())
        self.sources = json.loads((folder / "sources.json").read_text())
        self.cases = json.loads((folder / "quantity_cases.json").read_text())["cases"]
        self.refs = {(f["source"], f["fdc_id"]): {"description": f["expected_description"],
                     "foodNutrients": [{"nutrient": {"id": k, "unitName": unit}, "amount": value}
                                       for k, unit, value in [(1008, "kcal", 200), (1003, "g", 10), (1004, "g", 5), (1005, "g", 20)]]}
                     for f in self.foods.values()}
        self.snapshots = {}
        for source in self.sources["sources"]:
            body = "English synthetic unit-test source: " + source["key"]
            self.snapshots[source["key"]] = body
            source["sha256"] = hashlib.sha256(body.encode()).hexdigest()

    def build(self):
        return compile_dataset(self.spec, self.foods, self.sources, self.refs, self.snapshots)

    def test_forty_distinct_english_western_sources_and_original_quotas(self):
        result = self.build()
        self.assertEqual(len(result["recipes"]), 40)
        self.assertEqual(result["quota"], QUOTA)
        self.assertEqual(result["language"], "en")
        self.assertEqual(len({r["reference"]["url"] for r in result["recipes"]}), 40)
        self.assertEqual(len({json.dumps(r["ingredients_g"], sort_keys=True) for r in result["recipes"]}), 40)
        self.assertIsNone(re.search(r"[\u3400-\u9fff]", json.dumps(result, ensure_ascii=False)))
        self.assertNotIn("soy_sauce", result["foods"])
        self.assertTrue({"pasta", "olive_oil", "parmesan", "rosemary", "barley"} <= set(result["foods"]))
        self.assertTrue(all(r["reference"]["license"] == "CC-BY-SA-4.0" for r in result["recipes"]))
        self.assertTrue(all(r["reference"]["history_url"] and r["adaptation_notes"] for r in result["recipes"]))

    def test_english_instructions_and_safety_are_not_chinese_templates(self):
        data = self.build()
        recipes = {r["id"]: r for r in data["recipes"]}
        self.assertTrue(any("Parmesan" in s["text"] for s in recipes["C03"]["steps"]))
        self.assertTrue(any("mash" in s["text"] for s in recipes["L03"]["steps"]))
        self.assertEqual(recipes["L03"]["safety"]["official_minimum_celsius"], 71)
        self.assertEqual(recipes["L01"]["safety"]["official_minimum_celsius"], 63)
        self.assertEqual(recipes["C01"]["safety"]["project_target_celsius"], 74)
        self.assertEqual(recipes["F04"]["safety"]["project_target_celsius"], 63)
        self.assertIn("opaque", recipes["S01"]["safety"]["instruction"])

    def test_untranslated_text_or_missing_authored_method_rejected(self):
        before = copy.deepcopy(self.spec)
        self.spec["recipes"][0]["title"] = "English name 中文"
        with self.assertRaises(ValueError):
            self.build()
        self.spec = before
        self.spec["recipes"][0]["instructions"] = ["Only one incomplete step"]
        with self.assertRaises(ValueError):
            self.build()

    def test_independent_shared_stock_and_scaling_cases(self):
        dataset = self.build()
        for case in self.cases:
            with self.subTest(case=case["id"]):
                rows = {r["ingredient"]: r for r in inventory_balance(dataset, case["selections"], case["inventory_g"])}
                for ingredient, expected in case["expected_rows"].items():
                    for field, value in expected.items():
                        self.assertEqual(Decimal(rows[ingredient][field]), Decimal(value))
                if "expected_ingredient_keys" in case:
                    self.assertEqual(set(rows), set(case["expected_ingredient_keys"]))

    def test_dairy_wheat_egg_and_barley_are_declared(self):
        recipes = {r["id"]: r for r in self.build()["recipes"]}
        self.assertEqual(recipes["C03"]["declared_allergens"], ["egg", "milk", "wheat"])
        self.assertEqual(recipes["V03"]["declared_allergens"], ["milk", "wheat"])
        self.assertIn("barley_gluten", recipes["D03"]["declared_allergens"])
        self.assertEqual(recipes["S02"]["declared_allergens"], ["crustacean_shellfish", "milk"])

    def test_same_inputs_reproduce_and_old_specifications_are_untouched(self):
        old = ROOT / "config/test_recipes_v1"
        before = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in old.glob("*.json")}
        first, second = self.build(), self.build()
        self.assertEqual(first["dataset_sha256"], second["dataset_sha256"])
        after = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in old.glob("*.json")}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
