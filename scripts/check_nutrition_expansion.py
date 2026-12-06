"""Boundary checks for incremental food profiles and explicit defaults."""
import copy,json,sys,unittest
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.nutrition_expansion import ExpandedNutrition
from meal_agent.recipe_recovery import Recovery
from build_nutrition_expansion import build
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.w=ExpandedNutrition.load(ROOT);cls.p=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def c(self,s):return self.w.convert(self.p.line(s))
 def test_explicit_fat_percentage_preserved(self):
  self.assertEqual(self.c('100 g ground beef')['fdc_id'],171796);self.assertEqual(self.c('100 g 90% lean ground beef')['fdc_id'],174030);self.assertEqual(self.c('100 g 95% lean ground beef')['fdc_id'],171790)
  self.assertNotEqual(self.c('100 g 80% lean ground beef')['status'],'reference_nutrition_estimate_available')
 def test_project_defaults_are_exposed(self):
  r=self.c('1 cup brown sugar');self.assertEqual(r['grams_estimate'],'220');self.assertIn('defaults',r['assumption'])
  self.assertIn('default',self.c('1 tbsp oil')['assumption'])
 def test_meat_volume_not_inferred_from_profile(self):
  self.assertEqual(self.c('1 cup ground beef')['reason'],'food_profile_known_but_volume_density_missing')
 def test_cooked_bone_and_drained_forms_not_silently_matched(self):
  for s in ['100 g cooked ground beef','100 g bone in chicken breast','100 g chicken thighs','100 g chicken drumsticks','100 g peeled potatoes','1 cup drained cream of mushroom soup','100 g cooked salmon','1 cup rice','1 tbsp butter or margarine']:
   self.assertNotEqual(self.c(s)['status'],'reference_nutrition_estimate_available',s)
 def test_direct_mass_nutrient_arithmetic(self):
  r=self.c('100 g salmon fillets');self.assertFalse(r['weight_is_estimate'])
  self.assertEqual({k:Fraction(v) for k,v in r['nutrition_estimate'].items()},{k:Fraction(v) for k,v in r['reference_nutrients']['per_100g'].items()})
 def test_boneless_raw_meat_and_known_vegetable_mass(self):
  self.assertEqual(self.c('500 g boneless skinless chicken breasts')['grams_estimate'],'500');self.assertEqual(self.c('200 g broccoli')['grams_estimate'],'200')
 def test_package_is_only_allowed_for_flagged_food(self):
  r=self.c('1 (10 ounce) can condensed cream of mushroom soup');self.assertEqual(r['status'],'reference_nutrition_estimate_available');self.assertEqual(Fraction(r['grams_estimate_rational']),Fraction('283.49523125'));self.assertTrue(r['weight_is_estimate']);self.assertIn('nominal food contents',r['package_weight_policy'])
  for s in ['1 (10 ounce) can green beans','1 (10 ounce) package chicken thighs','1 can tomato paste']:
   self.assertNotEqual(self.c(s)['status'],'reference_nutrition_estimate_available',s)
 def test_vegetable_volume_not_inferred_from_mass_only(self):
  self.assertNotEqual(self.c('1 cup green beans')['status'],'reference_nutrition_estimate_available');self.assertEqual(self.c('1 cup chopped green beans')['grams_estimate'],'100')
 def test_no_mutation_and_table_rebuild(self):
  l=self.p.line('1 (10 ounce) package cream cheese');before=copy.deepcopy(l);self.w.convert(l);self.assertEqual(l,before)
  p=ROOT/'config/nutrition_expansion_table_v1.json';before=p.read_bytes();build();self.assertEqual(p.read_bytes(),before)
if __name__=='__main__':unittest.main()
