import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.preparation_proxy import PreparationProxy,food_key
from meal_agent.recipe_recovery import Recovery
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proxy=PreparationProxy(ROOT);cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    def test_onion_volume_is_labeled_proxy(self):
        r=self.proxy.convert(self.parser.line('1/2 cup minced onion'))
        self.assertIsNotNone(r);self.assertTrue(r['weight_is_estimate']);self.assertFalse(r['source_author_facts_replaced']);self.assertEqual(r['grams_estimate'],'80')
    def test_physical_states_not_erased(self):
        for a,b in [('dried onion','onion'),('cooked chicken','chicken'),('fresh bread crumbs','bread crumbs'),('95% lean beef','80% lean beef')]:self.assertNotEqual(food_key(a),food_key(b))
    def test_no_missing_amount_guessed(self):self.assertIsNone(self.proxy.convert(self.parser.line('minced onion')))
    def test_source_not_changed(self):
        r=self.parser.line('1/2 cup minced onion');before=json.dumps(r,sort_keys=True);self.proxy.convert(r);self.assertEqual(before,json.dumps(r,sort_keys=True))
if __name__=='__main__':unittest.main()
