"""Inventory is a soft selection priority, not a ban on other proteins/swaps."""
import copy
from decimal import Decimal
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from expansion_fixture import expanded_catalog
from meal_agent.quantified import plan_quantified,validate_plan,replace_quantified
from meal_agent.complete_lunch import replace_component
from meal_agent.inventory_priority import inventory_priority


class InventoryPriorityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=expanded_catalog()
        cls.request={'days':3,'complete_lunch':True,'inventory':[
            {'ingredient':'chicken_thigh','quantity':'500','unit':'g'},
            {'ingredient':'broccoli','quantity':'200','unit':'g'}]}
        cls.plan=plan_quantified(cls.catalog,cls.request)

    def test_stock_is_prioritized_across_all_available_distinct_mains(self):
        self.assertEqual(self.plan['status'],'estimated')
        validate_plan(self.plan,self.catalog)
        owned=[m for m in self.plan['meals'] if 'chicken_thigh' in m['ingredients_g']]
        # Two thigh recipes exist. Starting at the later one must not prune
        # the earlier one merely because its ID sorts before that prefix.
        self.assertEqual(len(owned),2)
        self.assertEqual({m['recipe_id'] for m in owned},{'western:C02','western:C06'})
        self.assertTrue(all(m['portion_factor']=='1' for m in self.plan['meals']))
        self.assertFalse(self.plan['request'].get('protein_groups'))
        self.assertNotIn('chicken_thigh',self.plan['request'].get('required_ingredients',[]))
        self.assertEqual(self.request['inventory'][0]['quantity'],'500')

    def test_dish_only_english_planner_uses_the_same_stock_preference(self):
        request=copy.deepcopy(self.request);request['complete_lunch']=False
        plan=plan_quantified(self.catalog,request);validate_plan(plan,self.catalog)
        self.assertEqual(sum('chicken_thigh' in m['ingredients_g'] for m in plan['meals']),2)

    def test_user_can_explicitly_swap_to_fish_without_losing_other_days(self):
        day=next(m['day'] for m in self.plan['meals'] if 'chicken_thigh' in m['ingredients_g'])
        result=replace_quantified(self.catalog,self.plan,day,protein_groups=['fish'])
        self.assertEqual(result['status'],'replaced')
        changed=result['plan'];validate_plan(changed,self.catalog)
        chosen=next(m for m in changed['meals'] if m['day']==day)
        groups={r['id']:r['group'] for r in self.catalog['recipes']}
        self.assertEqual(groups[chosen['recipe_id']],'fish')
        self.assertEqual(changed['request']['inventory'],self.plan['request']['inventory'])
        for old in self.plan['meals']:
            if old['day']!=day:
                new=next(m for m in changed['meals'] if m['day']==old['day'])
                self.assertEqual(new['ingredients_g'],old['ingredients_g'])

    def test_staple_swap_remains_available_after_inventory_first_selection(self):
        meal=next(m for m in self.plan['meals'] if m['component_selection']['staple_id'])
        choice=next(s['id'] for s in self.catalog['lunch_composition']['staples'] if s['id']!=meal['component_selection']['staple_id'])
        outcome=replace_component(self.catalog,self.plan,meal['day'],'staple',choice)
        self.assertEqual(outcome['status'],'replaced')
        validate_plan(outcome['plan'],self.catalog)
        changed=next(m for m in outcome['plan']['meals'] if m['day']==meal['day'])
        self.assertEqual(changed['recipe_id'],meal['recipe_id'])
        self.assertEqual(changed['component_selection']['staple_id'],choice)

    def test_explicit_protein_filters_override_stock_preferences(self):
        request=copy.deepcopy(self.request);request.update(days=1,protein_groups=['fish'])
        plan=plan_quantified(self.catalog,request);validate_plan(plan,self.catalog)
        groups={r['id']:r['group'] for r in self.catalog['recipes']}
        self.assertEqual(groups[plan['meals'][0]['recipe_id']],'fish')
        self.assertNotIn('chicken_thigh',plan['meals'][0]['ingredients_g'])

    def test_priority_is_capped_and_zero_stock_has_no_effect(self):
        score=inventory_priority(self.catalog,[{'ingredient':'chicken_thigh','quantity':'500'}])
        self.assertEqual(score({'chicken_thigh':Decimal(500)}),score({'chicken_thigh':Decimal(1000)}))
        empty=inventory_priority(self.catalog,[{'ingredient':'chicken_thigh','quantity':'0'}])
        self.assertEqual(empty({'salmon':Decimal(200)}),(0,Decimal(0),0))


if __name__=='__main__':unittest.main()
