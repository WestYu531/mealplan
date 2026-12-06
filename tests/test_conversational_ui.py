"""Real Streamlit reruns in a temporary project, with cloud/model calls forbidden."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from test_complete_lunch import m3_catalog
from meal_agent.storage import load_session,session_path
from meal_agent.quantified import validate_plan


@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Install UI dependencies')
class ConversationalUITests(unittest.TestCase):
    def test_pantry_then_plan_then_draft_swap_and_incremental_confirmation(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'config',root/'config')
            (root/'data/verified').mkdir(parents=True)
            catalog=m3_catalog();(root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root)}),patch('meal_agent.local_parsers.LocalIntentParser.parse',side_effect=AssertionError('Unexpected model call')) as model:
                app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
                app.text_area(key='western_request').set_value('I have some chicken')
                next(b for b in app.button if b.label=='Send').click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state['meal_state']['quantity_pending']['questions'],[])
                self.assertFalse(any(w.label.startswith('Amount for') for w in app.number_input))
                app.button(key='western_start_measuring').click().run()
                next(w for w in app.selectbox if w.label=='Specific food for chicken').set_value('chicken_breast')
                next(w for w in app.number_input if w.label=='Amount for chicken').set_value(500)
                next(w for w in app.checkbox if w.label.startswith('For chicken:')).check()
                next(w for w in app.selectbox if w.label=='Number of lunches').set_value(3)
                next(b for b in app.button if b.label=='Confirm and plan').click().run()
                self.assertFalse(app.exception);state=copy.deepcopy(app.session_state['meal_state'])
                self.assertIsNone(state['quantity_pending']);validate_plan(state['quantity_plan'],catalog)
                app.chat_input(key='western_chat').set_value('别这么麻烦').run()
                self.assertFalse(app.exception);state=copy.deepcopy(app.session_state['meal_state'])
                self.assertTrue(state['quantity_plan']['request']['prefer_simple'])
                app.chat_input(key='western_chat').set_value('I just found some beef').run()
                self.assertFalse(app.exception)
                self.assertFalse(app.button(key='chatq_replace_2').disabled)
                app.chat_input(key='western_chat').set_value('Change it').run()
                self.assertFalse(app.exception)
                app.button(key='western_choose_day_2').click().run()
                self.assertFalse(app.exception)
                self.assertTrue(app.session_state['meal_state']['quantity_pending']['defer_measurement'])
                app.button(key='western_start_measuring').click().run()
                self.assertFalse(any(w.label=='Amount for chicken_breast' for w in app.number_input))
                self.assertFalse(any(w.label=='Number of lunches' for w in app.selectbox))
                next(w for w in app.selectbox if w.label=='Specific food for beef').set_value('beef_sirloin')
                next(w for w in app.number_input if w.label=='Amount for beef').set_value(300)
                next(w for w in app.checkbox if w.label.startswith('For beef:')).check()
                next(b for b in app.button if b.label=='Confirm and plan').click().run()
                self.assertFalse(app.exception)
                state=copy.deepcopy(app.session_state['meal_state']);self.assertIsNone(state['quantity_pending'])
                validate_plan(state['quantity_plan'],catalog)
                request=state['quantity_plan']['request']
                self.assertEqual({x['ingredient']:x['quantity'] for x in request['inventory']},{'beef_sirloin':'300','chicken_breast':'500'})
                self.assertTrue(request['prefer_simple']);self.assertEqual(request['days'],3)
                name=app.query_params['session'];self.assertEqual(load_session(session_path(root,name),{})['quantity_plan'],state['quantity_plan'])
                restored=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                restored.query_params['session']=name;restored.run()
                self.assertFalse(restored.exception);self.assertEqual(restored.session_state['meal_state']['quantity_plan'],state['quantity_plan'])
                model.assert_not_called()

    def test_conflicting_swap_has_keep_and_explicit_allow_buttons(self):
        from streamlit.testing.v1 import AppTest
        from meal_agent.quantified import plan_quantified
        from meal_agent.western_chat_ui import fresh_state
        from meal_agent.storage import save_session
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'config',root/'config')
            (root/'data/verified').mkdir(parents=True)
            catalog=m3_catalog();(root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            state=fresh_state();state['quantity_plan']=plan_quantified(catalog,{'days':3,'inventory':[],
                'protein_groups':['beef','lamb'],'complete_lunch':True})
            self.assertEqual(state['quantity_plan']['status'],'estimated')
            original=copy.deepcopy(state['quantity_plan'])
            save_session(session_path(root,'conflict-test'),state)
            with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root)}),patch('meal_agent.local_parsers.LocalIntentParser.parse',side_effect=AssertionError('Unexpected model call')) as model:
                app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                app.query_params['session']='conflict-test';app.run()
                app.chat_input(key='western_chat').set_value('Replace day two with fish').run()
                self.assertFalse(app.exception);self.assertEqual(app.session_state['meal_state']['quantity_plan'],original)
                app.button(key='western_keep_conditions').click().run()
                self.assertFalse(app.exception);self.assertNotIn('dialogue_conflict',app.session_state['meal_state'])
                self.assertEqual(app.session_state['meal_state']['quantity_plan'],original)
                app.chat_input(key='western_chat').set_value('Replace day two with fish').run()
                app.button(key='western_allow_conflict').click().run()
                self.assertFalse(app.exception)
                plan=app.session_state['meal_state']['quantity_plan'];validate_plan(plan,catalog)
                self.assertEqual(plan['request']['protein_groups'],['beef','fish','lamb'])
                for before,after in zip(original['meals'],plan['meals']):
                    if before['day']!=2:self.assertEqual(before['recipe_id'],after['recipe_id'])
                model.assert_not_called()



if __name__=='__main__':unittest.main()
