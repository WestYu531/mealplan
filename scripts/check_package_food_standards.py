"""Regression checks for exact-weight precedence and food-specific package defaults."""
import copy,json,sys,unittest
from pathlib import Path
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.package_food_standards import PackageFoods
from meal_agent.recipe_recovery import Recovery
from build_package_food_standards import build
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.w=PackageFoods.load(ROOT);cls.p=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def c(self,s):return self.w.convert(self.p.line(s))
 def test_food_specific_cans(self):
  for s,g in [('1 can tomato soup','294'),('1 can cream of chicken soup','305'),('1 can cream of celery soup','305'),('1 can cream of mushroom soup','305')]:
   r=self.c(s);self.assertEqual(r['grams_estimate'],g);self.assertTrue(r['weight_is_estimate']);self.assertFalse(r['measured_edible_mass'])
 def test_project_convention_is_not_mislabeled_usda(self):
  r=self.c('1 can cream of mushroom soup');self.assertEqual(r['count_default_evidence']['source_kind'],'project_food_package_convention');self.assertEqual(r['count_default_evidence']['supporting_reference']['reference_fdc_id'],171146);self.assertEqual(r['fdc_id'],171155)
 def test_explicit_package_mass_before_default(self):
  self.assertEqual(Fraction(self.c('2 (10 ounce) cans cream of mushroom soup')['grams_estimate_rational']),Fraction('566.9904625'))
  r=self.c('1 can cream of mushroom soup (200 g)');self.assertEqual(r['grams_estimate'],'200');self.assertTrue(r['source_explicit_weight_override'])
  self.assertEqual(self.c('2 cans cream of mushroom soup (200 g each)')['grams_estimate'],'400')
  self.assertEqual(self.c('2 cans cream of mushroom soup (200 g total)')['grams_estimate'],'200')
  self.assertEqual(self.c('2 cans cream of mushroom soup (200 g)')['reason'],'explicit_weight_scope_ambiguous')
 def test_fractional_sticks_and_packets(self):
  self.assertEqual(self.c('1/2 stick margarine, melted')['grams_estimate'],'56.5');self.assertEqual(self.c('2 sticks butter')['grams_estimate'],'226');self.assertEqual(self.c('1 envelope onion soup mix')['grams_estimate'],'39');self.assertEqual(self.c('1 packet dry onion soup mix')['grams_estimate'],'39');self.assertEqual(self.c('2 chicken bouillon cubes')['grams_estimate'],'9.6')
 def test_no_generic_package_weight_or_size_guess(self):
  for s in ['1 can pork and beans','1 can tomatoes','1 large can cream of mushroom soup','1 family size can tomato soup','1 jar cream of chicken soup','1 package onion soup mix']:
   self.assertNotEqual(self.c(s)['status'],'reference_nutrition_estimate_available',s)
 def test_breadcrumb_and_cheese_forms(self):
  for s,g in [('1 cup bread crumbs','108'),('1 cup soft bread crumbs','45'),('1 cup fresh bread crumbs','45'),('1 cup seasoned bread crumbs','120'),('1 cup parmesan cheese','100'),('1 tablespoon shredded parmesan cheese','5')]:self.assertEqual(self.c(s)['grams_estimate'],g)
  self.assertNotEqual(self.c('1 cup panko bread crumbs')['status'],'reference_nutrition_estimate_available')
 def test_incompatible_forms_not_erased(self):
  for s in ['1 can low sodium cream of mushroom soup','1 can diluted tomato soup','1 can ready to serve tomato soup','1 can cream of chicken soup (reduced fat)','1 cup orange juice concentrate','1 stick butter or margarine','1 tsp garlic salt','1 tsp Dijon mustard']:
   self.assertNotEqual(self.c(s)['status'],'reference_nutrition_estimate_available',s)
 def test_usda_reference_amount_and_nutrition_equation(self):
  r=self.c('1 cup cream of celery soup');self.assertEqual(r['grams_estimate'],'252')
  r=self.c('100 g dry bread crumbs');self.assertEqual({k:Fraction(v) for k,v in r['nutrition_estimate'].items()},{k:Fraction(v) for k,v in r['reference_nutrients']['per_100g'].items()})
 def test_input_and_rebuild_unchanged(self):
  line=self.p.line('1 can cream of mushroom soup');before=copy.deepcopy(line);self.w.convert(line);self.assertEqual(before,line)
  p=ROOT/'config/package_food_standard_table_v1.json';before=p.read_bytes();build();self.assertEqual(before,p.read_bytes())
if __name__=='__main__':unittest.main()
