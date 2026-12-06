import json,sys,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.cached_profile_transfer import CachedProfileTransfer
from meal_agent.recipe_recovery import Recovery
from apply_bulk_food_mappings import key
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
        with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:cls.foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
        cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    def proposal(self,fid):return dict(case_id=1,fdc_id=fid,status='declared_default',assumptions=['Declared test reference'],structural_validation='passed')
    def test_reuse_profile_with_real_volume_portion(self):
        l=self.parser.line('1/2 cup minced onion');k=key(l)[0];t=CachedProfileTransfer({(k,'mass',None):self.proposal(170000)},self.foods);r=t.convert(l,k)
        self.assertEqual(r['grams_estimate'],'80');self.assertTrue(r['weight_is_estimate']);self.assertTrue(r['assumptions'])
    def test_unknown_food_is_not_forced(self):
        l=self.parser.line('1 cup unknown food');self.assertIsNone(CachedProfileTransfer({},self.foods).convert(l,key(l)[0]))
    def test_count_cannot_use_volume_portion(self):
        l=self.parser.line('1 can minced onion');k=key(l)[0];self.assertIsNone(CachedProfileTransfer({(k,'mass',None):self.proposal(170000)},self.foods).convert(l,k))
    def test_raw_profile_does_not_override_cooked(self):
        l=self.parser.line('100 g cooked onion');k=key(l)[0];self.assertIsNone(CachedProfileTransfer({(k,'mass',None):self.proposal(170000)},self.foods).convert(l,k))
if __name__=='__main__':unittest.main()
