import copy
from decimal import Decimal
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from western_fixture import catalog_fixture
from quantified_fixture import catalog_fixture as legacy_fixture
from meal_agent.quantified import (catalog_digest, compose_meal, load_active_catalog, number, plan_quantified,
    replace_quantified, render_quantified, scale_recipe, validate_plan, validate_request, variants)
from meal_agent.quantified_storage import save_quantified, load_quantified
from meal_agent.conversation import new_state
from meal_agent.intent import empty_intent
from meal_agent.quantity_conversation import handle_quantity_intent, resolve_food


class WesternIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = catalog_fixture()
        self.request = {'days': 3, 'inventory': [{'ingredient':'olive_oil', 'quantity':'20', 'unit':'g'}],
                        'protein_groups':['pork'], 'side_recipe_id':'western:V01'}

    def test_all_proteins_can_plan_and_sides_are_never_standalone_lunches(self):
        for group in ['chicken', 'pork', 'beef', 'lamb', 'duck', 'fish', 'shrimp']:
            with self.subTest(group=group):
                plan = plan_quantified(self.catalog, {'days':2, 'protein_groups':[group], 'require_meat':True})
                self.assertEqual(plan['status'], 'estimated')
                recipes = {r['id']:r for r in self.catalog['recipes']}
                self.assertTrue(all(recipes[m['recipe_id']]['group'] == group for m in plan['meals']))
                self.assertTrue(all(m['contains_meat'] for m in plan['meals']))
                validate_plan(plan, self.catalog)
        self.assertEqual(len(variants(self.catalog, validate_request({}, self.catalog))), 34)

    def test_combined_side_math_targets_and_shared_stock(self):
        main = self.catalog['recipes'][0]
        request = validate_request(self.request, self.catalog)
        combined = compose_meal(main, '1.25', self.catalog, request)
        side = next(r for r in self.catalog['recipes'] if r['id']=='western:V01')
        a, b = scale_recipe(main, '1.25', self.catalog), scale_recipe(side, '1.25', self.catalog)
        for macro in a['nutrition']:
            self.assertEqual(number(combined['nutrition'][macro]), number(a['nutrition'][macro])+number(b['nutrition'][macro]))
        self.assertEqual(number(combined['ingredients_g']['olive_oil']), number(a['ingredients_g']['olive_oil'])+number(b['ingredients_g']['olive_oil']))
        plan = plan_quantified(self.catalog, self.request)
        row = next(r for r in plan['ingredient_balance'] if r['ingredient']=='olive_oil')
        self.assertEqual(sum(number(x['from_stock_g']) for m in plan['meals'] for x in m['allocation'] if x['ingredient']=='olive_oil'), min(Decimal(20),number(row['required_g'])))
        bad = plan_quantified(self.catalog, {**self.request, 'excluded':['eggplant']})
        self.assertEqual(bad['status'], 'infeasible')
        bad = plan_quantified(self.catalog, {**self.request, 'targets':{'protein_g':{'min':'1000'}}})
        self.assertEqual(bad['status'], 'infeasible')

    def test_swap_preserves_other_days_side_and_original_inventory(self):
        original = plan_quantified(self.catalog, self.request)
        outcome = replace_quantified(self.catalog, original, 2)
        self.assertEqual(outcome['status'],'replaced')
        revised = outcome['plan']
        validate_plan(revised, self.catalog)
        self.assertEqual(revised['request'], original['request'])
        self.assertNotEqual(revised['meals'][1]['recipe_id'],original['meals'][1]['recipe_id'])
        for index in [0,2]:
            for field in ['recipe_id','ingredients_g','nutrition','portion_factor','components']:
                self.assertEqual(revised['meals'][index][field],original['meals'][index][field])
        self.assertTrue(all(m['components'][1]['recipe_id']=='western:V01' for m in revised['meals']))
        altered = copy.deepcopy(revised)
        altered['meals'][0]['nutrition']['energy_kcal']='1'
        with self.assertRaises(ValueError): validate_plan(altered, self.catalog)

    def test_step_grams_scale_but_safety_temperatures_do_not(self):
        from meal_agent.western_catalog import scale_english_steps
        self.assertEqual(scale_english_steps(['Use 4 g oil and 3 g garlic; oven 200°C; cook to 74°C.'],Decimal('1.5')),
                         ['Use 6 g oil and 4.5 g garlic; oven 200°C; cook to 74°C.'])

    def test_exact_pruning_matches_unpruned_oracle_with_portion_targets(self):
        catalog = copy.deepcopy(self.catalog)
        catalog['recipes']=catalog['recipes'][:5]
        catalog['catalog_sha256']=catalog_digest(catalog)
        for bounds in [{}, {'energy_kcal':{'min':'600','max':'1100'}}]:
            request=validate_request({'days':2,'allow_portion_adjustment':True,'targets':bounds,
                'inventory':[{'ingredient':'chicken_breast','quantity':'500','unit':'g'}]},catalog)
            groups=variants(catalog,request)
            stock={x['ingredient']:number(x['quantity']) for x in request['inventory']}
            ranked=[]
            for ids in itertools.combinations(sorted(groups),2):
                for meals in itertools.product(*(groups[k] for k in ids)):
                    need={}
                    for m in meals:
                        for k,v in m['ingredients_g'].items(): need[k]=need.get(k,Decimal(0))+number(v)
                    shortages=[max(v-stock.get(k,Decimal(0)),Decimal(0)) for k,v in need.items()]
                    factors=tuple(m['portion_factor'] for m in meals)
                    # Independent exhaustive reference for the stock-first
                    # objective; do not reuse the production ranking helper.
                    used=[min(need.get(k,Decimal(0)),amount)/amount for k,amount in stock.items() if amount>0]
                    protein_groups={'poultry','chicken','pork','beef','lamb','duck','fish','shrimp','egg','legume'}
                    proteins={k for k,f in catalog['foods'].items() if f['group'] in protein_groups}
                    new_proteins=len({k for k,v in need.items() if v>0 and k in proteins and k not in stock}) if proteins & stock.keys() else 0
                    score=(sum(abs(number(f)-1) for f in factors),-sum(v>0 for v in used),-sum(used,Decimal(0)),new_proteins,
                        sum(v>0 for v in shortages),sum(shortages),ids,factors)
                    ranked.append((score,ids,factors))
            actual=plan_quantified(catalog,request)
            if not ranked:
                self.assertEqual(actual['status'],'infeasible')
            else:
                _,ids,factors=min(ranked)
                self.assertEqual(tuple(m['recipe_id'] for m in actual['meals']),ids)
                self.assertEqual(tuple(m['portion_factor'] for m in actual['meals']),factors)

    def test_saved_western_and_legacy_plans_use_their_original_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'data/verified').mkdir(parents=True)
            legacy=legacy_fixture()
            for name,catalog in [('western_catalog.json',self.catalog),('quantified_catalog.json',legacy)]:
                (root/'data/verified'/name).write_text(json.dumps(catalog))
                plan=plan_quantified(catalog, {'days':2})
                identifier,_=save_quantified(root,plan,catalog)
                self.assertEqual(load_quantified(root,identifier),plan)
                self.assertEqual(load_active_catalog(root,plan),catalog)
            self.assertEqual(load_active_catalog(root),self.catalog)
            with self.assertRaises(ValueError): load_quantified(root,'../other')

    def test_chat_day_edit_keeps_protein_side_and_stock_options(self):
        plan=plan_quantified(self.catalog,self.request)
        state=new_state()
        state.update(active_mode='quantified',quantity_plan=plan)
        result=handle_quantity_intent(state,{**empty_intent('plan'),'days':2,'planning_mode':'quantified'},self.catalog)
        self.assertEqual(result['status'],'planned')
        revised=result['state']['quantity_plan']
        for key in ['protein_groups','side_recipe_id','inventory']:
            self.assertEqual(revised['request'][key],plan['request'][key])
        self.assertEqual(resolve_food('chicken breast',self.catalog),'chicken_breast')
        self.assertEqual(resolve_food('鸡胸肉',self.catalog),'chicken_breast')
        self.assertEqual(resolve_food('chicken breast',legacy_fixture()),'chicken_breast_raw')

    def test_export_has_both_recipe_and_food_references(self):
        plan=plan_quantified(self.catalog,self.request)
        text=render_quantified(plan,self.catalog)
        self.assertIn('https://en.wikibooks.org/',text)
        self.assertIn('CC BY-SA 4.0',text)
        self.assertIn('https://fdc.nal.usda.gov/',text)


if __name__=='__main__': unittest.main()
