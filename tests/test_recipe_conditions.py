"""Source-grounded constraints: cases exercise errors rather than copy the code."""
import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.recipe_conditions import compile_conditions,check_candidate,compatible_candidates
from meal_agent.source_quality import assess,excluded_source_terms,planning_source_check

def recipe(ingredients,steps,title='Lunch'):
 return dict(id='sample',title=title,original_ingredients=ingredients,steps=steps)
class ConditionTests(unittest.TestCase):
 def check(self,q,r,**kw):return check_candidate(r,compile_conditions(dict(query=q,**kw)))
 def test_exact_cut_not_substituted(self):
  r=recipe(['chicken thighs','spinach'],['Bake chicken thighs and spinach.'])
  self.assertFalse(self.check('Baked chicken breast with spinach',r)['compatible'])
 def test_brown_rice_not_white(self):
  r=recipe(['white rice','mushrooms'],['Cook rice with mushrooms until tender.'])
  self.assertFalse(self.check('Brown rice with mushrooms',r)['compatible'])
 def test_source_steps_catch_hidden_bacon(self):
  r=recipe(['pork','cabbage'],['Cook pork and cabbage; add bacon and simmer.'])
  c=self.check('Pork cabbage without bacon',r)
  self.assertEqual(c['excluded_evidence'],['bacon']);self.assertFalse(c['compatible'])
  self.assertIn('bacon',assess(r)['unlisted_material_foods'])
 def test_no_substring_false_positive(self):
  self.assertEqual(excluded_source_terms(recipe(['champagne','licorice'],['Mix and serve chilled.']),['ham','rice']),[])
 def test_title_cannot_establish_cooking_method(self):
  r=recipe(['carrots','honey'],['Steam carrots and toss with honey.'],'Roasted carrots')
  self.assertFalse(self.check('Roasted carrots with honey',r)['compatible'])
 def test_broth_not_chicken_and_oil_not_olives(self):
  r=recipe(['chicken broth','olive oil','rice'],['Cook rice in chicken broth with olive oil.'])
  self.assertFalse(self.check('Chicken with olives and rice',r)['compatible'])
 def test_good_same_food_aliases(self):
  r=recipe(['tuna','navy beans','lemon'],['Drain tuna and navy beans. Toss with lemon and serve.'],'Tuna salad')
  self.assertTrue(self.check('Tuna white bean salad',r)['compatible'])
 def test_pantry_is_preference_not_required(self):
  c=compile_conditions(dict(query='Lentil soup',ingredients=['salmon']))
  self.assertNotIn('salmon',c['foods'])
 def test_alternatives_need_confirmation(self):
  with self.assertRaisesRegex(ValueError,'alternative'):
   compatible_candidates([],dict(query='Chicken or beef with carrots'))
 def test_url_only_and_raw_assembly_rejected(self):
  for r in [recipe(['salmon'],['https://example.org/recipe']),recipe(['raw chicken','rice'],['Combine raw chicken and rice in a dish.'])]:
   self.assertFalse(assess(r)['automatic_planning_eligible'])
 def test_ordinary_unmeasured_seasoning_is_allowed(self):
  r=recipe(['chicken breast','broccoli'],['Bake chicken and broccoli. Add salt and pepper to taste.'])
  self.assertTrue(assess(r)['automatic_planning_eligible'])
 def test_empty_match_does_not_return_partial_as_exact(self):
  r=recipe(['rice','mushroom'],['Cook rice with mushroom and serve.'])
  ids,report=compatible_candidates([r],dict(query='Brown rice with mushrooms'))
  self.assertEqual(ids,[]);self.assertEqual(report['rejected'],1)
 def test_planning_rechecks_source_beyond_nutrition_ids(self):
  r=recipe(['pork','cabbage'],['Cook pork with cabbage and bacon.'])
  r['source_dataset']='mealplan-100k-v1'
  self.assertFalse(planning_source_check(r,{'excluded':[]},{'foods':{}}))
 def test_inputs_are_not_mutated(self):
  r=recipe(['lentil','carrot'],['Simmer lentils and carrots until tender.'])
  before=copy.deepcopy(r);self.check('Lentil carrot soup',r);self.assertEqual(r,before)
 def test_equipment_and_canned_vegetables_do_not_prove_meat_is_cooked(self):
  r=recipe(['chicken thigh','canned tomatoes','rice'],['Mix rice and canned tomatoes in a baking dish. Lay chicken thighs on top.'])
  self.assertIn('meat_method_has_no_cooking_action',assess(r)['flags'])
 def test_filling_is_not_complete_omelet_method(self):
  r=recipe(['eggs','tomatoes'],['Cook tomatoes until thick. Keep filling warm while preparing omelets.'],'Filled omelet')
  self.assertIn('egg_dish_missing_egg_preparation',assess(r)['flags'])
 def test_braising_is_not_soup(self):
  r=recipe(['pork','cabbage','water'],['Brown pork, add cabbage and half a cup of water. Simmer until tender.'],'Pork and cabbage')
  self.assertFalse(self.check('Pork and cabbage soup',r)['compatible'])
 def test_specific_bean_variety_is_preserved(self):
  r=recipe(['tuna','navy beans'],['Drain tuna and navy beans. Toss together and serve.'],'Bean salad')
  self.assertFalse(self.check('Tuna cannellini bean salad',r)['compatible'])
 def test_required_chicken_is_not_satisfied_by_broth(self):
  r=recipe(['chicken broth','rice'],['Cook rice in chicken broth until tender.'])
  self.assertFalse(self.check('rice',r,required=['chicken'])['compatible'])
 def test_target_unit_cannot_come_from_model_default(self):
  from meal_agent.intent import empty_intent,empty_quantity,retain_explicit_target_units
  parsed={**empty_intent('plan'),'quantity':{**empty_quantity(),'target_updates':[dict(nutrient='protein_g',bound='min',value='35',unit='g')]}}
  self.assertIsNone(retain_explicit_target_units(parsed,'Set minimum protein per lunch to 35')['quantity']['target_updates'][0]['unit'])
  self.assertEqual(retain_explicit_target_units(parsed,'Set minimum protein to 35 grams per lunch')['quantity']['target_updates'][0]['unit'],'g')
  self.assertEqual(parsed['quantity']['target_updates'][0]['unit'],'g')
 def test_recall_subset_does_not_erase_full_query_ranking(self):
  import tempfile,sqlite3
  from meal_agent.planning_repository import DB_PATH
  from meal_agent.planning_discovery import rank_query_union
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);p=root/DB_PATH;p.parent.mkdir(parents=True)
   with sqlite3.connect(p) as c:
    c.executescript('CREATE TABLE recipes(id TEXT PRIMARY KEY); CREATE VIRTUAL TABLE recipe_fts USING fts5(recipe_id UNINDEXED,title,ingredients,methods);')
    for key,extra in [('wrong','soy'),('right','Dijon')]:
     c.execute('INSERT INTO recipes VALUES(?)',[key]);c.execute('INSERT INTO recipe_fts VALUES(?,?,?,?)',[key,'Salmon honey glaze','salmon honey '+extra,'Mix and bake.'])
   self.assertEqual(rank_query_union(root,['wrong','right'],{'query':'salmon honey Dijon glaze'})[0],'right')
 def test_live_contract_checks_schema_locations_before_billing(self):
  sys.path.insert(0,str(ROOT/'scripts'))
  from evaluate_intent_contract import validate_expectations
  with self.assertRaisesRegex(ValueError,'top-level'):
   validate_expectations({'intent':[{'id':'bad','expected':{'fields':{'replacement_groups':['fish']}}}]})
 def test_explicit_fat_is_not_ignored_as_minor_seasoning(self):
  r=recipe(['salmon','lemon','olive oil'],['Bake salmon with lemon and olive oil.'])
  self.assertFalse(self.check('Baked salmon with lemon and butter',r)['compatible'])
 def test_named_cheese_is_not_any_cheese(self):
  r=recipe(['egg','mushroom','Swiss cheese'],['Beat egg. Cook mushrooms, add egg and Swiss cheese. Fold omelet and serve.'],'Mushroom omelet')
  self.assertFalse(self.check('Mushroom cheddar omelet',r)['compatible'])
 def test_optional_food_does_not_establish_required_presence(self):
  r=recipe(['lamb','garlic','mint jelly (optional)'],['Roast lamb with garlic. Serve with mint jelly if desired.'])
  self.assertFalse(self.check('Lamb with garlic and mint',r)['compatible'])
if __name__=='__main__':unittest.main()
