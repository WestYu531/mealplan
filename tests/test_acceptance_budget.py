"""Paid acceptance never dispatches before reserving its conservative maximum."""
from pathlib import Path
import sys,tempfile,unittest
from types import SimpleNamespace
from datetime import date
from unittest.mock import patch

class PricingDate(date):
    @classmethod
    def today(cls):return cls(2026,12,3)
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from acceptance_budget import AcceptanceBudget

class AcceptanceBudgetTests(unittest.TestCase):
    def setUp(self):
        fixed=patch('acceptance_budget.date',PricingDate);fixed.start();self.addCleanup(fixed.stop)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.json'
        self.kw={'model':'gemini-3.8-flash','contents':'fixture','config':{'max_output_tokens':4096}}
    def test_reservation_settlement_and_no_budget_reset(self):
        b=AcceptanceBudget(self.path,'.1');i=b.reserve(self.kw)
        reserved=b.summary()['reserved_or_spent_usd']
        b.settle(i,SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=100,total_token_count=200)))
        self.assertLess(float(b.summary()['reserved_or_spent_usd']),float(reserved))
        with self.assertRaises(ValueError):AcceptanceBudget(self.path,'.2').reserve(self.kw)
        with self.assertRaises(ValueError):b.settle(i,SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=100,total_token_count=200)))
    def test_limit_blocks_before_dispatch_and_unknown_failures_stay_reserved(self):
        b=AcceptanceBudget(self.path,'.02');b.reserve(self.kw)
        before=b.summary()
        with self.assertRaises(RuntimeError):b.reserve(self.kw)
        self.assertEqual(b.summary(),before)
    def test_missing_or_overbound_usage_never_refunds(self):
        b=AcceptanceBudget(self.path,'.1');i=b.reserve(self.kw);before=b.summary()
        b.settle(i,SimpleNamespace(usage_metadata=None));self.assertEqual(b.summary(),before)
        with self.assertRaises(RuntimeError):b.settle(i,SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=1000000,total_token_count=1000010)))
        self.assertEqual(b.summary(),before)

    def test_expired_price_refuses_before_creating_a_reservation(self):
        class ExpiredDate(PricingDate):
            @classmethod
            def today(cls):return cls(2027,1,1)
        with patch('acceptance_budget.date',ExpiredDate):
            with self.assertRaisesRegex(ValueError,'Reverify'):AcceptanceBudget(self.path,'.1').reserve(self.kw)
        self.assertFalse(self.path.exists())

    def test_non_global_endpoint_is_blocked_before_reservation_or_dispatch(self):
        from google.genai.models import Models
        b=AcceptanceBudget(self.path,'.1')
        with patch.object(Models,'generate_content') as dispatch,b.instrument():
            with self.assertRaisesRegex(ValueError,'global'):
                Models.generate_content(SimpleNamespace(_api_client=SimpleNamespace(location='us-central1')),**self.kw)
            dispatch.assert_not_called()
        self.assertFalse(self.path.exists())
