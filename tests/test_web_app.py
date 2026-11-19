"""Interaction tests against the actual Streamlit app with an isolated recipe DB."""
import copy
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.intent import empty_intent
from meal_agent.replacement import replace_lunch
from meal_agent.retrieval import build_index, load_aliases, open_index


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Install requirements-ui.txt for UI tests")
class WebAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from streamlit.testing.v1 import AppTest
        cls.AppTest = AppTest

    def setUp(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / "config", self.root / "config")
        self.aliases = load_aliases(self.root / "config/ingredient_aliases.json", self.root / "config/retrieval_aliases.json")
        source = self.root / "data/processed/foodcom/recipes_lunch.parquet"
        source.parent.mkdir(parents=True)
        records = []
        for identifier, extras in [("a", ["salt", "oil"]), ("b", ["salt", "rice"]),
                                   ("c", ["soy sauce", "carrot"]), ("d", ["salt", "mushroom"]),
                                   ("e", ["onion", "oil"])]:
            records.append(dict(recipe_id=identifier, title="Recipe " + identifier,
                                ingredient_names=["chicken breast", "broccoli", "egg", *extras],
                                instructions=["Source step; portions are unchanged."], total_minutes=20.0,
                                servings=4, source_url="https://www.food.com/recipe/test-1",
                                source_url_status="unverified", quality_flags=["quantity_units_not_available"],
                                precise_calculation_ready=False))
        pq.write_table(pa.Table.from_pylist(records), source)
        build_index(source, self.root / "indexes/recipes.sqlite", self.aliases)
        self.environment = patch.dict(os.environ, {"MEALPLAN_PROJECT_ROOT": str(self.root), "GOOGLE_CLOUD_PROJECT": "offline-test-project"})
        self.environment.start()
        self.model = patch("meal_agent.intent.GeminiIntentParser.parse", side_effect=AssertionError("Unexpected paid model request"))
        self.mock_model = self.model.start()

    def tearDown(self):
        self.model.stop()
        self.environment.stop()
        self.temporary.cleanup()

    def app(self):
        return self.AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()

    def assert_no_exception(self, app):
        self.assertEqual([item.message for item in app.exception], [])

    def test_example_replace_shopping_checks_downloads_and_refresh(self):
        app = self.app()
        self.assert_no_exception(app)
        self.assertIsNone(app.session_state["meal_state"]["plan"])
        app.button(key="try_example").click().run()
        self.assert_no_exception(app)
        state = copy.deepcopy(app.session_state["meal_state"])
        self.assertEqual(state["plan"]["planned_days"], 3)
        self.assertEqual(len(app.get("download_button")), 2)
        connection = open_index(self.root / "indexes/recipes.sqlite")
        try:
            expected = replace_lunch(connection, state["plan"], 2, self.aliases)
        finally:
            connection.close()
        retained = expected["change"]["shopping_retained"][0]
        removed = expected["change"]["shopping_removed"][0]
        name = app.session_state["active_session"]
        for ingredient in [retained, removed]:
            app.checkbox(key=f"shopping:{name}:{ingredient}").check().run()
            self.assert_no_exception(app)
        app.button(key="replace_2").click().run()
        self.assert_no_exception(app)
        current = app.session_state["meal_state"]
        self.assertEqual([m for m in current["plan"]["meals"] if m["day"] != 2],
                         [m for m in state["plan"]["meals"] if m["day"] != 2])
        self.assertEqual(current["plan"]["shopping_list"], expected["plan"]["shopping_list"])
        self.assertIn(retained, current["shopping_checked"])
        self.assertNotIn(removed, current["shopping_checked"])
        self.assertTrue(app.checkbox(key=f"shopping:{name}:{retained}").value)
        self.assertNotIn(removed, [item.label.split(" · ")[0] for item in app.checkbox])
        for ingredient in expected["change"]["shopping_added"]:
            self.assertFalse(app.checkbox(key=f"shopping:{name}:{ingredient}").value)
        app.run()
        self.assert_no_exception(app)
        self.assertEqual(app.session_state["meal_state"]["plan"], current["plan"])
        refreshed = self.AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        refreshed.query_params["session"] = name
        refreshed.run()
        self.assert_no_exception(refreshed)
        self.assertEqual(refreshed.session_state["meal_state"]["plan"], current["plan"])
        self.assertTrue(refreshed.checkbox(key=f"shopping:{name}:{retained}").value)
        self.mock_model.assert_not_called()

    def test_chat_submission_once_and_failed_model_preserves_plan(self):
        app = self.app()
        app.button(key="try_example").click().run()
        parsed = empty_intent("replace")
        parsed["replace_day"] = 2
        self.mock_model.side_effect = None
        self.mock_model.return_value = (parsed, {"total_tokens": 20})
        app.chat_input[0].set_value("第二天换一道菜").run()
        self.assert_no_exception(app)
        self.assertEqual(self.mock_model.call_count, 1)
        self.assertEqual(len(app.session_state["meal_state"]["plan"]["replacement_history"]), 1)
        app.run()
        self.assertEqual(self.mock_model.call_count, 1)
        before = copy.deepcopy(app.session_state["meal_state"])
        path = self.root / "data/processed/sessions" / (app.session_state["active_session"] + ".json")
        bytes_before = path.read_bytes()
        self.mock_model.side_effect = RuntimeError("credential-like internal detail MUST NOT be displayed")
        app.chat_input[0].set_value("再换一次").run()
        self.assert_no_exception(app)
        self.assertEqual(app.session_state["meal_state"], before)
        self.assertEqual(path.read_bytes(), bytes_before)
        self.assertNotIn("credential-like", " ".join(item.value for item in app.error))

    def test_new_conversation_isolated_and_old_plan_kept_on_disk(self):
        app = self.app()
        app.button(key="try_example").click().run()
        before = app.session_state["active_session"]
        plan_path = Path(app.session_state["meal_state"]["plan_path"])
        app.button(key="new_session").click().run()
        self.assert_no_exception(app)
        self.assertNotEqual(app.session_state["active_session"], before)
        self.assertIsNone(app.session_state["meal_state"]["plan"])
        self.assertTrue(plan_path.is_file())
        self.mock_model.assert_not_called()

    def test_replace_button_cannot_bypass_pending_unsupported_request(self):
        app = self.app()
        app.button(key="try_example").click().run()
        before = copy.deepcopy(app.session_state["meal_state"]["plan"])
        versions = set((self.root / "data/processed/plans").iterdir())
        parsed = empty_intent("replace")
        parsed.update(replace_day=2, unsupported_constraints=["不吃蘑菇"])
        self.mock_model.side_effect = None
        self.mock_model.return_value = (parsed, {"total_tokens": 20})
        app.chat_input[0].set_value("第二天换成不含蘑菇的").run()
        self.assert_no_exception(app)
        self.assertEqual(app.session_state["meal_state"]["plan"], before)
        app.button(key="replace_2").click().run()
        self.assert_no_exception(app)
        self.assertEqual(app.session_state["meal_state"]["plan"], before)
        self.assertEqual(set((self.root / "data/processed/plans").iterdir()), versions)
        self.assertEqual(self.mock_model.call_count, 1)
        self.assertTrue(any("不吃蘑菇" in item.value for item in app.warning))

    def test_missing_index_is_actionable_and_never_calls_model(self):
        (self.root / "indexes/recipes.sqlite").unlink()
        app = self.app()
        self.assert_no_exception(app)
        self.assertIn("索引", app.error[0].value)
        self.assertEqual(len(app.chat_input), 0)
        self.mock_model.assert_not_called()


if __name__ == "__main__":
    unittest.main()
