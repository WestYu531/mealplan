import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.recipe_recovery import Recovery
from meal_agent.source_quantity_choices import interpretation

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    def test_range(self):
        r=interpretation('2 to 4 cups chicken broth',self.parser)
        self.assertTrue(r['recovered_quantity_clue']);self.assertEqual(r['source_range']['chosen_rational'],'3');self.assertTrue(r['quantity_is_project_estimate'])
    def test_fraction_range(self):
        r=interpretation('1/2 to 3/4 cup milk',self.parser)
        self.assertEqual(r['interpreted_quantity']['quantity_rational'],'5/8')
    def test_optional_fat_included(self):
        r=interpretation('2 tablespoons butter (optional)',self.parser)
        self.assertTrue(r['recovered_quantity_clue']);self.assertIn('butter',r['interpreted_quantity']['food_text'])
    def test_preparation_or_is_not_food_alternative(self):
        self.assertTrue(interpretation('100 g beef strips (or thinner)',self.parser)['recovered_quantity_clue'])
        self.assertFalse(interpretation('100 g chicken or beef',self.parser)['interpreted_quantity']['quantity_clue'])
    def test_missing_and_vague_stay_unknown(self):
        for s in ['chicken parts','oil as needed','a few eggs','2 to 4 chicken thighs or legs']:
            self.assertFalse(interpretation(s,self.parser)['interpreted_quantity']['quantity_clue'],s)
    def test_word_and_approximation(self):
        r=interpretation('about two cups broccoli',self.parser)
        self.assertTrue(r['recovered_quantity_clue']);self.assertEqual(r['interpreted_quantity']['quantity_rational'],'2')
    def test_original_is_preserved(self):
        text='2–4 cups onion (optional)';r=interpretation(text,self.parser)
        self.assertEqual(r['original_raw_line'],text);self.assertFalse(r['source_author_text_replaced'])
    def test_approximate_source_mass_is_marked(self):
        r=interpretation('about 100 g beef',self.parser)
        self.assertTrue(r['source_quantity_is_approximate']);self.assertEqual(r['interpreted_quantity']['source_input_mass_g_rational'],'100')
if __name__=='__main__':unittest.main()
