"""Capability routing, measured-plan handoff and relevant clarification only."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from meal_agent.workspace_routing import route_request, nutrition_answer, query_draft, pantry_handoff, inventory_form_needed
from western_fixture import catalog_fixture


class WorkspaceRoutingTests(unittest.TestCase):
    def test_explicit_search_read_only_questions_and_edits_are_distinct(self):
        for text in ['Find recipes with chicken', 'Can you recommend recipes with broccoli?', '帮我找鸡肉菜谱', 'What can I cook with chicken and broccoli?', 'Any lunch ideas with beef?']:
            self.assertEqual(route_request(text), 'recipes')
        self.assertEqual(route_request('How much protein is in my plan?'), 'nutrition')
        self.assertEqual(route_request('How do I prep all three lunches on Sunday? Do I hit my protein target?'), 'prep_help')
        for text in ['Set minimum protein to 35 g per lunch', 'Plan three chicken lunches', 'Replace day two', 'I have chicken', 'What can I cook with chicken? Plan three lunches', 'Find recipes and replace day two']:
            self.assertEqual(route_request(text), 'planner')

    def test_read_only_nutrition_uses_saved_numbers_and_does_not_change_targets(self):
        state = {'quantity_plan': {'request': {'targets': {}}, 'meals': [
            {'day': 1, 'nutrition': {'protein_g': '40', 'energy_kcal': '600'}},
            {'day': 2, 'nutrition': {'protein_g': '30', 'energy_kcal': '500'}}]}}
        before = copy.deepcopy(state)
        reply = nutrition_answer(state, 'Do I meet 35 g protein per lunch?')
        self.assertIn('Day 1: 40 g', reply)
        self.assertIn('Day 2: 30 g', reply)
        self.assertIn('outside the protein bounds', reply)
        self.assertEqual(state, before)
        self.assertIn('No per-lunch protein bounds', nutrition_answer(state))

    def test_only_explicit_supported_search_constraints_are_extracted(self):
        draft = query_draft('Find chicken recipes without any mushrooms under 30 minutes')
        self.assertEqual(draft['max_minutes'], 30)
        self.assertEqual(draft['excluded'], ['mushrooms'])
        self.assertNotIn('without', draft['query'])
        self.assertEqual(query_draft('chicken recipes avoid mushrooms')['excluded'], ['mushrooms'])
        for text in ['vegan chicken recipes', '35 g protein lunch recipes', 'chicken recipes within half an hour', 'no-bake lunch', 'chicken without dairy', "chicken recipes don't include mushrooms", 'chicken recipes not mushrooms']:
            with self.subTest(text=text), self.assertRaises(ValueError): query_draft(text)

    def test_pantry_transfer_preserves_food_conditions_but_never_guesses_weights(self):
        request = {'ingredients': ['chicken', 'broccoli'], 'required': ['broccoli'], 'excluded': ['mushroom'], 'max_minutes': 30}
        before = copy.deepcopy(request)
        with self.assertRaises(ValueError): pantry_handoff(request, owned=False, accept_source_only_filters=True)
        with self.assertRaises(ValueError): pantry_handoff(request, owned=True, accept_source_only_filters=False)
        intent = pantry_handoff(request, owned=True, accept_source_only_filters=True)
        self.assertIsNone(intent['max_minutes'])
        self.assertEqual(intent['quantity']['excluded_add'], ['mushroom'])
        self.assertEqual(intent['quantity']['required_add'], ['broccoli'])
        self.assertTrue(all(i['quantity'] is None and i['state'] is None and not i['basis_confirmed'] for i in intent['quantity']['items']))
        self.assertEqual(request, before)

    def test_complete_inventory_does_not_reopen_for_unrelated_target_question(self):
        catalog = catalog_fixture()
        pending = {'days': 3, 'inventory_confirmed': True, 'items': [{'ingredient': 'chicken_breast', 'quantity': '500', 'unit': 'g', 'state': 'raw', 'basis_confirmed': True}],
            'questions': ['Are these targets per day or per lunch?']}
        self.assertFalse(inventory_form_needed(pending, catalog))
        pending['items'][0]['quantity'] = '-5'
        self.assertTrue(inventory_form_needed(pending, catalog))
        pending['items'][0]['quantity'] = None
        self.assertTrue(inventory_form_needed(pending, catalog))


if __name__ == '__main__': unittest.main()
