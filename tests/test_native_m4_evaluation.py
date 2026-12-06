"""Protect first-pass scoring from fabricated references or accidental leniency."""
import copy
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from evaluate_native_m4 import score_grounding,score_slots,quantile
from meal_agent.intent import empty_intent,empty_quantity


class NativeM4ScoringTests(unittest.TestCase):
    def test_extra_irrelevant_evidence_fails_even_if_one_gold_id_is_present(self):
        pack=dict(context_sha256='hash',passages=[dict(passage_id='E1',text='boil'),dict(passage_id='E2',text='salt')])
        case=dict(pack=pack,gold_ids=['E1'],expected='answered')
        result=dict(claims=copy.deepcopy(pack['passages']),context_sha256='hash',status='answered')
        r=score_grounding(case,result)
        self.assertFalse(r['passed']);self.assertTrue(r['citation_integrity']);self.assertEqual(r['precision'],.5)
        result['claims']=result['claims'][:1];self.assertTrue(score_grounding(case,result)['passed'])
        result['claims'][0]['text']='invented';self.assertFalse(score_grounding(case,result)['citation_integrity'])

    def test_wrong_context_and_wrong_abstention_never_pass(self):
        case=dict(pack=dict(context_sha256='one',passages=[]),gold_ids=[],expected='insufficient')
        self.assertFalse(score_grounding(case,dict(claims=[],context_sha256='two',status='insufficient'))['passed'])
        self.assertFalse(score_grounding(case,dict(claims=[],context_sha256='one',status='answered'))['passed'])
        self.assertTrue(score_grounding(case,dict(claims=[],context_sha256='one',status='insufficient'))['passed'])

    def test_plural_equivalence_does_not_relax_wrong_control_or_drop_mutation_checks(self):
        q={**empty_quantity(),'excluded_add':['onions','garlic']};v={**empty_intent('plan'),'quantity':q}
        case=dict(qchecks={'excluded_add':['onion','garlic']})
        before=copy.deepcopy(v);self.assertEqual(score_slots(v,case),[]);self.assertEqual(v,before)
        q['excluded_add']=[];q['required_add']=['onion','garlic']
        self.assertIn('excluded_add',score_slots(v,case))

    def test_nearest_rank_latency_keeps_tail(self):
        self.assertEqual(quantile(list(range(1,42)),.95),39)
        self.assertIsNone(quantile([],.95))


if __name__=='__main__':unittest.main()
