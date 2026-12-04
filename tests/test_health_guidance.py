"""Purpose persistence, explicit confirmation, failure safety and readable labels."""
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
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from western_fixture import catalog_fixture
from meal_agent.health_guidance import (local_goal_intent,standalone_goal,comparison_proposal,
    applied_to_menu,recover_goal)
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.service import execute_turn
from meal_agent.storage import load_session
from meal_agent.view_model import food_name,meal_card,shopping_items


class HealthGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        (self.root/'data/verified').mkdir(parents=True)
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(catalog_fixture()))
        from meal_agent.western_chat_ui import fresh_state
        self.path=self.root/'data/processed/sessions/goals.json'
        q={**empty_quantity(),'inventory_mode':'clear'}
        self.seed=execute_turn('Confirmed initial plan',fresh_state(),None,None,{},self.root,self.path,
            direct_intent={**empty_intent('plan'),'days':3,'quantity':q},workflow='langgraph')['state']

    def tearDown(self):self.tmp.cleanup()

    def goal(self):
        class NoCalls:
            def parse(self,*args):raise AssertionError('Goal-only input must not call model')
        return execute_turn('my health purpose is losing fat, can you recommend me these days lunch',
            self.seed,NoCalls(),None,{},self.root,self.path,workflow='langgraph')['state']

    def test_goal_only_is_saved_and_restored_without_changing_menu(self):
        old=copy.deepcopy(self.seed);state=self.goal()
        self.assertEqual(self.seed,old)
        self.assertEqual(state['quantity_plan'],old['quantity_plan'])
        self.assertEqual(state['health_goal']['status'],'needs_confirmation')
        self.assertFalse(applied_to_menu(state));self.assertIsNone(state['quantity_pending'])
        self.assertEqual(load_session(self.path,{})['health_goal'],state['health_goal'])
        self.assertIn('not been changed',state['messages'][-1]['text'])
        self.assertIsNotNone(local_goal_intent("I don't know",state))

    def test_confirmed_bounds_replan_then_explicit_clearing_reopens_guidance(self):
        state=self.goal()
        q={**empty_quantity(),'target_updates':[{'nutrient':'protein_g','bound':'min','value':'15','unit':'g'}],
           'target_scope':'per_meal'}
        result=execute_turn('Apply the targets I confirmed',state,None,None,{},self.root,self.path,
            direct_intent={**empty_intent('plan'),'quantity':q},workflow='langgraph')
        self.assertEqual(result['status'],'planned');state=result['state']
        self.assertTrue(applied_to_menu(state))
        self.assertEqual(state['health_goal']['applied_targets'],state['quantity_plan']['request']['targets'])
        q={**empty_quantity(),'clear_targets':True}
        cleared=execute_turn('Clear my targets',state,None,None,{},self.root,self.path,
            direct_intent={**empty_intent('plan'),'quantity':q},workflow='langgraph')['state']
        self.assertFalse(applied_to_menu(cleared))
        self.assertEqual(cleared['health_goal']['status'],'needs_confirmation')

    def test_failed_target_search_does_not_claim_goal_applied(self):
        state=self.goal()
        q={**empty_quantity(),'target_scope':'per_meal','target_updates':[
            {'nutrient':'protein_g','bound':'min','value':'100000','unit':'g'}]}
        result=execute_turn('Apply reviewed impossible target',state,None,None,{},self.root,self.path,
            direct_intent={**empty_intent('plan'),'quantity':q},workflow='langgraph')
        self.assertFalse(result['quantity_changed'])
        self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])
        self.assertFalse(applied_to_menu(result['state']))

    def test_goal_commit_failure_does_not_leak_into_original_state_or_file(self):
        before=self.path.read_bytes();state=copy.deepcopy(self.seed)
        with patch('meal_agent.graph_workflow.save_session',side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                execute_turn('I want to lose fat',state,None,None,{},self.root,self.path,workflow='langgraph')
        self.assertEqual(state,self.seed);self.assertEqual(self.path.read_bytes(),before)

    def test_shortcut_never_discards_mixed_constraints(self):
        for text in ['I want to lose fat with 35 g protein per lunch','fat loss but no beef',
                     'fat loss vegetarian lunches','I do not want to lose fat','减脂，但是不要鸡肉']:
            self.assertFalse(standalone_goal(text))
        for text in ['I want to lose fat','我想减脂']:
            self.assertTrue(standalone_goal(text))

    def test_recovery_only_uses_latest_goal_and_dismissal_stays_dismissed(self):
        old=copy.deepcopy(self.seed)
        old['messages'].append({'role':'user','text':'I want to lose fat'})
        recovered=recover_goal(old);self.assertIsNotNone(recovered)
        self.assertNotIn('health_goal',old)
        recovered['health_goal']={'purpose':None,'status':'dismissed'}
        self.assertIsNone(recover_goal(recovered))
        old['messages'].append({'role':'user','text':'Cancel that goal'})
        self.assertIsNone(recover_goal(old))

    def test_relative_proposal_is_derived_and_never_sets_a_personal_default(self):
        self.assertIsNone(comparison_proposal({'baseline':None}))
        goal={'baseline':{'energy_kcal':'757.65','protein_g':'39.93'}}
        self.assertEqual(comparison_proposal(goal),{'energy_max':757,'protein_min':40})

    def test_short_food_names_keep_identity_qualifiers_and_source_unchanged(self):
        catalog={'foods':{'cheese':{'aliases':["Cheese, cheddar (Includes foods for USDA's Food Distribution Program) [FDC 173414]"],
                                  'label':'Full original USDA reference','fdc_id':173414,'source_url':'https://fdc.nal.usda.gov/food-details/173414/nutrients'},
                          'beef':{'aliases':['Ground beef, 90% lean, 10% fat, raw [FDC 12345]']}}}
        old=copy.deepcopy(catalog)
        self.assertEqual(food_name(catalog,'cheese'),'Cheddar cheese')
        self.assertEqual(food_name(catalog,'beef'),'Ground beef, 90% lean, 10% fat, raw')
        self.assertEqual(catalog,old)


if __name__=='__main__':unittest.main()
