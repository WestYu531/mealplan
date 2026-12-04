"""Regression checks for food-specific volume/nutrient reference estimates."""
import copy,json,sys,unittest
from pathlib import Path
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.recipe_recovery import Recovery
from meal_agent.volume_standards import VolumeNutrition
from build_volume_standards import build

class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.w=VolumeNutrition.load(ROOT)
  cls.p=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def c(self,s):return self.w.convert(self.p.line(s))
 def test_food_specific_density(self):
  for text,g in [('1 cup flour','125'),('1 cup milk','244'),('1 cup olive oil','216'),('1 cup sugar','200')]:self.assertEqual(self.c(text)['grams_estimate'],g)
 def test_preparation_distinctions(self):
  for s,g in [('1 cup chopped onion','160'),('1 cup sliced onion','115'),('1 cup grated carrots','110'),('1 cup chopped carrots','128'),('1 cup shredded cheddar cheese','113'),('1 cup diced cheddar cheese','132')]:self.assertEqual(self.c(s)['grams_estimate'],g)
 def test_cooked_dry_distinctions(self):
  self.assertEqual(self.c('1 cup uncooked rice')['grams_estimate'],'185');self.assertEqual(self.c('1 cup cooked rice')['grams_estimate'],'158')
  self.assertEqual(self.c('1 cup rice')['status'],'unresolved')
 def test_exact_portion_before_scaling(self):
  self.assertEqual(self.c('1 teaspoon sugar')['grams_estimate'],'4.2')
  self.assertEqual(self.c('1 tablespoon sugar')['grams_estimate'],'12.5')
  self.assertTrue(self.c('1 tablespoon sugar')['volume_convention_applied'])
 def test_fractions_and_reference_amount(self):
  self.assertEqual(self.c('1/2 cup diced potatoes')['grams_estimate'],'75')
  self.assertEqual(self.c('1 1/2 cups flour')['grams_estimate'],'187.5')
 def test_volume_convention(self):
  self.assertEqual(self.c('240 ml flour')['grams_estimate'],'125')
  self.assertEqual(self.c('1 pint flour')['grams_estimate'],'250')
 def test_unsafe_forms_remain_unresolved(self):
  for s in ['1 cup cooked chopped onion','1 cup canned diced tomatoes','1 cup peeled diced potatoes','1 cup packed spinach','1 cup sifted flour','1 cup self rising flour','1 cup brown sugar','1 cup vegetable oil','1 cup oil','1 cup low fat milk','1 cup kosher salt','1 cup ground turkey']:
   self.assertEqual(self.c(s)['status'],'unresolved',s)
 def test_packages_and_vague_values_not_converted(self):
  for s in ['1 can tomatoes','1 (14 ounce) can tomatoes','olive oil to taste','1-2 cups milk','1 cup flour or cornstarch']:
   self.assertEqual(self.c(s)['status'],'not_applicable',s)
 def test_nutrient_equation_and_source_unchanged(self):
  line=self.p.line('100 g olive oil');before=copy.deepcopy(line);r=self.w.convert(line)
  self.assertEqual({k:Fraction(v) for k,v in r['nutrition_estimate'].items()},{k:Fraction(v) for k,v in r['reference_nutrients']['per_100g'].items()});self.assertEqual(line,before)
  self.assertFalse(r['weight_is_estimate']);self.assertTrue(r['food_profile_is_reference_estimate'])
 def test_hash_guard(self):
  t=copy.deepcopy(self.w.table);t['rules'][0]['fdc_id']=0
  with self.assertRaises(ValueError):VolumeNutrition(t)
 def test_rebuild_is_identical(self):
  path=ROOT/'config/volume_weight_standards.json';before=path.read_bytes();build();self.assertEqual(before,path.read_bytes())
if __name__=='__main__':unittest.main()
