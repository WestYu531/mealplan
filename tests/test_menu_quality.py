import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from meal_agent.menu_quality import (dish_family, instruction_time_floor,
                                    non_meal_reason, possible_unlisted_ingredients)
from meal_agent.planning import assemble_plan
from meal_agent.replacement import replace_from_candidates


def recipe(identifier, title, names, instructions=None, minutes=20):
    return dict(recipe_id=identifier, title=title, ingredient_names=names,
                instructions=instructions or ["Cook and serve."], total_minutes=minutes, servings=2,
                source_url="https://example.com", source_url_status="unverified",
                quality_flags=[], precise_calculation_ready=False)


class MenuQualityTests(unittest.TestCase):
    def test_pantry_only_cannot_generate_lunch(self):
        pool = [recipe("a", "Chicken Curry", ["chicken", "salt", "olive oil"])]
        plan = assemble_plan(pool, ["salt", "olive oil"], {}, days=1)
        self.assertEqual(plan["planned_days"], 0)
        self.assertEqual(plan["status"], "insufficient_candidates")

    def test_side_and_standalone_marinade_excluded_but_dish_with_dressing_kept(self):
        for title in ["Corn Side Dish", "Gourmet Marinade for Chicken", "Chicken Marinade", "Ranch Dressing"]:
            self.assertIsNotNone(non_meal_reason(recipe("x", title, ["chicken"])))
        self.assertIsNone(non_meal_reason(recipe("x", "Chicken Salad with Ranch Dressing", ["chicken"])))
        pool = [recipe("a", "Gourmet Marinade for Chicken", ["chicken", "oil"])]
        self.assertEqual(assemble_plan(pool, ["chicken"], {}, days=1)["planned_days"], 0)

    def test_fewer_new_groceries_can_outweigh_one_extra_inventory_match(self):
        pool = [recipe("a", "Chicken Soup", ["chicken", "beans", "peas", "tomato", "celery", "cilantro", "ginger"]),
                recipe("b", "Chicken Salad", ["chicken", "lettuce"])]
        plan = assemble_plan(pool, ["chicken", "beans"], {}, days=1)
        self.assertEqual(plan["meals"][0]["recipe_id"], "b")

    def test_known_dish_family_diversity_when_tradeoff_is_small(self):
        pool = [recipe("a", "Chicken Fried Rice", ["chicken", "rice", "egg", "salt"]),
                recipe("b", "Brown Chicken Fried Rice", ["chicken", "rice", "egg", "pepper"]),
                recipe("c", "Chicken Stir Fry", ["chicken", "broccoli", "oil"])]
        plan = assemble_plan(pool, ["chicken", "rice", "egg"], {}, days=2)
        self.assertEqual([m["recipe_id"] for m in plan["meals"]], ["a", "c"])
        self.assertEqual(dish_family(pool[0]), "fried_rice")

    def test_possible_omission_is_a_hint_not_an_added_shopping_item(self):
        record = recipe("a", "Chicken Sandwich", ["chicken"], ["Put chicken on bread and add lettuce."])
        before = copy.deepcopy(record)
        plan = assemble_plan([record], ["chicken"], {}, days=1)
        self.assertEqual(set(plan["meals"][0]["possible_unlisted_ingredients"]), {"bread", "lettuce"})
        self.assertEqual(plan["shopping_list"], [])
        self.assertEqual(record, before)

    def test_omission_risk_precedes_artificially_small_shopping_list(self):
        pool = [recipe("a", "Chicken Sandwich", ["chicken"], ["Put chicken on bread."]),
                recipe("b", "Chicken Salad", ["chicken", "lettuce", "tomato"])]
        plan = assemble_plan(pool, ["chicken"], {}, days=1)
        self.assertEqual(plan["meals"][0]["recipe_id"], "b")

    def test_explicit_step_duration_exceeding_cap_is_not_selected(self):
        bad = recipe("a", "Chicken Casserole", ["chicken"], ["Bake 20 minutes."], minutes=5)
        self.assertEqual(instruction_time_floor(bad), 20)
        self.assertEqual(assemble_plan([bad], ["chicken"], {}, days=1, max_minutes=10)["planned_days"], 0)
        self.assertEqual(instruction_time_floor(recipe("b", "Chicken", ["chicken"], ["Store leftovers for 3 hours."])), 0)
        timed = recipe("c", "Chicken", ["chicken"], ["Simmer 5-8 minutes. Then rest 2 minutes."])
        self.assertEqual(instruction_time_floor(timed), 5)

    def test_replacement_uses_same_quality_filters_without_changing_old_plan(self):
        old = recipe("a", "Chicken Curry", ["chicken", "onion"])
        plan = assemble_plan([old], ["chicken"], {}, days=1, max_minutes=30)
        original = copy.deepcopy(plan)
        candidates = [recipe("b", "Chicken Marinade", ["chicken", "oil"]),
                      recipe("c", "Chicken Casserole", ["chicken", "peas"], ["Bake 40 minutes."], minutes=5)]
        outcome = replace_from_candidates(plan, 1, candidates, {})
        self.assertEqual(outcome["status"], "no_alternative")
        self.assertEqual(outcome["plan"], original)


if __name__ == "__main__":
    unittest.main()
