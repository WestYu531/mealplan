"""General paraphrase exposure and evidence eligibility, not one-food patches."""
import copy
import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import test_planning_repository as repository_fixture
from meal_agent.local_parsers import scoped_schema,scoped_prep_schema
from meal_agent.planning_discovery import search,query_evidence,lexical_ids
from meal_agent.reviewed_support import search_ids


class ParaphraseExposureTests(unittest.TestCase):
    def test_supported_exclusion_and_inclusion_phrasings_are_exposed_for_any_food(self):
        for text in ['Omit celery and use lentils at least once.',
                     'Leave out courgette. One lunch needs to include chickpeas.',
                     'Use peas in one of the lunches, without onions.']:
            fields=scoped_schema(text,{})['properties']['extra']['properties']['quantity']['properties']
            self.assertIn('excluded_add',fields,text);self.assertIn('required_add',fields,text)

    def test_prep_variety_phrases_expose_slot_without_confirming_safety(self):
        from prep_fixture import fixture
        catalog,_,_=fixture()
        for text in ['I prefer unique main dishes.','Do not repeat a main.','Use distinct mains.']:
            _,_,updates=scoped_prep_schema(text,{},catalog)
            self.assertIn('repetition',updates);self.assertNotIn('cold_chain',updates)
        _,_,updates=scoped_prep_schema('I can keep lunch chilled on my commute and in the office fridge.',{},catalog)
        self.assertIn('cold_chain',updates)
        _,_,updates=scoped_prep_schema('I have a freezer and an oven.',{},catalog)
        self.assertNotIn('cold_chain',updates)

    def test_complete_literal_constraints_do_not_consume_compound_or_negated_edits(self):
        from meal_agent.local_literal_edits import ordinary_literal
        p=ordinary_literal('Omit carrots and celery from my lunches.',{})
        self.assertEqual(p['quantity']['excluded_add'],['carrots','celery'])
        p=ordinary_literal('Restrict all of my main dishes to beef and lamb.',{})
        self.assertEqual(p['quantity']['protein_groups'],['beef','lamb'])
        self.assertEqual(p['quantity']['replacement_groups'],[])
        for text in ['Omit carrots and add 100 g chicken.','Omit carrots and maintain my protein target.',
                     'Do not omit carrots.','Only fish for the mains and use rice once.',
                     'Only fish for day two.','Omit carrots if they are unavailable.']:
            self.assertIsNone(ordinary_literal(text,{}),text)

    def test_presence_rule_changes_preserve_inventory_and_reject_partial_commands(self):
        from meal_agent.local_literal_edits import ordinary_literal
        for text,field,names in [
            ('One meal needs to include pork. Keep my current stock amounts.','required_add',['pork']),
            ('Include carrots at least once.','required_add',['carrots']),
            ('Remove the rule to use shrimp; keep all other conditions.','required_remove',['shrimp']),
            ('cod is no longer required.','required_remove',['cod'])]:
            value=ordinary_literal(text,{})['quantity']
            self.assertEqual(value[field],names);self.assertEqual(value['items'],[])
            self.assertEqual(value['inventory_mode'],'keep');self.assertEqual(value['replacement_groups'],[])
        for text in ['One meal needs to include pork and add 200 g cod.',
                     'Remove the requirement to use cod; add 200 g shrimp.',
                     'Include carrots at least once. Keep energy below 600 kcal.',
                     'At least one meal must not include peas.',
                     'Use it at least once.','Use the cod I mentioned at least once.']:
            self.assertIsNone(ordinary_literal(text,{}),text)

    def test_plan_action_cannot_silently_carry_a_day_swap_group(self):
        import tempfile
        from unittest.mock import Mock
        from meal_agent.model_provider import intent_parser
        from meal_agent.intent import IntentResponseError
        import test_local_runtime as fixture
        with tempfile.TemporaryDirectory() as folder:
            parser=intent_parser(folder);parser.client=Mock()
            parser.client.chat.return_value=(fixture.LocalRuntimeCompilerTests.core(None,replace_protein_group='fish',extra={}),{})
            state={};before=copy.deepcopy(state)
            with self.assertRaises(IntentResponseError):parser.parse('Please update the menu.',state)
            self.assertEqual(state,before)

    def test_constraint_conjunction_is_complete_and_keeps_exclusion_distinct_from_rule_removal(self):
        from meal_agent.local_literal_edits import ordinary_literal
        for text in ['Include carrots at least once, and omit garlic.',
                     'Use carrots in at least one lunch and leave out garlic.']:
            q=ordinary_literal(text,{})['quantity']
            self.assertEqual(q['required_add'],['carrots']);self.assertEqual(q['excluded_add'],['garlic'])
            self.assertEqual(q['required_remove'],[]);self.assertEqual(q['items'],[])
        q=ordinary_literal('Omit carrots and celery.',{})['quantity']
        self.assertEqual(q['excluded_add'],['carrots','celery'])
        for text in ['Include carrots at least once and omit carrots.',
                     'Include carrots at least once and add 90 g shrimp.',
                     'Only fish mains are allowed and only beef mains are allowed.']:
            self.assertIsNone(ordinary_literal(text,{}),text)


