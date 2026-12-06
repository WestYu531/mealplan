"""Replay real source recipes through the portable annotation reconstruction."""
import copy,gzip,hashlib,json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from recover_recipe_evidence import compressed_text
from rebuild_delivery_from_annotations import rebuild
from render_delivery_report import run as render_report
source=ROOT/'data/processed/m5-data/planning-delivery-build-20261203T202950051376Z/recipe-candidates.jsonl.gz'
recipes=[]
for line in gzip.open(source,'rt'):
 recipes.append(json.loads(line))
 if len(recipes)==10:break
with tempfile.TemporaryDirectory(prefix='mealplan-rebuild-check-') as t:
 out=Path(t);foods={};ids=[]
 with compressed_text(out/'recipes.jsonl.gz') as dst,compressed_text(out/'frozen-annotations.jsonl.gz') as ann:
  for r in recipes:
   ids.append(r['recipe_id']);dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n');a=copy.deepcopy(r)
   for k in ['title','ingredients_original','instructions_original','estimated_batch_input_nutrients','estimated_batch_input_mass_g']:a.pop(k)
   for x in a['ingredients']:
    x.pop('original_text');ref=x['nutrition_reference']
    if ref:
     foods[str(ref['fdc_id'])]={k:ref[k] for k in ['description','food_category','per_100g']}
     for k in ['description','food_category','source_url','per_100g','nutrients','estimated_edible_grams']:ref.pop(k)
   ann.write(json.dumps(a,ensure_ascii=False,sort_keys=True)+'\n')
 (out/'recipe-order.json').write_text(json.dumps(ids));(out/'usda-used-foods.json').write_text(json.dumps(foods));(out/'manifest.json').write_text(json.dumps({'source_recipes':10,'test_fixture_only':True,'files_sha256':{'recipes.jsonl.gz':hashlib.sha256((out/'recipes.jsonl.gz').read_bytes()).hexdigest()}}))
 profile=render_report(out);assert profile['source_recipes']==10;assert 'DATA</script>' not in (out/'data-report.html').read_text()
 rebuild(out,ROOT/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv',out/'rebuilt.jsonl.gz')
print('Real-source fixture reconstruction passed; this is not the 100k release check.')
