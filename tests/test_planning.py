import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.planning import assemble_plan, render_plan


def recipe(identifier, names, minutes=20, title=None):
    return {"recipe_id": identifier, "title": title or identifier, "ingredient_names": names,
            "instructions": ["Original recipe for four people; do not rescale silently."],
            "total_minutes": minutes, "servings": 4, "source_url": "https://example.com/recipe",
            "source_url_status": "unverified", "quality_flags": ["quantity_units_not_available"],
            "precise_calculation_ready": False}


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.aliases = {"eggs": "egg", "鸡蛋": "egg", "tomatoes": "tomato"}
        self.candidates = [
            recipe("a", ["eggs", "tomato", "salt"]),
            recipe("b", ["tofu", "tomatoes", "salt", "olive oil"]),
            recipe("c", ["egg", "broccoli", "olive oil"]),
        ]

    def test_three_days_unique_and_source_unchanged(self):
        original = copy.deepcopy(self.candidates)
        plan = assemble_plan(self.candidates, ["egg", "tomato", "tofu"], self.aliases)
        self.assertEqual(plan["status"], "draft")
        self.assertEqual(plan["planned_days"], 3)
        self.assertEqual([m["day"] for m in plan["meals"]], [1, 2, 3])
        self.assertEqual(len({m["recipe_id"] for m in plan["meals"]}), 3)
        self.assertEqual(self.candidates, original)
        for meal in plan["meals"]:
            self.assertEqual(meal["servings"], 4)
            self.assertFalse(meal["portions_scaled"])
            self.assertEqual(meal["instructions"], self.candidates[0]["instructions"])

    def test_shopping_union_aliases_and_days(self):
        plan = assemble_plan(self.candidates, ["鸡蛋", "egg", "tofu"], self.aliases)
        shopping = {x["ingredient"]: x for x in plan["shopping_list"]}
        self.assertNotIn("egg", shopping)
        self.assertNotIn("tofu", shopping)
        self.assertEqual(set(shopping), {"tomato", "salt", "olive oil", "broccoli"})
        self.assertEqual(set(shopping["tomato"]["source_names"]), {"tomato", "tomatoes"})
        expected_days = [m["day"] for m in plan["meals"] if m["recipe_id"] in {"a", "b"}]
        self.assertEqual(shopping["salt"]["needed_on_days"], expected_days)
        self.assertTrue(all(x["quantity"] is None and x["unit"] is None for x in shopping.values()))

    def test_no_filler_or_relaxing_time_when_insufficient(self):
        pool = [recipe("a", ["egg", "salt"], 20), recipe("b", ["egg", "tofu"], 40),
                recipe("c", ["egg", "tomato"], None)]
        plan = assemble_plan(pool, ["egg"], self.aliases, max_minutes=30)
        self.assertEqual(plan["status"], "insufficient_candidates")
        self.assertEqual([m["recipe_id"] for m in plan["meals"]], ["a"])
        self.assertEqual(plan["unfilled_days"], [2, 3])

    def test_duplicate_ids_titles_and_combinations_are_not_repeated(self):
        pool = [recipe("a", ["egg", "salt"], title="A Dish"),
                recipe("a", ["egg", "tofu"]),
                recipe("b", ["salt", "eggs"]),
                recipe("c", ["egg", "tomato"], title="a dish")]
        plan = assemble_plan(pool, ["egg"], self.aliases)
        self.assertEqual(plan["planned_days"], 1)

    def test_covers_unused_inventory_then_reuses_groceries(self):
        pool = [recipe("a", ["egg", "tomato", "salt"]),
                recipe("b", ["egg", "tomato", "rice"]),
                recipe("c", ["tofu", "salt"])]
        plan = assemble_plan(pool, ["egg", "tomato", "tofu"], self.aliases)
        self.assertEqual([m["recipe_id"] for m in plan["meals"]], ["a", "c", "b"])
        self.assertEqual(plan["unused_inventory_ingredients"], [])

    def test_unmatched_inventory_no_results_and_no_fake_quantity(self):
        plan = assemble_plan(self.candidates, ["unknown"], self.aliases)
        self.assertEqual(plan["planned_days"], 0)
        self.assertEqual(plan["shopping_list"], [])
        self.assertEqual(plan["unused_inventory_ingredients"], ["unknown"])
        self.assertFalse(plan["inventory_quantities_checked"])
        self.assertFalse(plan["nutrition_checked"])
        self.assertIn("未安排的天数：1, 2, 3", render_plan(plan))

    def test_stale_retrieval_annotations_are_recomputed(self):
        candidate = recipe("a", ["egg", "salt"])
        candidate["missing_ingredients"] = ["egg"]
        plan = assemble_plan([candidate], ["egg"], self.aliases, days=1)
        self.assertEqual(plan["meals"][0]["missing_ingredients"], ["salt"])

    def test_invalid_days_and_time_rejected(self):
        for days in [0, 8, True, 1.5]:
            with self.assertRaises(ValueError):
                assemble_plan(self.candidates, ["egg"], self.aliases, days=days)
        for minutes in [0, -1, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                assemble_plan(self.candidates, ["egg"], self.aliases, max_minutes=minutes)
        with self.assertRaises(ValueError):
            assemble_plan(self.candidates, [], self.aliases)

    def test_save_outputs_and_refuse_overwrite(self):
        spec = importlib.util.spec_from_file_location("plan_meals_script", ROOT / "scripts/plan_meals.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        plan = assemble_plan(self.candidates, ["egg"], self.aliases, days=1)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "saved-plan"
            module.save_plan(plan, destination)
            self.assertEqual(json.loads((destination / "meal-plan.json").read_text()), plan)
            self.assertEqual((destination / "meal-plan.md").read_text(), render_plan(plan))
            with self.assertRaises(FileExistsError):
                module.save_plan(plan, destination)
            self.assertEqual(json.loads((destination / "meal-plan.json").read_text()), plan)


if __name__ == "__main__":
    unittest.main()
