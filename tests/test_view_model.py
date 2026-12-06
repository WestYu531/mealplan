"""Display summaries used by the redesigned plan views; no Streamlit needed."""
from pathlib import Path
import sys
import unittest
import copy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from test_complete_lunch import m3_catalog
from test_complete_lunch_ui import ready_plan
from meal_agent.view_model import cooking_steps, food_name, meal_card, protein_rows, shopping_items, week_summary

CATALOG = {'foods': {'chicken_breast': {'aliases': ['chicken breast']}, 'spinach': {'aliases': ['spinach']}}}


def meal(day, protein, energy='600', allocation=None):
    return {'day': day, 'title': f'Lunch {day}', 'portion_factor': '1', 'steps': ['Cook.', 'Serve.'],
            'ingredients_g': {'chicken_breast': '150', 'spinach': '80'},
            'nutrition': {'energy_kcal': energy, 'protein_g': protein, 'carbohydrate_g': '50.4', 'fat_g': '20.6'},
            **({'allocation': allocation} if allocation is not None else {})}


class ViewModelTests(unittest.TestCase):
    def test_card_marks_stock_and_buy_and_rounds_nutrition(self):
        card = meal_card(meal(1, '44.6', allocation=[
            {'ingredient': 'chicken_breast', 'from_stock_g': '150', 'purchase_g': '0'},
            {'ingredient': 'spinach', 'from_stock_g': '20', 'purchase_g': '60'}]), CATALOG)
        self.assertEqual(card['protein_g'], '44.60')
        self.assertEqual(card['fat_g'], '20.60')
        self.assertEqual(card['ingredients'], [{'name': 'chicken breast', 'kind': 'stock'}, {'name': 'spinach', 'kind': 'buy'}])

    def test_display_precision_does_not_mutate_saved_plan(self):
        plan = {'meals': [meal(1, '2.675')],
                'shopping_list': [{'ingredient': 'spinach', 'purchase_g': '133.333333333'}]}
        before = copy.deepcopy(plan)
        card = meal_card(plan['meals'][0], CATALOG)
        self.assertEqual(card['protein_g'], '2.68')
        self.assertEqual(card['portion_factor'], '1.00')
        self.assertEqual(shopping_items(plan, CATALOG)[0]['grams'], '133.33')
        self.assertEqual(week_summary(plan)['avg_protein_g'], '2.68')
        self.assertEqual(plan, before)

    def test_card_without_allocation_is_neutral(self):
        card = meal_card(meal(2, '40'), CATALOG)
        self.assertEqual({i['kind'] for i in card['ingredients']}, {'neutral'})

    def test_week_summary_and_protein_target(self):
        plan = {'meals': [meal(2, '40', '580'), meal(1, '44', '640')], 'request': {'targets': {'protein_g': {'min': '35'}}}}
        self.assertEqual(week_summary(plan), {'lunches': 2, 'avg_energy_kcal': '610.00', 'avg_protein_g': '42.00'})
        rows, target = protein_rows(plan)
        self.assertEqual([r['day'] for r in rows], ['Day 1', 'Day 2'])
        self.assertEqual(target, 35.0)
        self.assertEqual(protein_rows({'meals': [], 'request': {'targets': {}}}), ([], None))
        self.assertEqual(week_summary({'meals': []})['lunches'], 0)

    def test_unknown_food_falls_back_to_readable_key(self):
        self.assertEqual(food_name(CATALOG, 'olive_oil'), 'olive oil')

    def test_real_plan_shape(self):
        catalog = m3_catalog()
        plan = ready_plan(catalog)
        cards = [meal_card(m, catalog) for m in plan['meals']]
        self.assertEqual([c['day'] for c in cards], [1, 2])
        self.assertTrue(all(c['ingredients'] for c in cards))
        # Nothing is in stock for this plan, so every listed food is to be bought.
        self.assertEqual({i['kind'] for c in cards for i in c['ingredients']}, {'buy'})
        self.assertEqual(len(shopping_items(plan, catalog)), len(plan['shopping_list']))
        self.assertEqual([d['day'] for d in cooking_steps(plan)], [1, 2])


if __name__ == '__main__':
    unittest.main()
