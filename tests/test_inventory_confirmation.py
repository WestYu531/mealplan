"""Natural-language inventory -> explicit form -> persisted plan, without model calls."""
import copy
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
from expansion_fixture import expanded_catalog
from meal_agent.inventory_confirmation import confirmation_rows,confirmation_intent,UNKNOWN,REMOVE
from meal_agent.western_chat_ui import fresh_state
from meal_agent.quantity_conversation import _slots,handle_quantity_intent
from meal_agent.storage import save_session,session_path,load_session


def pending_state(catalog):
    state=fresh_state();pending=_slots(state,catalog)
    pending.update(days=3,inventory_confirmed=True,items=[
        {'ingredient':'chicken','quantity':None,'unit':None,'state':None,'basis_confirmed':False,'identity_question':'Which cut do you have?'},
        {'ingredient':'broccoli','quantity':'600','unit':'g','state':'raw','basis_confirmed':True},
        {'ingredient':'pasta','quantity':'300','unit':'g','state':'dry','basis_confirmed':True}],
        required_mentions=['chicken','broccoli','pasta'],questions=['Which cut do you have?'])
    state['quantity_pending']=pending
    return state


def selections():
    return [{'food':food,'quantity':amount,'unit':'g','basis_confirmed':True} for food,amount in
        [('chicken_breast',500),('broccoli',600),('pasta',300)]]


