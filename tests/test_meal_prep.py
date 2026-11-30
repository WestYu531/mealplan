"""M4 screening, five-day arithmetic, actual dates and partial-edit acceptance."""
import copy
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from prep_fixture import fixture,seeded_plan,write_fixture
from meal_agent.meal_prep_data import validate_library,library_digest,activate_prep_library,load_prep_library
from meal_agent.quantified import catalog_digest,MACROS,number
from meal_agent.meal_prep import (validate_prep_request,plan_meal_prep,validate_prep_plan,
    storage_schedule,replace_prep_meal,local_datetime)
from meal_agent.meal_prep_conversation import (fresh_prep_state,state_from_request,
    apply_prep_intent,empty_prep_intent,validate_prep_intent)
from meal_agent.intent import empty_quantity
from meal_agent.meal_prep_storage import save_prep_plan,load_prep_plan,render_prep_plan


def edit(q=None,action='plan',updates=None,**fields):
    intent=empty_prep_intent(action)
    if q is not None:intent['quantity']={**empty_quantity(),**q}
    if updates:intent['updates'].update(updates)
    intent.update(fields)
    return intent


class PrepDataTests(unittest.TestCase):
    def setUp(self):self.catalog,self.library,self.request=fixture()
    def test_all_40_dishes_and_three_staples_have_explicit_review_status(self):
        rows=self.library['reviews'];self.assertEqual(len(rows),55)
        self.assertEqual(Counter(r['role'] for r in rows if r['eligible_for_m4']),{'protein_dish':15,'vegetable_side':10,'staple_component':7})
        self.assertTrue(all(r['kitchen_tested'] is False and r['freezer_quality']=='not_kitchen_tested' for r in rows))
        self.assertTrue(all(r['reason'] for r in rows))
    def test_changed_recipe_formulation_cannot_inherit_old_screening(self):
        catalog=copy.deepcopy(self.catalog);catalog['recipes'][0]['ingredients']['potato']='999'
        catalog['catalog_sha256']=catalog_digest(catalog)
        library=copy.deepcopy(self.library);library['catalog_sha256']=catalog['catalog_sha256'];library['library_sha256']=library_digest(library)
        with self.assertRaises(ValueError):validate_library(library,catalog)
    def test_relaxed_temperatures_or_storage_bounds_are_blocked(self):
        for field,value in [('project_fridge_max_hours',120),('reheat_min_c',60),('fridge_max_c',8),('max_servings_per_cooking_run',5)]:
            lib=copy.deepcopy(self.library);lib['guidance']['policy'][field]=value;lib['library_sha256']=library_digest(lib)
            with self.subTest(field=field),self.assertRaises(ValueError):validate_library(lib,self.catalog)
    def test_pending_salads_and_cream_dishes_are_not_silently_enabled(self):
        rows={r['id']:r for r in self.library['reviews']}
        for key in ['western:V03','western:V04','western:V06','western:C04','western:P04']:
            self.assertFalse(rows[key]['eligible_for_m4'])
        request=copy.deepcopy(self.request);request['lunch']['side_recipe_id']='western:V06'
        self.assertEqual(plan_meal_prep(self.catalog,self.library,request)['status'],'infeasible')
    def test_every_guidance_reference_has_a_clickable_source_and_review_date(self):
        sources={s['id']:s for s in self.library['guidance']['sources']}
        for row in self.library['reviews']:
            for key in row['storage_rule_sources']+row['quality_rule_sources']:
                self.assertTrue(sources[key]['url'].startswith('https://'));self.assertEqual(sources[key]['checked_on'],'2026-11-29')


