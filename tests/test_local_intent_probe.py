import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.local_intent_probe import compile_probe,probe_messages
from meal_agent.local_llm import LocalModelError


def neutral():
    return dict(action='plan',days=None,replace_day=None,ownership=None,inventory_mode='keep',items=[],
                desired_foods=None,replace_protein_group=None,targets=[],target_scope=None,
                prefer_simple=None,addition_use=None,unsupported_constraints=[],question='')


class CompactLocalProbeTests(unittest.TestCase):
    def test_neutral_fields_are_filled_in_code(self):
        value=compile_probe(neutral(),'Please help.')
        self.assertIsNone(value['quantity']);self.assertIsNone(value['people'])
        self.assertIsNone(value['days']);self.assertFalse(value['clear_time_limit'])

    def test_addition_keeps_only_the_explicit_new_amount(self):
        raw=neutral();raw.update(ownership='inventory',inventory_mode='patch',items=[{
            'food':'salmon','operation':'add','amount':'120','unit':'g','input_form':None}])
        item=compile_probe(raw,'I bought another 120 g salmon.')['quantity']['items'][0]
        self.assertEqual(item['quantity'],'120');self.assertEqual(item['operation'],'add')
        self.assertIsNone(item['state']);self.assertFalse(item['basis_confirmed']);self.assertIsNone(item['replaces'])

    def test_desired_foods_never_become_owned_stock(self):
        raw=neutral();raw.update(ownership='preference',desired_foods=['beef','vegetables'])
        value=compile_probe(raw,'I want beef and vegetables.')
        self.assertEqual(value['ingredients'],['beef']);self.assertEqual(value['ingredient_categories'],['vegetables'])
        self.assertIsNone(value['quantity'])

    def test_numeric_target_does_not_gain_an_unstated_unit(self):
        raw=neutral();raw.update(targets=[{'nutrient':'protein_g','bound':'min','value':'40','unit':'g'}],target_scope='per_day')
        value=compile_probe(raw,'Protein target 40 for the whole day.')
        self.assertIsNone(value['quantity']['target_updates'][0]['unit'])
        self.assertEqual(value['quantity']['target_scope'],'per_day')

    def test_conflicting_stock_preference_or_unknown_item_fields_fail(self):
        raw=neutral();raw.update(ownership='preference',items=[{}])
        with self.assertRaises(LocalModelError):compile_probe(raw,'I want food.')
        raw.update(ownership='inventory',inventory_mode='patch',items=[{'food':'chicken','surprise':'x'}])
        with self.assertRaises(LocalModelError):compile_probe(raw,'I have chicken.')

    def test_context_cannot_supply_previous_amounts_or_days(self):
        messages=probe_messages('I found fish.',True)
        supplied=json.loads(messages[-1]['content'])
        self.assertEqual(supplied['reference_state'],{'has_prior_inventory':True})
        self.assertEqual(supplied['latest_user_message'],'I found fish.')


if __name__=='__main__':unittest.main()
