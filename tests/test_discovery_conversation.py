"""Development regressions for explicit, nonmutating discovery transitions."""
import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from meal_agent.discovery_conversation import apply_search_turn

class DiscoveryConversationTests(unittest.TestCase):
    def test_followup_conditions_preserve_query_and_other_filters(self):
        first = apply_search_turn('chicken broccoli under 30 minutes without peanuts')['request']
        original = copy.deepcopy(first)
        second = apply_search_turn('Make it under 20 minutes', first)['request']
        self.assertEqual(first, original)
        self.assertEqual(second['query'], first['query'])
        self.assertEqual(second['max_minutes'], 20)
        third = apply_search_turn('Also avoid mushrooms', second)['request']
        self.assertEqual(third['excluded'], ['peanuts', 'mushrooms'])
        fourth = apply_search_turn('Actually salmon instead', third)['request']
        self.assertEqual(fourth['query'], 'salmon')
        self.assertEqual(fourth['max_minutes'], 20)
        fifth = apply_search_turn('Remove the time limit', fourth)['request']
        self.assertIsNone(fifth['max_minutes'])
        self.assertEqual(apply_search_turn('Allow mushrooms again', fifth)['request']['excluded'], ['peanuts'])

    def test_explicit_pantry_and_ambiguous_clear(self):
        first = apply_search_turn('I have chicken and broccoli')['request']
        added = apply_search_turn('I also found salmon', first)['request']
        self.assertEqual(added['ingredients'], ['chicken', 'broccoli', 'salmon'])
        self.assertEqual(added['query'], 'chicken, broccoli, salmon')
        before = copy.deepcopy(added)
        self.assertEqual(apply_search_turn('forget restrictions', added)['action'], 'clarify')
        self.assertEqual(added, before)
        added['method'] = 'ingredients'
        self.assertEqual(apply_search_turn('salmon instead', added)['action'], 'clarify')
        for text in ['I have chicken without peanuts', 'I have 500 grams chicken']:
            with self.assertRaises(ValueError): apply_search_turn(text, first)

    def test_cached_source_selection_and_bounded_answers(self):
        response = {'results': [{'recipe_id': str(i), 'title': f'Food {i}', 'instructions': ['Original method'],
            'source_url': f'https://www.food.com/recipe/{i}'} for i in (1, 2)]}
        self.assertEqual(apply_search_turn('How do I cook it?', response=response)['action'], 'clarify')
        answer = apply_search_turn('How do I cook the second one?', response=response)
        self.assertEqual(answer['selected_recipe_id'], '2')
        self.assertIn('Original method', answer['message'])
        self.assertIn('https://www.food.com/recipe/2', answer['message'])
        self.assertEqual(apply_search_turn('Show its cooking steps', response=response, selected='2')['action'], 'answer')
        self.assertIn('cannot confirm', apply_search_turn('Can I freeze it?', response=response)['message'])
        with self.assertRaises(ValueError): apply_search_turn('Make it 35 g protein')
        self.assertEqual(apply_search_turn('Use these in a plan')['action'], 'clarify')
        self.assertEqual(apply_search_turn('Go back to my plan')['action'], 'planner')

if __name__ == '__main__': unittest.main()
