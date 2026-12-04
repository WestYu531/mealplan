"""Publication boundaries, version restoration and web operation without a model."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from prep_fixture import fixture,seeded_plan,write_fixture
from meal_agent.meal_prep_conversation import fresh_prep_state,empty_prep_intent,state_from_request
from meal_agent.meal_prep_storage import (prep_session_path,load_prep_state,save_prep_plan,load_prep_plan)
from meal_agent.meal_prep_workflow import execute_prep_turn
from meal_agent.meal_prep_data import load_prep_library,library_digest
from meal_agent.meal_prep import validate_prep_request
from meal_agent.service import graph_available


class PrepWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.catalog,self.library,self.request=fixture();write_fixture(self.root,self.catalog,self.library)
        self.request=validate_prep_request(self.request,self.catalog)
    def tearDown(self):self.tmp.cleanup()
    def create(self,workflow='legacy'):
        return execute_prep_turn('Confirmed form',fresh_prep_state(),MagicMock(),self.root,prep_session_path(self.root,'unit'),
            direct_intent=empty_prep_intent(),form_request=self.request,workflow=workflow)
    def test_graph_and_legacy_publish_equivalent_plans_without_model_calls(self):
        if not graph_available():self.skipTest('LangGraph required')
        first=self.create('langgraph');second=self.create('legacy')
        self.assertEqual(first['state']['plan'],second['state']['plan'])
        self.assertIn('publish_plan',first['workflow_trace'])
        self.assertEqual(load_prep_plan(self.root,second['state']['plan_id']),second['state']['plan'])
        self.assertEqual(load_prep_state(self.root,'unit'),second['state'])
    def test_provider_failure_does_not_mutate_or_write_existing_state(self):
        first=self.create();before=copy.deepcopy(first['state']);path=prep_session_path(self.root,'unit');body=path.read_bytes()
        parser=MagicMock();parser.parse.side_effect=RuntimeError('simulated provider failure')
        with self.assertRaises(RuntimeError):execute_prep_turn('Change it',before,parser,self.root,path,workflow='legacy')
        self.assertEqual(before,first['state']);self.assertEqual(path.read_bytes(),body);parser.parse.assert_called_once()
    def test_session_write_failure_removes_only_the_new_artifact(self):
        first=self.create();path=prep_session_path(self.root,'unit');body=path.read_bytes()
        parent=self.root/'data/processed/meal-prep-plans';files=set(parent.iterdir())
        intent=empty_prep_intent('replace');intent['swap_day']=4
        with patch('meal_agent.meal_prep_workflow.save_session',side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):execute_prep_turn('Swap day four',first['state'],None,self.root,path,direct_intent=intent,workflow='legacy')
        self.assertEqual(set(parent.iterdir()),files);self.assertEqual(path.read_bytes(),body)
    def test_original_library_restores_after_current_library_changes(self):
        plan=seeded_plan(self.catalog,self.library,self.request);name,_=save_prep_plan(self.root,plan,self.catalog,self.library)
        archive=self.root/'data/verified/meal-prep-archive';archive.mkdir()
        (archive/(self.library['library_sha256']+'.json')).write_text(json.dumps(self.library))
        current=copy.deepcopy(self.library);current['scope']+=' New document release.';current['library_sha256']=library_digest(current)
        (self.root/'data/verified/meal_prep_library.json').write_text(json.dumps(current))
        self.assertEqual(load_prep_plan(self.root,name),plan)
        self.assertEqual(load_prep_library(self.root,plan)[1],self.library)
    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ValueError):prep_session_path(self.root,'../../outside')
        with self.assertRaises(ValueError):load_prep_plan(self.root,'../../outside')


@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Streamlit required')
class PrepUITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest=AppTest;self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        self.catalog,self.library,self.request=fixture();write_fixture(self.root,self.catalog,self.library)
        self.env=patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(self.root),'GOOGLE_CLOUD_PROJECT':'offline-test'});self.env.start()
        self.model=patch('meal_agent.meal_prep_conversation.PrepIntentParser.parse',side_effect=AssertionError('No live call expected'));self.mock=self.model.start()
    def tearDown(self):self.model.stop();self.env.stop();self.tmp.cleanup()
    def app(self,name=None):
        app=self.AppTest.from_file(str(ROOT/'app.py'),default_timeout=30);app.query_params['mode']='prep'
        if name:app.query_params['prep_session']=name
        app.run();self.assertFalse(app.exception);return app
    def seed(self):
        from meal_agent.storage import save_session
        state=fresh_prep_state();state['plan']=seeded_plan(self.catalog,self.library,self.request)
        state=state_from_request(state,state['plan']['request'],self.catalog)
        name='m4-ui';save_session(prep_session_path(self.root,name),state);return name,state
    def test_five_day_workspace_generates_from_confirmed_form_and_restores(self):
        app=self.app()
        self.assertTrue(app.button(key='p4_generate').disabled)
        for key in ['p4_freezer','p4_safety']:app.checkbox(key=key).check()
        app.run()
        self.assertFalse(app.button(key='p4_generate').disabled)
        app.button(key='p4_generate').click().run()
        self.assertFalse(app.exception)
        plan=app.session_state['prep_state']['plan'];self.assertEqual(len(plan['meals']),5)
        restored=self.app(app.query_params['prep_session'])
        self.assertEqual(restored.session_state['prep_state']['plan'],plan)
        self.mock.assert_not_called()
    def test_swap_button_updates_saved_plan_batches_and_downloads(self):
        name,state=self.seed();app=self.app(name)
        app.selectbox(key='p4_main_choice_4').set_value('western:F01');app.button(key='p4_swap_4').click().run()
        self.assertFalse(app.exception);plan=app.session_state['prep_state']['plan']
        self.assertEqual(plan['meals'][3]['recipe_id'],'western:F01')
        for i in [0,1,2,4]:self.assertEqual(plan['meals'][i],state['plan']['meals'][i])
        self.assertNotEqual(plan['batches'],state['plan']['batches'])
        self.assertEqual(len(app.get('download_button')),3);self.mock.assert_not_called()
    def test_unsafe_form_change_keeps_saved_plan_and_cancellation_recovers(self):
        name,state=self.seed();app=self.app(name);app.checkbox(key='p4_freezer').uncheck()
        app.button(key='p4_generate').click().run()
        self.assertFalse(app.exception);self.assertEqual(app.session_state['prep_state']['plan'],state['plan'])
        self.assertTrue(any('72-hour' in w.value or '72-hour' in w.value for w in app.warning))
        app.button(key='p4_cancel').click().run();self.assertFalse(app.exception)
        self.assertTrue(app.checkbox(key='p4_freezer').value)
    def test_restored_form_shows_auto_components_and_combined_safety(self):
        name,state=self.seed();app=self.app(name)
        self.assertTrue(app.checkbox(key='p4_safety').value)
        expected=state['plan']['request']['lunch']
        self.assertEqual(app.selectbox(key='p4_staple').value,expected.get('staple_component_id') or 'auto')
        self.assertEqual(app.selectbox(key='p4_side').value,expected.get('side_recipe_id') or 'auto')
        self.assertEqual(app.button(key='p4_generate').label,'Update five-day prep plan')

    def test_form_update_is_blocked_while_chat_foods_await_confirmation(self):
        from meal_agent.storage import save_session
        name,state=self.seed()
        state['items'].append({'ingredient':'some chicken','quantity':None,'unit':None})
        save_session(prep_session_path(self.root,name),state)
        app=self.app(name)
        self.assertTrue(app.button(key='p4_generate').disabled)
        self.assertTrue(any('drop them' in w.value for w in app.warning))

    def test_new_prep_conversation_keeps_saved_files(self):
        name,state=self.seed();app=self.app(name)
        app.button(key='p4_new').click().run();self.assertFalse(app.exception)
        self.assertIsNone(app.session_state['prep_state']['plan'])
        self.assertTrue(prep_session_path(self.root,name).exists())


if __name__=='__main__':unittest.main()