class PrepMenuTests(unittest.TestCase):
    def setUp(self):self.catalog,self.library,self.request=fixture()
    def test_five_lunches_respect_each_repetition_mode(self):
        for mode,cap in [('variety',1),('moderate',2),('few_batches',3)]:
            request=copy.deepcopy(self.request);request['repetition']=mode
            plan=plan_meal_prep(self.catalog,self.library,request)
            self.assertEqual(plan['status'],'estimated');validate_prep_plan(plan,self.catalog,self.library)
            self.assertEqual([m['day'] for m in plan['meals']],[1,2,3,4,5])
            self.assertLessEqual(max(Counter(m['recipe_id'] for m in plan['meals']).values()),cap)
    def test_equipment_filters_cover_every_added_component(self):
        request=copy.deepcopy(self.request);request['equipment']=['oven']
        # Main-only oven recipes still need staples, whose declared method needs a hob.
        self.assertEqual(plan_meal_prep(self.catalog,self.library,request)['status'],'infeasible')
        request['equipment']=['hob'];plan=plan_meal_prep(self.catalog,self.library,request)
        self.assertEqual(plan['status'],'estimated')
        self.assertTrue(all(set(b['required_equipment'])<={'hob'} for b in plan['batches']))
    def test_targets_and_exclusions_apply_to_the_whole_lunch(self):
        request=copy.deepcopy(self.request)
        request['lunch'].update(excluded=['pasta','potato'],required_ingredients=['barley'],targets={'energy_kcal':{'max':'100000'},'protein_g':{'min':'1'}})
        plan=plan_meal_prep(self.catalog,self.library,request);validate_prep_plan(plan,self.catalog,self.library)
        self.assertTrue(any('barley' in m['ingredients_g'] for m in plan['meals']))
        self.assertTrue(all(not {'pasta','potato'}&m['ingredients_g'].keys() for m in plan['meals']))
        request['lunch']['targets']['energy_kcal']['max']='1'
        self.assertEqual(plan_meal_prep(self.catalog,self.library,request)['status'],'infeasible')
    def test_unknown_or_missing_conditions_are_rejected(self):
        for key in ['freezer','prep_start','timezone']:
            request=copy.deepcopy(self.request);request.pop(key)
            with self.subTest(key=key),self.assertRaises(ValueError):validate_prep_request(request,self.catalog)
        request=copy.deepcopy(self.request);request['budget']=20
        with self.assertRaises(ValueError):validate_prep_request(request,self.catalog)
    def test_unsupported_cold_chain_reheat_or_thermometer_is_not_ignored(self):
        for key in ['cold_chain','microwave','thermometer']:
            request=copy.deepcopy(self.request);request[key]=False
            with self.subTest(key=key),self.assertRaises(ValueError):plan_meal_prep(self.catalog,self.library,request)


class PrepStorageTests(unittest.TestCase):
    def setUp(self):self.catalog,self.library,self.request=fixture()
    def test_sunday_to_friday_cannot_be_all_refrigerated(self):
        request=validate_prep_request(self.request,self.catalog)
        _,rows=storage_schedule(request,self.library)
        self.assertEqual([r['storage'] for r in rows],['refrigerated']*3+['frozen']*2)
        self.assertEqual([r['conservative_age_hours'] for r in rows],['22','46','70','94','118'])
    def test_early_sunday_preparation_changes_wednesday_storage(self):
        request=copy.deepcopy(self.request);request['prep_start']='2026-11-29T08:00'
        _,rows=storage_schedule(validate_prep_request(request,self.catalog),self.library)
        self.assertEqual(rows[2]['storage'],'frozen');self.assertEqual(rows[2]['conservative_age_hours'],'76')
    def test_no_freezer_needs_a_feasible_later_session(self):
        request=copy.deepcopy(self.request);request['freezer']=False
        with self.assertRaises(ValueError):plan_meal_prep(self.catalog,self.library,request)
        request.update(strategy='split_week',second_prep_start='2026-12-02T18:00',second_prep_end='2026-12-02T20:00',future_supply_confirmed=True)
        plan=plan_meal_prep(self.catalog,self.library,request);validate_prep_plan(plan,self.catalog,self.library)
        self.assertTrue(all(r['storage']=='refrigerated' for r in plan['daily_handling']))
        self.assertEqual([r['prep_session_id'] for r in plan['daily_handling']],['prep-1']*3+['prep-2']*2)
    def test_later_raw_supply_is_a_separate_confirmation(self):
        request=copy.deepcopy(self.request);request.update(strategy='split_week',second_prep_start='2026-12-02T18:00',second_prep_end='2026-12-02T20:00')
        with self.assertRaisesRegex(ValueError,'raw-food'):validate_prep_request(request,self.catalog)
    def test_storage_clock_rejects_nonexistent_and_ambiguous_dst_times(self):
        from zoneinfo import ZoneInfo
        for value in ['2026-03-08T02:30','2026-11-01T01:30']:
            with self.subTest(value=value),self.assertRaises(ValueError):local_datetime(value,ZoneInfo('America/Los_Angeles'))
    def test_wrong_weekday_and_inverted_windows_are_rejected(self):
        for update in [{'first_lunch_date':'2026-12-01'},{'prep_end':'2026-11-29T12:00'},{'prep_end':'2026-11-30T13:00'}]:
            with self.subTest(update=update),self.assertRaises(ValueError):validate_prep_request({**self.request,**update},self.catalog)


