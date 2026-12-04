"""Use the real pinned USDA table to verify count defaults and precedence."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.count_standards import CountWeights
from meal_agent.recipe_recovery import Recovery
from build_count_standards import build


class CountStandardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.weights=CountWeights.load(ROOT)
        cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))

    def convert(self,text):
        return self.weights.convert(self.parser.line(text))

    def test_known_default_item_weights(self):
        for text,expected in [('2 eggs','100'),('1 onion','110'),('1 potato','213'),('1 tomato','123'),('1 carrot','61')]:
            with self.subTest(text=text):
                result=self.convert(text)
                self.assertEqual(result['grams_estimate'],expected)
                self.assertTrue(result['weight_is_estimate'])
                self.assertFalse(result['measured_individual_item'])

    def test_stated_size_precedes_default(self):
        self.assertEqual(self.convert('2 small eggs')['grams_estimate'],'76')
        self.assertEqual(self.convert('1 large onion')['grams_estimate'],'150')
        self.assertEqual(self.convert('1 large carrot')['grams_estimate'],'72')
        self.assertEqual(self.convert('1 carrot, cut into small pieces')['grams_estimate'],'61')

    def test_dozens_halves_and_preparation_halving(self):
        self.assertEqual(self.convert('1/2 dozen eggs')['grams_estimate'],'300')
        self.assertEqual(self.convert('2 onion halves')['grams_estimate'],'110')
        self.assertEqual(self.convert('2 onions, halved')['grams_estimate'],'220')

    def test_measure_is_food_specific(self):
        self.assertEqual(self.convert('3 garlic cloves')['grams_estimate'],'9')
        self.assertEqual(self.convert('1 head garlic')['grams_estimate'],'30')
        self.assertEqual(self.convert('1 bunch green onions')['grams_estimate'],'90')
        self.assertEqual(self.convert('1 head broccoli')['grams_estimate'],'304')
        self.assertEqual(self.convert('1 bunch broccoli')['grams_estimate'],'608')
        self.assertEqual(self.convert('1 clove onion')['status'],'unresolved')

    def test_portion_reference_amount_is_divided(self):
        self.assertEqual(self.convert('2 sprigs parsley')['grams_estimate'],'2')
        r=self.convert('9 sprigs cilantro')
        self.assertEqual(r['grams_estimate'],'20')

    def test_explicit_mass_is_not_replaced_by_count(self):
        self.assertEqual(self.convert('200 g onion')['reason'],'explicit_mass_retained')
        self.assertEqual(self.convert('2 (16 oz) cans tomatoes')['reason'],'explicit_mass_retained')
        r=self.convert('2 chicken breasts (150 g each)')
        self.assertEqual(r['grams_estimate'],'300')
        self.assertFalse(r['weight_is_estimate'])
        self.assertEqual(self.convert('2 chicken breasts (300 g total)')['grams_estimate'],'300')
        self.assertEqual(self.convert('2 chicken breasts (300 g)')['reason'],'explicit_weight_scope_ambiguous')
        self.assertEqual(self.convert('1 onion (1 1/2 oz)')['grams_rational'],'136077711/3200000')
        self.assertEqual(self.convert('1/2 dozen eggs (50 g each)')['grams_estimate'],'300')
        self.assertEqual(self.convert('2 onion halves (55 g each)')['grams_estimate'],'110')

    def test_explicit_cooking_form_is_not_raw_default(self):
        for text in ['2 boiled eggs','2 frozen carrots','2 chicken breasts, bone-in','2 chicken breasts, skin-on']:
            self.assertEqual(self.convert(text)['status'],'unresolved',text)
        self.assertEqual(self.convert('2 eggplants')['status'],'unresolved')
        self.assertEqual(self.convert('2 onions, optional')['status'],'not_count')

    def test_juice_and_peeled_food_variants(self):
        self.assertEqual(self.convert('1 lemon, juiced')['grams_estimate'],'48')
        self.assertEqual(self.convert('1 lemon')['grams_estimate'],'58')
        self.assertEqual(self.convert('1 apple, peeled')['grams_estimate'],'161')
        self.assertEqual(self.convert('1 lemon, zested')['status'],'unresolved')
        self.assertIsNone(self.convert('1 potato, peeled')['nutrition_estimate'])

    def test_slices_are_not_whole_loaves(self):
        self.assertEqual(self.convert('2 slices bread')['grams_estimate'],'58')
        self.assertEqual(self.convert('2 slices whole wheat bread')['grams_estimate'],'64')
        self.assertEqual(self.convert('2 bread')['status'],'unresolved')

    def test_count_nutrition_is_explicitly_an_estimate(self):
        r=self.convert('1 egg')
        self.assertEqual(r['nutrition_estimate']['energy_kcal'],'71.5')
        self.assertEqual(r['reference_fdc_id'],171287)
        self.assertEqual(r['count_rational'],'1')

    def test_source_lines_are_not_mutated(self):
        line=self.parser.line('2 eggs')
        before=copy.deepcopy(line)
        self.weights.convert(line)
        self.assertEqual(line,before)

    def test_table_is_reproducible_from_source(self):
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'one.json';b=Path(folder)/'two.json'
            build(a);build(b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.assertEqual(a.read_bytes(),(ROOT/'config/count_weight_standards.json').read_bytes())


if __name__=='__main__':
    unittest.main()
