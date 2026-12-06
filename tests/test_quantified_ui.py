import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import shutil
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from quantified_fixture import catalog_fixture


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Install requirements-ui.txt for quantity UI tests")
class QuantifiedUITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest = AppTest
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT/"config",self.root/"config")
        folder = self.root / "data/verified"
        folder.mkdir(parents=True)
        (folder / "quantified_catalog.json").write_text(json.dumps(catalog_fixture()))
        self.environment = patch.dict(os.environ, {"MEALPLAN_PROJECT_ROOT":str(self.root),"GOOGLE_CLOUD_PROJECT":"offline-test-project"})
        self.environment.start()
        self.model = patch("meal_agent.local_parsers.LocalIntentParser.parse", side_effect=AssertionError("Quantity workflow must not call a model"))
        self.mock_model = self.model.start()

    def tearDown(self):
        self.model.stop()
        self.environment.stop()
        self.temporary.cleanup()

    def app(self):
        app = self.AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        app.query_params["mode"] = "quantified"
        app.run()
        self.assertEqual([item.message for item in app.exception], [])
        return app

    def submit(self, app):
        next(button for button in app.button if button.label == "Plan my lunches").click().run()
        self.assertEqual([item.message for item in app.exception], [])

    def test_generate_replace_and_restore_with_quantities_without_big_index(self):
        app = self.app()
        app.button(key="q_example").click().run()
        app.checkbox(key="q_require_meat").check()
        self.submit(app)
        original = copy.deepcopy(app.session_state["q_plan"])
        self.assertEqual(len(original["meals"]),3)
        self.assertTrue(all(meal["contains_meat"] for meal in original["meals"]))
        self.assertEqual(original["request"]["targets"],{})
        app.button(key="q_replace_2").click().run()
        self.assertEqual([item.message for item in app.exception], [])
        revised = app.session_state["q_plan"]
        self.assertNotEqual(revised["meals"][1]["recipe_id"],original["meals"][1]["recipe_id"])
        for index in [0,2]:
            for key in ["recipe_id","portion_factor","ingredients_g","nutrition"]:
                self.assertEqual(revised["meals"][index][key],original["meals"][index][key])
        identifier = app.session_state["q_plan_id"]
        restored = self.AppTest.from_file(str(ROOT/"app.py"),default_timeout=20)
        restored.query_params.update({"mode":"quantified","qplan":identifier})
        restored.run()
        self.assertEqual([item.message for item in restored.exception], [])
        self.assertEqual(restored.session_state["q_plan"], revised)
        self.assertIn("500 g",restored.text_area(key="q_inventory").value)
        self.assertTrue(restored.checkbox(key="q_require_meat").value)
        self.mock_model.assert_not_called()

    def test_infeasible_goal_or_unknown_unit_keeps_previous_version(self):
        app=self.app()
        app.button(key="q_example").click().run()
        self.submit(app)
        before=copy.deepcopy(app.session_state["q_plan"])
        identifier=app.session_state["q_plan_id"]
        app.number_input(key="q_protein_min").set_value(1000.0)
        self.submit(app)
        self.assertEqual(app.session_state["q_plan"],before)
        self.assertEqual(app.session_state["q_plan_id"],identifier)
        self.assertTrue(any("Too few different lunches" in item.value for item in app.warning))
        app.text_area(key="q_inventory").set_value("鸡胸肉 2 个")
        self.submit(app)
        self.assertEqual(app.session_state["q_plan"],before)
        self.assertTrue(any("个数" in item.value for item in app.error))
        self.mock_model.assert_not_called()

    def test_form_plan_handoff_to_chat_preserves_stock_and_needs_no_big_index(self):
        from meal_agent.intent import empty_intent
        app=self.app()
        app.button(key="q_example").click().run()
        self.submit(app)
        original=copy.deepcopy(app.session_state["q_plan"])
        app.button(key="q_to_chat").click().run()
        self.assertEqual([item.message for item in app.exception],[])
        self.assertEqual(len(app.chat_input),1)
        self.assertEqual(app.session_state["meal_state"]["quantity_plan"],original)
        self.mock_model.assert_not_called()
        parsed=empty_intent("plan")
        parsed["days"]=2
        self.mock_model.side_effect=None
        self.mock_model.return_value=(parsed,{"total_tokens":20})
        app.chat_input[0].set_value("改成两天").run()
        self.assertEqual([item.message for item in app.exception],[])
        result=app.session_state["meal_state"]["quantity_plan"]
        self.assertEqual(result["request"]["days"],2)
        self.assertEqual(result["request"]["inventory"],original["request"]["inventory"])


if __name__ == "__main__":
    unittest.main()
