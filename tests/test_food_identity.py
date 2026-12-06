"""Ordinary food wording must resolve without losing qualifier safeguards."""
import copy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from expansion_fixture import expanded_catalog
from prep_fixture import fixture
from meal_agent.western_data_quality import classify_ingredient
from meal_agent.western_conversation import get_lexicon
from meal_agent.food_identity import refresh_pending_foods,deduplicate_questions
from meal_agent.conversation import new_state
from meal_agent.quantity_conversation import handle_quantity_intent,_slots
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.meal_prep_conversation import (apply_prep_intent,fresh_prep_state,
    state_from_request,empty_prep_intent)
from meal_agent.meal_prep import validate_prep_request


def item(name,quantity='500',unit='g',form='raw',basis=True):
    return {'ingredient':name,'quantity':quantity,'unit':unit,'state':form,
        'basis_confirmed':basis,'operation':'set','replaces':None}


def screenshot_intent():
    return {**empty_intent('plan'),'days':3,'ingredient_context':'inventory',
        'quantity':{**empty_quantity(),'inventory_mode':'set',
            'items':[item('boneless skinless chicken breast'),item('broccoli','600'),item('dry pasta','300',form='dry')],
            'required_add':['boneless skinless chicken breast','broccoli','dry pasta']}}


class FoodIdentityTests(unittest.TestCase):
    def setUp(self):self.catalog=expanded_catalog();self.lexicon=get_lexicon(self.catalog)
    def classify(self,name):return classify_ingredient(name,self.lexicon,self.catalog['foods'])

    def test_word_order_punctuation_hyphen_and_plural_are_supported(self):
        for name in ['boneless skinless chicken breast','skinless, boneless chicken breasts',
            'Chicken breast (boneless, skinless)','RAW, BONELESS & SKINLESS CHICKEN BREAST',
            'boneless pork tenderloin','raw Atlantic farmed salmon','dry long-grain brown rice']:
            with self.subTest(name=name):self.assertEqual(self.classify(name)['status'],'exact')

    def test_categories_stay_unresolved_and_incompatible_qualifiers_are_not_erased(self):
        for name in ['chicken','beef','salmon','rice','white rice']:
            with self.subTest(name=name):self.assertEqual(self.classify(name)['status'],'clarification_required')
        for name in ['bone-in chicken breast','skin-on chicken breast','smoked chicken breast',
            'ground chicken breast','wild Atlantic salmon','low-fat whole milk','80/20 ground beef',
            'no chicken breast','chicken breast with beef']:
            with self.subTest(name=name):self.assertNotEqual(self.classify(name)['status'],'exact')
        for name in ['cooked, chicken breast','roasted chicken breast','boiled rice']:
            with self.subTest(name=name):self.assertEqual(self.classify(name)['status'],'unsupported_form')

    def test_two_profile_matches_require_clarification(self):
        lex=copy.deepcopy(self.lexicon)
        lex['foods']['other_breast']=copy.deepcopy(lex['foods']['chicken_breast'])
        result=classify_ingredient('skinless, boneless chicken breast',lex,self.catalog['foods'])
        # The duplicate has no supporting source label for optional qualifiers;
        # make the collision explicit with an equivalent alias.
        lex['foods']['other_breast']['aliases']=['breast chicken skinless boneless']
        result=classify_ingredient('skinless, boneless chicken breast',lex,self.catalog['foods'])
        self.assertEqual(result['status'],'clarification_required')
        self.assertEqual(set(result['candidate_food_ids']),{'chicken_breast','other_breast'})

    def test_screenshot_prompt_plans_without_reasking_the_known_food(self):
        outcome=handle_quantity_intent(new_state(),screenshot_intent(),self.catalog)
        self.assertEqual(outcome['status'],'planned')
        request=outcome['state']['quantity_plan']['request']
        self.assertEqual({r['ingredient']:r['quantity'] for r in request['inventory']},
            {'chicken_breast':'500','broccoli':'600','pasta':'300'})
        self.assertEqual(set(request['required_ingredients']),{'chicken_breast','broccoli','pasta'})

    def test_pending_screenshot_recovers_without_reentering_amounts(self):
        state=new_state();slots=_slots(state,self.catalog)
        entries=screenshot_intent()['quantity']['items']
        slots.update(days=3,inventory_confirmed=True,items=[{k:v for k,v in i.items() if k not in ['operation','replaces']} for i in entries],
            required_mentions=['boneless skinless chicken breast','broccoli','dry pasta'],
            catalog_options={'complete_lunch':True},questions=['Old unresolved food question'])
        slots['items'][0]['identity_question']='Which exact supported food is boneless skinless chicken breast?'
        state['quantity_pending']=slots
        before=copy.deepcopy(state)
        outcome=handle_quantity_intent(state,empty_intent('plan'),self.catalog)
        self.assertEqual(outcome['status'],'planned');self.assertEqual(state,before)
        self.assertIsNone(outcome['state']['quantity_pending'])
        self.assertEqual(next(r['quantity'] for r in outcome['state']['quantity_plan']['request']['inventory'] if r['ingredient']=='chicken_breast'),'500')

    def test_name_resolution_does_not_confirm_form_or_guess_missing_units(self):
        parsed=screenshot_intent();parsed['quantity']['items'][0].update(state=None,basis_confirmed=False,unit=None)
        outcome=handle_quantity_intent(new_state(),parsed,self.catalog)
        self.assertEqual(outcome['status'],'clarification')
        pending=outcome['state']['quantity_pending']
        chicken=next(i for i in pending['items'] if i['ingredient']=='chicken_breast')
        self.assertIsNone(chicken['unit']);self.assertFalse(chicken['basis_confirmed'])
        self.assertFalse(chicken.get('identity_question'));self.assertNotIn('Which exact supported food',outcome['message'])

    def test_unknown_inventory_and_required_food_share_one_question(self):
        parsed=screenshot_intent();parsed['quantity']['items'][0]['ingredient']='mystery protein'
        parsed['quantity']['required_add']=['mystery protein']
        outcome=handle_quantity_intent(new_state(),parsed,self.catalog)
        self.assertEqual(outcome['status'],'clarification')
        self.assertEqual(outcome['message'].count('Which exact supported food is "mystery protein"'),1)

    def test_duplicate_pending_aliases_require_total_instead_of_merging_stock(self):
        items=[item('chicken_breast','200'),item('boneless skinless chicken breast','300')]
        for i in items:i.pop('operation');i.pop('replaces')
        rows,_=refresh_pending_foods(items,self.catalog,self.lexicon)
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]['needs_total']);self.assertIsNone(rows[0]['quantity'])

    def test_m4_uses_the_same_resolution_and_recovers_pending_names(self):
        catalog,library,request=fixture();request=validate_prep_request(request,catalog)
        state=state_from_request(fresh_prep_state(),request,catalog)
        state['items']=[{k:v for k,v in item('boneless skinless chicken breast').items() if k not in ['operation','replaces']}]
        state['items'][0]['identity_question']='Old unresolved food question'
        state['questions']=['Old unresolved food question']
        result=apply_prep_intent(state,empty_prep_intent(),catalog,library)
        self.assertEqual(result['status'],'planned')
        self.assertEqual(result['state']['plan']['request']['lunch']['inventory'],[{'ingredient':'chicken_breast','quantity':'500','unit':'g'}])

    def test_question_deduplication_keeps_other_food_questions(self):
        first='Which exact food is X?';second='Which exact food is Y?'
        self.assertEqual(deduplicate_questions(['For the ingredient you require: '+first,first,second]),
            ['For the ingredient you require: '+first,second])


