"""Resolve food-specific package defaults against pinned source portions."""
import hashlib,json,sys,zipfile
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.count_standards import catalog_digest
from meal_agent.source_standardization import nutrient_profile

def build():
 path=ROOT/'config/package_food_standards_v1.json';d=json.loads(path.read_text());source=ROOT/d['source_archive'];assert hashlib.sha256(source.read_bytes()).hexdigest()==d['source_sha256']
 with zipfile.ZipFile(source) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
 assert len(foods)==d['food_count_expected'];foods={f['fdcId']:f for f in foods};rules=[]
 def evidence(fid,pid):
  f=foods[fid];ps=[p for p in f['foodPortions'] if p['id']==pid];assert len(ps)==1;p=ps[0];amount=Fraction(str(p['amount']));g=Fraction(str(p['gramWeight']));assert amount>0 and g>0
  return {'reference_fdc_id':fid,'reference_food_description':f['description'],'portion_id':pid,'modifier':p['modifier'],'reference_amount':str(amount),'reference_grams':str(g),'grams_per_unit_rational':str(g/amount)}
 for r in d['rules']:
  f=foods[r['fdc_id']];assert f['description']==r['expected_description'];p={u:evidence(r['fdc_id'],pid) for u,pid in r['portions'].items()};resolved={**r,'resolved_portions':p,'reference_nutrients':nutrient_profile(f),'reference_url':f"https://fdc.nal.usda.gov/food-details/{f['fdcId']}/nutrients"};assert not resolved['reference_nutrients']['missing_macros']
  c=r.get('count_default')
  if c:
   if 'portion_id' in c:
    e=evidence(c.get('reference_fdc_id') or r['fdc_id'],c['portion_id']);e.update(unit=c['unit'],source_kind='USDA_food_portion_default')
   else:
    g=Fraction(c['grams_rational']);assert g>0;e={'unit':c['unit'],'grams_per_unit_rational':str(g),'source_kind':'project_food_package_convention','reason':c['reason'],'supporting_reference':evidence(c['reference_fdc_id'],c['reference_portion_id']) if c.get('reference_portion_id') else None}
   resolved['resolved_count_default']=e
  rules.append(resolved)
 table={**d,'rules':rules,'definition_sha256':hashlib.sha256(path.read_bytes()).hexdigest()};table['catalog_sha256']=catalog_digest(table);out=ROOT/'config/package_food_standard_table_v1.json';text=json.dumps(table,ensure_ascii=False,indent=2)+'\n'
 if out.exists() and out.read_text()!=text:raise ValueError('Existing version differs; create a new version instead of overwriting')
 out.write_text(text);print(json.dumps({'rules':len(rules),'catalog_sha256':table['catalog_sha256']}));return table
if __name__=='__main__':build()
