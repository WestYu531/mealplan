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
        self.parser=patch('meal_agent.local_parsers.LocalIntentParser.parse',side_effect=AssertionError('Unexpected model call'))
        self.model=self.parser.start()
    def tearDown(self): self.parser.stop();self.environment.stop();self.tmp.cleanup()
    def app(self,query=None):
        app=self.AppTest.from_file(str(ROOT/'app.py'),default_timeout=20)
        if query: app.query_params.update(query)
        app.run();self.assertEqual([e.message for e in app.exception],[])
        return app
    def send(self,app,text,parsed):
        count=self.model.call_count
        from meal_agent.dialogue_policy import direct_edit
        from meal_agent.quantified import load_active_catalog
        current=app.session_state['meal_state']
        expected_calls=int(direct_edit(text,current,load_active_catalog(self.root,current.get('quantity_plan'))) is None)
        self.model.side_effect=None;self.model.return_value=(parsed,{'total_tokens':10})
        app.chat_input(key='western_chat').set_value(text).run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(self.model.call_count-count,expected_calls)
    def demo(self,app):
        app.button(key='western_chat_example').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        return copy.deepcopy(app.session_state['meal_state']['quantity_plan'])

    def test_simple_language_health_question_and_preference_button_need_no_model(self):
        app=self.app();old=self.demo(app)
        app.chat_input(key='western_chat').set_value('can you help choose some easy meal').run()
        self.assertFalse(app.exception)
        state=app.session_state['meal_state'];plan=state['quantity_plan']
        self.assertIsNone(state['quantity_pending'])
        self.assertTrue(plan['request']['prefer_simple'])
        self.assertEqual(plan['request']['inventory'],old['request']['inventory'])
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        app.chat_input(key='western_chat').set_value('make it healthier').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['meal_state']['quantity_plan'],plan)
        self.assertIsNone(app.session_state['meal_state']['quantity_pending'])
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        app.button(key='western_simple_preference').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.session_state['meal_state']['quantity_plan']['request']['prefer_simple'])
        restored=self.app({'session':app.query_params['session']})
        self.assertFalse(restored.session_state['meal_state']['quantity_plan']['request']['prefer_simple'])
        self.model.assert_not_called()

    def test_fat_loss_goal_requires_review_then_restores_confirmed_targets(self):
        app=self.app();old=self.demo(app)
        app.chat_input(key='western_chat').set_value('I want to lose fat').run()
        self.assertFalse(app.exception)
        state=app.session_state['meal_state']
        self.assertEqual(state['quantity_plan'],old)
        self.assertEqual(state['health_goal']['status'],'needs_confirmation')
        self.assertTrue(any('has not been updated' in x.value for x in app.info))
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        app.radio(key='health_goal_mode').set_value('I have my own targets').run()
        app.number_input(key='health_protein_own').set_value(15.0)
        next(b for b in app.button if b.label=='Confirm targets and replan').click().run()
        self.assertFalse(app.exception)
        state=app.session_state['meal_state']
        self.assertEqual(state['health_goal']['status'],'targets_applied')
        self.assertEqual(state['quantity_plan']['request']['targets']['protein_g']['min'],'15')
        self.assertEqual(state['quantity_plan']['request']['inventory'],old['request']['inventory'])
        restored=self.app({'session':app.query_params['session']})
        self.assertEqual(restored.session_state['meal_state']['health_goal'],state['health_goal'])
        restored.chat_input(key='western_chat').set_value('I want to lose fat').run()
        self.assertFalse(restored.exception)
        self.assertIsNone(restored.radio(key='health_goal_mode').value)
        self.assertEqual(restored.session_state['meal_state']['quantity_plan'],state['quantity_plan'])
        restored.button(key='health_goal_clear').click().run()
        self.assertFalse(restored.exception)
        self.assertEqual(restored.session_state['meal_state']['health_goal']['status'],'dismissed')
        self.assertEqual(restored.session_state['meal_state']['quantity_plan'],state['quantity_plan'])
        self.model.assert_not_called()

    def test_four_input_profile_recommends_without_manual_macros_then_eat_well(self):
        from test_complete_lunch import m3_catalog
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(m3_catalog()))
        app=self.app();old=self.demo(app)
        app.button_group(key='health_selected_goal').set_value('fat_loss').run()
        self.assertFalse(app.exception)
        self.assertEqual({w.key for w in app.number_input if w.key.startswith('health_profile_')},
                         {'health_profile_age','health_profile_height','health_profile_weight'})
        app.selectbox(key='health_profile_sex').set_value('male')
        app.number_input(key='health_profile_age').set_value(30)
        app.number_input(key='health_profile_height').set_value(175.0)
        app.number_input(key='health_profile_weight').set_value(70.0)
        next(b for b in app.button if b.label=='Recommend lunches').click().run()
        self.assertFalse(app.exception)
        state=copy.deepcopy(app.session_state['meal_state'])
        self.assertEqual(state['health_goal']['status'],'targets_applied')
        self.assertEqual(state['nutrition_profile'],{'sex':'male','age':30,'height_cm':'175.0','weight_kg':'70.0'})
        self.assertTrue(state['quantity_plan']['request']['targets'])
        self.assertEqual(state['quantity_plan']['request']['inventory'],old['request']['inventory'])
        app.button_group(key='health_selected_goal').set_value('eat_well').run()
        self.assertFalse(app.exception)
        self.assertFalse(any(w.key.startswith('health_profile_') for w in app.number_input))
        app.button(key='health_eat_well').click().run();self.assertFalse(app.exception)
        state=copy.deepcopy(app.session_state['meal_state'])
        self.assertEqual(state['health_goal']['status'],'targets_applied')
        self.assertEqual(state['health_goal']['purpose'],'eat_well')
        self.assertEqual(state['quantity_plan']['request']['targets'],{})
        restored=self.app({'session':app.query_params['session']})
        self.assertEqual(restored.session_state['meal_state']['health_goal'],state['health_goal'])
        self.assertEqual(restored.session_state['meal_state']['nutrition_profile'],state['nutrition_profile'])
        self.model.assert_not_called()

    def test_eat_well_on_a_fresh_chat_needs_no_profile(self):
        app=self.app()
        app.button_group(key='health_selected_goal').set_value('eat_well').run()
        self.assertFalse(app.exception)
        self.assertFalse(any(w.key.startswith('health_profile_') for w in app.number_input))
        app.button(key='health_eat_well').click().run()
        self.assertFalse(app.exception)
        state=app.session_state['meal_state']
        self.assertNotIn('nutrition_profile',state)
        self.assertEqual(state['health_goal']['purpose'],'eat_well')
        self.assertTrue(state['quantity_pending'])
        self.model.assert_not_called()

    def test_home_opens_a_fresh_welcome_conversation(self):
        app=self.app();self.demo(app)
        old=app.query_params['session']
        app.button_group(key='top_nav').set_value('home').run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertNotEqual(app.query_params['session'],old)
        self.assertEqual(app.session_state['planner_task'],'plan')
        self.assertEqual(app.button_group(key='top_nav').value,'home')
        self.assertTrue(any('Welcome to MealPlan' in m.value for m in app.markdown))
        app.button(key='western_chat_example').click().run()
        self.assertEqual(app.button_group(key='top_nav').value,'plan')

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

    def test_confirmed_added_food_replans_without_an_inclusion_question(self):
        app=self.app();old=self.demo(app)
        self.send(app,'I found 200 g raw edible spinach.',intent({'inventory_mode':'patch','items':[item('spinach','200','g','raw',True)]},ingredient_context='inventory'))
        state=app.session_state['meal_state']
        self.assertIsNone(state['quantity_pending'])
        self.assertIn('spinach',{i['ingredient'] for i in state['quantity_plan']['request']['inventory']})
        self.assertNotIn('spinach',state['quantity_plan']['request']['required_ingredients'])
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        self.send(app,'Include it.',intent({'addition_use':True}))
        plan=app.session_state['meal_state']['quantity_plan']
        self.assertIn('spinach',plan['request']['required_ingredients'])
        self.assertTrue(any('spinach' in m['ingredients_g'] for m in plan['meals']))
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
        next(b for b in app.button if b.label=='Generate plan').click().run()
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
        app.button_group(key='top_nav').set_value('quantified').run()
        self.assertEqual([e.message for e in app.exception],[])
        next(b for b in app.button if b.label=='Generate plan').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(app.session_state['q_plan']['request']['targets'],before)

    def test_cancel_pending_button_is_model_free_and_restores_usable_menu(self):
        app=self.app();old=self.demo(app)
        self.send(app,'I also found spinach.',intent({'inventory_mode':'patch','items':[item('spinach')]}))
        calls=self.model.call_count
        app.button(key='western_cancel_pending').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertEqual(self.model.call_count,calls)
        self.assertEqual(app.session_state['meal_state']['quantity_plan'],old)
        self.assertIsNone(app.session_state['meal_state']['quantity_pending'])
        self.assertFalse(app.button(key='chatq_replace_2').disabled)
        self.assertTrue(any('cancelled' in value.value for value in app.success))

    def test_pending_day_swap_survives_page_reload_and_finishes_after_answer(self):
        app=self.app();old=self.demo(app)
        self.send(app,'Replace a lunch with fish.',intent({'replacement_groups':['fish']},action='replace'))
        session=app.query_params['session']
        restored=self.app({'session':session})
        self.assertEqual(restored.session_state['meal_state']['quantity_pending']['replacement_groups'],['fish'])
        self.send(restored,'Day two.',intent(action='replace',replace_day=2))
        revised=restored.session_state['meal_state']['quantity_plan']
        self.assertTrue(any(key in revised['meals'][1]['ingredients_g'] for key in ['cod','salmon']))
        self.assertEqual(revised['meals'][0]['recipe_id'],old['meals'][0]['recipe_id'])

    def test_queued_swap_is_shown_and_completes_after_stock_clarification(self):
        app=self.app();old=self.demo(app)
        self.send(app,'I also have spinach; swap day two with fish.',intent({'inventory_mode':'patch','items':[item('spinach')],'replacement_groups':['fish']},action='replace',replace_day=2))
        self.assertEqual(app.session_state['meal_state']['quantity_pending']['queued_swap']['day'],2)
        self.assertTrue(app.button(key='chatq_replace_2').disabled)
        self.send(app,'200 g raw edible spinach, optional.',intent({'inventory_mode':'patch','addition_use':False,'items':[item('spinach','200','g','raw',True)]}))
        revised=app.session_state['meal_state']['quantity_plan']
        self.assertTrue(any(key in revised['meals'][1]['ingredients_g'] for key in ['cod','salmon']))
        self.assertEqual(revised['meals'][0]['recipe_id'],old['meals'][0]['recipe_id'])
        self.assertIsNone(app.session_state['meal_state']['quantity_pending'])

    def test_new_chat_clears_the_previous_form_plan_pointer_but_keeps_saved_files(self):
        app=self.app();self.demo(app)
        previous=copy.deepcopy(app.session_state['meal_state'])
        saved=Path(previous['quantity_plan_path'])
        self.assertTrue(saved.is_file())
        app.button(key='new_western_session').click().run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertIsNone(app.session_state['meal_state']['quantity_plan'])
        self.assertNotIn('qplan',app.query_params)
        self.assertTrue(saved.is_file())
        app.button_group(key='top_nav').set_value('quantified').run()
        self.assertEqual([e.message for e in app.exception],[])
        self.assertNotIn('q_plan',app.session_state)
        self.model.assert_not_called()


if __name__=='__main__': unittest.main()