class PendingIdentityUITests(unittest.TestCase):
    def test_recheck_button_recovers_saved_session_without_model_call(self):
        import json
        import os
        import shutil
        import tempfile
        from unittest.mock import patch
        from streamlit.testing.v1 import AppTest
        from meal_agent.storage import save_session,session_path,load_session
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            shutil.copytree(ROOT/'config',root/'config')
            (root/'data/verified').mkdir(parents=True)
            catalog=expanded_catalog()
            (root/'data/verified/western_catalog.json').write_text(json.dumps(catalog))
            state=new_state()
            state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
            slots=_slots(state,catalog)
            slots.update(days=3,inventory_confirmed=True,
                items=[{k:v for k,v in i.items() if k not in ['operation','replaces']} for i in screenshot_intent()['quantity']['items']],
                required_mentions=['boneless skinless chicken breast','broccoli','dry pasta'],
                catalog_options={'complete_lunch':True},questions=['Old unresolved food question'])
            slots['items'][0]['identity_question']='Old unresolved food question'
            state['quantity_pending']=slots
            path=session_path(root,'identity-ui');save_session(path,state)
            with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root),'GOOGLE_CLOUD_PROJECT':'offline-test','MEALPLAN_WORKFLOW':'langgraph'}), patch('meal_agent.local_parsers.LocalIntentParser.parse',side_effect=AssertionError('No live call expected')) as model:
                app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
                app.query_params.update({'session':'identity-ui'})
                app.run();self.assertFalse(app.exception)
                app.button(key='western_recheck_identity').click().run()
                self.assertFalse(app.exception)
                result=app.session_state['meal_state']
                self.assertIsNone(result['quantity_pending'])
                inventory=result['quantity_plan']['request']['inventory']
                self.assertEqual({i['ingredient']:i['quantity'] for i in inventory},
                    {'chicken_breast':'500','broccoli':'600','pasta':'300'})
                self.assertEqual(load_session(path,{})['quantity_plan'],result['quantity_plan'])
                model.assert_not_called()


if __name__=='__main__':unittest.main()
