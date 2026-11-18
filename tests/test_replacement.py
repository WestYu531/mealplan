import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.planning import assemble_plan, render_plan
from meal_agent.replacement import replace_from_candidates


def recipe(identifier, ingredients, minutes=20, title=None):
    return {"recipe_id": identifier, "title": title or identifier,
            "ingredient_names": ingredients, "instructions": ["Original unscaled instruction."],
            "total_minutes": minutes, "servings": 4, "source_url": "https://example.com/recipe",
            "source_url_status": "unverified", "quality_flags": ["quantity_units_not_available"],
            "precise_calculation_ready": False}


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.aliases = {"eggs": "egg", "mushrooms": "mushroom"}
        self.originals = [recipe("a", ["egg", "tomato", "salt"]),
                          recipe("b", ["tofu", "rice", "salt"]),
                          recipe("c", ["egg", "broccoli", "oil"])]
        self.plan = assemble_plan(self.originals, ["egg", "tofu"], self.aliases, max_minutes=30)
        self.day = next(m["day"] for m in self.plan["meals"] if m["recipe_id"] == "a")
        self.new = recipe("d", ["tofu", "mushroom", "salt"])

    def replace(self, candidates=None, plan=None, day=None):
        return replace_from_candidates(plan if plan is not None else self.plan,
                                       self.day if day is None else day,
                                       [self.new] if candidates is None else candidates, self.aliases)

    def test_changes_only_target_and_preserves_constraints_and_inputs(self):
        original, candidate = copy.deepcopy(self.plan), copy.deepcopy(self.new)
        result = self.replace()
        self.assertEqual(result["status"], "replaced")
        updated = result["plan"]
        for before, after in zip(self.plan["meals"], updated["meals"]):
            if before["day"] == self.day:
                self.assertEqual(after["recipe_id"], "d")
                self.assertEqual(after["servings"], 4)
                self.assertEqual(after["instructions"], self.new["instructions"])
                self.assertFalse(after["portions_scaled"])
            else:
                self.assertEqual(before, after)
        for field in ["inventory_ingredients", "requested_days", "max_minutes", "target_people", "status", "unfilled_days"]:
            self.assertEqual(original[field], updated[field])
        self.assertEqual(self.plan, original)
        self.assertEqual(self.new, candidate)
        updated["meals"][0]["instructions"].append("mutated")
        self.assertEqual(self.plan, original)
        self.assertEqual(self.new, candidate)

    def test_shopping_removes_exclusive_keeps_shared_and_adds_new(self):
        result = self.replace()
        self.assertEqual(result["change"]["shopping_removed"], ["tomato"])
        self.assertEqual(result["change"]["shopping_added"], ["mushroom"])
        self.assertIn("salt", result["change"]["shopping_retained"])
        shopping = {x["ingredient"]: x for x in result["plan"]["shopping_list"]}
        self.assertNotIn("tomato", shopping)
        self.assertEqual(shopping["mushroom"]["needed_on_days"], [self.day])
        self.assertEqual(shopping["mushroom"]["recipe_ids"], ["d"])
        expected = [m["day"] for m in result["plan"]["meals"] if m["recipe_id"] in {"b", "d"}]
        self.assertEqual(shopping["salt"]["needed_on_days"], expected)
        self.assertTrue(all(x["quantity"] is None and x["unit"] is None for x in shopping.values()))

    def test_no_alternative_keeps_entire_plan_unchanged(self):
        original = copy.deepcopy(self.plan)
        pool = self.originals + [recipe("d", ["tofu", "mushroom"], minutes=31),
                                 recipe("e", ["tofu", "pepper"], minutes=None),
                                 recipe("f", ["unknown", "salt"]),
                                 recipe("g", ["eggs", "tomato", "salt"]),
                                 recipe("h", ["tofu", "mushroom"], title=" A ")]
        result = self.replace(pool)
        self.assertEqual(result["status"], "no_alternative")
        self.assertEqual(result["plan"], original)
        self.assertEqual(self.plan, original)
        self.assertIsNone(result["change"])

    def test_repeated_replacement_does_not_cycle_back(self):
        first = self.replace()["plan"]
        second = self.replace([recipe("e", ["egg", "carrot"])], plan=first)["plan"]
        self.assertEqual(len(second["replacement_history"]), 2)
        result = self.replace(self.originals + [self.new], plan=second)
        self.assertEqual(result["status"], "no_alternative")
        self.assertEqual(result["plan"], second)

    def test_shopping_recomputed_from_raw_lists_not_stale_summaries(self):
        plan = copy.deepcopy(self.plan)
        plan["shopping_list"] = [{"ingredient": "fake"}]
        for meal in plan["meals"]:
            meal["missing_ingredients"] = ["fake"]
        updated = self.replace(plan=plan)["plan"]
        self.assertNotIn("fake", [x["ingredient"] for x in updated["shopping_list"]])
        self.assertIn("rice", [x["ingredient"] for x in updated["shopping_list"]])

    def test_inventory_coverage_updates(self):
        single = assemble_plan([recipe("a", ["egg", "tomato"])], ["egg", "tofu"], self.aliases, days=1)
        updated = self.replace(plan=single, day=1)["plan"]
        self.assertEqual(updated["used_inventory_ingredients"], ["tofu"])
        self.assertEqual(updated["unused_inventory_ingredients"], ["egg"])

    def test_aliases_merge_and_never_buy_owned_ingredients(self):
        result = self.replace([recipe("d", ["eggs", "mushrooms", "mushroom", "salt"])])
        names = [x["ingredient"] for x in result["plan"]["shopping_list"]]
        self.assertNotIn("egg", names)
        self.assertEqual(names.count("mushroom"), 1)
        self.assertIn("最近一次换菜", render_plan(result["plan"]))

    def test_day_validation_and_unfilled_day(self):
        for day in [0, 4, True, 1.5]:
            with self.assertRaises(ValueError):
                self.replace(day=day)
        partial = assemble_plan([self.originals[0]], ["egg"], self.aliases, days=3)
        with self.assertRaises(ValueError):
            self.replace(plan=partial, day=2)
        updated = self.replace(plan=partial, day=1, candidates=[recipe("d", ["egg", "mushroom"])])["plan"]
        self.assertEqual(updated["unfilled_days"], [2, 3])
        self.assertEqual(updated["status"], "insufficient_candidates")

    def test_invalid_saved_plan_is_rejected(self):
        for value in [None, [], {}, {**self.plan, "schema_version": "2.0"},
                      {**self.plan, "max_minutes": "30"}, {**self.plan, "planned_days": 7},
                      {**self.plan, "replacement_history": [{"old_recipe_id": "a", "new_recipe_id": "d"}]},
                      {**self.plan, "target_people": 2}, {**self.plan, "inventory_ingredients": []}]:
            with self.assertRaises(ValueError):
                self.replace(plan=value if value is not None else {})
        bad = copy.deepcopy(self.plan)
        bad["meals"][0]["total_minutes"] = 100
        with self.assertRaises(ValueError):
            self.replace(plan=bad)


if __name__ == "__main__":
    unittest.main()
