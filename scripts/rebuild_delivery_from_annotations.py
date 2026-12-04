"""Portable standard-library rebuild: pinned recipe text + frozen annotations.

No model calls or machine-specific ML packages are needed.
"""
import argparse,ast,csv,gzip,hashlib,io,json,sqlite3,tempfile
from fractions import Fraction
from decimal import Decimal,localcontext
from pathlib import Path

def decimal(v):
 with localcontext() as c:
  c.prec=32;return format((Decimal(v.numerator)/Decimal(v.denominator)).quantize(Decimal('.000001')).normalize(),'f')
def strings(v):
 try:a=json.loads(v)
 except (json.JSONDecodeError,TypeError):a=ast.literal_eval(v)
 if not isinstance(a,list) or not all(isinstance(x,str) for x in a):raise ValueError('Invalid source string array')
 return a

def rebuild(package,source,output):
 temp=tempfile.TemporaryDirectory(prefix='mealplan-rebuild-',dir=output.parent);db=sqlite3.connect(str(Path(temp.name)/'rebuild.sqlite'));db.execute('PRAGMA synchronous=OFF');db.execute('PRAGMA journal_mode=OFF');db.execute('CREATE TABLE annotations(record INTEGER PRIMARY KEY,payload TEXT)');db.execute('CREATE TABLE results(recipe_id TEXT PRIMARY KEY,payload TEXT)');wanted=set()
 for line in gzip.open(package/'frozen-annotations.jsonl.gz','rt'):
  x=json.loads(line);wanted.add(x['original_csv_record']);db.execute('INSERT INTO annotations VALUES(?,?)',(x['original_csv_record'],line))
 db.commit()
 foods=json.loads((package/'usda-used-foods.json').read_text());csv.field_size_limit(10000000);found_count=0
 with source.open(encoding='utf-8-sig',newline='') as f:
  for n,row in enumerate(csv.DictReader(f),1):
   if n not in wanted:continue
   wanted.remove(n);r=json.loads(db.execute('SELECT payload FROM annotations WHERE record=?',(n,)).fetchone()[0]);originals=strings(row['ingredients']);steps=strings(row['directions']);source_sha=hashlib.sha256(json.dumps([row['title'],originals,steps],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
   if source_sha!=r['source_text_sha256']:raise ValueError('Source facts differ at CSV record '+str(n))
   r.update(title=row['title'],ingredients_original=originals,instructions_original=steps);totals={k:Fraction(0) for k in ['energy_kcal','protein_g','fat_g','carbohydrate_g']};mass=Fraction(0)
   for i,x in enumerate(r['ingredients']):
    x['original_text']=originals[i];ref=x['nutrition_reference']
    if not ref:continue
    f=foods[str(ref['fdc_id'])];g=Fraction(ref['estimated_edible_grams_rational']);mass+=g
    ref.update(description=f['description'],food_category=f['food_category'],source_url=f"https://fdc.nal.usda.gov/food-details/{ref['fdc_id']}/nutrients",per_100g=f['per_100g'],estimated_edible_grams=decimal(g),nutrients={k:decimal(g*Fraction(v)/100) for k,v in f['per_100g'].items()})
    for k,v in ref['nutrients'].items():totals[k]+=Fraction(v)
   r.update(estimated_batch_input_mass_g=decimal(mass),estimated_batch_input_nutrients={k:decimal(v) for k,v in totals.items()});db.execute('INSERT INTO results VALUES(?,?)',(r['recipe_id'],json.dumps(r,ensure_ascii=False,sort_keys=True)));found_count+=1
   if not wanted:break
 if wanted:raise ValueError('Missing source records: '+str(len(wanted)))
 db.commit()
 order=json.loads((package/'recipe-order.json').read_text());expected_count=json.loads((package/'manifest.json').read_text())['source_recipes'];assert len(order)==found_count==expected_count
 with output.open('wb') as raw,gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=1,mtime=0) as z,io.TextIOWrapper(z,encoding='utf-8') as dst:
  for rid in order:dst.write(db.execute('SELECT payload FROM results WHERE recipe_id=?',(rid,)).fetchone()[0]+'\n')
 db.close();temp.cleanup()
 digest=hashlib.sha256(output.read_bytes()).hexdigest();expected=json.loads((package/'manifest.json').read_text())['files_sha256']['recipes.jsonl.gz']
 if digest!=expected:raise ValueError('Rebuilt data checksum differs: '+digest)
 print(json.dumps({'status':'passed','recipes':len(order),'byte_identical':True,'sha256':digest}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();rebuild(a.package,a.source,a.output)