class PrepBatchEditTests(unittest.TestCase):
    def setUp(self):self.catalog,self.library,self.request=fixture()
    def test_combined_stock_and_session_purchases_sum_once(self):
        self.request['lunch']['inventory']=[{'ingredient':'pasta','quantity':'100','unit':'g'}]
        plan=seeded_plan(self.catalog,self.library,self.request);validate_prep_plan(plan,self.catalog,self.library)
        row=next(r for r in plan['ingredient_balance'] if r['ingredient']=='pasta')
        self.assertEqual((row['required_g'],row['from_stock_g'],row['purchase_g']),('350','100','250'))
        allocations=[r for s in plan['prep_sessions'] for r in s['ingredient_requirements'] if r['ingredient']=='pasta']
        self.assertEqual(sum(number(r['from_stock_g']) for r in allocations),100)
        self.assertEqual(sum(number(r['purchase_g']) for r in allocations),250)
    def test_batch_totals_and_macros_equal_independent_meal_sums(self):
        plan=seeded_plan(self.catalog,self.library,self.request)
        batch_totals={}
        for batch in plan['batches']:
            self.assertEqual(batch['servings_per_run'],1);self.assertIsNone(batch['duration_minutes'])
            self.assertFalse(batch['multi_serving_capacity_verified'])
            for key,value in batch['total_ingredients_g'].items():batch_totals[key]=batch_totals.get(key,Decimal(0))+number(value)
        self.assertEqual(batch_totals,{r['ingredient']:number(r['required_g']) for r in plan['ingredient_balance']})
        for macro in MACROS:
            expected=sum(number(g)*number(self.catalog['foods'][k]['per_100g'][macro])/100 for m in plan['meals'] for k,g in m['ingredients_g'].items())
            self.assertEqual(number(plan['total_nutrition'][macro]),expected)
    def test_main_swap_changes_only_one_day_and_rebuilds_batches(self):
        plan=seeded_plan(self.catalog,self.library,self.request);before=copy.deepcopy(plan)
        outcome=replace_prep_meal(self.catalog,self.library,plan,4,identifier='western:F01')
        self.assertEqual(outcome['status'],'replaced');new=outcome['plan'];validate_prep_plan(new,self.catalog,self.library)
        self.assertEqual(plan,before)
        for index in [0,1,2,4]:self.assertEqual(new['meals'][index],plan['meals'][index])
        self.assertNotEqual(new['batches'],plan['batches']);self.assertEqual(new['daily_handling'],plan['daily_handling'])
    def test_component_swap_keeps_main_and_other_component(self):
        plan=seeded_plan(self.catalog,self.library,self.request)
        outcome=replace_prep_meal(self.catalog,self.library,plan,4,role='staple',identifier='ST03')
        self.assertEqual(outcome['status'],'replaced');new=outcome['plan'];validate_prep_plan(new,self.catalog,self.library)
        self.assertEqual(new['meals'][3]['components'][0],plan['meals'][3]['components'][0])
        self.assertEqual(new['meals'][3]['components'][2],plan['meals'][3]['components'][2])
    def test_tampered_dates_temperatures_batch_counts_or_stock_fail_restore(self):
        plan=seeded_plan(self.catalog,self.library,self.request)
        for mode in ['date','temperature','runs','stock','amount']:
            bad=copy.deepcopy(plan)
            if mode=='date':bad['daily_handling'][4]['eat_at']='2026-12-06T12:00:00-08:00'
            elif mode=='temperature':bad['daily_handling'][4]['cold_storage_c']=10
            elif mode=='runs':bad['batches'][0]['portion_runs']=100
            elif mode=='amount':bad['meals'][0]['ingredients_g']['pasta']='900'
            else:bad['ingredient_balance'][0]['from_stock_g']='900'
            with self.subTest(mode=mode),self.assertRaises(ValueError):validate_prep_plan(bad,self.catalog,self.library)
    def test_failed_or_pending_dish_swap_retains_exact_original(self):
        plan=seeded_plan(self.catalog,self.library,self.request)
        outcome=replace_prep_meal(self.catalog,self.library,plan,1,identifier='western:C04')
        self.assertEqual(outcome['status'],'no_alternative');self.assertEqual(outcome['plan'],plan)
    def test_export_cites_recipes_author_adaptations_and_food_safety_sources(self):
        plan=seeded_plan(self.catalog,self.library,self.request);text=render_prep_plan(plan,self.catalog)
        for value in ['Wikibooks contributors','Project quantities','fdc.nal.usda.gov','foodsafety.gov','nchfp.uga.edu','Individual cooking runs','74 C']:
            self.assertIn(value,text)


