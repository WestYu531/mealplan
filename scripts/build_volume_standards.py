"""Build food/form-specific volume and nutrient standards from pinned USDA data."""
import json,hashlib,zipfile,sys
from pathlib import Path
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.source_standardization import nutrient_profile
from meal_agent.count_standards import catalog_digest

def build():
 definition_path=ROOT/'config/volume_standards_v1.json'
 d=json.loads(definition_path.read_text()); source=ROOT/d['source_archive']
 assert hashlib.sha256(source.read_bytes()).hexdigest()==d['source_sha256']
 with zipfile.ZipFile(source) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
 assert len(foods)==d['food_count_expected'];by={x['fdcId']:x for x in foods};rules=[]
 for r in d['rules']:
  food=by[r['fdc_id']];assert food['description']==r['expected_description']
  portions={}
  for unit,identifier in r['portions'].items():
   matches=[p for p in food.get('foodPortions',[]) if p['id']==identifier];assert len(matches)==1
   p=matches[0];amount=Fraction(str(p['amount']));grams=Fraction(str(p['gramWeight']));assert amount>0 and grams>0
   portions[unit]={'portion_id':identifier,'modifier':p['modifier'],'reference_amount':str(amount),'reference_grams':str(grams),'grams_per_unit_rational':str(grams/amount)}
  profile=nutrient_profile(food);assert not profile['missing_macros']
  rules.append({**r,'resolved_portions':portions,'reference_nutrients':profile,'reference_url':f"https://fdc.nal.usda.gov/food-details/{food['fdcId']}/nutrients"})
 table={**d,'rules':rules,'definition_sha256':hashlib.sha256(definition_path.read_bytes()).hexdigest()};table['catalog_sha256']=catalog_digest(table)
 (ROOT/'config/volume_weight_standards.json').write_text(json.dumps(table,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'rules':len(rules),'catalog_sha256':table['catalog_sha256']}))
 return table
if __name__=='__main__':build()
