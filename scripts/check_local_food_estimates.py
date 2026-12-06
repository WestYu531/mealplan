import copy,json,sys,unittest,zipfile
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.local_food_estimates import validate_proposal,apply_estimate
from meal_agent.recipe_recovery import Recovery

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
        with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:cls.foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
        cls.parser=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    def p(self,food,kind='volume',unit='cup',weight=240,yield_=1):
        return dict(case_id=1,status='project_estimate',fdc_id=food,unit=unit,grams_per_unit_estimate=weight,edible_fraction_estimate=yield_,assumptions=['Explicit project estimate'],project_rule_version='local-food-estimates-1',project_query_hint='',source_compatible_variant='')
    def entry(self,source,fid,kind='volume',unit=None):return dict(case=dict(case_id=1,kind=kind,unit=unit,source_food=source),query=source,candidates=[{'fdc_id':fid}])
    def test_explicit_condiment_proxy_is_labeled(self):
        p,e=validate_proposal(self.p(172234,weight=249),self.entry('Dijon mustard',172234),self.foods);self.assertIsNone(e)
        r=apply_estimate(self.parser.line('1 tablespoon Dijon mustard'),p,self.foods[172234],self.parser)
        self.assertEqual(Fraction(r[1]['grams_rational']),Fraction(249,16));self.assertFalse(r[1]['source_author_facts_replaced'])
    def test_wrong_cereal_and_topping_classes_rejected(self):
        self.assertIsNone(validate_proposal(self.p(169687),self.entry('rice krispies',169687),self.foods)[0])
        fid=next(fid for fid,f in self.foods.items() if f['description'].startswith('Salad dressing, mayonnaise, regular'))
        self.assertIsNone(validate_proposal(self.p(fid),self.entry('cool whip',fid),self.foods)[0])
    def test_uncooked_rice_default_cannot_be_cooked(self):self.assertIsNone(validate_proposal(self.p(168878),self.entry('rice',168878),self.foods)[0])
    def test_explicit_mass_overrides_model_count(self):
        p=self.p(171077,'count','item',272);l=self.parser.line('4 boneless skinless chicken breasts (6 oz each)');before=copy.deepcopy(l)
        r=apply_estimate(l,p,self.foods[171077],self.parser);self.assertIsNotNone(r)
        self.assertEqual(Fraction(r[1]['grams_rational']),4*6*Fraction('28.349523125'));self.assertEqual(l,before)
    def test_volume_source_mass_is_not_ignored(self):
        fid=next(fid for fid,f in self.foods.items() if f['description'].startswith('Cheese, cheddar'))
        r=apply_estimate(self.parser.line('2 cups cheddar cheese (8 oz)'),self.p(fid,weight=113),self.foods[fid],self.parser)
        self.assertEqual(Fraction(r[1]['grams_rational']),8*Fraction('28.349523125'))
    def test_missing_unit_for_uncountable_food_stays_unresolved(self):
        self.assertIsNone(apply_estimate(self.parser.line('1/2 rice'),self.p(168877,'count','item',185),self.foods[168877],self.parser))
    def test_source_listed_material_alternative(self):
        fid=next(fid for fid,f in self.foods.items() if f['description']=='Butter, salted')
        p,e=validate_proposal(self.p(fid,weight=227),self.entry('butter or margarine',fid),self.foods);self.assertIsNone(e)
        r=apply_estimate(self.parser.line('1 cup butter or margarine'),p,self.foods[fid],self.parser);self.assertIsNotNone(r);self.assertEqual(r[0]['food_text'],'butter')
    def test_skin_on_is_not_skinless(self):
        p=self.p(171077,'mass','gram',1,.8)
        self.assertIsNone(apply_estimate(self.parser.line('100 g skin-on chicken breast'),p,self.foods[171077],self.parser))
if __name__=='__main__':unittest.main()