class RetrievalEvidenceTests(unittest.TestCase):
    setUp=repository_fixture.RepositoryTests.setUp

    def test_unrepresented_queries_return_empty_without_filler_for_all_methods(self):
        for text in ['xqznotrecipe927','zzunknown99 yynotfood77']:
            for method in ['bm25','ingredients','semantic','hybrid']:
                with self.subTest(text=text,method=method),patch('meal_agent.planning_discovery.semantic_available',return_value=True),patch('meal_agent.planning_discovery.subprocess.run',side_effect=AssertionError('Unknown query must not invoke vector worker')):
                    r=search(self.root,dict(query=text,method=method))
                    self.assertEqual(r['results'],[]);self.assertFalse(r['query_vocabulary_covered'])
                    self.assertIn('vocabulary',r['message'])

    def test_reviewed_supplement_requires_positive_query_evidence(self):
        self.assertEqual(search_ids(self.root,dict(query='unlistedwordxyz729')),[])
        self.assertTrue(query_evidence(self.root,dict(query='chicken')))
        self.assertTrue(query_evidence(self.root,dict(query='prawns')))
        self.assertTrue(query_evidence(self.root,dict(query='')))

    def test_zero_pantry_overlap_does_not_return_arbitrary_source_recipes(self):
        self.assertEqual(lexical_ids(self.root,dict(query='',method='ingredients',ingredients=['unlistedwordxyz729'])),[])

    def test_unknown_query_does_not_hide_missing_semantic_installation(self):
        with self.assertRaisesRegex(ValueError,'not ready'):
            search(self.root,dict(query='xqznotrecipe927',method='semantic'))

    def test_daily_target_is_retained_for_clarification_not_applied_as_lunch_limit(self):
        from meal_agent.service import execute_turn
        from meal_agent.western_chat_ui import fresh_state
        from meal_agent.intent import empty_intent,empty_quantity
        path=self.root/'data/processed/sessions/daily-scope.json'
        direct={**empty_intent('plan'),'planning_mode':'quantified','days':3,
                'quantity':{**empty_quantity(),'inventory_mode':'clear','complete_lunch':True}}
        state=execute_turn('Create example.',fresh_state(),None,None,{},self.root,path,direct_intent=direct)['state']
        before=copy.deepcopy(state['quantity_plan']);self.assertTrue(before)
        edit={**empty_intent('plan'),'planning_mode':'quantified','quantity':{**empty_quantity(),'target_scope':'per_day',
              'target_updates':[dict(nutrient='energy_kcal',bound='max',value='1700',unit='kcal')]}}
        r=execute_turn('Limit the entire day to 1700 kcal.',state,None,None,{},self.root,path,direct_intent=edit)
        self.assertEqual(r['state']['quantity_plan'],before)
        self.assertEqual(r['state']['quantity_pending']['target_scope'],'per_day')
        self.assertTrue(r['state']['quantity_pending']['questions'])


if __name__=='__main__':unittest.main()
