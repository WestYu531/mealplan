"""Regression checks for observed food-identity and dimensional errors."""
import json,sys,unittest,zipfile
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.typed_reference_conversion import TypedConversion
from meal_agent.typed_food_references import typed_defect
from meal_agent.count_standards import CountWeights
from meal_agent.planning_quantity_normalization import PlanningRecovery
from meal_agent.source_quantity_choices_v2 import interpretation
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
  with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:cls.foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
  cls.converter=TypedConversion(cls.foods);cls.converter.bind_counts(CountWeights.load(ROOT))
  cls.parser=PlanningRecovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def line(self,s):return interpretation(s,self.parser)['interpreted_quantity']
 def convert(self,s,f=None):return self.converter.convert(self.line(s),f)
 def test_cornflakes_not_whole_corn(self):
  f,_=self.converter.types.choose(self.line("7 cups Kellogg's Corn Flakes, crushed"));self.assertIsNone(f)
  f=next(f for f in self.foods.values() if f['description']=='Corn, sweet, yellow, raw');self.assertIsNotNone(typed_defect(self.line('7 cups corn flakes'),f))
 def test_chilies_not_tomato(self):
  f=next(f for f in self.foods.values() if f['description'].startswith('Tomatoes, red, ripe, canned, with green chilies'));self.assertIsNotNone(typed_defect(self.line('1 can chopped green chilies'),f))
 def test_chicken_not_extracted_fat_or_organs(self):
  r=self.convert('2 cups cooked chicken');self.assertIsNotNone(r);self.assertIn('meat only',r['reference_description']);self.assertGreater(float(Fraction(r['grams_rational'])),200)
  f=next(f for f in self.foods.values() if f['description']=='Fat, chicken');self.assertIsNotNone(typed_defect(self.line('1 lb chicken'),f))
 def test_soup_not_chicken_meat(self):
  f,_=self.converter.types.choose(self.line('1 can cream of chicken soup'));self.assertIn('Soup, cream',f['description'])
 def test_sugar_is_not_fruit(self):self.assertTrue(self.convert('1 cup raw sugar')['reference_description'].startswith('Sugars,'))
 def test_canned_beans_not_raw(self):self.assertIn('canned',self.convert('1 can black beans')['reference_description'])
 def test_tomatoes_not_juice(self):
  r=self.convert('1 can diced tomatoes');self.assertIsNotNone(r);self.assertTrue(r['reference_description'].startswith('Tomatoes,'));self.assertGreater(float(Fraction(r['grams_rational'])),300)
 def test_grated_cheese_not_melted_volume(self):
  f=self.foods[173414];r=self.convert('2 cups grated cheese',f);self.assertIsNotNone(r);self.assertLess(float(Fraction(r['grams_rational'])),300)
 def test_whole_squash_not_slice(self):
  r=self.convert('5 small yellow squash');self.assertIsNotNone(r);self.assertGreater(float(Fraction(r['grams_rational'])),400)
 def test_can_mushroom_not_one_mushroom(self):
  r=self.convert('1 small can mushrooms');self.assertIsNotNone(r);self.assertGreater(float(Fraction(r['grams_rational'])),70)
 def test_half_package_not_half_tortilla(self):
  r=self.convert('1/2 package flour tortillas',self.foods[167535]);self.assertIsNotNone(r);self.assertGreater(float(Fraction(r['grams_rational'])),200)
 def test_drop_not_tablespoon(self):
  r=self.convert('4 drops hot sauce',next(f for f in self.foods.values() if f['description']=='Sauce, ready-to-serve, pepper or hot'));self.assertIsNotNone(r);self.assertLess(float(Fraction(r['grams_rational'])),1)
 def test_implicit_cabbage_head(self):
  r=self.convert('head of cabbage');self.assertIsNotNone(r);self.assertGreater(float(Fraction(r['grams_rational'])),400)
 def test_jelly_not_dried_currant(self):self.assertEqual(self.convert('1 cup red currant jelly')['reference_description'],'Jellies')
if __name__=='__main__':unittest.main()
