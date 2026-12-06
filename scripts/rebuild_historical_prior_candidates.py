"""Rebuild the 18,797 earlier Allrecipes/Culinary candidate IDs from raw files."""
import ast,csv,json,re,sys,argparse
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.allrecipes_audit import number,digest_row
from meal_agent.recipenlg_audit import QuantityScreen
from audit_recipenlg import digest

def strings(text):
 try:v=ast.literal_eval(text)
 except (ValueError,SyntaxError,TypeError):return []
 return v if isinstance(v,list) and v and all(isinstance(x,str) and x.strip() for x in v) else []
def historical_identity(url):
 url=str(url).strip()
 if not url:return None
 p=urlsplit(url if '://' in url else 'https://'+url)
 if '.' not in p.netloc:return None
 host=p.netloc.lower().removeprefix('www.');m=re.search(r'/recipe/(\d+)',p.path)
 return 'allrecipes:'+m[1] if host=='allrecipes.com' and m else host+p.path.rstrip('/')+('?' + p.query if p.query else '')
def rebuild(allrecipes_details,output):
 policy=json.loads((ROOT/'config/allrecipes_audit_policy.json').read_text());screen=json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text());parser=QuantityScreen(policy,screen)
 a=set()
 with allrecipes_details.open() as f:
  for raw in f:
   r=json.loads(raw)
   if r['planning_hint'] and r['main_quantity_candidate']:a.add(r['source_key'])
 p=ROOT/'data/raw/m5-data/culinary-zenodo-15169428/dataset.csv';assert digest(p)=='c6f0c2e51c103e7ba44ef14bc9711f964cba2b8e16cb9998f45d4035421ee4df'
 seen=set();c=set();meal=re.compile(r'\b(?:dinner|lunch|main dishes?|main courses?|pasta|seafood|meat and poultry)\b',re.I)
 with p.open(encoding='latin-1',newline='') as f:
  for row in csv.DictReader(f,delimiter=';'):
   if None in row or any(v is None for v in row.values()):continue
   key=historical_identity(row.get('URL','')) or 'row:'+digest_row(row)
   if key in seen:continue
   seen.add(key);title=row.get('Name','').strip();lines=strings(row.get('Ingredients_Raw',''));steps=strings(row.get('Instructions',''))
   try:v=ast.literal_eval(row.get('Servings',''))
   except (ValueError,SyntaxError,TypeError):v=[]
   servings=number(str(v[0]) if isinstance(v,list) and v else row.get('Servings',''),integer=True)
   categories=strings(row.get('Category','')) or [row.get('Category','')]
   if title and lines and steps and servings is not None and not re.search(r'\bturkey\b',title+' '+' '.join(lines),re.I) and meal.search(' '.join(categories)) and parser.recipe(lines)['core_quantity_clues']:c.add(key)
 assert (len(a),len(c),len(a&c),len(a|c))==(6190,16597,3990,18797),(len(a),len(c),len(a&c),len(a|c))
 result={'unique_source_keys':len(a|c),'source_keys':sorted(a|c),'counts':{'allrecipes':len(a),'culinary':len(c),'overlap':len(a&c)},'raw_culinary_sha256':digest(p),'allrecipes_details_sha256':digest(allrecipes_details),'script_sha256':digest(Path(__file__))}
 output.parent.mkdir(parents=True,exist_ok=True)
 if output.exists():raise ValueError('Refusing to overwrite historical evidence')
 output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'output':str(output),'counts':result['counts'],'union':len(a|c)}));return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--allrecipes-details',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();rebuild(a.allrecipes_details,a.output)
