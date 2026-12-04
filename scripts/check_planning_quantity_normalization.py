import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.planning_quantity_normalization import PlanningRecovery
from meal_agent.source_quantity_choices_v2 import interpretation
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.p=PlanningRecovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    def test_pinch_seasoning_not_missing_main_food(self):
        for s in ['pinch of basil','dash of paprika','salt or pepper to taste','garlic salt to taste']:self.assertEqual(self.p.line(s)['role'],'ordinary',s)
    def test_oil_not_silently_omitted(self):
        for s in ['oil as needed','dash of olive oil','knob of butter','some cream']:
            self.assertIn(self.p.line(s)['role'],['core','high_impact'])
    def test_qualitative_fat_has_explicit_project_dose(self):
        r=interpretation('knob of butter',self.p);self.assertEqual(r['interpreted_quantity']['source_input_mass_g_rational'],'10');self.assertTrue(r['quantity_is_project_estimate']);self.assertEqual(r['original_raw_line'],'knob of butter')
    def test_T_convention_does_not_break_tomatoes(self):
        r=interpretation('2 T butter',self.p);self.assertEqual(r['interpreted_quantity']['unit'],'tablespoon');self.assertIn('tomatoes',interpretation('2 Tomatoes',self.p)['interpreted_quantity']['food_text'])
    def test_high_impact_mixture_not_ordinary(self):self.assertNotEqual(self.p.line('salt and butter to taste')['role'],'ordinary')
    def test_comma_does_not_hide_butter(self):
        r=self.p.line('salt, pepper and butter to taste');self.assertNotEqual(r['role'],'ordinary');self.assertFalse(r['quantity_clue'])
    def test_large_material_herb_not_disguised(self):self.assertNotEqual(self.p.line('1 cup chopped garlic')['role'],'ordinary')
if __name__=='__main__':unittest.main()
