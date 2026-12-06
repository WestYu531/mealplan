"""Resolve incremental nutrient rules against pinned USDA foods and portions."""
import argparse,hashlib,json,sys,zipfile
from pathlib import Path
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.count_standards import catalog_digest
from meal_agent.source_standardization import nutrient_profile

def build():
 definition_path=ROOT/'config/nutrition_expansion_v1.json';d=json.loads(definition_path.read_text());source=ROOT/d['source_archive']
 assert hashlib.sha256(source.read_bytes()).hexdigest()==d['source_sha256']
 with zipfile.ZipFile(source) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
 assert len(foods)==d['food_count_expected'];foods={f['fdcId']:f for f in foods};rules=[]
 for r in d['rules']:
  f=foods[r['fdc_id']];assert f['description']==r['expected_description'];portions={}
  for unit,pid in r['portions'].items():
   ps=[p for p in f['foodPortions'] if p['id']==pid];assert len(ps)==1;p=ps[0]
   amount=Fraction(str(p['amount']));grams=Fraction(str(p['gramWeight']));assert amount>0 and grams>0
   portions[unit]={'portion_id':pid,'modifier':p['modifier'],'reference_amount':str(amount),'reference_grams':str(grams),'grams_per_unit_rational':str(grams/amount)}
  profile=nutrient_profile(f);assert not profile['missing_macros']
  rules.append({**r,'resolved_portions':portions,'reference_nutrients':profile,'reference_url':f"https://fdc.nal.usda.gov/food-details/{f['fdcId']}/nutrients"})
 result={**d,'rules':rules,'definition_sha256':hashlib.sha256(definition_path.read_bytes()).hexdigest()};result['catalog_sha256']=catalog_digest(result)
 out=ROOT/'config/nutrition_expansion_table_v1.json';text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
 if out.exists() and out.read_text()!=text:raise ValueError('Existing versioned table differs; create a new version rather than overwrite')
 out.write_text(text);print(json.dumps({'rules':len(rules),'catalog_sha256':result['catalog_sha256']}));return result
if __name__=='__main__':build()
