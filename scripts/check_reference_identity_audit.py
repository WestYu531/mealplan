import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from meal_agent.reference_identity_audit import defect
class Tests(unittest.TestCase):
 def test_cheez_whiz_is_not_beans(self):self.assertIsNotNone(defect('small jar cheez whiz','Beans, small white, cooked'))
 def test_plain_pasta_is_not_a_meal_mix(self):self.assertIsNotNone(defect('lasagna noodles','Pasta mix, Italian four cheese lasagna, unprepared'))
 def test_parmesan_is_a_cheese(self):self.assertIsNone(defect('parmesan','Cheese, parmesan, hard'))
 def test_brand_topping_is_checked(self):
  self.assertIsNone(defect('cool whip','Dessert topping, semisolid, frozen'));self.assertIsNotNone(defect('cool whip','Salad dressing, mayonnaise type'))
 def test_tree_nuts_are_not_water_chestnuts(self):self.assertIsNotNone(defect('water chestnuts','Nuts, chestnuts, european, raw'))
 def test_other_species_not_added(self):self.assertIsNotNone(defect('pork sausage','Sausage, pork and turkey, cooked'))
 def test_oats_are_not_oat_bran(self):self.assertIsNotNone(defect('oats','Oat bran, raw'))
if __name__=='__main__':unittest.main()
