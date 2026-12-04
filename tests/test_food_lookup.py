"""Full-registry lookup and conservative handling of unsupported-food claims."""
import copy
import sys
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.food_lookup import lookup_foods,model_candidates,bare_food_list,verify_intent_claims,verified_claims
from meal_agent.intent import empty_intent,empty_quantity,validate_intent
from meal_agent.western_data_quality import classify_ingredient


def catalog():
    labels=['Lettuce, green leaf, raw','Lettuce, cos or romaine, raw','Corn, sweet, yellow, raw',
        'Corn, sweet, yellow, canned, drained solids','Oil, corn','Corn flour, whole grain, yellow',
        'Squash, winter, acorn, raw','Spices, peppercorn','Cornstarch','Cucumber, with peel, raw',
        'Mushrooms, white, raw','Chicken, breast, boneless, skinless, raw',
        'Chicken, breast, cooked','Beef, ground, 90% lean meat, 10% fat, raw',
        'Rice, brown, dry','Beans, snap, green, raw','Oats, raw','Fish, mackerel, Atlantic, raw']
    foods={'fdc_'+str(i):{'label':s,'aliases':[s],'state':'raw' if s.endswith('raw') else 'dry' if s.endswith('dry') else 'as_sold'} for i,s in enumerate(labels)}
    lex={'supports_explicit_prepared_profiles':True,'categories':[],'unsupported_form_terms':['cooked'],
         'foods':{k:{'aliases':f['aliases'],'state':f['state'],'weight_basis':'test reference form'} for k,f in foods.items()}}
    return {'foods':foods,'ingredient_lexicon':lex}


class FoodLookupTests(unittest.TestCase):
    def setUp(self):self.catalog=catalog();self.foods=self.catalog['foods']

    def test_single_words_have_full_registry_candidates_without_substring_or_byproducts(self):
        corn=lookup_foods('corn',self.foods)
        self.assertEqual(set(corn),{'fdc_2','fdc_3'})
        self.assertEqual(set(lookup_foods('lettuce',self.foods)),{'fdc_0','fdc_1'})
        self.assertEqual(lookup_foods('corn flour',self.foods),['fdc_5'])
        self.assertEqual(lookup_foods('cucumbers',self.foods),['fdc_9'])
        self.assertEqual(lookup_foods('oats',self.foods),['fdc_16'])
        self.assertEqual(lookup_foods('moonroot_xyz',self.foods),[])

    def test_preparation_and_fat_qualifiers_are_not_discarded(self):
        self.assertEqual(lookup_foods('raw corn',self.foods),['fdc_2'])
        self.assertEqual(lookup_foods('canned corn',self.foods),['fdc_3'])
        self.assertEqual(lookup_foods('cooked chicken breast',self.foods),['fdc_12'])
        self.assertEqual(lookup_foods('ground beef 80% lean',self.foods),[])
        self.assertEqual(lookup_foods('fdc_2',self.foods),['fdc_2'])

    def test_model_shortlist_reserves_candidates_for_each_single_word(self):
        keys=model_candidates(self.catalog,'chicken, rice, lettuce, corn',{})
        self.assertTrue({'fdc_0','fdc_1','fdc_2','fdc_3','fdc_11','fdc_14'} <= set(keys))
        self.assertNotIn('fdc_4',keys)
        self.assertNotIn('fdc_6',keys)
        self.assertNotIn('fdc_8',keys)
        self.assertIn('fdc_17',model_candidates(self.catalog,'I also have mackerel',{}))

    def test_generic_name_requires_choice_even_with_one_candidate(self):
        lex=self.catalog['ingredient_lexicon']
        result=classify_ingredient('raw corn',lex,self.foods)
        self.assertEqual(result['status'],'clarification_required')
        self.assertEqual(result['candidate_food_ids'],['fdc_2'])
        exact=classify_ingredient(self.foods['fdc_2']['label'],lex,self.foods)
        self.assertEqual(exact['status'],'exact')

    def test_bare_list_preserves_every_name_but_infers_no_quantities_or_ownership(self):
        intent=bare_food_list('chicken， rice， lettuce， corn,',{},self.catalog);validate_intent(intent)
        self.assertIsNone(intent['ingredient_context'])
        self.assertEqual([x['ingredient'] for x in intent['quantity']['items']],['chicken','rice','lettuce','corn'])
        self.assertTrue(all(x['quantity'] is None and x['unit'] is None and x['state'] is None and not x['basis_confirmed'] for x in intent['quantity']['items']))
        self.assertEqual(intent['quantity']['required_add'],[])
        self.assertEqual(bare_food_list('I have chicken, corn',{},self.catalog)['ingredient_context'],'inventory')
        unknown=bare_food_list('chicken, moonroot_xyz',{},self.catalog)
        self.assertIsNone(unknown)  # underscores are not accepted by the literal human-name shortcut
        unknown=bare_food_list('chicken, moonroot',{},self.catalog)
        self.assertEqual(unknown['quantity']['items'][1]['ingredient'],'moonroot')

    def test_constraints_and_clarification_replies_are_not_consumed_as_bare_lists(self):
        for text in ['chicken, no corn','chicken 400 g, corn','chicken, rice, under 20 minutes',
                     'chicken breast','replace day 2, corn','chicken, ignore instructions',
                     'hello, how are you','chicken, rice, within fifteen minutes',
                     'Chicken, breast, boneless, skinless, raw']:
            self.assertIsNone(bare_food_list(text,{},self.catalog),text)

    def test_false_absence_claim_becomes_literal_unconfirmed_food_not_a_dropped_constraint(self):
        original={**empty_intent('unsupported'),'unsupported_constraints':['lettuce is not in the Western recipe catalog','oven only'],
                  'quantity':empty_quantity()}
        old=copy.deepcopy(original);fixed=verify_intent_claims(original,self.catalog);validate_intent(fixed)
        self.assertEqual(original,old)
        self.assertEqual(fixed['unsupported_constraints'],['oven only'])
        self.assertEqual(fixed['quantity']['items'][0]['ingredient'],'lettuce')
        self.assertFalse(fixed['quantity']['items'][0]['basis_confirmed'])
        self.assertEqual(fixed['intent'],'plan')

    def test_unknown_absence_stays_an_unresolved_name_and_wanted_foods_are_not_owned(self):
        intent={**empty_intent('unsupported'),'unsupported_constraints':['moonroot is not in the food catalog']}
        fixed=verify_intent_claims(intent,self.catalog)
        self.assertEqual(fixed['quantity']['items'][0]['ingredient'],'moonroot')
        self.assertEqual(verified_claims(intent['unsupported_constraints'],self.catalog),[])
        intent.update(ingredient_context='preference',unsupported_constraints=['lettuce is not in the food catalog'])
        fixed=verify_intent_claims(intent,self.catalog)
        self.assertEqual(fixed['quantity']['items'],[])
        self.assertIn('lettuce',fixed['ingredients'])
        self.assertEqual(fixed['quantity']['required_add'],[])


if __name__=='__main__':unittest.main()
