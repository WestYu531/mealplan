"""Boundary checks for the portable reproduction entry point."""
import importlib.util,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from reproduce_planning_data import policy,steps,verified
from download_recipenlg import digest
from rebuild_historical_prior_candidates import historical_identity
class Tests(unittest.TestCase):
 def test_source_hashes_and_versions_pinned(self):
  p=policy();self.assertEqual(len(p['inputs']),5)
  for x in p['inputs']:self.assertEqual(len(x['sha256']),64);self.assertGreater(x['bytes'],0);self.assertFalse(Path(x['path']).is_absolute())
 def test_checksum_never_accepts_size_alone(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'input';p.write_bytes(b'abc');item={'bytes':3,'sha256':digest(p)};self.assertTrue(verified(p,item));p.write_bytes(b'def');self.assertFalse(verified(p,item));p.write_bytes(b'longer');self.assertFalse(verified(p,item))
 def test_stages_have_required_validation_dependencies(self):
  names=[n for n,_ in steps(policy())];self.assertLess(names.index('historical_prior'),names.index('validate_audit'))
  for before,after in [('validate_audit','recovery'),('validate_recovery','batches'),('validate_batches','count'),('validate_count','volume'),('validate_volume','cohort')]:self.assertLess(names.index(before),names.index(after))
 def test_paths_match_existing_dependency_policies(self):
  p=policy()['outputs'];read=lambda name:json.loads((ROOT/'config'/name).read_text())
  self.assertEqual(p['audit'],read('recipe_recovery_policy.json')['previous_audit']);self.assertEqual(p['recovery'],read('recipe_batch_policy.json')['recovery_run']);self.assertEqual(p['batches'],read('count_standards_v1.json')['input_batches']);self.assertEqual(p['count']+'/source-recipe-batches-count-standardized.jsonl.gz',read('volume_standards_v1.json')['input_dataset'])
 def test_no_activation_or_model_stage(self):
  for name,args in steps(policy()):self.assertNotIn('--activate',args);self.assertNotIn('google',args[0]);self.assertNotIn('chat',args[0])
 def test_historical_identity_keeps_query_ids(self):
  self.assertEqual(historical_identity('https://www.allrecipes.com/recipe/123/name/'),'allrecipes:123');self.assertEqual(historical_identity('www.cookbooks.com/Recipe-Details.aspx?id=1'),'cookbooks.com/Recipe-Details.aspx?id=1');self.assertIsNone(historical_identity(''))
if __name__=='__main__':unittest.main()
