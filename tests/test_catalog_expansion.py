"""Source identity, new grain arithmetic, rice handling and old-plan recovery."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from expansion_fixture import inputs,expanded_catalog
from meal_agent.catalog_expansion import expand_catalog,digest
from meal_agent.quantified import plan_quantified,validate_plan,MACROS,load_active_catalog
from meal_agent.quantified_storage import save_quantified,load_quantified
from meal_agent.complete_lunch import compose_complete
from meal_agent.western_conversation import get_lexicon
from meal_agent.western_data_quality import classify_ingredient
from meal_agent.provenance import component_sources
from meal_agent.meal_prep import plan_meal_prep,validate_prep_plan
from meal_agent.meal_prep_data import library_digest,validate_library
from prep_fixture import fixture


class ExpansionTests(unittest.TestCase):
    def test_additions_preserve_all_original_recipes_and_food_profiles(self):
        args=inputs();base=copy.deepcopy(args[0]);catalog=expand_catalog(*args)
        self.assertEqual(args[0],base)
        self.assertEqual((len(catalog['recipes']),len(catalog['foods']),len(catalog['lunch_composition']['staples'])),(48,60,7))
        self.assertEqual(catalog['recipes'][:40],base['recipes'])
        self.assertEqual({k:catalog['foods'][k] for k in base['foods']},base['foods'])
        self.assertFalse(catalog['catalog_expansion']['source_household_measures_converted'])
    def test_changed_source_id_title_method_or_url_blocks_the_addendum(self):
        for field,value in [('source_recipe_id',-1),('source_title','Wrong dish'),('final_url','https://example.com/wrong'),('instructions_source',[])]:
            args=inputs();first=args[1]['sources'][0]['key'];args[3][first][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):expand_catalog(*args)
    def test_missing_or_wrong_unit_nutrients_are_never_zero_filled(self):
        for mode in ['missing','wrong_unit']:
            args=inputs();row=next(iter(args[2].values()))
            if mode=='missing':row['foodNutrients'].pop()
            else:row['foodNutrients'][0]['nutrient']['unitName']='g'
            with self.subTest(mode=mode),self.assertRaises(ValueError):expand_catalog(*args)
    def test_unknown_usda_description_and_duplicate_side_are_blocked(self):
        args=inputs();next(iter(args[2].values()))['description']='Rice, cooked'
        with self.assertRaises(ValueError):expand_catalog(*args)
        args=inputs();args[1]['recipes'][1]['ingredients_g']=args[1]['recipes'][0]['ingredients_g'].copy()
        with self.assertRaises(ValueError):expand_catalog(*args)
    def test_expansion_cannot_overwrite_existing_catalog_foods_or_repeat_activation(self):
        args=inputs();args[1]['foods']['pasta']=args[1]['foods'].pop('quinoa')
        with self.assertRaises(ValueError):expand_catalog(*args)
        catalog=expanded_catalog();args=inputs();args=(catalog,*args[1:])
        with self.assertRaises(ValueError):expand_catalog(*args)
    def test_rice_stays_a_clarification_category_and_cooked_weights_are_not_accepted(self):
        lex=get_lexicon(expanded_catalog())
        rice=classify_ingredient('rice',lex)
        self.assertEqual(rice['status'],'clarification_required');self.assertEqual(set(rice['candidate_food_ids']),{'rice_white','rice_brown'})
        self.assertEqual(classify_ingredient('dry unenriched long-grain white rice',lex)['food_id'],'rice_white')
        self.assertEqual(classify_ingredient('cooked rice',lex)['status'],'unsupported_form')
    def test_new_staples_can_cover_explicit_inclusion_and_calculate_exactly(self):
        catalog=expanded_catalog()
        for key in ['rice_white','rice_brown','quinoa','couscous']:
            with self.subTest(food=key):
                plan=plan_quantified(catalog,{'days':1,'complete_lunch':True,'required_ingredients':[key]})
                validate_plan(plan,catalog)
                self.assertIn(key,plan['meals'][0]['ingredients_g'])
                for macro in MACROS:
                    expected=sum(Decimal(g)*Decimal(catalog['foods'][k]['per_100g'][macro])/100 for k,g in plan['meals'][0]['ingredients_g'].items())
                    self.assertEqual(Decimal(plan['meals'][0]['nutrition'][macro]),expected)
    def test_new_sides_can_be_required_and_have_correct_foodcom_attribution(self):
        catalog=expanded_catalog();row=next(r for r in catalog['recipes'] if r['id']=='western:E04')
        main=next(r for r in catalog['recipes'] if r['id']=='western:F01')
        request={'days':1,'complete_lunch':True,'side_recipe_id':row['id']}
        plan=plan_quantified(catalog,request);validate_plan(plan,catalog)
        component=next(c for c in plan['meals'][0]['components'] if c['recipe_id']==row['id'])
        text='\n'.join(component_sources(component))
        self.assertIn('Food.com',text);self.assertNotIn('Wikibooks contributors',text)
        self.assertIn('Only the project-authored adaptation',text)
        self.assertNotIn('github.com',text)  # No unuploaded adaptation link is presented as accessible.
    def test_old_plans_restore_against_their_original_catalog(self):
        base,*_=inputs();old=plan_quantified(base,{'days':1,'complete_lunch':True})
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);folder=root/'data/verified';folder.mkdir(parents=True)
            (folder/'western_catalog.json').write_text(json.dumps(base));name,_=save_quantified(root,old,base)
            archive=folder/'catalog-archive';archive.mkdir();(archive/(base['catalog_sha256']+'.json')).write_text(json.dumps(base))
            (folder/'western_catalog.json').write_text(json.dumps(expanded_catalog()))
            self.assertEqual(load_quantified(root,name),old);self.assertEqual(load_active_catalog(root,old),base)
    def test_rice_meals_get_stricter_chilling_in_batches_days_and_sources(self):
        catalog,library,request=fixture()
        request['lunch'].update(required_ingredients=['rice_white'],staple_component_id='ST04')
        plan=plan_meal_prep(catalog,library,request);validate_prep_plan(plan,catalog,library)
        rice_days=[r for m,r in zip(plan['meals'],plan['daily_handling']) if 'rice_white' in m['ingredients_g']]
        self.assertTrue(rice_days)
        self.assertTrue(all('one hour' in r['rice_handling'] and 'USU_RICE' in r['source_ids'] for r in rice_days))
        batches=[b for b in plan['batches'] if 'rice_white' in b['per_run_ingredients_g']]
        self.assertTrue(all(b['cool_within_minutes']==60 for b in batches))
        self.assertTrue(any('one hour' in s['cooling'] for s in plan['prep_sessions']))
        bad=copy.deepcopy(plan);bad['daily_handling'][0].pop('rice_handling')
        with self.assertRaises(ValueError):validate_prep_plan(bad,catalog,library)
    def test_new_rice_is_usable_in_both_conversations_not_only_the_form(self):
        from meal_agent.conversation import new_state
        from meal_agent.intent import empty_intent,empty_quantity
        from meal_agent.quantity_conversation import handle_quantity_intent
        from meal_agent.meal_prep_conversation import fresh_prep_state,state_from_request,apply_prep_intent,empty_prep_intent
        from prep_fixture import seeded_plan
        item={'ingredient':'dry unenriched long-grain white rice','quantity':'300','unit':'g','state':'dry','basis_confirmed':True,'operation':'set','replaces':None}
        q={**empty_quantity(),'inventory_mode':'set','items':[item],'required_add':['dry unenriched long-grain white rice']}
        parsed={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','quantity':q}
        catalog=expanded_catalog();outcome=handle_quantity_intent(new_state(),parsed,catalog)
        self.assertEqual(outcome['status'],'planned')
        self.assertEqual(outcome['state']['quantity_plan']['request']['inventory'],[{'ingredient':'rice_white','quantity':'300','unit':'g'}])
        self.assertTrue(any('rice_white' in m['ingredients_g'] for m in outcome['state']['quantity_plan']['meals']))
        catalog,library,request=fixture();state=fresh_prep_state();state['plan']=seeded_plan(catalog,library,request)
        state=state_from_request(state,state['plan']['request'],catalog)
        parsed=empty_prep_intent();parsed.update(ingredient_context='inventory',quantity={**empty_quantity(),'inventory_mode':'patch','items':[item],'addition_use':True})
        outcome=apply_prep_intent(state,parsed,catalog,library)
        self.assertEqual(outcome['status'],'planned')
        self.assertIn('rice_white',outcome['state']['plan']['request']['lunch']['required_ingredients'])
        self.assertTrue(any('rice_white' in m['ingredients_g'] for m in outcome['state']['plan']['meals']))

    def test_activation_failure_restores_both_active_files(self):
        import importlib.util
        from unittest.mock import patch
        from prep_fixture import write_fixture
        sys.path.insert(0,str(ROOT/'scripts'))
        spec=importlib.util.spec_from_file_location('expansion_cli',ROOT/'scripts/expand_recipe_catalog.py')
        cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
        catalog,library,_=fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);write_fixture(root,catalog,library)
            paths=[root/'data/verified/western_catalog.json',root/'data/verified/meal_prep_library.json']
            before={p:p.read_bytes() for p in paths}
            marker=root/'data/verified/preserved-archive.json';marker.write_text('preserve')
            def first(_root):
                paths[0].write_text('partial catalog publication')
                return paths[0],catalog
            def second(_root):
                paths[1].write_text('partial library publication')
                raise OSError('simulated second publication failure')
            result={'catalog_sha256':catalog['catalog_sha256'],'prep_library_sha256':library['library_sha256']}
            with patch.object(cli,'ROOT',root),patch.object(cli,'build',return_value=result),\
                 patch('activate_western_catalog.activate',side_effect=first),\
                 patch('meal_agent.meal_prep_data.activate_prep_library',side_effect=second),\
                 patch('sys.argv',['expand_recipe_catalog.py','--activate']):
                with self.assertRaises(OSError):cli.main()
            self.assertEqual({p:p.read_bytes() for p in paths},before)
            self.assertEqual(marker.read_text(),'preserve')

    def test_relaxed_rice_chilling_policy_is_blocked(self):
        catalog,library,_=fixture();library['guidance']['policy']['rice_cool_within_minutes']=120;library['library_sha256']=library_digest(library)
        with self.assertRaises(ValueError):validate_library(library,catalog)


if __name__=='__main__':unittest.main()
