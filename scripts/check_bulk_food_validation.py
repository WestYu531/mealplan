"""Source-attribute and physical-unit guard tests using the real pinned USDA archive."""
import copy,json,sys,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.bulk_food_validation import convert
from meal_agent.recipe_recovery import Recovery
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  p=json.loads((ROOT/'config/count_standards_v1.json').read_text())
  with zipfile.ZipFile(ROOT/p['source_archive']) as z:cls.foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
  cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
 def c(self,line,fid,pid=None):
  return convert(self.parser.line(line),{'case_id':1,'fdc_id':fid,'portion_id':pid,'status':'declared_default','structural_validation':'passed','assumptions':['Declared reference estimate']},self.foods[fid])
 def test_direct_mass(self):
  r=self.c('100 g ground beef',171796);self.assertEqual(r['grams_estimate'],'100');self.assertEqual(r['status'],'reference_nutrition_estimate_available')
 def test_species_and_percentage_mismatch(self):
  self.assertEqual(self.c('100 g pork',171796)['status'],'unresolved');self.assertEqual(self.c('100 g 95% lean ground beef',171796)['status'],'unresolved')
 def test_states_and_yields(self):
  for text,fid in [('100 g cooked rice',168877),('100 g raw rice',168878),('100 g frozen spinach',168462),('100 g bone-in chicken breast',171077)]:self.assertEqual(self.c(text,fid)['status'],'unresolved')
 def test_volume_and_fraction(self):
  self.assertEqual(self.c('1/2 cup chopped onion',170000,85855)['grams_estimate'],'80');self.assertEqual(self.c('2 tablespoons chopped onion',170000,85855)['grams_estimate'],'20')
 def test_unit_dimensions(self):
  self.assertEqual(self.c('1 cup ground beef',171796,89381)['status'],'unresolved');self.assertEqual(self.c('1 can onion',170000,85855)['status'],'unresolved')
 def test_real_count_with_parenthetical_weight(self):
  self.assertEqual(self.c('2 slices cheddar cheese',173414,92472)['grams_estimate'],'56')
 def test_drained_package_not_gross_mass(self):
  self.assertEqual(self.c('1 (14 ounce) can drained tomatoes',170051)['status'],'unresolved')
 def test_identity_and_form_guards(self):
  self.assertEqual(self.c('1 tbsp dijon mustard',172234,90130)['status'],'unresolved');self.assertEqual(self.c('1 cup evaporated milk',171265,88314)['status'],'unresolved')
 def test_no_source_mutation(self):
  l=self.parser.line('100 g ground beef');before=copy.deepcopy(l);convert(l,{'case_id':1,'fdc_id':171796,'portion_id':None,'status':'declared_default','structural_validation':'passed','assumptions':[]},self.foods[171796]);self.assertEqual(l,before)
if __name__=='__main__':unittest.main()
