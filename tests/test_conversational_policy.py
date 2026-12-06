"""Behavioral acceptance: natural edits, minimal questions and retained calculations."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from test_complete_lunch import m3_catalog
from test_western_chat import item,intent
from meal_agent.conversation import new_state
from meal_agent.dialogue_policy import direct_edit,presentation,apply_western_turn,missing_day_choices
from meal_agent.intent import validate_intent,empty_intent
from meal_agent.inventory_confirmation import confirmation_rows,confirmation_intent
from meal_agent.quantified import plan_quantified,validate_plan
from meal_agent.workspace_routing import route_request,inventory_form_needed


class ConversationalPolicyTests(unittest.TestCase):
    def setUp(self):self.catalog=m3_catalog()

    def ready(self):
        state=new_state();state.update(conversation_family='western_en_v2',active_mode='quantified')
        state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[
            {'ingredient':'chicken_breast','quantity':'500','unit':'g'},
            {'ingredient':'broccoli','quantity':'600','unit':'g'}],
            'complete_lunch':True,'required_ingredients':['zucchini'],
            'targets':{'protein_g':{'min':'15'}}})
        self.assertEqual(state['quantity_plan']['status'],'estimated')
        return state

    def turn(self,text,state,parsed=None):
        parsed=parsed if parsed is not None else direct_edit(text,state,self.catalog)
        validate_intent(parsed)
        before=copy.deepcopy(state)
        out=presentation(text,state,parsed,apply_western_turn(state,parsed,self.catalog))
        self.assertEqual(state,before)
        if out.get('quantity_changed'):validate_plan(out['state']['quantity_plan'],self.catalog)
        return out

    def test_frozen_wording_contract(self):
        suite=json.loads((ROOT/'config/evaluation/conversational-dialogue-v1.json').read_text())
        for case in suite['cases']:
            with self.subTest(id=case['id'],text=case['text']):
                if case['kind']=='route':
                    self.assertEqual(route_request(case['text']),case['expected']['route']);continue
                parsed=direct_edit(case['text'],self.ready(),self.catalog)
                if case['kind']=='fallback':self.assertIsNone(parsed);continue
                self.assertIsNotNone(parsed);validate_intent(parsed)
                for key,value in case['expected'].items():
                    if key=='missing_weight':self.assertEqual(all(i['quantity'] is None for i in parsed['quantity']['items']),value)
                    elif key in ['required_remove','excluded_add']:self.assertTrue(parsed['quantity'][key])
                    else:self.assertEqual(parsed.get(key,(parsed.get('quantity') or {}).get(key)),value)

    def test_simple_edit_preserves_hard_conditions_without_questions(self):
        old=self.ready();out=self.turn('别这么麻烦',old)
        self.assertEqual(out['status'],'planned');self.assertIsNone(out['state']['quantity_pending'])
        for key in ['inventory','targets','days','required_ingredients']:
            self.assertEqual(out['state']['quantity_plan']['request'][key],old['quantity_plan']['request'][key])

    def test_scoped_style_keeps_other_days_and_global_preference(self):
        old=self.ready();out=self.turn('Make the second lunch easier',old)
        self.assertIn(out['status'],['replaced','no_alternative'])
        plan=out['state']['quantity_plan']
        self.assertEqual(plan['request'],old['quantity_plan']['request'])
        for before,after in zip(old['quantity_plan']['meals'],plan['meals']):
            if before['day']!=2:self.assertEqual(before,after)

    def test_new_stock_defaults_optional_without_inclusion_question(self):
        old=self.ready()
        out=self.turn('Confirmed additional stock',old,intent({'inventory_mode':'patch','items':[item('beef sirloin','300','g','raw',True)]},ingredient_context='inventory'))
        self.assertEqual(out['status'],'planned');self.assertIsNone(out['state']['quantity_pending'])
        self.assertNotIn('beef_sirloin',out['state']['quantity_plan']['request']['required_ingredients'])
        stock={r['ingredient']:r['quantity'] for r in out['state']['quantity_plan']['request']['inventory']}
        self.assertEqual(stock['beef_sirloin'],'300');self.assertEqual(stock['chicken_breast'],'500')

    def test_unweighed_pantry_can_be_recorded_then_confirmed_once(self):
        out=self.turn('I also have some beef',self.ready())
        self.assertEqual(out['status'],'recorded')
        pending=out['state']['quantity_pending']
        self.assertEqual(pending['questions'],[])
        self.assertFalse(inventory_form_needed(pending,self.catalog))
        self.assertEqual(len(pending['items']),3)
        started=self.turn('Plan with these ingredients',out['state'],empty_intent('plan'))
        pending=started['state']['quantity_pending']
        self.assertTrue(inventory_form_needed(pending,self.catalog))
        rows=confirmation_rows(pending,self.catalog,only_missing=True)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['original'],'beef')
        parsed=confirmation_intent(pending,self.catalog,[{'food':'beef_sirloin','quantity':300,'unit':'g','basis_confirmed':True}],3,False,only_missing=True)
        done=self.turn('Confirm missing beef details',started['state'],parsed)
        self.assertEqual(done['status'],'planned');self.assertIsNone(done['state']['quantity_pending'])
        self.assertEqual(done['state']['quantity_plan']['request']['targets'],out['state']['quantity_plan']['request']['targets'])

    def test_unweighed_stock_does_not_block_simple_saved_menu_edit(self):
        old=self.ready();draft=self.turn('I found beef',old)['state']
        out=self.turn('Something easy',draft)
        self.assertEqual(out['status'],'planned')
        self.assertTrue(out['state']['quantity_pending']['defer_measurement'])
        self.assertNotIn('beef_sirloin',{i['ingredient'] for i in out['state']['quantity_plan']['request']['inventory']})
        self.assertEqual(out['state']['quantity_plan']['request']['inventory'],old['quantity_plan']['request']['inventory'])

    def test_unknown_swap_day_asks_only_day_and_retains_destination(self):
        old=self.ready();out=self.turn('Change it',old)
        self.assertEqual(out['status'],'clarification')
        self.assertEqual(missing_day_choices(out['state']['quantity_pending'],old['quantity_plan']),[1,2,3])
        done=self.turn('day two',out['state'])
        self.assertIn(done['status'],['replaced','no_alternative'])

    def test_day_only_missing_has_buttons_even_when_stock_is_confirmed(self):
        old=self.ready();from meal_agent.quantity_conversation import _slots
        pending=_slots(old,self.catalog);pending['days']=None
        self.assertEqual(missing_day_choices(pending,None,self.catalog),[1,2,3])

    def test_withdrawing_presence_keeps_inventory_and_exclusions(self):
        old=self.ready();out=self.turn('No need to include zucchini',old)
        self.assertEqual(out['status'],'planned')
        request=out['state']['quantity_plan']['request']
        self.assertNotIn('zucchini',request['required_ingredients'])
        self.assertEqual(request['inventory'],old['quantity_plan']['request']['inventory'])

    def test_excluding_chicken_keeps_owned_stock_but_removes_it_from_meals(self):
        old=self.ready();out=self.turn("I don't want chicken anymore",old)
        self.assertEqual(out['status'],'planned')
        plan=out['state']['quantity_plan']
        self.assertEqual(plan['request']['inventory'],old['quantity_plan']['request']['inventory'])
        self.assertTrue(all('chicken_breast' not in m['ingredients_g'] for m in plan['meals']))

    def test_prep_new_confirmed_stock_is_optional_without_inclusion_question(self):
        from prep_fixture import fixture,seeded_plan
        from meal_agent.meal_prep_conversation import fresh_prep_state,state_from_request,empty_prep_intent,apply_prep_intent
        from meal_agent.intent import empty_quantity
        from meal_agent.meal_prep import validate_prep_plan
        catalog,library,request=fixture()
        state=fresh_prep_state();state['plan']=seeded_plan(catalog,library,request)
        state=state_from_request(state,state['plan']['request'],catalog)
        original=copy.deepcopy(state)
        q={**empty_quantity(),'inventory_mode':'patch','items':[item('broccoli','200','g','raw',True)]}
        out=apply_prep_intent(state,{**empty_prep_intent(),'action':'plan','ingredient_context':'inventory','quantity':q},catalog,library)
        self.assertEqual(state,original)
        self.assertEqual(out['state']['awaiting_inclusion'],[])
        self.assertFalse(any('stock only' in x for x in out['state']['questions']))
        self.assertEqual(out['status'],'planned')
        validate_prep_plan(out['state']['plan'],catalog,library)

    def test_prep_simple_language_needs_no_model_or_new_safety_answers(self):
        from meal_agent.local_parsers import LocalPrepParser
        from meal_agent.model_provider import runtime_config
        from prep_fixture import fixture
        from unittest.mock import Mock
        catalog,library,_=fixture()
        parser=LocalPrepParser(ROOT,runtime_config(ROOT));parser.client=Mock()
        parsed,usage=parser.parse('别这么麻烦',{},catalog,library)
        self.assertTrue(parsed['quantity']['prefer_simple'])
        self.assertTrue(all(v is None for v in parsed['updates'].values()))
        self.assertEqual(usage['model_calls'],0);parser.client.chat.assert_not_called()


    def test_duplicate_global_group_is_normalized_only_when_explicit_and_consistent(self):
        from meal_agent.local_parsers import LocalIntentParser
        from meal_agent.model_provider import runtime_config
        from meal_agent.intent import IntentResponseError
        from unittest.mock import Mock
        recorded=json.loads((ROOT/'config/evaluation/conversational-native-v1.json').read_text())['cases'][-1]
        # Complete valid wire shape; only the duplicate group caused refusal.
        raw=dict(action='plan',days=None,replace_day=None,ownership=None,inventory_mode='keep',items=[],
                 desired_foods=None,replace_protein_group='fish',targets=[],target_scope=None,
                 prefer_simple=None,addition_use=None,unsupported_constraints=[],question='',
                 extra={'quantity':{'protein_groups':['fish']}})
        parser=LocalIntentParser(ROOT,runtime_config(ROOT));parser.client=Mock()
        parser.client.chat.return_value=(raw,{})
        parsed,usage=parser.parse(recorded['text'],{})
        self.assertEqual(parsed['quantity']['protein_groups'],['fish'])
        self.assertEqual(parsed['quantity']['replacement_groups'],[])
        self.assertTrue(usage['normalized_duplicate_global_group'])
        for global_groups,text in [(['beef'],recorded['text']),([],recorded['text']),(['fish'],'Please update the menu.')]:
            with self.subTest(groups=global_groups,text=text):
                bad=copy.deepcopy(raw);bad['extra']['quantity']['protein_groups']=global_groups
                parser.client.chat.return_value=(bad,{})
                with self.assertRaises(IntentResponseError):parser.parse(text,{})


    def test_day_simplicity_actually_selects_a_minimal_proxy_without_global_change(self):
        from meal_agent.quantified import variants
        from meal_agent.meal_preferences import menu_preference_score
        state=new_state();state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[],'complete_lunch':True})
        old=copy.deepcopy(state['quantity_plan'])
        out=self.turn('Make day two simpler',state)
        self.assertEqual(out['status'],'replaced')
        banned={m['recipe_id'] for m in old['meals']}
        options=[m for key,rows in variants(self.catalog,old['request']).items() if key not in banned for m in rows]
        choice=out['state']['quantity_plan']['meals'][1]
        self.assertEqual(menu_preference_score([choice],{'prefer_simple':True}),
                         min(menu_preference_score([m],{'prefer_simple':True}) for m in options))
        self.assertEqual(out['state']['quantity_plan']['request'],old['request'])

    def test_conflict_asks_once_before_any_restriction_is_changed(self):
        state=new_state();state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[],
                 'protein_groups':['beef','lamb'],'complete_lunch':True})
        old=copy.deepcopy(state['quantity_plan'])
        out=self.turn('Replace day two with fish',state)
        self.assertEqual(out['status'],'clarification');self.assertEqual(out['state']['quantity_plan'],old)
        self.assertTrue(out['state']['dialogue_conflict'])
        approved=out['state']['dialogue_conflict']['approved_intent']
        done=self.turn('Allow this change',out['state'],approved)
        self.assertEqual(done['status'],'replaced')
        self.assertNotIn('dialogue_conflict',done['state'])
        self.assertEqual(done['state']['quantity_plan']['request']['protein_groups'],['beef','fish','lamb'])
        for a,b in zip(old['meals'],done['state']['quantity_plan']['meals']):
            if a['day']!=2:self.assertEqual(a['recipe_id'],b['recipe_id'])



if __name__=='__main__':unittest.main()