class PrepConversationTests(unittest.TestCase):
    def setUp(self):self.catalog,self.library,self.request=fixture()
    def ready(self):
        state=fresh_prep_state();state['plan']=seeded_plan(self.catalog,self.library,self.request)
        return state_from_request(state,state['plan']['request'],self.catalog)
    def turn(self,state,intent):return apply_prep_intent(state,intent,self.catalog,self.library)
    def test_form_generates_one_consistent_confirmed_state(self):
        outcome=apply_prep_intent(fresh_prep_state(),empty_prep_intent(),self.catalog,self.library,form_request=validate_prep_request(self.request,self.catalog))
        self.assertEqual(outcome['status'],'planned');self.assertTrue(outcome['plan_changed'])
        self.assertEqual(outcome['state']['questions'],[])
    def test_missing_swap_day_retains_fish_target_across_short_reply(self):
        state=self.ready();first=self.turn(state,edit({'replacement_groups':['fish']},action='replace'))
        self.assertEqual(first['status'],'clarification');self.assertEqual(first['state']['plan'],state['plan'])
        result=self.turn(first['state'],edit(action='replace',swap_day=4))
        self.assertEqual(result['status'],'replaced')
        self.assertEqual(result['state']['plan']['meals'][3]['recipe_id'],'western:F01')
    def test_missing_day_component_intent_keeps_main(self):
        state=self.ready();first=self.turn(state,edit({'replacement_component':{'role':'staple','id':'ST03'}}))
        result=self.turn(first['state'],edit(action='replace',swap_day=4))
        self.assertEqual(result['status'],'replaced');new=result['state']['plan']
        self.assertEqual(new['meals'][3]['component_selection']['staple_id'],'ST03')
        self.assertEqual(new['meals'][3]['components'][0],state['plan']['meals'][3]['components'][0])
    def test_addition_clarifies_identity_weight_and_inclusion_without_dropping_stock(self):
        state=self.ready()
        q={'inventory_mode':'patch','items':[{'ingredient':'salmon','quantity':'300','unit':'g','state':None,'basis_confirmed':False,'operation':'set','replaces':None}]}
        first=self.turn(state,edit(q,ingredient_context='inventory'))
        self.assertEqual(first['status'],'clarification');self.assertEqual(first['state']['plan'],state['plan'])
        q={'inventory_mode':'patch','items':[{'ingredient':'farmed Atlantic salmon','quantity':None,'unit':None,'state':'raw','basis_confirmed':True,'operation':'set','replaces':'salmon'}],'addition_use':True}
        result=self.turn(first['state'],edit(q,ingredient_context='inventory'))
        self.assertEqual(result['status'],'planned')
        self.assertEqual(result['state']['plan']['request']['lunch']['inventory'],[{'ingredient':'salmon','quantity':'300','unit':'g'}])
        self.assertTrue(any('salmon' in m['ingredients_g'] for m in result['state']['plan']['meals']))
    def test_unsafe_condition_edit_preserves_plan_and_can_be_cancelled(self):
        state=self.ready();first=self.turn(state,edit(updates={'freezer':False}))
        self.assertEqual(first['status'],'clarification');self.assertEqual(first['state']['plan'],state['plan'])
        cancelled=self.turn(first['state'],edit(action='cancel'))
        self.assertEqual(cancelled['status'],'cancelled');self.assertTrue(cancelled['state']['draft']['freezer'])
    def test_unknown_side_then_cancel_does_not_leave_hidden_blocker(self):
        state=self.ready();first=self.turn(state,edit({'side_action':'set','side_recipe_id':'imaginary side'}))
        cancelled=self.turn(first['state'],edit(action='cancel'))
        result=self.turn(cancelled['state'],edit(action='replace',swap_day=4,swap_recipe_id='western:F01'))
        self.assertEqual(result['status'],'replaced')
    def test_unsupported_requests_survive_unrelated_answers_until_withdrawn(self):
        state=self.ready();first=self.turn(state,edit(unsupported_constraints=['Finish all cooking in exactly 30 minutes']))
        second=self.turn(first['state'],edit(updates={'freezer':True}))
        self.assertEqual(second['status'],'clarification');self.assertEqual(second['state']['plan'],state['plan'])
        final=self.turn(second['state'],edit(drop_unsupported_constraints=True))
        self.assertEqual(final['status'],'planned')
    def test_target_units_and_scope_are_not_inferred(self):
        state=self.ready()
        first=self.turn(state,edit({'target_updates':[{'nutrient':'protein_g','bound':'min','value':'20','unit':None}],'target_scope':'per_day'}))
        self.assertEqual(first['status'],'clarification');self.assertEqual(first['state']['plan'],state['plan'])
        final=self.turn(first['state'],edit({'target_updates':[{'nutrient':'protein_g','bound':'min','value':None,'unit':'g'}],'target_scope':'per_meal'}))
        self.assertEqual(final['status'],'planned')
    def test_new_bare_stock_or_target_number_does_not_inherit_old_units(self):
        request=copy.deepcopy(self.request)
        request['lunch'].update(inventory=[{'ingredient':'pasta','quantity':'200','unit':'g'}],targets={'protein_g':{'min':'20'}})
        state=fresh_prep_state();state['plan']=seeded_plan(self.catalog,self.library,request)
        state=state_from_request(state,state['plan']['request'],self.catalog)
        q={'inventory_mode':'patch','items':[{'ingredient':'dry pasta','quantity':'300','unit':None,'state':None,
            'basis_confirmed':False,'operation':'set','replaces':None}]}
        result=self.turn(state,edit(q,ingredient_context='inventory'))
        self.assertEqual(result['status'],'clarification')
        self.assertIsNone(result['state']['items'][0]['unit'])
        state=fresh_prep_state();state['plan']=seeded_plan(self.catalog,self.library,request)
        state=state_from_request(state,state['plan']['request'],self.catalog)
        result=self.turn(state,edit({'target_updates':[{'nutrient':'protein_g','bound':'min','value':'30','unit':None}]}))
        self.assertEqual(result['status'],'clarification')
        self.assertIsNone(result['state']['target_units']['protein_g']['min'])

    def test_unit_only_new_target_requires_a_number_and_preserves_menu(self):
        state=self.ready()
        first=self.turn(state,edit({'target_updates':[{'nutrient':'protein_g','bound':'min','value':None,'unit':'g'}],'target_scope':'per_meal'}))
        self.assertEqual(first['status'],'clarification');self.assertEqual(first['state']['plan'],state['plan'])
        self.assertIsNone(first['state']['draft']['lunch']['targets']['protein_g']['min'])
        final=self.turn(first['state'],edit({'target_updates':[{'nutrient':'protein_g','bound':'min','value':'20','unit':'g'}]}))
        self.assertEqual(final['status'],'planned')

    def test_withdrawing_food_rule_resolves_existing_identity_without_claiming_stock(self):
        state=self.ready();request=copy.deepcopy(state['plan']['request']);request['lunch']['excluded']=['white_mushroom']
        # Start from a valid independently generated menu with the known exclusion.
        state['plan']=plan_meal_prep(self.catalog,self.library,request)
        state=state_from_request(state,state['plan']['request'],self.catalog)
        result=self.turn(state,edit({'excluded_remove':['white mushrooms']}))
        self.assertEqual(result['status'],'planned')
        self.assertEqual(result['state']['plan']['request']['lunch']['excluded'],[])
        self.assertEqual(result['state']['plan']['request']['lunch']['inventory'],[])
        first=self.turn(self.ready(),edit({'required_add':['beef']}))
        self.assertEqual(first['status'],'clarification')
        final=self.turn(first['state'],edit({'required_remove':['beef']}))
        self.assertEqual(final['status'],'planned')
        self.assertEqual(final['state']['plan']['request']['lunch']['required_ingredients'],[])

    def test_casual_preference_question_does_not_regenerate_the_confirmed_plan(self):
        state=self.ready();result=self.turn(state,edit(action='clarify',question='Should fish appear once or restrict every main?'))
        self.assertFalse(result['plan_changed']);self.assertEqual(result['state']['plan'],state['plan'])


if __name__=='__main__':unittest.main()
