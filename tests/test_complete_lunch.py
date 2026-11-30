"""M3 arithmetic, reconstruction, constraint and multi-turn regressions."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from western_fixture import catalog_fixture
from meal_agent.complete_lunch import (enable_composition,meal_options,compose_complete,
    presence,replace_component,select_menu)
from meal_agent.quantified import (plan_quantified,validate_plan,scale_recipe,number,
    make_plan,with_inventory_feedback,MACROS,replace_quantified,load_active_catalog)
from meal_agent.quantified_storage import save_quantified,load_quantified
from meal_agent.quantity_conversation import handle_quantity_intent
from meal_agent.conversation import new_state
from meal_agent.intent import empty_intent,empty_quantity,validate_intent


def m3_catalog():
    folder=ROOT/'config/western_recipes_en_v1'
    return enable_composition(catalog_fixture(),json.loads((folder/'planning_policy.json').read_text()),
        json.loads((folder/'staple_components.json').read_text())['components'])


def parsed(q=None,action='plan',**fields):
    return {**empty_intent(action),'quantity':{**empty_quantity(),**q} if q is not None else None,**fields}


class CompleteLunchTests(unittest.TestCase):
    def setUp(self): self.catalog=m3_catalog()
    def request(self,**kwargs):
        return {'days':1,'inventory':[],'targets':{},'require_meat':False,
            'allow_portion_adjustment':False,'excluded':[],'complete_lunch':True,**kwargs}
    def recipe(self,key): return next(r for r in self.catalog['recipes'] if r['id']=='western:'+key)
    def meal(self,key='C02',staple='ST01',side=None):
        return compose_complete(self.recipe(key),'1',self.catalog,self.request(),{'staple_id':staple,'side_id':side})
    def plan(self,meals,**kwargs):
        request=self.request(days=len(meals),**kwargs)
        return with_inventory_feedback(make_plan([{**m,'day':i} for i,m in enumerate(meals,1)],request,self.catalog),self.catalog)

    def test_all_34_mains_have_complete_base_portion_options(self):
        mains=[r for r in self.catalog['recipes'] if r['role']=='protein_dish']
        self.assertEqual(len(mains),34)
        for recipe in mains:
            with self.subTest(main=recipe['id']):
                options=list(meal_options(recipe,'1',self.catalog,self.request()))
                self.assertTrue(options)
                for meal in options:
                    self.assertTrue(meal['component_presence']['has_staple'])
                    self.assertTrue(meal['component_presence']['has_vegetables'])

    def test_existing_components_are_not_duplicated(self):
        choices=list(meal_options(self.recipe('C01'),'1',self.catalog,self.request()))
        self.assertEqual(len(choices),1)
        self.assertEqual(choices[0]['component_selection'],{'staple_id':None,'side_id':None})
        self.assertEqual(choices[0]['ingredients_g'],self.recipe('C01')['ingredients'])

    def test_partial_vegetables_get_a_side_but_breadcrumbs_are_not_staples(self):
        meal=next(meal_options(self.recipe('C04'),'1',self.catalog,self.request()))
        self.assertIsNone(meal['component_selection']['staple_id'])
        self.assertIsNotNone(meal['component_selection']['side_id'])
        breaded=next(meal_options(self.recipe('C03'),'1',self.catalog,self.request()))
        self.assertIsNotNone(breaded['component_selection']['staple_id'])

    def test_smaller_main_rechecks_presence_and_keeps_side_base_portion(self):
        meal=next(meal_options(self.recipe('C01'),'0.75',self.catalog,self.request()))
        self.assertIsNotNone(meal['component_selection']['side_id'])
        self.assertEqual(meal['components'][1]['portion_factor'],'1')
        self.assertTrue(meal['component_presence']['has_vegetables'])

    def test_component_inputs_and_macros_sum_exactly_to_whole_lunch(self):
        meal=self.meal(side='western:V01')
        for macro in MACROS:
            expected=sum((number(g)*number(self.catalog['foods'][k]['per_100g'][macro])/100 for k,g in meal['ingredients_g'].items()),Decimal(0))
            self.assertEqual(number(meal['nutrition'][macro]),expected)
            self.assertEqual(sum(number(c['nutrition'][macro]) for c in meal['components']),expected)
        amounts={}
        for component in meal['components']:
            for k,v in component['ingredients_g'].items(): amounts[k]=amounts.get(k,Decimal(0))+number(v)
        self.assertEqual(amounts,{k:number(v) for k,v in meal['ingredients_g'].items()})

    def test_target_is_checked_after_staple_is_added(self):
        main=scale_recipe(self.recipe('C02'),'1',self.catalog)
        request=self.request(targets={'energy_kcal':{'max':main['nutrition']['energy_kcal']}})
        self.assertEqual(list(meal_options(self.recipe('C02'),'1',self.catalog,request)),[])

    def test_exclusions_cover_staples_and_sides(self):
        options=list(meal_options(self.recipe('C02'),'1',self.catalog,self.request(excluded=['pasta','barley'])))
        self.assertTrue(options)
        self.assertEqual({m['component_selection']['staple_id'] for m in options},{'ST03'})
        self.assertTrue(all(not set(m['ingredients_g']) & {'pasta','barley'} for m in options))

    def test_fixed_component_is_a_constraint_and_does_not_rewrite_embedded_staples(self):
        options=list(meal_options(self.recipe('C02'),'1',self.catalog,self.request(staple_component_id='ST01',excluded=['pasta'])))
        self.assertEqual(options,[])
        options=list(meal_options(self.recipe('C01'),'1',self.catalog,self.request(staple_component_id='ST01')))
        self.assertEqual(options[0]['component_selection']['staple_id'],None)

    def test_required_food_can_come_from_added_staple(self):
        plan=plan_quantified(self.catalog,self.request(days=3,required_ingredients=['barley']))
        validate_plan(plan,self.catalog)
        self.assertTrue(any('barley' in m['ingredients_g'] for m in plan['meals']))
        self.assertEqual(len({m['recipe_id'] for m in plan['meals']}),3)

    def test_stock_is_reserved_once_across_three_lunches(self):
        plan=self.plan([self.meal('C02'),self.meal('C03'),self.meal('C06')],inventory=[{'ingredient':'pasta','quantity':'100','unit':'g'}])
        validate_plan(plan,self.catalog)
        row=next(r for r in plan['ingredient_balance'] if r['ingredient']=='pasta')
        self.assertEqual((row['required_g'],row['from_stock_g'],row['purchase_g']),('210','100','110'))
        self.assertEqual(sum(number(a['from_stock_g']) for m in plan['meals'] for a in m['allocation'] if a['ingredient']=='pasta'),100)

    def test_staple_swap_keeps_main_other_component_and_other_days(self):
        old=self.plan([self.meal(side='western:V01'),self.meal('C03')])
        original=copy.deepcopy(old)
        outcome=replace_component(self.catalog,old,1,'staple','ST03')
        self.assertEqual(outcome['status'],'replaced')
        new=outcome['plan']; validate_plan(new,self.catalog)
        self.assertEqual(old,original)
        self.assertEqual(new['meals'][1],old['meals'][1])
        self.assertEqual(new['meals'][0]['recipe_id'],old['meals'][0]['recipe_id'])
        self.assertEqual(new['meals'][0]['components'][0],old['meals'][0]['components'][0])
        self.assertEqual(new['meals'][0]['components'][2],old['meals'][0]['components'][2])
        self.assertEqual(outcome['change']['purchase_delta_g']['potato'],'200')

    def test_side_swap_recalculates_estimates_and_retains_staple(self):
        old=self.plan([self.meal(side='western:V01')])
        outcome=replace_component(self.catalog,old,1,'vegetable_side','western:V02')
        self.assertEqual(outcome['status'],'replaced')
        validate_plan(outcome['plan'],self.catalog)
        self.assertEqual(outcome['plan']['meals'][0]['component_selection']['staple_id'],'ST01')
        self.assertNotEqual(outcome['plan']['total_nutrition'],old['total_nutrition'])

    def test_embedded_component_and_impossible_swap_keep_original(self):
        old=self.plan([self.meal('C01',staple=None)])
        self.assertEqual(replace_component(self.catalog,old,1,'staple','ST03')['plan'],old)
        old=self.plan([self.meal()],excluded=['potato'])
        self.assertEqual(replace_component(self.catalog,old,1,'staple','ST03')['plan'],old)

    def test_tampered_component_selection_amounts_or_estimates_are_rejected(self):
        old=self.plan([self.meal()])
        for field in ['selection','component','nutrition']:
            bad=copy.deepcopy(old)
            if field=='selection': bad['meals'][0]['component_selection']['staple_id']='ST03'
            elif field=='component': bad['meals'][0]['components'][1]['ingredients_g']['pasta']='999'
            else: bad['meals'][0]['nutrition']['energy_kcal']='0'
            with self.subTest(field=field),self.assertRaises(ValueError): validate_plan(bad,self.catalog)

    def test_unknown_unsupported_and_conflicting_requests_are_not_ignored(self):
        for update in [{'staple_component_id':'rice'}, {'complete_lunch':'yes'}, {'budget':20}]:
            with self.subTest(update=update),self.assertRaises(ValueError): plan_quantified(self.catalog,self.request(**update))
        result=plan_quantified(self.catalog,self.request(required_ingredients=['pasta'],excluded=['pasta']))
        self.assertEqual(result['status'],'infeasible')

    def test_saved_plan_restores_original_composition_catalog(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); dest=root/'data/verified';dest.mkdir(parents=True)
            (dest/'western_catalog.json').write_text(json.dumps(self.catalog))
            old=self.plan([self.meal()]); identifier,_=save_quantified(root,old,self.catalog)
            archive=dest/'catalog-archive';archive.mkdir()
            (archive/(self.catalog['catalog_sha256']+'.json')).write_text(json.dumps(self.catalog))
            (dest/'western_catalog.json').write_text(json.dumps(catalog_fixture()))
            self.assertEqual(load_quantified(root,identifier),old)
            self.assertEqual(load_active_catalog(root,old),self.catalog)

    def test_main_swap_still_validates_whole_lunch_and_preserves_other_days(self):
        old=self.plan([self.meal('C02'),self.meal('C03')])
        outcome=replace_quantified(self.catalog,old,1)
        self.assertEqual(outcome['status'],'replaced')
        validate_plan(outcome['plan'],self.catalog)
        self.assertEqual(outcome['plan']['meals'][1],old['meals'][1])

    def test_pruned_search_does_not_claim_infeasibility(self):
        # A greedy two-food prefix cannot be completed in one more lunch;
        # b+c is a real cover that width-one pruning discards.
        def candidate(key,ingredients):
            return {'recipe_id':key,'portion_factor':'1','ingredients_g':{k:'1' for k in ingredients},
                    'component_selection':{'staple_id':None,'side_id':None}}
        groups={'a':[candidate('a',['garlic','salt'])],
                'b':[candidate('b',['garlic','pasta'])],
                'c':[candidate('c',['salt','barley'])],
                'd':[candidate('d',['potato'])]}
        with patch('meal_agent.complete_lunch.BEAM_WIDTH',1):
            result=select_menu(groups,self.request(days=2,required_ingredients=['garlic','salt','pasta','barley']),self.catalog)
        self.assertEqual(result['status'],'search_limited')
        self.assertIn('does not prove',result['message'])


class M3ConversationTests(unittest.TestCase):
    setUp=CompleteLunchTests.setUp
    request=CompleteLunchTests.request
    recipe=CompleteLunchTests.recipe
    meal=CompleteLunchTests.meal
    plan=CompleteLunchTests.plan
    def turn(self,state,intent): return handle_quantity_intent(state,intent,self.catalog)
    def ready(self):
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        state['quantity_plan']=self.plan([self.meal(side='western:V01'),self.meal('C03')])
        return state

    def test_new_chat_defaults_to_complete_lunches_but_old_plan_stays_dish_only(self):
        first=self.turn(new_state(),parsed({'inventory_mode':'clear'},days=2))
        self.assertEqual(first['status'],'planned')
        self.assertTrue(first['state']['quantity_plan']['request']['complete_lunch'])
        state=new_state();state['quantity_plan']=plan_quantified(self.catalog,{'days':1})
        result=self.turn(state,parsed(days=2))
        self.assertEqual(result['status'],'planned')
        self.assertFalse(result['state']['quantity_plan']['request'].get('complete_lunch',False))

    def test_missing_day_retains_requested_component_then_replaces_only_it(self):
        state=self.ready()
        first=self.turn(state,parsed({'replacement_component':{'role':'staple','id':'ST03'}},action='replace'))
        self.assertEqual(first['status'],'clarification')
        result=self.turn(first['state'],parsed(action='replace',replace_day=1))
        self.assertEqual(result['status'],'replaced')
        self.assertEqual(result['state']['quantity_plan']['meals'][0]['component_selection']['staple_id'],'ST03')
        self.assertEqual(result['state']['quantity_plan']['meals'][1],state['quantity_plan']['meals'][1])

    def test_stock_edit_and_component_swap_are_applied_atomically(self):
        state=self.ready()
        q={'inventory_mode':'patch','items':[{'ingredient':'dry pasta','quantity':'300','unit':'g','state':'dry',
            'basis_confirmed':True,'operation':'set','replaces':None}],'addition_use':False,
            'replacement_component':{'role':'staple','id':'ST03'}}
        result=self.turn(state,parsed(q,action='replace',replace_day=1,ingredient_context='inventory'))
        self.assertEqual(result['status'],'replaced')
        plan=result['state']['quantity_plan'];validate_plan(plan,self.catalog)
        self.assertEqual(plan['request']['inventory'],[{'ingredient':'pasta','quantity':'300','unit':'g'}])
        self.assertEqual(plan['meals'][0]['component_selection']['staple_id'],'ST03')
        self.assertEqual(plan['meals'][1]['components'],state['quantity_plan']['meals'][1]['components'])

    def test_component_request_with_plan_intent_queues_and_survives_short_day_reply(self):
        state=self.ready()
        first=self.turn(state,parsed({'replacement_component':{'role':'staple','id':'ST02'}}))
        self.assertEqual(first['status'],'clarification')
        self.assertEqual(first['state']['quantity_pending']['queued_swap']['component']['id'],'ST02')
        result=self.turn(first['state'],parsed(action='replace',replace_day=1))
        self.assertEqual(result['status'],'replaced')
        self.assertEqual(result['state']['quantity_plan']['meals'][0]['component_selection']['staple_id'],'ST02')
        self.assertEqual(result['state']['quantity_plan']['meals'][1],state['quantity_plan']['meals'][1])

    def test_unknown_component_is_clarified_and_can_be_cancelled(self):
        state=self.ready()
        result=self.turn(state,parsed({'replacement_component':{'role':'staple','id':'rice'}},action='replace',replace_day=1))
        self.assertEqual(result['status'],'clarification')
        self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])
        cancelled=self.turn(result['state'],parsed({'cancel_pending':True}))
        self.assertEqual(cancelled['status'],'cancelled')
        self.assertIsNone(cancelled['state']['quantity_pending'])

    def test_main_and_component_swap_cannot_silently_discard_each_other(self):
        bad=parsed({'replacement_component':{'role':'staple','id':'ST03'},'replacement_groups':['fish']},action='replace',replace_day=1)
        with self.assertRaises(ValueError):validate_intent(bad)

if __name__=='__main__':unittest.main()
