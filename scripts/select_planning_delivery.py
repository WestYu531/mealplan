"""Deterministically select 100k source recipes after measured duplicate checks."""
import argparse,gzip,hashlib,json,re,sys
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from recover_recipe_evidence import compressed_text
from run_local_food_completion import atomic,sha

def words(t):return re.findall('[a-z0-9]+',t.casefold())
def method_shingles(r):
 w=words(' '.join(r['instructions_original']));return set(zip(w,w[1:]))
def ingredient_signature(r):
 parts=[]
 for x in r['ingredients']:
  f=x['nutrition_reference']
  if f:
   g=float(f['estimated_edible_grams']);g=round(g,1-int(__import__('math').floor(__import__('math').log10(g)))) if g else 0
   parts.append((str(f['fdc_id']),str(g)))
  elif x['role']=='ordinary':parts.append(('seasoning',' '.join(words(x['project_food_text']))))
 return tuple(sorted(parts))
def run(build,target=100000,exclusions=None):
 if target<100000:raise ValueError('Delivery target cannot be smaller than 100,000')
 exclusion=json.loads(exclusions.read_text()) if exclusions else {};bad_ids=set(exclusion.get('recipe_ids',[]));bad_pairs={tuple(x) for x in exclusion.get('food_pairs',[])};rows=[];rejected=defaultdict(int)
 for raw in gzip.open(build/'recipe-candidates.jsonl.gz','rt'):
  r=json.loads(raw)
  if r['recipe_id'] in bad_ids or any((x['project_food_text'],x['nutrition_reference']['fdc_id']) in bad_pairs for x in r['ingredients'] if x['nutrition_reference']):rejected['semantic_review_exclusion']+=1;continue
  # An explicit cooked ingredient cannot borrow raw-food per-100g values.
  wrong_state=False
  method=' '.join(r['instructions_original']).casefold()
  ingredient_text=' '.join(r['ingredients_original']).casefold()
  if re.search(r'jell[ -]?o|gelatin dessert',ingredient_text) and 'marshmallow' in ingredient_text:wrong_state=True
  if 'jerky' in r['title'].casefold() and not any(i['nutrition_reference'] and any(a in (i['nutrition_reference']['food_category'] or '').lower() for a in ['beef','pork','poultry','finfish','lamb','sausage']) for i in r['ingredients']):wrong_state=True
  for x in r['ingredients']:
   f=x['nutrition_reference']
   if not f:continue
   text=x['project_food_text'].casefold();desc=f['description'].casefold();original=x['original_text'].casefold()
   head=re.split(r'[,;(]|\bwith\b|\bfor\b',text)[0]
   for animal in ['chicken','beef','pork','lamb','salmon','tuna','shrimp','duck','goose','goat','rabbit','bison']:
    if re.search(r'\b'+animal+r'\b',head) and not re.search(r'\b'+animal+r'\b',desc):wrong_state=True
   if re.search(r'\bhamburg(?:er)?\b',head) and not re.search(r'\b(?:buns?|rolls?)\b',head) and 'beef' not in desc:wrong_state=True
   if re.search(r'\b(gravy|soup|sauce|broth)\b',head) and re.search(r'\b(dry|dehydrated|powder)\b',desc) and not re.search(r'dry|powder|dehydrated|mix|instant|bouillon|cube|packet|envelope',text):wrong_state=True
   if re.search(r'\brice\b',head) and not re.search(r'vinegar|wine',head) and 'rice' not in desc:wrong_state=True
   if re.search(r'\bnoodles?\b',head) and not re.search(r'noodle|pasta|macaroni|spaghetti',desc):wrong_state=True
   if re.search(r'\bchocolate\b',head) and 'chocolate' not in desc:wrong_state=True
   is_can=bool(re.search(r'\bcanned\b|\bcan\b',original))
   if is_can and re.search(r'\b(raw|frozen)\b',desc):wrong_state=True
   if is_can and desc.startswith('milk,') and not re.search(r'canned|evaporated|condensed',desc):wrong_state=True
   if re.search(r'\bcondensed\b',text) and 'condensed' not in desc:wrong_state=True
   if 'buttermilk' in text and 'buttermilk' not in desc:wrong_state=True
   if 'hock' in text and 'hock' not in desc:wrong_state=True
   if desc.startswith('frosting') and 'frosting' not in text:wrong_state=True
   if re.search(r'chili|chile|cayenne',text) and desc=='spices, pepper, black':wrong_state=True
   if 'chicken' in text and re.search(r'skin[ -]on|with (?:the )?skin',text) and 'meat and skin' not in desc:wrong_state=True
   if re.search(r'skinless|skin removed',text) and 'meat and skin' in desc:wrong_state=True
   if re.search(r'egg yolks?',text) and 'yolk' not in desc:wrong_state=True
   if re.search(r'egg whites?',text) and 'white' not in desc:wrong_state=True
   if 'juice' in text and 'smoothie' not in text and 'smoothie' in desc:wrong_state=True
   if re.search(r'\b(raw|uncooked)\b',desc) and desc.startswith('rice,') and re.search(r'\bcooked rice\b|\bcold rice\b',method) and not re.search(r'\bcook (?:the )?rice\b|\bboil (?:the )?rice\b',method):wrong_state=True
   if re.search(r'\b(?:chilies|chilis|chiles|chili|chile)\b',text) and not re.search(r'\btomatoes?\b',text) and desc.startswith('tomato'):wrong_state=True
   # Unhandled poultry cuts must never become generic breast by default.
   for part in ['wing','thigh','drumstick','breast','leg']:
    if re.search(r'\bchicken\b',text) and re.search(r'\b'+part+r's?\b',text) and not re.search(r'\b'+part+r's?\b',desc):wrong_state=True
   if re.search(r'sugar[ -]?free',text) and desc.startswith('sugars,'):wrong_state=True
   if re.search(r'\b(cooked|boiled|roasted|fried|baked|steamed|grilled)\b',text) and re.search(r'\braw\b',desc):wrong_state=True
   if re.search(r'\b(raw|uncooked)\b',text) and re.search(r'\b(cooked|boiled|roasted|fried|baked|steamed|grilled)\b',desc) and not re.search(r'\b(raw|uncooked)\b',desc):wrong_state=True
  if wrong_state:rejected['food_type_or_processing_state_mismatch']+=1;continue
  rows.append((hashlib.sha256(r['recipe_id'].encode()).hexdigest(),raw))
 rows.sort();groups=defaultdict(list);chosen=[]
 for _,raw in rows:
  r=json.loads(raw);signature=ingredient_signature(r);method=method_shingles(r);near=False
  for existing in groups[signature]:
   union=method|existing
   if union and len(method&existing)/len(union)>=.85:near=True;break
  if near:rejected['same_normalized_inputs_and_near_identical_method']+=1;continue
  groups[signature].append(method);chosen.append(raw)
  if len(chosen)==target:break
 out=build/('selection-'+hashlib.sha256(json.dumps(exclusion,sort_keys=True).encode()).hexdigest()[:12])
 if out.exists():raise ValueError('Selection already exists; preserve it')
 out.mkdir()
 with compressed_text(out/'recipe-candidates.jsonl.gz') as f:f.writelines(chosen)
 atomic(out/'report.json',dict(status='selected_for_validation_not_release',counts={'whole_recipe_candidates_written':len(chosen)},target=target,selection_method='sha256_source_id_order',duplicate_method='identical_USDA_foods_and_two_significant_digit_weights_plus_method_bigram_Jaccard_at_least_0.85',rejections=dict(rejected),parent_candidate_sha256=sha(build/'recipe-candidates.jsonl.gz'),target_met=len(chosen)==target,limits=['Duplicate detection does not prove absence of every semantic recipe duplicate.']))
 print(json.dumps({'selection':str(out),'selected':len(chosen),'target_met':len(chosen)==target}),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('--exclusions',type=Path);a=p.parse_args();run(a.build,exclusions=a.exclusions)
