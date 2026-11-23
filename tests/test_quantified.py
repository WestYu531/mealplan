import copy
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.quantified import (catalog_digest, grams, make_plan, parse_inventory_lines, plan_quantified,
                                  replace_quantified, scale_recipe, validate_catalog, validate_plan, validate_request)
from meal_agent.quantified_storage import load_quantified, save_quantified
from quantified_fixture import catalog_fixture


class QuantifiedTests(unittest.TestCase):
    def setUp(self):
        self.catalog = catalog_fixture()
        self.recipes = {recipe["id"]: recipe for recipe in self.catalog["recipes"]}

    def test_hand_calculated_macro_and_portion_oracle(self):
        # Independent pencil-and-paper total: 150+210+54+16 kcal.
        meal = scale_recipe(self.recipes["q01"], "1", self.catalog)
        self.assertEqual(Decimal(meal["nutrition"]["energy_kcal"]), Decimal("430"))
        self.assertEqual(Decimal(meal["nutrition"]["protein_g"]), Decimal("40"))
        self.assertEqual(Decimal(meal["nutrition"]["fat_g"]), Decimal("5.3"))
        self.assertEqual(Decimal(meal["nutrition"]["carbohydrate_g"]), Decimal("54.2"))
        larger = scale_recipe(self.recipes["q01"], "1.5", self.catalog)
        self.assertEqual(larger["ingredients_g"]["chicken_breast_raw"], "225")
        self.assertEqual(Decimal(larger["nutrition"]["energy_kcal"]), Decimal("645"))
        self.assertEqual(Decimal(larger["nutrition"]["protein_g"]), Decimal("60"))

    def test_kg_and_duplicate_stock_are_aggregated_without_guessing(self):
        request = validate_request({"inventory": [{"ingredient":"鸡胸肉","quantity":"0.3","unit":"kg"},
                                                   {"ingredient":"鸡胸肉","quantity":"200","unit":"g"}]}, self.catalog)
        self.assertEqual(request["inventory"], [{"ingredient":"chicken_breast_raw","quantity":"500","unit":"g"}])
        self.assertEqual(grams("0.125", "kg"), Decimal(125))
        for quantity, unit in [("2", "个"), ("1", "cup"), ("50", "ml"), ("-1", "g"), ("NaN", "g"), (True, "g")]:
            with self.assertRaises(ValueError):
                grams(quantity, unit)

    def test_cooked_raw_mismatch_and_invalid_targets_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_inventory_lines("熟米饭 300 g", self.catalog)
        with self.assertRaises(ValueError):
            parse_inventory_lines("鸡胸肉 两个", self.catalog)
        for request in [{"targets":{"energy_kcal":{"min":700,"max":500}}}, {"targets":{"protein_g":{"min":"Infinity"}}},
                        {"targets":None}, {"days":True}, {"days":5}, {"invented_condition":True}]:
            with self.assertRaises(ValueError):
                validate_request(request, self.catalog)

    def test_original_stock_is_reserved_once_across_days(self):
        request = validate_request({"inventory":[{"ingredient":"鸡胸肉","quantity":500,"unit":"g"},
                                                 {"ingredient":"糙米","quantity":300,"unit":"g"},
                                                 {"ingredient":"西兰花","quantity":500,"unit":"g"}]}, self.catalog)
        meals = [{**scale_recipe(self.recipes[key], "1", self.catalog), "day":day}
                 for day, key in enumerate(["q01","q02","q06"], 1)]
        plan = make_plan(meals, request, self.catalog)
        rows = {item["ingredient"]: item for item in plan["ingredient_balance"]}
        self.assertEqual(rows["chicken_breast_raw"]["required_g"], "450")
        self.assertEqual(rows["chicken_breast_raw"]["remaining_g"], "50")
        self.assertEqual(rows["broccoli_raw"]["required_g"], "330")
        self.assertEqual(rows["broccoli_raw"]["remaining_g"], "170")
        self.assertEqual(rows["white_rice_dry"]["purchase_g"], "70")
        self.assertEqual(rows["brown_rice_dry"]["remaining_g"], "230")
        validate_plan(plan, self.catalog)

    def test_targets_meat_exclusion_and_no_silent_relaxation(self):
        request = {"days":3,"require_meat":True,"excluded":["chicken_thigh_raw"],
                   "targets":{"energy_kcal":{"min":400,"max":800},"protein_g":{"min":30}},"allow_portion_adjustment":True}
        plan = plan_quantified(self.catalog, request)
        self.assertEqual(plan["status"], "estimated")
        for meal in plan["meals"]:
            self.assertTrue(meal["contains_meat"])
            self.assertNotIn("chicken_thigh_raw", meal["ingredients_g"])
            self.assertGreaterEqual(Decimal(meal["nutrition"]["protein_g"]), 30)
            self.assertLessEqual(Decimal(meal["nutrition"]["energy_kcal"]), 800)
        result = plan_quantified(self.catalog, {"days":3,"targets":{"protein_g":{"min":1000}}})
        self.assertEqual(result["status"], "infeasible")
        self.assertNotIn("meals", result)
        meat_excluded = plan_quantified(self.catalog, {"days":3,"excluded":["chicken_breast_raw","chicken_thigh_raw","beef_ground_raw"]})
        self.assertEqual(meat_excluded["status"], "infeasible")

    def test_portion_search_can_satisfy_a_goal_that_base_portion_cannot(self):
        catalog = copy.deepcopy(self.catalog)
        catalog["recipes"] = [self.recipes["q01"]]
        catalog["catalog_sha256"] = catalog_digest(catalog)
        request = {"days":1,"targets":{"energy_kcal":{"min":645,"max":645},"protein_g":{"min":60}},
                   "allow_portion_adjustment":True}
        result = plan_quantified(catalog, request)
        self.assertEqual(result["status"],"estimated")
        self.assertEqual(result["meals"][0]["portion_factor"],"1.5")
        request["allow_portion_adjustment"] = False
        self.assertEqual(plan_quantified(catalog, request)["status"],"infeasible")

    def test_replacement_recomputes_from_original_stock_and_preserves_other_foods(self):
        catalog = copy.deepcopy(self.catalog)
        catalog["recipes"] = [self.recipes[key] for key in ["q01","q02","q06","q09"]]
        catalog["catalog_sha256"] = catalog_digest(catalog)
        request = validate_request({"inventory":[{"ingredient":"鸡胸肉","quantity":300,"unit":"g"}]}, catalog)
        meals = [{**scale_recipe(self.recipes[key], "1", catalog), "day":day} for day, key in enumerate(["q01","q02","q06"],1)]
        plan = make_plan(meals, request, catalog)
        original = copy.deepcopy(plan)
        result = replace_quantified(catalog, plan, 2)
        self.assertEqual(result["status"], "replaced")
        revised = result["plan"]
        self.assertEqual(revised["meals"][1]["recipe_id"], "q09")
        for index in [0, 2]:
            for field in ["recipe_id","portion_factor","ingredients_g","nutrition","steps"]:
                self.assertEqual(revised["meals"][index][field], plan["meals"][index][field])
        rows = {item["ingredient"]: item for item in revised["ingredient_balance"]}
        self.assertEqual(rows["chicken_breast_raw"]["required_g"], "410")
        self.assertEqual(rows["chicken_breast_raw"]["purchase_g"], "110")
        self.assertEqual(revised["request"]["inventory"], plan["request"]["inventory"])
        self.assertEqual(result["change"]["purchase_delta_g"]["chicken_breast_raw"], "-40")
        self.assertEqual(plan, original)
        validate_plan(revised, catalog)
        failure = replace_quantified(catalog, revised, 3)
        self.assertEqual(failure["status"], "no_alternative")
        self.assertEqual(failure["plan"], revised)

    def test_tampered_values_and_catalog_versions_fail_closed(self):
        plan = plan_quantified(self.catalog, {"days":1})
        broken = copy.deepcopy(plan)
        broken["meals"][0]["nutrition"]["energy_kcal"] = "0"
        with self.assertRaises(ValueError):
            replace_quantified(self.catalog, broken, 1)
        changed = copy.deepcopy(self.catalog)
        changed["foods"]["chicken_breast_raw"]["per_100g"]["protein_g"] = "0"
        with self.assertRaises(ValueError):
            validate_catalog(changed)
        changed["catalog_sha256"] = catalog_digest(changed)
        with self.assertRaises(ValueError):
            replace_quantified(changed, plan, 1)

    def test_save_restore_is_versioned_and_does_not_overwrite(self):
        plan = plan_quantified(self.catalog, {"days":1})
        with tempfile.TemporaryDirectory() as directory:
            first, folder = save_quantified(directory, plan, self.catalog)
            raw = (folder / "plan.json").read_bytes()
            second, _ = save_quantified(directory, plan, self.catalog)
            self.assertNotEqual(first, second)
            self.assertEqual((folder / "plan.json").read_bytes(), raw)
            self.assertEqual(load_quantified(directory, first, self.catalog), plan)
            with self.assertRaises(ValueError):
                load_quantified(directory, "../private", self.catalog)

    def test_builder_uses_declared_nutrients_and_never_zero_fills_missing(self):
        spec = importlib.util.spec_from_file_location("quantity_builder", ROOT / "scripts/build_quantified_catalog.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        foods = json.loads((ROOT / "config/standard_foods.json").read_text())
        raw = []
        for food in foods.values():
            raw.append({"fdcId":food["fdc_id"],"description":"SYNTHETIC TEST ONLY","foodNutrients":[
                {"nutrient":{"id":identifier,"unitName":unit,"name":"synthetic"},"amount":amount}
                for identifier,unit,amount in [(2047,"kcal",100),(2048,"kcal",200),(1003,"g",20),(1004,"g",2),(1005,"g",3)]]})
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "test.zip"
            with zipfile.ZipFile(archive,"w") as zipped:
                zipped.writestr("foods.json",json.dumps({"FoundationFoods":raw}))
            catalog = builder.build(archive,ROOT/"config/standard_foods.json",ROOT/"config/standard_recipes.json")
            self.assertEqual(catalog["foods"]["chicken_breast_raw"]["per_100g"]["energy_kcal"], "100")
            raw[0]["foodNutrients"] = [n for n in raw[0]["foodNutrients"] if n["nutrient"]["id"] != 1003]
            with zipfile.ZipFile(archive,"w") as zipped:
                zipped.writestr("foods.json",json.dumps({"FoundationFoods":raw}))
            with self.assertRaises(ValueError):
                builder.build(archive,ROOT/"config/standard_foods.json",ROOT/"config/standard_recipes.json")


if __name__ == "__main__":
    unittest.main()
