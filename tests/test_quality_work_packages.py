"""Acceptance cases for source completeness, dish types and reviewed complements."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from meal_agent.recipe_conditions import compile_conditions,check_candidate
from meal_agent.source_quality import assess
from meal_agent.reviewed_support import recipes,supplement_mains
from test_recipe_conditions import recipe

class QualityPackageTests(unittest.TestCase):
 def matches(self,q,r):return check_candidate(r,compile_conditions({'query':q}))['compatible']
 def test_curry_powder_does_not_turn_salad_into_curry(self):
  r=recipe(['chickpeas','spinach','curry powder'],['Mix chickpeas with spinach and curry powder. Serve cold.'],'Chickpea salad')
  self.assertFalse(self.matches('Chickpea spinach curry',r))
 def test_casserole_container_does_not_establish_a_casserole(self):
  r=recipe(['cod','garlic'],['Place cod and garlic in a casserole dish. Bake until done.'],'Baked cod')
  self.assertFalse(self.matches('Cod casserole with garlic',r))
 def test_actual_curry_retains_named_foods(self):
  r=recipe(['chickpeas','spinach','curry powder'],['Cook chickpeas and spinach with curry powder. Simmer until thick.'],'Chickpea spinach curry')
  self.assertTrue(self.matches('Chickpea spinach curry',r))
 def test_maple_is_not_brown_sugar(self):
  r=recipe(['salmon','brown sugar','soy sauce'],['Mix brown sugar and soy sauce. Brush on salmon and bake.'],'Salmon glaze')
  self.assertFalse(self.matches('Salmon with maple syrup and soy sauce',r))
 def test_duck_eggs_are_not_duck_meat(self):
  r=recipe(['duck eggs','orange juice'],['Mix duck eggs with orange juice and cook until set.'])
  self.assertFalse(self.matches('Duck with orange',r))
 def test_strip_must_belong_to_requested_beef(self):
  r=recipe(['ground beef','bell pepper strips'],['Cook ground beef with bell pepper strips. Stir fry until done.'])
  self.assertFalse(self.matches('Beef strips with bell peppers',r))
 def test_ground_spice_does_not_require_ground_meat(self):
  r=recipe(['chickpeas','ground cumin'],['Cook chickpeas with ground cumin until tender.'])
  self.assertTrue(self.matches('Chickpeas with ground cumin',r))
 def test_meat_not_used_in_method_is_flagged(self):
  r=recipe(['pork chops','potatoes','cream'],['Layer potatoes, add cream and bake for half an hour.'])
  self.assertIn('listed_main_food_absent_from_method',assess(r)['flags'])
 def test_all_ingredients_instruction_covers_meat(self):
  r=recipe(['pork chops','potatoes','cream'],['Combine all ingredients and bake until pork is done.'])
  self.assertNotIn('listed_main_food_absent_from_method',assess(r)['flags'])
 def test_first_n_does_not_cover_later_meat(self):
  r=recipe(['potatoes','onions','pork chops'],['Combine first 2 ingredients and bake until potatoes are tender.'])
  self.assertIn('listed_main_food_absent_from_method',assess(r)['flags'])
 def test_first_n_can_cover_listed_meat(self):
  r=recipe(['pork chops','potatoes','onions'],['Combine first 2 ingredients and bake until tender.'])
  self.assertNotIn('listed_main_food_absent_from_method',assess(r)['flags'])
 def test_generic_method_without_other_food_mentions_is_not_rejected(self):
  r=recipe(['chicken breast'],['Place in pan and bake until fully cooked.'])
  self.assertNotIn('listed_main_food_absent_from_method',assess(r)['flags'])
 def test_raw_egg_casserole_needs_final_cook(self):
  r=recipe(['sweet potato','egg','cinnamon'],['Cook sweet potatoes and mash. Add eggs and cinnamon.'],'Sweet potato casserole')
  self.assertIn('egg_oven_dish_missing_final_cook',assess(r)['flags'])
 def test_dangling_topping_is_not_complete_recipe(self):
  r=recipe(['sweet potato','cinnamon'],['Mix ingredients in dish.','Add topping:'],'Sweet potato casserole')
  self.assertIn('unfinished_instruction_heading',assess(r)['flags'])
 def test_generic_mushroom_soup_is_not_whole_mushrooms(self):
  r=recipe(['chicken thighs','mushroom soup'],['Mix all ingredients and bake until chicken is done.'],'Chicken casserole')
  self.assertFalse(self.matches('Chicken thigh casserole with mushrooms',r))
 def test_if_desired_is_not_a_fixed_tuna_choice(self):
  r=recipe(['tuna (if desired)','cucumber','mayonnaise'],['Mix all ingredients and serve chilled.'],'Salad')
  self.assertFalse(self.matches('Tuna cucumber mayonnaise salad',r))
 def test_curry_soup_is_not_a_plain_curry(self):
  r=recipe(['chickpeas','tomato','curry powder'],['Cook all ingredients and blend until smooth.'],'Chickpea curry soup')
  self.assertFalse(self.matches('Chickpea tomato curry',r))
 def test_ownership_does_not_erase_requested_dish_type(self):
  c=compile_conditions({'query':'I have chicken and want a curry'})
  self.assertEqual(c['foods'],[]);self.assertEqual(c['formats'],['curry'])
  self.assertEqual(compile_conditions({'query':'I have curry powder'})['formats'],[])
 def test_alternative_does_not_relax_request_or_enter_results(self):
  from meal_agent.recipe_conditions import compatible_candidates
  req={'query':'Duck with honey and soy sauce'};before=copy.deepcopy(req)
  r=recipe(['duck','honey'],['Roast duck with honey until cooked.'],'Honey duck')
  ids,screen=compatible_candidates([r],req)
  self.assertEqual(ids,[]);self.assertEqual(req,before)
  alt=screen['alternatives_requiring_change'][0]
  self.assertTrue(alt['requires_explicit_change']);self.assertEqual(alt['missing_conditions'],['food:soy sauce'])
 def test_excluded_food_never_becomes_suggested_alternative(self):
  from meal_agent.recipe_conditions import compatible_candidates
  r=recipe(['duck','bacon','honey'],['Roast duck with bacon and honey until cooked.'])
  _,screen=compatible_candidates([r],{'query':'Duck with honey and soy sauce','excluded':['bacon']})
  self.assertEqual(screen['alternatives_requiring_change'],[])
 def test_reviewed_helpers_preserve_project_identity_and_do_not_mutate_inputs(self):
  with tempfile.TemporaryDirectory() as tmp:
   from expansion_fixture import expanded_catalog
   base=expanded_catalog();p=Path(tmp)/'data/verified/western_catalog.json';p.parent.mkdir(parents=True);p.write_text(json.dumps(base))
   rows=recipes(tmp);self.assertTrue(rows);self.assertTrue(all(r['source_dataset']=='mealplan-reviewed-formulations' for r in rows))
   req={'days':3,'inventory':[{'ingredient':'salmon','quantity':'200','unit':'g'}],'required_ingredients':['salmon'],'excluded':[]}
   before=copy.deepcopy(req);found=supplement_mains(tmp,[],req,base)
   self.assertTrue(any('salmon' in r['ingredients'] for r in found));self.assertEqual(req,before)
 def test_reference_drift_is_not_silently_used(self):
  with tempfile.TemporaryDirectory() as tmp:
   from expansion_fixture import expanded_catalog
   base=expanded_catalog();p=Path(tmp)/'data/verified/western_catalog.json';p.parent.mkdir(parents=True);p.write_text(json.dumps(base))
   runtime=copy.deepcopy(base);runtime['foods']['salmon']['per_100g']['protein_g']='999'
   req={'days':1,'inventory':[],'required_ingredients':['salmon'],'excluded':[]}
   with self.assertRaisesRegex(ValueError,'references differ'):supplement_mains(tmp,[],req,runtime)
if __name__=='__main__':unittest.main()
