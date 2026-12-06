"""Generic stock-edit regressions: many foods, ambiguity and conflicts."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from western_fixture import catalog_fixture
from meal_agent.conversation import new_state
from meal_agent.intent import empty_intent,empty_quantity,validate_intent
from meal_agent.quantity_conversation import handle_quantity_intent
from meal_agent.quantified import plan_quantified,validate_plan,replace_quantified
from meal_agent.service import execute_turn
from meal_agent.storage import load_session


def item(name,amount=None,unit=None,form=None,basis=False,operation='set',replaces=None):
    return dict(ingredient=name,quantity=amount,unit=unit,state=form,basis_confirmed=basis,operation=operation,replaces=replaces)


def intent(q=None,action='plan',**fields):
    return {**empty_intent(action),'quantity':{**empty_quantity(),**q} if q is not None else None,**fields}


class WesternChatTests(unittest.TestCase):
    def setUp(self): self.catalog=catalog_fixture()
    def turn(self,state,parsed): return handle_quantity_intent(state,parsed,self.catalog)
    def ready(self,**request):
        state=new_state();state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[{'ingredient':'beef_sirloin','quantity':'400','unit':'g'},
            {'ingredient':'lamb_cubes','quantity':'400','unit':'g'}],**request})
        self.assertEqual(state['quantity_plan']['status'],'estimated')
        return state

    def test_generic_meats_require_exact_forms_without_losing_original_amounts(self):
        first=self.turn(new_state(),intent({'inventory_mode':'set','items':[item('beef','400','g'),item('lamb','300','g')]},days=3,ingredient_context='inventory'))
        self.assertEqual(first['status'],'clarification')
        self.assertIsNone(first['state']['quantity_plan'])
        self.assertIn('sirloin',first['message'])
        second=self.turn(first['state'],intent({'inventory_mode':'patch','items':[
            item('beef sirloin',form='raw',basis=True,replaces='beef'),item('boneless lamb cubes',form='raw',basis=True,replaces='lamb')]}))
        self.assertEqual(second['status'],'planned')
        self.assertEqual({i['ingredient']:i['quantity'] for i in second['state']['quantity_plan']['request']['inventory']},{'beef_sirloin':'400','lamb_cubes':'300'})

    def test_many_added_foods_are_confirmed_and_actually_included(self):
        for phrase,key,form in [('farmed Atlantic salmon','salmon','raw'),('peeled raw shrimp','shrimp','raw'),
                ('spinach','spinach','raw'),('chicken breast','chicken_breast','raw'),('pork tenderloin','pork_tenderloin','raw'),
                ('broccoli','broccoli','raw'),('apple with skin','apple','raw')]:
            with self.subTest(food=key):
                old=self.ready();original=copy.deepcopy(old)
                first=self.turn(old,intent({'inventory_mode':'patch','items':[item(phrase,'200','g',form,True)]},ingredient_context='inventory'))
                self.assertEqual(old,original)
                self.assertEqual(first['status'],'planned')
                self.assertIsNone(first['state']['quantity_pending'])
                self.assertNotIn(key,first['state']['quantity_plan']['request']['required_ingredients'])
                second=self.turn(first['state'],intent({'addition_use':True}))
                self.assertEqual(second['status'],'planned')
                plan=second['state']['quantity_plan']
                self.assertIn(key,plan['request']['required_ingredients'])
                self.assertTrue(any(key in m['ingredients_g'] for m in plan['meals']))
                stock={i['ingredient']:i['quantity'] for i in plan['request']['inventory']}
                self.assertEqual(stock[key],'200');self.assertEqual(stock['beef_sirloin'],'400');self.assertEqual(stock['lamb_cubes'],'400')
                self.assertIn(key,{f['ingredient'] for f in plan['inventory_feedback']})
                validate_plan(plan,self.catalog)

    def test_piece_then_identity_then_grams_then_inclusion_are_separate(self):
        state=self.ready()
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('salmon','1','piece')]},ingredient_context='inventory'))
        self.assertEqual(first['status'],'clarification');self.assertIn('farmed',first['message'])
        second=self.turn(first['state'],intent({'inventory_mode':'patch','items':[item('farmed Atlantic salmon',replaces='salmon')]}))
        self.assertIn('g or kg',second['message']);self.assertFalse(second['state']['quantity_pending']['awaiting_basis'])
        third=self.turn(second['state'],intent({'inventory_mode':'patch','items':[item('farmed Atlantic salmon','200','g','raw',True)]}))
        self.assertEqual(third['status'],'planned')
        self.assertIsNone(third['state']['quantity_pending'])
        fourth=self.turn(third['state'],intent({'addition_use':True}))
        self.assertEqual(fourth['status'],'planned')
        self.assertTrue(any('salmon' in m['ingredients_g'] for m in fourth['state']['quantity_plan']['meals']))

    def test_stock_only_is_optional_not_a_hidden_requirement_or_exclusion(self):
        first=self.turn(self.ready(),intent({'inventory_mode':'patch','items':[item('broccoli','200','g','raw',True)]}))
        second=self.turn(first['state'],intent({'addition_use':False}))
        self.assertEqual(second['status'],'planned')
        request=second['state']['quantity_plan']['request']
        self.assertNotIn('broccoli',request['required_ingredients']);self.assertNotIn('broccoli',request['excluded'])

    def test_user_filters_are_not_silently_relaxed_to_include_new_food(self):
        state=self.ready(protein_groups=['beef','lamb'])
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('farmed Atlantic salmon','200','g','raw',True)]}))
        second=self.turn(first['state'],intent({'addition_use':True}))
        self.assertEqual(second['status'],'infeasible');self.assertEqual(second['state']['quantity_plan'],first['state']['quantity_plan'])
        self.assertIn('allowed protein groups',second['message'])
        swap=self.turn(second['state'],intent(action='replace',replace_day=1))
        self.assertEqual(swap['status'],'infeasible')
        self.assertEqual(swap['state']['quantity_plan'],first['state']['quantity_plan'])
        self.assertEqual(swap['state']['quantity_pending']['queued_swap']['day'],1)
        fixed=self.turn(second['state'],intent({'protein_groups':[]}))
        self.assertEqual(fixed['status'],'planned');self.assertIn('salmon',fixed['state']['quantity_plan']['request']['required_ingredients'])

    def test_side_only_food_explains_filtered_out_and_can_be_enabled_with_side(self):
        state=self.ready()
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('cucumber','200','g','raw',True)]}))
        second=self.turn(first['state'],intent({'addition_use':False}))
        self.assertEqual(second['status'],'planned')
        feedback=next(f for f in second['state']['quantity_plan']['inventory_feedback'] if f['ingredient']=='cucumber')
        self.assertGreater(feedback['catalog_recipe_count'],0);self.assertEqual(feedback['eligible_main_count'],0)
        self.assertEqual(feedback['reason'],'filtered_out')
        third=self.turn(second['state'],intent({'required_add':['cucumber']}))
        self.assertEqual(third['status'],'infeasible')
        fourth=self.turn(third['state'],intent({'side_action':'set','side_recipe_id':'western:V06'}))
        self.assertEqual(fourth['status'],'planned')
        self.assertTrue(all('cucumber' in m['ingredients_g'] for m in fourth['state']['quantity_plan']['meals']))

    def test_add_and_set_amounts_keep_stock_targets_and_side(self):
        state=self.ready(side_recipe_id='western:V01',targets={'fat_g':{'max':'100'},'carbohydrate_g':{'max':'200'}})
        first=self.turn(state,intent({'inventory_mode':'patch','items':[item('beef sirloin','0.2','kg',operation='add')]}))
        self.assertEqual(first['status'],'planned')
        request=first['state']['quantity_plan']['request'];self.assertEqual(request['inventory'][0]['quantity'],'600')
        second=self.turn(first['state'],intent({'inventory_mode':'patch','items':[item('beef sirloin','300')]}))
        self.assertEqual(second['status'],'clarification')
        third=self.turn(second['state'],intent({'inventory_mode':'patch','items':[item('beef sirloin',unit='g')]},days=2))
        self.assertEqual(third['status'],'planned')
        request=third['state']['quantity_plan']['request'];self.assertEqual(request['days'],2)
        self.assertEqual(request['side_recipe_id'],'western:V01');self.assertEqual(request['targets'],state['quantity_plan']['request']['targets'])

    def test_required_foods_survive_swaps_or_no_alternative_is_reported(self):
        state=self.ready(required_ingredients=['beef_sirloin'])
        day=next(m['day'] for m in state['quantity_plan']['meals'] if 'beef_sirloin' in m['ingredients_g'])
        outcome=self.turn(state,intent({'replacement_groups':['fish']},action='replace',replace_day=day))
        if outcome['status']=='replaced':
            validate_plan(outcome['state']['quantity_plan'],self.catalog)
            self.assertTrue(any('beef_sirloin' in m['ingredients_g'] for m in outcome['state']['quantity_plan']['meals']))
        else: self.assertEqual(outcome['status'],'no_alternative')
        unconstrained=self.ready()
        replaced=self.turn(unconstrained,intent({'replacement_groups':['fish']},action='replace',replace_day=2))
        self.assertEqual(replaced['status'],'replaced')
        self.assertTrue(any(k in replaced['state']['quantity_plan']['meals'][1]['ingredients_g'] for k in ['salmon','cod']))
        for i in [0,2]: self.assertEqual(replaced['state']['quantity_plan']['meals'][i]['recipe_id'],unconstrained['quantity_plan']['meals'][i]['recipe_id'])

    def test_impossible_inclusion_and_exclusion_keep_prior_menu(self):
        state=self.ready()
        result=self.turn(state,intent({'required_add':['broccoli'],'excluded_add':['broccoli']}))
        self.assertEqual(result['status'],'infeasible');self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])
        fixed=self.turn(result['state'],intent({'required_remove':['broccoli']}))
        self.assertEqual(fixed['status'],'planned')

    def test_desired_amount_is_not_stock_and_unsupported_conditions_persist(self):
        q={'inventory_mode':'set','items':[item('chicken breast','500','g')]}
        result=self.turn(new_state(),intent(q,days=2,ingredient_context='preference'))
        self.assertEqual(result['status'],'unsupported');self.assertIsNone(result['state']['quantity_plan'])
        state=self.ready()
        first=self.turn(state,intent(max_minutes=20))
        second=self.turn(first['state'],intent(days=2))
        self.assertEqual(second['status'],'unsupported');self.assertEqual(second['state']['quantity_plan'],state['quantity_plan'])
        self.assertEqual(self.turn(second['state'],intent(clear_time_limit=True))['status'],'planned')

    def test_simultaneous_swap_and_stock_edit_keeps_the_edit_pending(self):
        state=self.ready()
        result=self.turn(state,intent({'inventory_mode':'patch','items':[item('spinach')]},action='replace',replace_day=2,ingredient_context='inventory'))
        self.assertEqual(result['status'],'clarification')
        self.assertTrue(any(i['ingredient']=='spinach' for i in result['state']['quantity_pending']['items']))
        self.assertEqual(result['state']['quantity_plan'],state['quantity_plan'])

    def test_fresh_service_routes_to_western_without_an_index_and_persists_pending(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data/verified').mkdir(parents=True)
            (root/'data/verified/western_catalog.json').write_text(json.dumps(self.catalog))
            path=root/'data/processed/sessions/test.json'
            result=execute_turn('I have beef. Plan three lunches.',new_state(),None,None,{},root,path,
                direct_intent=intent(ingredients=['beef'],ingredient_context='inventory',days=3))
            self.assertEqual(result['status'],'clarification')
            self.assertEqual(result['state']['conversation_family'],'western_en_v2')
            self.assertEqual(load_session(path,{}),result['state'])
            self.assertTrue(any(i['ingredient']=='beef' for i in result['state']['quantity_pending']['items']))

    def test_explicit_same_turn_stock_only_does_not_ask_again(self):
        result=self.turn(self.ready(),intent({'inventory_mode':'patch','addition_use':False,
            'items':[item('spinach','200','g','raw',True)]},ingredient_context='inventory'))
        self.assertEqual(result['status'],'planned')
        self.assertNotIn('spinach',result['state']['quantity_plan']['request']['required_ingredients'])
        self.assertTrue(any(i['ingredient']=='spinach' for i in result['state']['quantity_plan']['request']['inventory']))

    def test_category_stock_removal_is_not_a_dietary_ban(self):
        result=self.turn(self.ready(),intent({'inventory_mode':'patch','items':[item('beef',operation='remove')]}))
        self.assertEqual(result['status'],'planned')
        request=result['state']['quantity_plan']['request']
        self.assertFalse(any(i['ingredient']=='beef_sirloin' for i in request['inventory']))
        self.assertEqual(request['excluded'],[])

    def test_desired_protein_filter_preserves_owned_stock(self):
        state=self.ready()
        result=self.turn(state,intent({'protein_groups':['chicken']},ingredient_context='preference'))
        self.assertEqual(result['status'],'planned')
        self.assertEqual(result['state']['quantity_plan']['request']['inventory'],state['quantity_plan']['request']['inventory'])
        self.assertEqual(result['state']['quantity_plan']['request']['protein_groups'],['chicken'])

    def test_required_ingredient_can_need_a_higher_portion_than_unconstrained_choices(self):
        # A required dish remains eligible even if meeting the target needs a
        # larger portion than other dishes; global distance pruning cannot drop it.
        from meal_agent.quantified import catalog_digest,scale_recipe
        catalog=copy.deepcopy(self.catalog)
        mains=[r for r in catalog['recipes'] if r['id'] in ['western:F01','western:C04','western:B02']]
        catalog['recipes']=mains;catalog['catalog_sha256']=catalog_digest(catalog)
        required=next(r for r in mains if r['id']=='western:F01')
        base=float(scale_recipe(required,'1',catalog)['nutrition']['protein_g'])
        result=plan_quantified(catalog,{'days':1,'required_ingredients':['salmon'],'allow_portion_adjustment':True,
            'targets':{'protein_g':{'min':str(base*1.1)}}})
        self.assertEqual(result['status'],'estimated')
        self.assertIn('salmon',result['meals'][0]['ingredients_g'])
        self.assertGreater(float(result['meals'][0]['portion_factor']),1)

    def test_legacy_retrieval_gives_each_new_food_its_own_candidate_opportunity(self):
        from unittest.mock import patch
        from meal_agent.planning import plan_lunches
        from test_planning import recipe
        for food in ['salmon','spinach','pork','broccoli']:
            with self.subTest(food=food):
                old=recipe('old',['beef','onion'],title='Beef Skillet')
                new=recipe('new',[food],title='Simple '+food+' Bowl')
                def search(connection,names,aliases,limit,max_minutes):
                    rows=[new] if names==[food] else [old]
                    return {'query_ingredients':names,'unrecognized_ingredients':[],'results':rows}
                with patch('meal_agent.planning.search',side_effect=search) as queried:
                    plan=plan_lunches(None,['beef','onion',food],{},days=2)
                self.assertTrue(any(call.args[1]==[food] for call in queried.call_args_list))
                self.assertIn('new',[m['recipe_id'] for m in plan['meals']])
                self.assertEqual(plan['ingredient_candidate_coverage'][food],1)


if __name__=='__main__': unittest.main()
