"""English Western UI acceptance, with synthetic data and no model calls."""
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
sys.path.insert(0,str(ROOT/'src'))
from western_fixture import catalog_fixture
from quantified_fixture import catalog_fixture as legacy_fixture
from meal_agent.quantified import plan_quantified
from meal_agent.quantified_storage import save_quantified


@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Install requirements-ui.txt')
class WesternUITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest=AppTest
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        (self.root/'data/verified').mkdir(parents=True)
        self.catalog=catalog_fixture()
        self.legacy=legacy_fixture()
        for name,catalog in [('western_catalog.json',self.catalog),('quantified_catalog.json',self.legacy)]:
            (self.root/'data/verified'/name).write_text(json.dumps(catalog))
        self.env=patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(self.root),'GOOGLE_CLOUD_PROJECT':'offline-test'})
        self.env.start()
        self.model=patch('meal_agent.local_parsers.LocalIntentParser.parse',side_effect=AssertionError('No model call expected'))
        self.mock=self.model.start()

    def tearDown(self):
        self.model.stop()
        self.env.stop()
        self.tmp.cleanup()

    def app(self,query=None):
        app=self.AppTest.from_file(str(ROOT/'app.py'),default_timeout=20)
        app.query_params.update(query or {"mode":"quantified"})
        app.run()
        self.assertEqual([x.message for x in app.exception],[])
        return app

    def submit(self,app):
        next(b for b in app.button if b.label=='Generate plan').click().run()
        self.assertEqual([x.message for x in app.exception],[])

    def test_generate_swap_restore_and_download(self):
        app=self.app()
        self.assertEqual(app.title[0].value,'Portions & nutrition')
        app.button(key='w_example').click().run()
        app.multiselect(key='w_groups').set_value(['pork'])
        app.selectbox(key='w_side').set_value('western:V01')
        self.submit(app)
        original=copy.deepcopy(app.session_state['q_plan'])
        self.assertEqual(original['request']['protein_groups'],['pork'])
        self.assertEqual(original['request']['side_recipe_id'],'western:V01')
        self.assertEqual(len(original['meals']),3)
        app.button(key='q_replace_2').click().run()
        self.assertEqual([x.message for x in app.exception],[])
        revised=app.session_state['q_plan']
        self.assertNotEqual(revised['meals'][1]['recipe_id'],original['meals'][1]['recipe_id'])
        for i in [0,2]:
            self.assertEqual(revised['meals'][i]['ingredients_g'],original['meals'][i]['ingredients_g'])
        restored=self.app({'mode':'quantified','qplan':app.session_state['q_plan_id']})
        self.assertEqual(restored.session_state['q_plan'],revised)
        self.assertEqual(restored.multiselect(key='w_groups').value,['pork'])
        self.assertEqual(restored.selectbox(key='w_side').value,'western:V01')
        self.assertEqual(len(restored.get('download_button')),2)
        self.mock.assert_not_called()

    def test_bad_goal_and_bad_unit_keep_previous_plan(self):
        app=self.app()
        app.multiselect(key='w_groups').set_value(['chicken'])
        self.submit(app)
        old=copy.deepcopy(app.session_state['q_plan'])
        app.number_input(key='w_protein_min').set_value(1000.0)
        self.submit(app)
        self.assertEqual(app.session_state['q_plan'],old)
        self.assertTrue(any('No constraints were relaxed' in x.value for x in app.warning))
        app.session_state['w_inventory_rows']=[{'Ingredient':'chicken breast','Amount':None,'Unit':'g'}]
        self.submit(app)
        self.assertEqual(app.session_state['q_plan'],old)
        self.assertTrue(app.error)

    def test_example_inventory_fills_table_and_restores_from_saved_plan(self):
        app=self.app()
        app.button(key='w_example').click().run()
        rows=app.session_state['w_inventory_rows']
        self.assertEqual([r['Unit'] for r in rows],['g']*len(rows))
        self.assertIn('chicken breast',[r['Ingredient'] for r in rows])
        self.submit(app)
        inventory=app.session_state['q_plan']['request']['inventory']
        self.assertEqual(len(inventory),len(rows))
        restored=self.app({'mode':'quantified','qplan':app.session_state['q_plan_id']})
        self.assertEqual(sorted(r['Ingredient'] for r in restored.session_state['w_inventory_rows']),sorted(r['Ingredient'] for r in rows))
        first=restored.session_state['w_inventory_rows'][0]['id']
        restored.button(key=f'w_inv_{first}_remove').click().run()
        self.assertEqual(len(restored.session_state['w_inventory_rows']),len(rows)-1)
        restored.button(key='w_inv_add').click().run()
        self.assertEqual(restored.session_state['w_inventory_rows'][-1]['Ingredient'],None)
        self.assertEqual(restored.selectbox(key='w_side').value,'auto')

    def test_handoff_preserves_filters_and_chat_day_edit(self):
        from meal_agent.intent import empty_intent
        app=self.app()
        app.multiselect(key='w_groups').set_value(['beef'])
        app.selectbox(key='w_side').set_value('western:V02')
        self.submit(app)
        old=copy.deepcopy(app.session_state['q_plan'])
        app.button(key='q_to_chat').click().run()
        self.assertEqual([x.message for x in app.exception],[])
        self.assertEqual(app.session_state['meal_state']['quantity_plan'],old)
        self.mock.assert_not_called()
        self.mock.side_effect=None
        self.mock.return_value=({**empty_intent('plan'),'planning_mode':'quantified','days':2},{'total_tokens':20})
        app.chat_input[0].set_value('Change to two days').run()
        self.assertEqual([x.message for x in app.exception],[])
        request=app.session_state['meal_state']['quantity_plan']['request']
        self.assertEqual(request['days'],2)
        self.assertEqual(request['protein_groups'],['beef'])
        self.assertEqual(request['side_recipe_id'],'western:V02')

    def test_legacy_saved_plan_remains_available_and_can_start_new_western_plan(self):
        old=plan_quantified(self.legacy,{'days':2})
        identifier,_=save_quantified(self.root,old,self.legacy)
        app=self.app({'mode':'quantified','qplan':identifier})
        self.assertEqual(app.session_state['q_plan'],old)
        next(b for b in app.button if b.label=='Start a new Western recipe plan').click().run()
        self.assertEqual([x.message for x in app.exception],[])
        self.assertTrue(any(b.label=='Generate plan' for b in app.button))
        self.assertTrue((self.root/'data/processed/quantified-plans'/identifier/'plan.json').exists())


if __name__=='__main__': unittest.main()
