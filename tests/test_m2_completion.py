"""Acceptance of complete M2 conversations and retained pending actions."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from western_fixture import catalog_fixture
from test_western_chat import item,intent
from meal_agent.conversation import new_state
from meal_agent.intent import empty_intent
from meal_agent.quantity_conversation import handle_quantity_intent
from meal_agent.quantified import plan_quantified,validate_plan
from meal_agent.service import execute_turn
from meal_agent.storage import load_session


class M2CompletionTests(unittest.TestCase):
    def setUp(self): self.catalog=catalog_fixture()
    def ready(self,**request):
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[
            {'ingredient':'beef_sirloin','quantity':'500','unit':'g'}, {'ingredient':'lamb_cubes','quantity':'400','unit':'g'}],**request})
        return state
    def turn(self,state,parsed): return handle_quantity_intent(state,parsed,self.catalog)

    def test_group_is_retained_when_user_only_supplies_missing_day(self):
        state=self.ready()
        first=self.turn(state,intent({'replacement_groups':['fish']},action='replace'))
        self.assertEqual(first['status'],'clarification')
        self.assertEqual(first['state']['quantity_pending']['replacement_groups'],['fish'])
        second=self.turn(first['state'],intent(action='replace',replace_day=2))
        self.assertEqual(second['status'],'replaced')
        plan=second['state']['quantity_plan']
        self.assertTrue(any(k in plan['meals'][1]['ingredients_g'] for k in ['salmon','cod']))
        for i in [0,2]:self.assertEqual(plan['meals'][i]['recipe_id'],state['quantity_plan']['meals'][i]['recipe_id'])

    def test_exact_ingredient_is_retained_when_day_missing(self):
        first=self.turn(self.ready(),intent({'replacement_ingredients':['Atlantic cod']},action='replace'))
        second=self.turn(first['state'],intent(action='replace',replace_day=1))
        self.assertEqual(second['status'],'replaced')
        self.assertIn('cod',second['state']['quantity_plan']['meals'][0]['ingredients_g'])

    def test_replacement_identity_clarification_preserves_day_and_other_days(self):
        state=self.ready()
        first=self.turn(state,intent({'replacement_ingredients':['fish']},action='replace',replace_day=2))
        self.assertEqual(first['status'],'clarification')
        second=self.turn(first['state'],intent({'replacement_ingredients':['Atlantic cod']},action='replace'))
        self.assertEqual(second['status'],'replaced')
        self.assertIn('cod',second['state']['quantity_plan']['meals'][1]['ingredients_g'])
        self.assertEqual(second['state']['quantity_plan']['meals'][0]['recipe_id'],state['quantity_plan']['meals'][0]['recipe_id'])

    def test_combined_inventory_change_and_swap_execute_once_without_repetition(self):
        state=self.ready(targets={'protein_g':{'min':'10'}},side_recipe_id='western:V01')
        original=copy.deepcopy(state)
        result=self.turn(state,intent({'inventory_mode':'patch','items':[item('top sirloin','300','g')],
                                     'replacement_groups':['fish']},action='replace',replace_day=2))
        self.assertEqual(result['status'],'replaced')
        self.assertEqual(state,original)
        plan=result['state']['quantity_plan'];validate_plan(plan,self.catalog)
        self.assertEqual({i['ingredient']:i['quantity'] for i in plan['request']['inventory']}['beef_sirloin'],'300')
        self.assertEqual(plan['request']['targets'],original['quantity_plan']['request']['targets'])
        self.assertEqual(plan['request']['side_recipe_id'],'western:V01')
        for i in [0,2]:self.assertEqual(plan['meals'][i]['recipe_id'],original['quantity_plan']['meals'][i]['recipe_id'])
        self.assertTrue(any(k in plan['meals'][1]['ingredients_g'] for k in ['salmon','cod']))
        self.assertIsNone(result['state']['quantity_pending'])

    def test_combined_action_waits_for_stock_then_finishes_saved_swap(self):
        state=self.ready()
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('spinach')],
                                     'replacement_groups':['fish']},action='replace',replace_day=2,ingredient_context='inventory'))
        self.assertEqual(first['status'],'clarification')
        self.assertEqual(first['state']['quantity_pending']['queued_swap']['day'],2)
        self.assertEqual(first['state']['quantity_plan'],state['quantity_plan'])
        second=self.turn(first['state'],intent({'inventory_mode':'patch','addition_use':False,'items':[item('spinach','200','g','raw',True)]}))
        self.assertEqual(second['status'],'replaced')
        plan=second['state']['quantity_plan']
        self.assertTrue(any(i['ingredient']=='spinach' and i['quantity']=='200' for i in plan['request']['inventory']))
        self.assertTrue(any(k in plan['meals'][1]['ingredients_g'] for k in ['salmon','cod']))
        self.assertEqual(plan['meals'][0]['recipe_id'],state['quantity_plan']['meals'][0]['recipe_id'])

    def test_pending_combined_action_survives_session_restore_and_backend_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data/verified').mkdir(parents=True)
            (root/'data/verified/western_catalog.json').write_text(json.dumps(self.catalog))
            path=root/'data/processed/sessions/test.json'
            first=execute_turn('Add spinach and swap day 2 for fish',self.ready(),None,None,{},root,path,
                direct_intent=intent({'inventory_mode':'patch','items':[item('spinach')],'replacement_groups':['fish']},action='replace',replace_day=2),workflow='legacy')
            restored=load_session(path,{})
            self.assertEqual(restored,first['state'])
            second=execute_turn('200 g raw edible spinach, stock only',restored,None,None,{},root,path,
                direct_intent=intent({'inventory_mode':'patch','addition_use':False,'items':[item('spinach','200','g','raw',True)]}))
            self.assertEqual(second['status'],'replaced')
            self.assertIn('spinach',[i['ingredient'] for i in second['state']['quantity_plan']['request']['inventory']])

    def test_failed_combined_action_keeps_old_stock_and_menu_until_adjusted(self):
        state=self.ready(protein_groups=['beef'])
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('top sirloin','300','g')],
                                     'replacement_groups':['fish']},action='replace',replace_day=2))
        self.assertEqual(first['status'],'no_alternative')
        self.assertEqual(first['state']['quantity_plan'],state['quantity_plan'])
        self.assertEqual(first['state']['quantity_pending']['queued_swap']['groups'],['fish'])
        fixed=self.turn(first['state'],intent({'protein_groups':[]}))
        self.assertEqual(fixed['status'],'replaced')
        self.assertEqual({i['ingredient']:i['quantity'] for i in fixed['state']['quantity_plan']['request']['inventory']}['beef_sirloin'],'300')

    def test_cancelling_discards_only_pending_changes_not_confirmed_constraints(self):
        state=self.ready(required_ingredients=['beef_sirloin'],targets={'protein_g':{'min':'10'}})
        first=self.turn(state,intent({'target_updates':[{'nutrient':'protein_g','bound':'min','value':'1000','unit':'g'}],'target_scope':'per_meal'}))
        self.assertEqual(first['status'],'infeasible')
        cancelled=self.turn(first['state'],intent({'cancel_pending':True}))
        self.assertEqual(cancelled['status'],'cancelled')
        self.assertIsNone(cancelled['state']['quantity_pending'])
        self.assertEqual(cancelled['state']['quantity_plan'],state['quantity_plan'])
        self.assertFalse(cancelled['quantity_changed'])

    def test_cancel_then_new_edit_does_not_reapply_the_cancelled_addition(self):
        first=self.turn(self.ready(),intent({'inventory_mode':'patch','items':[item('spinach')]}))
        second=self.turn(first['state'],intent({'cancel_pending':True},days=2))
        self.assertEqual(second['status'],'planned')
        self.assertEqual(second['state']['quantity_plan']['request']['days'],2)
        self.assertNotIn('spinach',[i['ingredient'] for i in second['state']['quantity_plan']['request']['inventory']])

    def test_replacing_full_inventory_does_not_treat_existing_food_as_new(self):
        result=self.turn(self.ready(),intent({'inventory_mode':'set','items':[item('top sirloin','300','g','raw',True),
            item('boneless lamb cubes','200','g','raw',True)]},ingredient_context='inventory'))
        self.assertEqual(result['status'],'planned')
        self.assertIsNone(result['state']['quantity_pending'])

    def test_cancel_releases_pending_swap_without_losing_confirmed_stock(self):
        state=self.ready()
        first=self.turn(state,intent({'replacement_groups':['fish']},action='replace'))
        result=self.turn(first['state'],intent({'cancel_pending':True}))
        self.assertEqual(result['status'],'cancelled')
        self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])
        normal=self.turn(result['state'],intent(days=2))
        self.assertEqual(normal['status'],'planned')
        self.assertFalse(normal['state']['quantity_pending'])

    def test_clarification_reply_also_retains_new_unsupported_constraints(self):
        state=self.ready()
        first=self.turn(state,intent(action='clarify',unsupported_constraints=['Automatically choose my weight-loss calorie goal'],question='What goal do you want?'))
        self.assertEqual(first['status'],'unsupported')
        self.assertEqual(first['state']['quantity_pending']['unsupported_constraints'],['Automatically choose my weight-loss calorie goal'])
        second=self.turn(first['state'],intent(days=2))
        self.assertEqual(second['status'],'unsupported')
        self.assertEqual(second['state']['quantity_plan'],state['quantity_plan'])
        self.assertEqual(self.turn(second['state'],intent(drop_unsupported_constraints=True))['status'],'planned')

    def test_view_request_with_an_explicit_day_edit_does_not_ignore_that_edit(self):
        result=self.turn(self.ready(),intent(action='show',days=2))
        self.assertEqual(result['status'],'planned')
        self.assertEqual(result['state']['quantity_plan']['request']['days'],2)

    def test_invalid_nutrient_range_names_the_conflict_and_keeps_saved_menu(self):
        state=self.ready()
        first=self.turn(state,intent({'target_scope':'per_meal','target_updates':[
            {'nutrient':'protein_g','bound':'min','value':'20','unit':'g'},
            {'nutrient':'protein_g','bound':'max','value':'10','unit':'g'}]}))
        self.assertEqual(first['status'],'clarification')
        self.assertIn('Protein minimum exceeds its maximum',first['message'])
        self.assertEqual(first['state']['quantity_plan'],state['quantity_plan'])
        second=self.turn(first['state'],intent({'target_updates':[{'nutrient':'protein_g','bound':'max','value':'1000','unit':'g'}]}))
        self.assertEqual(second['status'],'planned')
        self.assertEqual(second['state']['quantity_plan']['request']['targets']['protein_g'],{'min':'20','max':'1000'})

    def test_casual_preference_stays_pending_and_never_becomes_owned_stock(self):
        state=self.ready()
        first=self.turn(state,intent(action='clarify',ingredients=['fish'],ingredient_context='preference',question='Should fish appear once or in every lunch?'))
        self.assertEqual(first['status'],'clarification')
        self.assertEqual(first['state']['quantity_pending']['preference_pending']['names'],['fish'])
        second=self.turn(first['state'],intent(days=2))
        self.assertEqual(second['status'],'clarification')
        self.assertEqual(second['state']['quantity_plan'],state['quantity_plan'])
        third=self.turn(second['state'],intent({'required_add':['Atlantic cod']}))
        self.assertEqual(third['status'],'planned')
        self.assertEqual(third['state']['quantity_plan']['request']['inventory'],state['quantity_plan']['request']['inventory'])
        self.assertIn('cod',third['state']['quantity_plan']['request']['required_ingredients'])

    def test_all_macro_bounds_groups_and_side_can_be_edited_then_cleared(self):
        state=self.ready(side_recipe_id='western:V01')
        changes=[]
        for nutrient,minimum,maximum,unit in [('energy_kcal','0','2000','kcal'),('protein_g','10','200','g'),('fat_g','0','100','g'),('carbohydrate_g','0','200','g')]:
            changes.extend([{'nutrient':nutrient,'bound':'min','value':minimum,'unit':unit},{'nutrient':nutrient,'bound':'max','value':maximum,'unit':unit}])
        first=self.turn(state,intent({'protein_groups':['fish'],'side_action':'clear','target_scope':'per_meal','target_updates':changes}))
        self.assertEqual(first['status'],'planned')
        request=first['state']['quantity_plan']['request']
        self.assertEqual(set(request['targets']),{'energy_kcal','protein_g','fat_g','carbohydrate_g'})
        self.assertEqual(request['protein_groups'],['fish']);self.assertIsNone(request['side_recipe_id'])
        self.assertEqual(request['inventory'],state['quantity_plan']['request']['inventory'])
        second=self.turn(first['state'],intent({'clear_targets':True,'protein_groups':[],'side_action':'set','side_recipe_id':'western:V03'}))
        self.assertEqual(second['status'],'planned')
        request=second['state']['quantity_plan']['request']
        self.assertEqual(request['targets'],{});self.assertEqual(request['protein_groups'],[])
        self.assertEqual(request['side_recipe_id'],'western:V03')

    def test_target_scope_and_units_require_confirmation_before_application(self):
        state=self.ready()
        first=self.turn(state,intent({'target_scope':'per_day','target_updates':[{'nutrient':'protein_g','bound':'min','value':'10','unit':None}]}))
        self.assertEqual(first['status'],'clarification')
        self.assertIn('per lunch or per day',first['message'])
        self.assertEqual(first['state']['quantity_plan'],state['quantity_plan'])
        second=self.turn(first['state'],intent({'target_scope':'per_meal','target_updates':[{'nutrient':'protein_g','bound':'min','value':None,'unit':'g'}]}))
        self.assertEqual(second['status'],'planned')
        self.assertEqual(second['state']['quantity_plan']['request']['targets']['protein_g'],{'min':'10'})

    def test_cooked_weight_remains_blocked_after_an_unrelated_yes(self):
        state=self.ready()
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('top sirloin','200','g','cooked',True)]}))
        self.assertEqual(first['status'],'clarification')
        self.assertIn('Cooked weights cannot be converted',first['message'])
        second=self.turn(first['state'],intent({'confirm_requested_basis':True}))
        self.assertEqual(second['status'],'clarification')
        self.assertEqual(second['state']['quantity_plan'],state['quantity_plan'])

    def test_required_excluded_conflict_identifies_the_food(self):
        state=self.ready()
        result=self.turn(state,intent({'required_add':['broccoli'],'excluded_add':['broccoli']}))
        self.assertEqual(result['status'],'infeasible')
        self.assertIn('required and excluded: broccoli',result['message'])
        self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])

    def test_cancel_with_redundant_drop_unsupported_does_not_replan(self):
        state=self.ready()
        first=self.turn(state,intent(action='clarify',unsupported_constraints=['Choose my calorie target automatically']))
        cancelled=self.turn(first['state'],intent({'cancel_pending':True},drop_unsupported_constraints=True))
        self.assertEqual(cancelled['status'],'cancelled')
        self.assertFalse(cancelled['quantity_changed'])
        self.assertEqual(cancelled['state']['quantity_plan'],state['quantity_plan'])
        self.assertIsNone(cancelled['state']['quantity_pending'])


if __name__=='__main__':unittest.main()
