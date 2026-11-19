import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from meal_agent.conversation import handle_intent, new_state
from meal_agent.intent import context_for_model, empty_intent, validate_intent
from meal_agent.retrieval import build_index, load_aliases, open_index


def intent(action, **kwargs):
    return {**empty_intent(action), **kwargs}


class ConversationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow as pa
        import pyarrow.parquet as pq
        cls.directory = tempfile.TemporaryDirectory()
        root = Path(cls.directory.name)
        cls.aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        records = []
        for identifier, ingredients in [
                ("a", ["egg", "tomato", "salt"]), ("b", ["tofu", "rice", "salt"]),
                ("c", ["egg", "broccoli", "oil"]), ("d", ["egg", "mushroom", "salt"]),
                ("e", ["egg", "carrot", "pepper"])]:
            records.append(dict(recipe_id=identifier, title=identifier, ingredient_names=ingredients,
                                instructions=["Original source step"], total_minutes=20.0,
                                servings=4, source_url="https://example.com", source_url_status="unverified",
                                quality_flags=["quantity_units_not_available"], precise_calculation_ready=False))
        source, cls.index = root / "source.parquet", root / "index.sqlite"
        pq.write_table(pa.Table.from_pylist(records), source)
        build_index(source, cls.index, cls.aliases)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def setUp(self):
        self.connection = open_index(self.index)

    def tearDown(self):
        self.connection.close()

    def turn(self, state, parsed):
        return handle_intent(self.connection, state, parsed, self.aliases)

    def ready(self):
        return self.turn(new_state(), intent("plan", ingredients=["egg", "tofu"], days=3, max_minutes=30))["state"]

    def test_clarification_merges_slots_and_preserves_inputs(self):
        original = new_state()
        first = self.turn(original, intent("plan", ingredients=["鸡蛋", "tofu"]))
        self.assertEqual(first["status"], "clarification")
        self.assertIsNone(original["pending"])
        second = self.turn(first["state"], intent("plan", days=3, max_minutes=30))
        self.assertEqual(second["status"], "planned")
        self.assertEqual(second["state"]["plan"]["inventory_ingredients"], ["egg", "tofu"])
        self.assertEqual(second["state"]["plan"]["max_minutes"], 30)

    def test_desired_food_and_vegetable_category_survive_day_followup(self):
        first = self.turn(new_state(), intent("plan", ingredients=["egg", "tofu"],
                                            ingredient_context="preference", ingredient_categories=["vegetables"]))
        self.assertEqual(first["status"], "clarification")
        self.assertIn("蔬菜", first["message"])
        second = self.turn(first["state"], intent("plan", days=3))
        self.assertEqual(second["status"], "clarification")
        self.assertIn("蔬菜", second["message"])
        self.assertNotIn("没有精确匹配", second["message"])
        self.assertEqual(second["state"]["pending"]["slots"]["days"], 3)
        self.assertEqual(second["state"]["pending"]["slots"]["ingredients"], ["egg", "tofu"])
        third = self.turn(second["state"], intent("plan", ingredients=["egg", "tofu", "broccoli"], ingredient_categories=[]))
        self.assertEqual(third["status"], "planned")
        plan = third["state"]["plan"]
        self.assertEqual(plan["planning_mode"], "preference")
        self.assertEqual(plan["inventory_ingredients"], [])
        required = {name for meal in plan["meals"] for name in meal["ingredient_names"]}
        self.assertEqual({x["ingredient"] for x in plan["shopping_list"]}, required)
        self.assertTrue(all(not meal["matched_ingredients"] for meal in plan["meals"]))
        self.assertIn("库存尚未确认", third["message"])
        before = copy.deepcopy(plan)
        replacement = self.turn(third["state"], intent("replace", replace_day=2))
        self.assertEqual(replacement["status"], "replaced")
        after = replacement["state"]["plan"]
        self.assertEqual([m for m in before["meals"] if m["day"] != 2], [m for m in after["meals"] if m["day"] != 2])
        self.assertEqual(after["inventory_ingredients"], [])
        from meal_agent.replacement import validate_saved_plan
        validate_saved_plan(after, self.aliases)

    def test_legacy_generic_token_is_clarified_and_explicit_inventory_replaces_preference(self):
        first = self.turn(new_state(), intent("plan", ingredients=["egg", "vegetables"], days=3))
        self.assertEqual(first["status"], "clarification")
        self.assertIn("蔬菜", first["message"])
        second = self.turn(first["state"], intent("plan", ingredients=["egg", "tomato"], ingredient_context="inventory"))
        self.assertEqual(second["status"], "planned")
        self.assertEqual(second["state"]["plan"]["inventory_ingredients"], ["egg", "tomato"])
        self.assertFalse(second["state"]["pending"])

    def test_preference_change_keeps_previously_confirmed_owned_stock(self):
        state = self.ready()
        result = self.turn(state, intent("plan", ingredients=["egg", "broccoli"], ingredient_context="preference"))
        self.assertEqual(result["status"], "planned")
        plan = result["state"]["plan"]
        self.assertEqual(plan["inventory_status"], "confirmed")
        self.assertEqual(plan["inventory_ingredients"], ["egg", "tofu"])
        self.assertNotIn("egg", [item["ingredient"] for item in plan["shopping_list"]])
        self.assertNotIn("tofu", [item["ingredient"] for item in plan["shopping_list"]])
        from meal_agent.replacement import validate_saved_plan
        validate_saved_plan(plan, self.aliases)

    def test_clarification_intent_with_extracted_fields_does_not_lose_them(self):
        result = self.turn(new_state(), intent("clarify", ingredients=["egg"], ingredient_context="preference", ingredient_categories=["vegetables"]))
        self.assertEqual(result["state"]["pending"]["slots"]["ingredients"], ["egg"])

    def test_replace_asks_day_then_keeps_other_days(self):
        state = self.ready()
        original = copy.deepcopy(state)
        first = self.turn(state, intent("replace"))
        self.assertEqual(first["status"], "clarification")
        second = self.turn(first["state"], intent("replace", replace_day=2))
        self.assertEqual(second["status"], "replaced")
        self.assertEqual([m for m in state["plan"]["meals"] if m["day"] != 2],
                         [m for m in second["state"]["plan"]["meals"] if m["day"] != 2])
        self.assertEqual(state, original)
        self.assertEqual(second["state"]["plan"]["max_minutes"], 30)

    def test_unsupported_constraints_persist_until_explicitly_dropped(self):
        first = self.turn(new_state(), intent("plan", ingredients=["egg"], unsupported_constraints=["减脂热量目标"]))
        self.assertEqual(first["status"], "unsupported")
        second = self.turn(first["state"], intent("plan", days=3))
        self.assertEqual(second["status"], "unsupported")
        self.assertIsNone(second["state"]["plan"])
        third = self.turn(second["state"], intent("plan", drop_unsupported_constraints=True))
        self.assertEqual(third["status"], "planned")

    def test_unsupported_constraints_cannot_disappear_when_action_changes(self):
        first = self.turn(self.ready(), intent("replace", replace_day=2, unsupported_constraints=["不吃蘑菇"]))
        self.assertEqual(first["status"], "unsupported")
        second = self.turn(first["state"], intent("plan", days=3))
        self.assertEqual(second["status"], "unsupported")
        self.assertEqual(second["state"]["plan"], first["state"]["plan"])

    def test_unknown_inventory_is_not_silently_ignored(self):
        first = self.turn(new_state(), intent("plan", ingredients=["egg", "unrecognized food"], days=3))
        self.assertEqual(first["status"], "clarification")
        self.assertIn("unrecognized food", first["message"])
        self.assertIsNone(first["state"]["plan"])
        second = self.turn(first["state"], intent("plan", ingredients=["egg"]))
        self.assertEqual(second["status"], "planned")

    def test_show_does_not_discard_a_new_unsupported_condition(self):
        result = self.turn(self.ready(), intent("show", unsupported_constraints=["显示每日热量并限制花生"]))
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("显示每日热量并限制花生", result["state"]["pending"]["unsupported_constraints"])

    def test_replace_never_silently_changes_constraints(self):
        state = self.ready()
        result = self.turn(state, intent("replace", replace_day=2, max_minutes=60))
        self.assertEqual(result["status"], "clarification")
        self.assertEqual(result["state"]["plan"], state["plan"])
        self.assertFalse(result["plan_changed"])

    def test_invalid_days_people_and_meals_are_not_executed(self):
        for fields, status in [({"days": 8}, "clarification"), ({"people": 2}, "unsupported"),
                               ({"meal_type": "other"}, "unsupported"), ({"max_minutes": -1}, "clarification")]:
            result = self.turn(new_state(), intent("plan", **{"ingredients": ["egg"], "days": 3, **fields}))
            self.assertEqual(result["status"], status)
            self.assertIsNone(result["state"]["plan"])

    def test_explicit_time_removal_and_show(self):
        state = self.ready()
        shown = self.turn(state, intent("show"))
        self.assertEqual(shown["state"], state)
        self.assertFalse(shown["plan_changed"])
        changed = self.turn(state, intent("plan", clear_time_limit=True))
        self.assertIsNone(changed["state"]["plan"]["max_minutes"])

    def test_bad_model_output_rejected_and_prompt_has_no_recipe_instructions(self):
        for bad in [{}, {**empty_intent(), "tool": "delete"}, {**empty_intent(), "days": True},
                    {**empty_intent(), "max_minutes": float("nan")},
                    {**empty_intent(), "ingredients": ["x" * 151]}]:
            with self.assertRaises(ValueError):
                validate_intent(bad)
        context = json.dumps(context_for_model(self.ready()))
        self.assertNotIn("Original source step", context)
        self.assertNotIn("source_url", context)

    def test_session_round_trip_and_model_failure_does_not_overwrite(self):
        spec = importlib.util.spec_from_file_location("meal_chat_script", ROOT / "scripts/chat.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        state = self.ready()
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "session.json"
            module.save_session(session, state)
            self.assertEqual(module.load_session(session, self.aliases), state)
            before = session.read_bytes()
            class FailingParser:
                def parse(self, text, state):
                    raise ValueError("malformed response")
            with self.assertRaises(ValueError):
                module.process_turn("换第二天", state, FailingParser(), self.connection, self.aliases, session)
            self.assertEqual(session.read_bytes(), before)
            session.write_text('{"broken":true}')
            with self.assertRaises(ValueError):
                module.load_session(session, self.aliases)


if __name__ == "__main__":
    unittest.main()
