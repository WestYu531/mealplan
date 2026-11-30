"""M3 web flow and graph persistence; no network or model calls."""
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
from test_complete_lunch import m3_catalog,parsed
from meal_agent.complete_lunch import compose_complete
from meal_agent.quantified import make_plan,validate_request,with_inventory_feedback
from meal_agent.quantified_storage import save_quantified,load_quantified
from meal_agent.service import execute_turn,graph_available
from meal_agent.conversation import new_state
from meal_agent.storage import load_session


def ready_plan(catalog):
    request=validate_request({'days':2,'complete_lunch':True},catalog)
    meals=[]
    for day,key in [(1,'western:C02'),(2,'western:C03')]:
        recipe=next(r for r in catalog['recipes'] if r['id']==key)
        meals.append({**compose_complete(recipe,'1',catalog,request,{'staple_id':'ST01','side_id':'western:V01'}),'day':day})
    return with_inventory_feedback(make_plan(meals,request,catalog),catalog)


class M3PersistenceTests(unittest.TestCase):
    def test_component_swap_publishes_via_graph_and_restores_exactly(self):
        if not graph_available(): self.skipTest('LangGraph runtime is required for this test')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'data/verified').mkdir(parents=True)
            catalog=m3_catalog();(root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en',quantity_plan=ready_plan(catalog))
            from meal_agent.storage import session_path
            parser=MagicMock();path=session_path(root,'m3-graph')
            outcome=execute_turn('Change day one staple to potato',state,parser,None,{},root,path,workflow='langgraph',
                direct_intent=parsed({'replacement_component':{'role':'staple','id':'ST03'}},action='replace',replace_day=1))
            self.assertEqual(outcome['status'],'replaced')
            parser.parse.assert_not_called()
            self.assertEqual(load_session(path,{})['quantity_plan'],outcome['state']['quantity_plan'])
            self.assertEqual(load_quantified(root,outcome['state']['quantity_plan_id']),outcome['state']['quantity_plan'])
            self.assertIn('publish_plan',outcome['workflow_trace'])


@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Streamlit required')
class M3UITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest=AppTest;self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        (self.root/'data/verified').mkdir(parents=True)
        self.catalog=m3_catalog()
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(self.catalog))
        self.env=patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(self.root),'GOOGLE_CLOUD_PROJECT':'offline-test'})
        self.env.start()
        self.model=patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('No live call expected'))
        self.mock=self.model.start()
    def tearDown(self):
        self.model.stop();self.env.stop();self.tmp.cleanup()
    def app(self,query):
        app=self.AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
        app.query_params.update(query);app.run();self.assertFalse(app.exception)
        return app

    def test_form_defaults_to_complete_lunch_and_can_restore(self):
        app=self.app({'mode':'quantified'})
        self.assertTrue(app.checkbox(key='w_complete').value)
        app.number_input(key='w_days').set_value(2)
        next(b for b in app.button if b.label=='Generate Western plan').click().run()
        self.assertFalse(app.exception)
        plan=app.session_state['q_plan']
        self.assertTrue(plan['request']['complete_lunch'])
        self.assertTrue(all(m['component_presence']['has_staple'] and m['component_presence']['has_vegetables'] for m in plan['meals']))
        restored=self.app({'mode':'quantified','qplan':app.session_state['q_plan_id']})
        self.assertEqual(restored.session_state['q_plan'],plan)
        self.assertTrue(restored.checkbox(key='w_complete').value)
        self.mock.assert_not_called()

    def test_form_component_swap_preserves_other_days_and_downloads(self):
        plan=ready_plan(self.catalog);identifier,_=save_quantified(self.root,plan,self.catalog)
        app=self.app({'mode':'quantified','qplan':identifier})
        app.selectbox(key='q_staple_choice_1').set_value('ST03')
        app.button(key='q_staple_swap_1').click().run()
        self.assertFalse(app.exception)
        revised=app.session_state['q_plan']
        self.assertEqual(revised['meals'][0]['component_selection']['staple_id'],'ST03')
        self.assertEqual(revised['meals'][1],plan['meals'][1])
        self.assertEqual(len(app.get('download_button')),2)
        self.assertTrue(any('Project-authored formulation' in c.value for c in app.caption))
        self.mock.assert_not_called()

    def test_chat_component_button_uses_persisted_workflow_without_model(self):
        from meal_agent.storage import save_session,session_path
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en',quantity_plan=ready_plan(self.catalog))
        save_session(session_path(self.root,'m3-ui'),state)
        app=self.app({'session':'m3-ui'})
        app.selectbox(key='chatq_staple_choice_1').set_value('ST03')
        app.button(key='chatq_staple_swap_1').click().run()
        self.assertFalse(app.exception)
        plan=app.session_state['meal_state']['quantity_plan']
        self.assertEqual(plan['meals'][0]['component_selection']['staple_id'],'ST03')
        self.assertEqual(plan['meals'][1]['components'],state['quantity_plan']['meals'][1]['components'])
        self.mock.assert_not_called()

    def test_fixed_staple_conflict_keeps_saved_form_plan(self):
        plan=ready_plan(self.catalog)
        plan['request']['staple_component_id']='ST01'
        identifier,_=save_quantified(self.root,plan,self.catalog)
        app=self.app({'mode':'quantified','qplan':identifier})
        old=copy.deepcopy(app.session_state['q_plan'])
        app.selectbox(key='q_staple_choice_1').set_value('ST03')
        app.button(key='q_staple_swap_1').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['q_plan'],old)
        self.assertTrue(any('No replacement component' in w.value for w in app.warning))


if __name__=='__main__':unittest.main()
