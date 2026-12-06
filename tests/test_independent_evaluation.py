"""Evaluation arithmetic and source-text scoring, without cloud/data downloads."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from evaluate_independent import grade,dcg,wilson,extract_checks
from meal_agent.intent import empty_intent,empty_quantity

class IndependentEvaluationTests(unittest.TestCase):
    def test_source_text_grades_full_partial_and_forbidden(self):
        q={'concepts':[['chicken'],['bell pepper','capsicum']],'forbidden':['cream']}
        self.assertEqual(grade(q,'Skillet',['200g chicken','2 capsicums']),2)
        self.assertEqual(grade(q,'Skillet',['200g chicken']),1)
        self.assertEqual(grade(q,'Skillet',['chicken','bell peppers','heavy cream']),0)
        self.assertEqual(grade(q,'Chickenless',['tofu']),0)
    def test_ranking_discount_and_small_sample_intervals(self):
        self.assertGreater(dcg([2,1,0]),dcg([0,1,2]));self.assertEqual(dcg([]),0)
        lo,hi=wilson(10,10);self.assertLess(lo,.8);self.assertAlmostEqual(hi,1)
        self.assertIsNone(wilson(0,0))
    def test_slot_oracle_accepts_kg_and_flags_wrong_stock_operation(self):
        case={'expected':{'items':[{'terms':['chicken'],'grams':'500'}],'stock_operation':['chicken','add','500']}}
        q=empty_quantity();q['items']=[{'ingredient':'chicken breast','quantity':'.5','unit':'kg','operation':'set'}]
        parsed={**empty_intent('plan'),'quantity':q}
        checks=extract_checks(case,parsed,{'status':'clarification','state':{}},{})
        self.assertTrue(next(c['passed'] for c in checks if c['check']=='item chicken'))
        self.assertFalse(next(c['passed'] for c in checks if c['check']=='stock operation add'))
