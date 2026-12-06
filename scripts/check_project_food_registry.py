import json,sys,unittest,zipfile
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.project_food_registry import ProjectFoodRegistry
from meal_agent.planning_quantity_normalization import PlanningRecovery
from meal_agent.reference_identity_audit import defect
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
  with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:cls.foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
  cls.registry=ProjectFoodRegistry(cls.foods);cls.parser=PlanningRecovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def test_package_source_weight_is_preserved(self):
  l=self.parser.line('1 (8 oz.) carton sour cream');self.assertEqual(l['kind'],'package_mass');self.assertEqual(float(Fraction(l['package_gross_mass_g_rational'])),226.796185)
 def test_parenthesis_order_is_recovered(self):
  l=self.parser.line('2 cans (10 ounces) cream of mushroom soup');self.assertEqual(l['kind'],'package_mass');self.assertAlmostEqual(float(Fraction(l['package_gross_mass_g_rational'])),566.9904625)
 def test_miracle_whip_class_is_registered(self):
  r=self.registry.convert(self.parser.line('1 cup miracle whip'));self.assertIsNotNone(r);self.assertEqual(r['fdc_id'],171403)
 def test_opaque_cheese_brand_not_beans_or_meat_spread(self):
  self.assertIsNotNone(defect('cheez whiz','Beans, small white, cooked'));self.assertIsNotNone(defect('cheez whiz','Ham and cheese spread'))
 def test_source_food_alternative_is_explicit(self):
  l=self.parser.line('1 stick butter or margarine');self.assertTrue(l['quantity_clue']);self.assertEqual(l['source_listed_alternative_selected'],'stick butter');self.assertEqual(l['raw_line'],'1 stick butter or margarine')
 def test_uniform_stick_prescription_is_labeled(self):
  l=self.parser.line('2 sticks butter');food=next(f for f in self.foods.values() if f['description']=='Butter, salted');r=self.registry.container(l,food);self.assertIsNotNone(r);self.assertAlmostEqual(float(Fraction(r['grams_rational'])),226.796185);self.assertTrue(r['weight_is_estimate'])
 def test_headers_are_not_missing_food(self):
  self.assertEqual(self.parser.line('For the salad:')['role'],'metadata');self.assertEqual(self.parser.line('salt, divided')['role'],'ordinary');self.assertEqual(self.parser.line('kosher salt and freshly ground black pepper')['role'],'ordinary')
if __name__=='__main__':unittest.main()