class InventoryConfirmationTests(unittest.TestCase):
    def setUp(self):self.catalog=expanded_catalog();self.pending=pending_state(self.catalog)['quantity_pending']
    def test_unknown_food_is_not_selected_and_existing_fields_are_prefilled(self):
        rows=confirmation_rows(self.pending,self.catalog)
        self.assertIsNone(rows[0]['identity']);self.assertIn('chicken_thigh',rows[0]['choices'])
        self.assertIsNone(rows[0]['quantity']);self.assertFalse(rows[0]['basis_confirmed'])
        self.assertEqual(rows[1]['identity'],'broccoli');self.assertEqual(rows[1]['quantity'],'600')
        self.assertTrue(rows[1]['basis_confirmed'])
        legs=copy.deepcopy(self.pending);legs['items'][0]['ingredient']='chicken legs'
        self.assertIsNone(confirmation_rows(legs,self.catalog)[0]['identity'])
    def test_selected_reference_is_unambiguous_for_every_catalog_food(self):
        from meal_agent.western_data_quality import classify_ingredient
        for identifier,food in self.catalog['foods'].items():
            with self.subTest(food=identifier):
                result=classify_ingredient(food['label'],self.catalog['ingredient_lexicon'],self.catalog['foods'])
                self.assertEqual(result.get('food_id'),identifier)
        # Merely mentioning a category in chat must still require a choice.
        for name in ['salmon','ground beef','rice','vegetables']:
            self.assertEqual(classify_ingredient(name,self.catalog['ingredient_lexicon'],self.catalog['foods'])['status'],'clarification_required')

    def test_options_stay_in_the_named_food_family(self):
        lex=self.catalog['ingredient_lexicon']
        vegetables=next(c['candidate_food_ids'] for c in lex['categories'] if c['id']=='vegetables')
        for name,expected in [('beef',{'beef_sirloin','beef_ground'}),('牛肉',{'beef_sirloin','beef_ground'}),
                ('some beef',{'beef_sirloin','beef_ground'}),('chicken legs',{'chicken_breast','chicken_thigh'}),
                ('vegetables',set(vegetables)),('some vegetables',set(vegetables)),('蔬菜',set(vegetables)),
                ('broccoli',{'broccoli'}),('fresh broccoli',{'broccoli'}),('mystery item',set())]:
            pending=copy.deepcopy(self.pending)
            pending['items']=[{'ingredient':name,'quantity':None,'unit':None,'state':None,'basis_confirmed':False}]
            if name in self.catalog['foods']:pending['items'][0]['identity_question']='Needs confirmation'
            with self.subTest(name=name):self.assertEqual(set(confirmation_rows(pending,self.catalog)[0]['choices']),expected)

    def test_unrelated_food_cannot_be_submitted_for_a_row(self):
        selected=selections();selected[0]['food']='salmon'
        with self.assertRaisesRegex(ValueError,'related food'):
            confirmation_intent(self.pending,self.catalog,selected,3,False)

    def test_confirmed_category_profiles_do_not_restart_identity_questions(self):
        for identifier in ['beef_ground','salmon','cod','shrimp','potato','rice_white','rice_brown']:
            with self.subTest(food=identifier):
                state=fresh_state();pending=_slots(state,self.catalog)
                pending.update(days=3,inventory_confirmed=True,items=[{'ingredient':identifier,'quantity':'500','unit':'g',
                    'state':self.catalog['foods'][identifier]['state'],'basis_confirmed':True,'identity_question':'Stale food question'}],
                    required_mentions=[],questions=['Stale food question'])
                state['quantity_pending']=pending
                rows=confirmation_rows(pending,self.catalog)
                self.assertEqual(rows[0]['identity'],identifier)
                parsed=confirmation_intent(pending,self.catalog,[{'food':identifier,'quantity':500,'unit':'g','basis_confirmed':True}],3,False)
                outcome=handle_quantity_intent(state,parsed,self.catalog)
                self.assertEqual(outcome['status'],'planned',outcome['message'])
                self.assertIsNone(outcome['state']['quantity_pending'])
                self.assertEqual(outcome['state']['quantity_plan']['request']['inventory'],[{'ingredient':identifier,'quantity':'500','unit':'g'}])

    def test_incomplete_or_ambiguous_submission_does_not_change_draft(self):
        before=copy.deepcopy(self.pending)
        for field,value in [('food',UNKNOWN),('quantity',None),('quantity',-1),('unit','cups')]:
            selected=selections();selected[0][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                confirmation_intent(self.pending,self.catalog,selected,3,False)
        self.assertEqual(self.pending,before)
    def test_selected_food_needs_no_separate_weighing_checkbox(self):
        selected=[{k:v for k,v in row.items() if k!='basis_confirmed'} for row in selections()]
        parsed=confirmation_intent(self.pending,self.catalog,selected,3,False)
        self.assertTrue(all(item['basis_confirmed'] for item in parsed['quantity']['items']))
    def test_confirm_preserves_conditions_and_remaps_required_chicken(self):
        state=pending_state(self.catalog)
        parsed=confirmation_intent(state['quantity_pending'],self.catalog,selections(),3,False)
        outcome=handle_quantity_intent(state,parsed,self.catalog)
        self.assertEqual(outcome['status'],'planned')
        request=outcome['state']['quantity_plan']['request']
        self.assertEqual(request['days'],3)
        self.assertEqual(set(request['required_ingredients']),{'chicken_breast','broccoli','pasta'})
        self.assertEqual({r['ingredient']:r['quantity'] for r in request['inventory']},
            {'chicken_breast':'500','broccoli':'600','pasta':'300'})
    def test_remove_row_clears_its_requirement_without_deleting_other_stock(self):
        selected=selections();selected[0]['food']=REMOVE
        parsed=confirmation_intent(self.pending,self.catalog,selected,3,False)
        outcome=handle_quantity_intent(pending_state(self.catalog),parsed,self.catalog)
        self.assertEqual(outcome['status'],'planned')
        request=outcome['state']['quantity_plan']['request']
        self.assertEqual({i['ingredient'] for i in request['inventory']},{'broccoli','pasta'})
        self.assertNotIn('chicken',request['required_ingredients'])
    def test_cooked_or_piece_weights_are_not_relabelled_as_raw_grams(self):
        pending=copy.deepcopy(self.pending)
        pending['items'][1].update(state='cooked')
        pending['items'][2].update(unit='cups')
        rows=confirmation_rows(pending,self.catalog)
        self.assertTrue(rows[1]['needs_input_weight']);self.assertFalse(rows[1]['basis_confirmed'])
        self.assertTrue(rows[2]['needs_input_weight'])

    def test_duplicate_selected_food_is_not_silently_combined(self):
        selected=selections();selected[1]['food']='chicken_breast'
        with self.assertRaisesRegex(ValueError,'same food'):
            confirmation_intent(self.pending,self.catalog,selected,3,False)


class InventoryConfirmationUITests(unittest.TestCase):
    def test_screenshot_beef_session_generates_and_restores_without_reasking(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);shutil.copytree(ROOT/'config',root/'config')
            (root/'data/verified').mkdir(parents=True)
            catalog=expanded_catalog();(root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            state=fresh_state();pending=_slots(state,catalog)
            pending.update(days=3,inventory_confirmed=True,items=[
                {'ingredient':'beef_ground','quantity':'500.0','unit':'g','state':'raw','basis_confirmed':True,
                    'identity_question':'Can you confirm raw ground beef with 90% lean meat and 10% fat?'},
                {'ingredient':'broccoli','quantity':'200.0','unit':'g','state':'raw','basis_confirmed':True}],
                required_mentions=[],questions=['Can you confirm raw ground beef with 90% lean meat and 10% fat?'])
            state['quantity_pending']=pending;path=session_path(root,'beef-loop');save_session(path,state)
            with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root),'GOOGLE_CLOUD_PROJECT':'offline-test','MEALPLAN_WORKFLOW':'langgraph'}),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('No model expected')) as model:
                app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                app.query_params['session']='beef-loop';app.run();self.assertFalse(app.exception)
                beef=next(w for w in app.selectbox if w.label=='Specific food for beef_ground')
                self.assertEqual(beef.value,'beef_ground')
                self.assertEqual(len(beef.options),3)  # exact profile, unsure, remove
                broccoli=next(w for w in app.selectbox if w.label=='Specific food for broccoli')
                self.assertEqual(len(broccoli.options),3)
                next(b for b in app.button if b.label=='Confirm and plan').click().run()
                self.assertFalse(app.exception)
                result=app.session_state['meal_state'];self.assertIsNone(result['quantity_pending'])
                plan=result['quantity_plan'];self.assertEqual(len(plan['meals']),3)
                self.assertEqual({i['ingredient']:i['quantity'] for i in plan['request']['inventory']},{'beef_ground':'500','broccoli':'200'})
                restored=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                restored.query_params['session']='beef-loop';restored.run();self.assertFalse(restored.exception)
                self.assertEqual(restored.session_state['meal_state']['quantity_plan'],plan)
                self.assertFalse(any(w.label.startswith('Specific food for') for w in restored.selectbox))
                model.assert_not_called()

    def test_saved_ambiguous_chicken_can_be_confirmed_without_another_model_call(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);shutil.copytree(ROOT/'config',root/'config')
            (root/'data/verified').mkdir(parents=True)
            catalog=expanded_catalog();(root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            state=pending_state(catalog);path=session_path(root,'stock-form');save_session(path,state)
            with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root),'GOOGLE_CLOUD_PROJECT':'offline-test','MEALPLAN_WORKFLOW':'langgraph'}),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('No model expected')) as model:
                app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                app.query_params['session']='stock-form';app.run();self.assertFalse(app.exception)
                food=next(w for w in app.selectbox if w.label=='Specific food for chicken')
                self.assertEqual(food.value,UNKNOWN)
                self.assertEqual(next(w for w in app.number_input if w.label=='Amount for broccoli').value,600)
                self.assertEqual(next(w for w in app.selectbox if w.label=='Number of lunches').value,3)
                # Missing fields show a useful message and leave persisted draft untouched.
                next(b for b in app.button if b.label=='Confirm and plan').click().run()
                self.assertIsNone(app.session_state['meal_state']['quantity_plan'])
                self.assertEqual(load_session(path,{})['quantity_pending'],state['quantity_pending'])
                next(w for w in app.selectbox if w.label=='Specific food for chicken').set_value('chicken_breast')
                next(w for w in app.number_input if w.label=='Amount for chicken').set_value(500)
                self.assertFalse(any(w.label.startswith('For chicken:') for w in app.checkbox))
                next(b for b in app.button if b.label=='Confirm and plan').click().run()
                self.assertFalse(app.exception)
                result=app.session_state['meal_state']
                self.assertIsNone(result['quantity_pending'])
                self.assertEqual(result['quantity_plan']['request']['days'],3)
                self.assertEqual(load_session(path,{})['quantity_plan'],result['quantity_plan'])
                model.assert_not_called()


if __name__=='__main__':unittest.main()
