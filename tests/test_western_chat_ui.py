"""English fresh chat works without the legacy SQLite index or real model calls."""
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
from meal_agent.intent import empty_intent,empty_quantity
from test_western_chat import item,intent


@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Install requirements-ui.txt')
class WesternChatUITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest=AppTest;self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        (self.root/'data/verified').mkdir(parents=True)
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(catalog_fixture()))
        self.environment=patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(self.root),'GOOGLE_CLOUD_PROJECT':'offline-test'})
        self.environment.start()
        self.parser=patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('Unexpected model call'))
        self.model=self.parser.start()
    def tearDown(self): self.parser.stop();self.environment.stop();self.tmp.cleanup()
    def app(self,query=None):
        app=self.AppTest.from_file(str(ROOT/'app.py'),default_timeout=20)
        if query: app.query_params.update(query)
        app.run();self.assertEqual([e.message for e in app.exception],[])
        return app
    def send(self,app,text,parsed):
        count=self.model.call_count
        self.model.side_effect=None;self.model.return_value=(parsed,{'total_tokens':10})
        app.chat_input[0].set_value(text).run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(self.model.call_count,count+1)
    def demo(self,app):
        app.button(key='western_chat_example').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        return copy.deepcopy(app.session_state['meal_state']['quantity_plan'])

    def test_default_chat_demo_swap_and_restore_use_no_index_or_model(self):
        app=self.app();self.assertEqual(len(app.chat_input),1)
        original=self.demo(app);self.model.assert_not_called()
        app.button(key='chatq_replace_2').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        revised=app.session_state['meal_state']['quantity_plan']
        self.assertNotEqual(revised['meals'][1]['recipe_id'],original['meals'][1]['recipe_id'])
        self.assertEqual(revised['meals'][0]['ingredients_g'],original['meals'][0]['ingredients_g'])
        restored=self.app({'session':app.query_params['session']})
        self.assertEqual(restored.session_state['meal_state']['quantity_plan'],revised)
        self.model.assert_not_called()
        self.assertEqual(len(restored.get('download_button')),2)

    def test_added_food_pauses_swap_then_confirmation_includes_it(self):
        app=self.app();old=self.demo(app)
        self.send(app,'I found 200 g raw edible spinach.',intent({'inventory_mode':'patch','items':[item('spinach','200','g','raw',True)]},ingredient_context='inventory'))
        self.assertEqual(app.session_state['meal_state']['quantity_plan'],old)
        self.assertTrue(app.button(key='chatq_replace_2').disabled)
        self.assertTrue(any('stock only' in x.value for x in app.warning))
        self.send(app,'Include it.',intent({'addition_use':True}))
        plan=app.session_state['meal_state']['quantity_plan']
        self.assertIn('spinach',plan['request']['required_ingredients'])
        self.assertTrue(any('spinach' in m['ingredients_g'] for m in plan['meals']))
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        restored=self.app({'session':app.query_params['session']})
        self.assertEqual(restored.session_state['meal_state']['quantity_plan'],plan)
        self.assertEqual(self.model.call_count,2)

    def test_malformed_model_reply_keeps_state_and_does_not_retry_on_rerender(self):
        from meal_agent.intent import IntentResponseError
        app=self.app();old=self.demo(app)
        before=copy.deepcopy(app.session_state['meal_state'])
        self.model.side_effect=IntentResponseError('raw low-level parser error not for display')
        app.chat_input[0].set_value('Change to two days').run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(app.session_state['meal_state'],before)
        self.assertEqual(app.session_state['meal_state']['quantity_plan'],old)
        self.assertEqual(self.model.call_count,1)
        self.assertTrue(any('incomplete or invalid' in w.value for w in app.warning))
        app.run();self.assertEqual(self.model.call_count,1)

    def test_form_and_chat_handoff_preserve_required_foods_and_hidden_bounds(self):
        app=self.app({'mode':'quantified'})
        app.multiselect(key='w_required').set_value(['spinach'])
        next(b for b in app.button if b.label=='Generate Western plan').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        app.button(key='q_to_chat').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(app.session_state['meal_state']['quantity_plan']['request']['required_ingredients'],['spinach'])
        self.send(app,'Change to two days',intent(days=2))
        request=app.session_state['meal_state']['quantity_plan']['request']
        self.assertEqual(request['days'],2);self.assertEqual(request['required_ingredients'],['spinach'])

    def test_legacy_migration_copies_names_without_rewriting_original_session(self):
        from meal_agent.conversation import new_state
        from meal_agent.planning import assemble_plan
        from meal_agent.storage import save_session,session_path
        from test_planning import recipe
        state=new_state()
        state['plan']=assemble_plan([recipe('a',['beef'],title='Beef Skillet'),recipe('b',['lamb'],title='Lamb Stew')],['beef','lamb'],{},days=2)
        original=session_path(self.root,'old-session');save_session(original,state);before=original.read_bytes()
        app=self.app({'session':'old-session'})
        app.button(key='migrate_western').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertNotEqual(app.query_params['session'],'old-session')
        migrated=app.session_state['meal_state']
        self.assertEqual(migrated['conversation_family'],'western_en_v2')
        self.assertEqual({i['ingredient'] for i in migrated['quantity_pending']['items']},{'beef','lamb'})
        self.assertEqual(original.read_bytes(),before)
        self.assertIsNone(migrated['quantity_plan'])

    def test_switching_back_to_form_keeps_confirmed_macro_bounds(self):
        app=self.app();self.demo(app)
        updates=[{'nutrient':n,'bound':'max','value':v,'unit':'g'} for n,v in [('fat_g','100'),('carbohydrate_g','200'),('protein_g','1000')]]
        self.send(app,'Confirm these per-lunch macro maxima.',intent({'target_updates':updates,'target_scope':'per_meal'}))
        before=copy.deepcopy(app.session_state['meal_state']['quantity_plan']['request']['targets'])
        app.radio(key='planning_workspace').set_value('份量与营养（试用）').run()
        self.assertEqual([e.message for e in app.exception],[])
        next(b for b in app.button if b.label=='Generate Western plan').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(app.session_state['q_plan']['request']['targets'],before)


if __name__=='__main__': unittest.main()
