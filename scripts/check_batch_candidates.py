"""Batch eligibility never manufactures yield or accepts unverified quantities."""
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.batch_evidence import batch_blocker


class BatchChecks(unittest.TestCase):
    def setUp(self):
        self.policy=json.loads((ROOT/'config/recipe_batch_policy.json').read_text())
        self.record={'meal_hint':True,'core_quantity_clues':True,'legacy_amounts_unverified':False,'reference_statuses':[]}

    def test_missing_original_yield_does_not_require_guessing(self):
        self.assertIsNone(batch_blocker(self.record,self.policy))
        before=self.record.copy()
        batch_blocker(self.record,self.policy)
        self.assertEqual(self.record,before)
        self.assertNotIn('servings',self.record)

    def test_missing_major_quantities_remain_blocked(self):
        self.assertEqual(batch_blocker({**self.record,'core_quantity_clues':False},self.policy),'major_quantity_missing_or_ambiguous')

    def test_unverified_legacy_fractions_are_not_accepted_as_batches(self):
        self.assertEqual(batch_blocker({**self.record,'legacy_amounts_unverified':True},self.policy),'legacy_amounts_not_crosschecked')

    def test_known_numeric_conflicts_are_not_hidden_by_batch_basis(self):
        for status in ['numeric_quantity_conflict','unit_conflict','package_size_conflict','legacy_fraction_repair_proposed']:
            self.assertEqual(batch_blocker({**self.record,'reference_statuses':[status]},self.policy),'source_numeric_or_unit_conflict')


if __name__=='__main__':
    unittest.main()
