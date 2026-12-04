"""Offline structural and billing-calculation boundaries; no live model calls."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from run_100k_annotation_job import validate_reply,cost
from prepare_100k_annotation_job import words
class Tests(unittest.TestCase):
 def setUp(self):
  self.case={'case_id':0,'candidate_ids':[171796],'kind':'mass'};self.catalog={171796:{'portions':[{'id':89381}]}};self.good={'case_id':0,'fdc_id':171796,'portion_id':None,'status':'declared_default','canonical_food':'ground beef','assumptions':['85/15 reference, not source-confirmed fat ratio'],'reason':'direct mass reference'}
 def validate(self,r,c=None):return validate_reply([r],[c or self.case],self.catalog)
 def test_valid_reference_remains_unapproved(self):
  good,bad=self.validate(self.good);self.assertEqual(len(good),1);self.assertEqual(bad,[]);self.assertFalse(good[0]['recipe_qualification_granted']);self.assertEqual(good[0]['semantic_approval'],'pending')
 def test_unknown_fdc_rejected(self):
  r={**self.good,'fdc_id':123};good,bad=self.validate(r);self.assertEqual(len(bad),1);self.assertEqual(good,[])
 def test_foreign_portion_rejected(self):
  r={**self.good,'portion_id':9999};self.assertEqual(len(self.validate(r)[1]),1)
 def test_direct_mass_does_not_accept_extra_count(self):
  self.assertEqual(len(self.validate({**self.good,'portion_id':89381})[1]),1)
 def test_missing_portion_for_volume_rejected(self):
  self.assertEqual(len(self.validate(self.good,{**self.case,'kind':'volume'})[1]),1)
 def test_default_needs_explicit_assumption(self):
  self.assertEqual(len(self.validate({**self.good,'assumptions':[]})[1]),1)
 def test_unresolved_and_no_invented_nutrients(self):
  r={**self.good,'fdc_id':None,'portion_id':None,'status':'unresolved'};self.assertEqual(len(self.validate(r)[0]),1)
  self.assertEqual(len(self.validate({**self.good,'grams':999})[1]),1)
 def test_cost_includes_output_thinking_price(self):
  p={'input_usd_per_million':.75,'output_usd_per_million_including_thinking':3.75};self.assertAlmostEqual(cost(1000000,1000000,p),4.5)
 def test_plural_food_anchors_preserved(self):
  self.assertIn('nut',words('chopped nuts'));self.assertIn('tomato',words('canned tomatoes'));self.assertIn('chop',words('pork chops'));self.assertIn('raw',words('raw chicken'))
if __name__=='__main__':unittest.main()
