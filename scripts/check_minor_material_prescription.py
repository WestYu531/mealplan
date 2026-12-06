"""Boundary checks for the disclosed one-input adaptation policy."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from meal_agent.minor_material_prescription import prescribe

def fixture():
 ref=dict(food_category='Vegetables and Vegetable Products',description='Onions, raw',per_100g=dict(energy_kcal='40',protein_g='1',fat_g='0',carbohydrate_g='9'),estimated_edible_grams_rational='300',estimated_edible_grams='300',nutrients=dict(energy_kcal='400',protein_g='20',fat_g='10',carbohydrate_g='50'),assumptions=[])
 mapped=[dict(role='core',nutrition_reference=copy.deepcopy(ref)) for _ in range(3)]
 missing=dict(role='core',nutrition_reference=None,source_measure_kind='unquantified',project_food_text='onion',quantity_interpretation=dict(choices=[],quantity_is_project_estimate=False))
 return dict(ingredients=mapped+[missing],instructions_original=['Cook until tender.']),ref
class Tests(unittest.TestCase):
 def test_one_minor_input_is_labeled_and_source_is_preserved(self):
  r,ref=fixture();self.assertTrue(prescribe(r,lambda _:({}, {},ref)));x=r['ingredients'][-1];self.assertTrue(x['quantity_interpretation']['missing_source_quantity']);self.assertEqual(x['source_measure_kind'],'unquantified');self.assertEqual(x['nutrition_reference']['estimated_edible_grams'],'100')
 def test_multiple_missing_inputs_are_not_prescribed(self):
  r,ref=fixture();r['ingredients'].append(copy.deepcopy(r['ingredients'][-1]));self.assertFalse(prescribe(r,lambda _:({}, {},ref)))
 def test_large_energy_share_is_rejected(self):
  r,ref=fixture();ref['per_100g']['energy_kcal']='10000';self.assertFalse(prescribe(r,lambda _:({}, {},ref)))
 def test_not_enough_known_inputs_is_rejected(self):
  r,ref=fixture();r['ingredients'].pop(0);r['ingredients'].pop(0);self.assertFalse(prescribe(r,lambda _:({}, {},ref)))
 def test_deep_frying_is_not_given_small_oil_dose(self):
  r,ref=fixture();r['instructions_original']=['Deep fry in oil.'];self.assertFalse(prescribe(r,lambda _:({}, {},ref)))
if __name__=='__main__':unittest.main()
