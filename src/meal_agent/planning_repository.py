"""Versioned source-recipe repository and bounded adapters for the existing planner.

The release is immutable. Runtime portions are project choices; pantry-reference
bridges retain both USDA IDs and explicitly recalculate nutrition, never author facts.
"""
import copy,gzip,hashlib,json,re,sqlite3,zlib,os
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

DB_PATH='indexes/planning-v1/recipes.sqlite'
_ROOTS={}
# Reviewed same-form reference bridges. Percent fat, skin and cooked states are
# deliberately not erased. Other references retain their distinct FDC identities.
BRIDGES={171077:'chicken_breast',173627:'chicken_thigh',168249:'pork_tenderloin',
 174030:'beef_ground',175167:'salmon',171955:'cod',175179:'shrimp',170379:'broccoli',
 170393:'carrot',170427:'green_pepper',170108:'red_pepper',171287:'egg'}
POLICY_VERSION='source-runtime-2'
BASE_ENERGY=Decimal(400)

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def pack(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def tokens(s):return re.findall(r'[a-z0-9]+',s.casefold())
def bind(catalog,root):
 _ROOTS[id(catalog)]=Path(root).resolve()
 if len(_ROOTS)>128:_ROOTS.pop(next(iter(_ROOTS)))
 return catalog
def runtime(catalog):return catalog.get('catalog_family')=='source_runtime_en_v1'
def db_root(catalog):
 root=_ROOTS.get(id(catalog))
 if root is None:raise ValueError('Reload the versioned source catalog before planning.')
 return root

def open_db(root):
 c=sqlite3.connect((Path(root)/DB_PATH).resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
 from .source_quality import contains
 c.create_function('source_contains',2,contains,deterministic=True)
 return c

def available(root):return (Path(root)/DB_PATH).is_file()
def metadata(root):
 with open_db(root) as c:return json.loads(c.execute("SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])

def food_group(description,category=''):
 d=description.casefold();cat=category.casefold()
 if 'poultry' in cat:
  return 'duck' if 'duck' in d else 'chicken' if 'chicken' in d else 'other_protein'
 if 'beef' in cat:return 'beef'
 if 'pork' in cat:return 'pork'
 if 'lamb' in cat:return 'lamb' if d.startswith('lamb') else 'beef' if d.startswith('veal') else 'other_protein'
 if 'finfish' in cat:return 'shrimp' if 'shrimp' in d else 'other_protein' if re.search(r'\b(crab|crayfish|lobster|clam|oyster|mussel|scallop|octopus|squid|whelk|abalone|conch)\b',d) else 'fish'
 if cat=='dairy and egg products' and d.startswith('egg'):return 'egg'
 if 'legume' in cat and re.match(r'(beans|lentils|chickpeas|tofu|tempeh|peas, split)',d):return 'legume'
 return 'vegetable' if 'vegetable' in cat else 'other'

def source_form(description):
 d=description.casefold()
 if re.search(r'\b(cooked|boiled|roasted|fried|baked|stewed|scrambled)\b',d):return 'cooked'
 if 'canned' in d:return 'canned'
 if 'frozen' in d:return 'frozen'
 if re.search(r'\b(dry|dried|dehydrated|powder|uncooked)\b',d) or d.startswith('rice,') and 'raw' in d:return 'dry'
 if 'raw' in d or 'fresh' in d:return 'raw'
 return 'as_sold'

def registry(base,used):
 foods=copy.deepcopy(base['foods']);mapping={};originals={}
 by_fdc={f['fdc_id']:k for k,f in foods.items()}
 labels={f['label'].casefold() for f in foods.values()}
 for fid0,f in used.items():
  fid=int(fid0);key=by_fdc.get(fid) or (BRIDGES.get(fid) if BRIDGES.get(fid) in foods else None)
  if key: mapping[fid]=key;continue
  key='fdc_'+str(fid);description=f['description'];form=source_form(description)
  label=description+' [FDC '+str(fid)+']';aliases=[label]
  if description.casefold() not in labels:aliases.append(description);labels.add(description.casefold())
  foods[key]=dict(fdc_id=fid,label=label,source_description=description,source_url=f'https://fdc.nal.usda.gov/food-details/{fid}/nutrients',
   aliases=aliases,state=form if form in {'raw','dry'} else 'as_sold',source_form=form,
   weight_basis=('dry grams' if form=='dry' else 'raw edible grams' if form=='raw' else form+' edible grams in the described reference form; no raw/cooked conversion'),
   group=food_group(description,f.get('food_category') or ''),per_100g=f['per_100g'],declared_allergens=[],
   allergen_status='not_certified',source='SR Legacy 2018',food_category=f.get('food_category'))
  mapping[fid]=key
 return foods,mapping

def runtime_lexicon(base,foods):
 from .western_conversation import get_lexicon
 lex=copy.deepcopy(get_lexicon(base));lex['supports_explicit_prepared_profiles']=True
 for key,f in foods.items():
  if key not in lex['foods']:
   lex['foods'][key]=dict(canonical_name=f['aliases'][0],aliases=f['aliases'][:],state=f['state'],weight_basis=f['weight_basis'],basis_confirmation_required=True,method_mention_terms=[])
 return lex

def adapt_record(r,foods,mapping):
 from .quantified import number,text_number,MEAT_GROUPS
 amounts={};changes=[];groups=Counter();material=Counter()
 for x in r['ingredients']:
  ref=x['nutrition_reference']
  if not ref:continue
  key=mapping[ref['fdc_id']];g=number(ref['estimated_edible_grams']);amounts[key]=amounts.get(key,Decimal(0))+g
  source_group=food_group(ref['description'],ref.get('food_category') or '')
  if source_group in MEAT_GROUPS|{'egg','legume'}:
   groups[source_group]+=float(g*number(ref['per_100g']['protein_g'])/100);material[source_group]+=float(g)
  if ref['fdc_id']!=foods[key]['fdc_id']:
   changes.append(dict(original_fdc_id=ref['fdc_id'],runtime_fdc_id=foods[key]['fdc_id'],food_id=key,basis='explicit_same_form_pantry_reference_proxy; runtime nutrients recalculated'))
 energy=sum(g*number(foods[k]['per_100g']['energy_kcal'])/100 for k,g in amounts.items())
 if energy<=0:return None
 scale=BASE_ENERGY/energy
 protein=sum(g*number(foods[k]['per_100g']['protein_g'])/100 for k,g in amounts.items())*scale
 mass=sum(amounts.values())*scale
 dominant=max(groups,key=groups.get) if groups else 'vegetable'
 is_main=bool(groups and protein>=10 and material[dominant]*float(scale)>=30 and 90<=mass<=1000)
 role='protein_dish' if is_main else 'recipe_component'
 quantities={k:text_number((g*scale).quantize(Decimal('.000001'))) for k,g in amounts.items()}
 quantities={k:g for k,g in quantities.items() if number(g)>0}
 notes=['Project base portion: scale the source batch to about 400 kcal before any added staple/vegetable components. This is not the author serving size or a personal nutrition recommendation.',
  'Input nutrition is estimated using the displayed USDA references. Ordinary omitted seasonings are not zero; sodium and allergen safety are not established.',
  'Use the displayed scaled ingredient table. Original source methods describe the original batch; cooking times, raw/cooked yields and freezer suitability are not inferred.']
 if changes:notes.append('Explicit same-form pantry reference proxies were applied; runtime nutrition is recalculated and may differ from the frozen release estimate. Both reference IDs are retained in the source record.')
 return dict(id=r['recipe_id'],title=r['title'],role=role,group=dominant,base_servings=1,
  ingredients=quantities,steps=r['instructions_original'][:],reference=dict(key=r['recipe_id'],title=r['title'],url=r['source_url'],publisher='RecipeNLG',
   corpus_record=r['original_csv_record'],source_text_sha256=r['source_text_sha256'],license_url='https://recipenlg.cs.put.poznan.pl/dataset'),
  adaptation_notes=notes,declared_allergens=[],allergen_status='not_certified',process_water_g='unknown',safety={},source_dataset='mealplan-100k-v1',
  source_annotation_sha256=r['project_annotation_sha256'],source_original_servings=r.get('source_original_servings'),
  runtime_portion_basis='project_400_kcal_input_portion_not_author_servings',runtime_reference_changes=changes,
  source_batch_nutrients=r['estimated_batch_input_nutrients'],original_ingredients=r['ingredients_original'],
  source_ingredient_evidence=[dict(original=x['original_text'],role=x['role'],reference=x['nutrition_reference']) for x in r['ingredients']],
  meal_prep_reviewed=False)

def build(root,release,output=None):
 from .quantified import load_catalog,catalog_digest,validate_catalog
 root=Path(root).resolve();release=Path(release).resolve();target=Path(output or root/DB_PATH).resolve()
 if target.exists():raise ValueError('Preserve the existing runtime index; build a new version explicitly.')
 manifest=json.loads((release/'manifest.json').read_text());source=release/'recipes.jsonl.gz'
 if manifest.get('status')!='complete_100000_source_recipes_reproduction_passed' or digest(source)!=manifest['files_sha256']['recipes.jsonl.gz']:raise ValueError('Release status/checksum mismatch.')
 if digest(release/'usda-used-foods.json')!=manifest['files_sha256']['usda-used-foods.json']:raise ValueError('USDA release reference checksum mismatch.')
 base=load_catalog(root/'data/verified/western_catalog.json');used=json.loads((release/'usda-used-foods.json').read_text());foods,mapping=registry(base,used)
 template=copy.deepcopy(base);template.update(catalog_family='source_runtime_en_v1',foods=foods,
  recipes=[copy.deepcopy(r) for r in base['recipes'] if r['role']=='vegetable_side'],
  ingredient_lexicon=runtime_lexicon(base,foods),review_status='source_project_estimates; no kitchen or clinical certification',
  calculation_basis='estimated ingredient inputs in the explicitly described reference form; frozen original source records retained',
  runtime_repository=dict(relative_path=DB_PATH,dataset_sha256=digest(source),policy_version=POLICY_VERSION,recipe_count=manifest['source_recipes']))
 # Preserve the old, already authored add-on formulations and their exact FDC values.
 policy=template['lunch_composition']['policy']
 for k,f in foods.items():
  if k not in base['foods'] and f['group']=='vegetable' and not re.search(r'potato|corn|pea|bean|juice|sauce|soup|dry|dehydrated',f['label'],re.I):policy['non_starchy_vegetable_ids'].append(k)
  if k not in base['foods'] and re.match(r'(rice,|pasta,|noodles,|potatoes,)',f['source_description'],re.I):policy['staple_minimum_input_g'][k]='100' if f['source_form']!='dry' else '40'
 template['catalog_sha256']=catalog_digest(template);validate_catalog(template)
 target.parent.mkdir(parents=True,exist_ok=True);stage=target.with_suffix('.building.sqlite')
 if stage.exists():raise ValueError('An unfinished index exists; preserve it before retrying.')
 c=sqlite3.connect(stage);c.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
 CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
 CREATE TABLE recipes(id TEXT PRIMARY KEY,title TEXT,role TEXT,protein_group TEXT,payload BLOB NOT NULL);
 CREATE TABLE ingredients(recipe_id TEXT,food_id TEXT,grams REAL);
 CREATE INDEX ingredient_food ON ingredients(food_id,recipe_id);
 CREATE INDEX recipe_role ON recipes(role,protein_group);
 CREATE VIRTUAL TABLE recipe_fts USING fts5(recipe_id UNINDEXED,title,ingredients,methods,tokenize='unicode61');''')
 counts=Counter()
 try:
  for line in gzip.open(source,'rt'):
   r=json.loads(line);adapted=adapt_record(r,foods,mapping)
   if adapted is None:raise ValueError('Zero input energy in released source '+r['recipe_id'])
   c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(adapted['id'],adapted['title'],adapted['role'],adapted['group'],zlib.compress(pack(adapted).encode(),1)))
   c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(adapted['id'],k,float(g)) for k,g in adapted['ingredients'].items()])
   c.execute('INSERT INTO recipe_fts VALUES(?,?,?,?)',(adapted['id'],adapted['title'],' '.join(x['project_food_text'] for x in r['ingredients']),' '.join(r['instructions_original'])))
   counts['recipes']+=1;counts[adapted['role']]+=1
   if counts['recipes']%10000==0:c.commit();print(pack(dict(indexed=counts['recipes'])),flush=True)
  assert counts['recipes']==manifest['source_recipes']==100000
  info=dict(schema_version=POLICY_VERSION,dataset_sha256=template['runtime_repository']['dataset_sha256'],recipe_count=counts['recipes'],main_candidates=counts['protein_dish'],food_profiles=len(foods),source_package='mealplan-100k-v1',model_calls=0)
  c.execute('INSERT INTO metadata VALUES(?,?)',('manifest',pack(info)));c.execute('INSERT INTO metadata VALUES(?,?)',('catalog',pack(template)));c.commit()
  assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 finally:c.close()
 os.replace(stage,target);return info

@lru_cache(maxsize=8)
def _template(path,stamp):
 with open_db(path) as c:return json.loads(c.execute("SELECT value FROM metadata WHERE key='catalog'").fetchone()[0])
def load_runtime_catalog(root):
 path=Path(root)/DB_PATH;c=copy.deepcopy(_template(str(Path(root).resolve()),path.stat().st_mtime_ns));return bind(c,root)

def get_recipes(root,ids):
 if not ids:return []
 with open_db(root) as c:
  rows=c.execute('SELECT id,payload FROM recipes WHERE id IN ('+','.join('?' for _ in ids)+')',list(ids)).fetchall();by={r['id']:json.loads(zlib.decompress(r['payload'])) for r in rows}
 if any(k.startswith('western:') and k not in by for k in ids):
  from .reviewed_support import recipes as reviewed_recipes
  by.update({r['id']:r for r in reviewed_recipes(root) if r['id'] in ids and r['id'] not in by})
 return [by[k] for k in ids if k in by]

def candidate_ids(root,request,limit=20,*,exclude_ids=None):
 """Query the whole eligible population; union per-required-food hits before capping."""
 foods=[x['ingredient'] for x in request['inventory'] if Decimal(x['quantity'])>0];required=request.get('required_ingredients',[]);excluded=request['excluded'];groups=request.get('protein_groups',[])
 with open_db(root) as c:
  clauses=["r.role='protein_dish'"];params=[]
  if groups:clauses.append('r.protein_group IN ('+','.join('?' for _ in groups)+')');params+=groups
  if excluded:clauses.append('NOT EXISTS(SELECT 1 FROM ingredients e WHERE e.recipe_id=r.id AND e.food_id IN ('+','.join('?' for _ in excluded)+'))');params+=excluded
  if exclude_ids:
   banned=sorted(set(exclude_ids));clauses.append('r.id NOT IN ('+','.join('?' for _ in banned)+')');params+=banned
  where=' AND '.join(clauses);ids=[]
  # Every required food gets a retrieval opportunity; a chicken-heavy global
  # ranking cannot silently hide a newly required fish.
  for key in required:
   rows=c.execute('SELECT r.id FROM recipes r JOIN ingredients i ON i.recipe_id=r.id WHERE '+where+' AND i.food_id=? ORDER BY r.id LIMIT ?',params+[key,max(64,limit*4)]).fetchall();ids.extend(row[0] for row in rows)
  # Give each stocked protein an opportunity even when inclusion is only a
  # preference. A high-overlap chicken ranking must not starve stocked fish.
  profiles=json.loads(c.execute("SELECT value FROM metadata WHERE key='catalog'").fetchone()[0])['foods']
  for key in foods:
   if key in required or profiles[key]['group'] not in {'poultry','chicken','beef','pork','lamb','duck','fish','shrimp','egg','legume'}:continue
   rows=c.execute("SELECT r.id FROM recipes r JOIN ingredients i ON i.recipe_id=r.id WHERE "+where+" AND i.food_id=? AND r.protein_group IN ('chicken','beef','pork','lamb','duck','fish','shrimp','egg','legume') ORDER BY r.id LIMIT ?",params+[key,max(32,limit*2)]).fetchall()
   ids.extend(row[0] for row in rows)
  # Category recall is separate from exact-profile recall. A stocked cut may
  # have only one compatible source recipe; other beef/fish/etc. variants must
  # still get a retrieval opportunity, with purchases rather than fake stock use.
  owned_groups=sorted({('chicken' if profiles[k]['group']=='poultry' else profiles[k]['group']) for k in foods
                       if profiles[k]['group'] in {'poultry','chicken','beef','pork','lamb','duck','fish','shrimp','egg','legume'}})
  for group in owned_groups:
   rows=c.execute('SELECT r.id FROM recipes r WHERE '+where+' AND r.protein_group=? ORDER BY r.id LIMIT ?',params+[group,max(64,limit*4)]).fetchall()
   ids.extend(row[0] for row in rows)
  if foods:
   rows=c.execute('SELECT r.id,COUNT(DISTINCT i.food_id) AS hits FROM recipes r LEFT JOIN ingredients i ON i.recipe_id=r.id AND i.food_id IN ('+','.join('?' for _ in foods)+') WHERE '+where+' GROUP BY r.id ORDER BY hits DESC,r.id LIMIT ?',foods+params+[limit*4]).fetchall()
  else:rows=c.execute('SELECT r.id FROM recipes r WHERE '+where+' ORDER BY r.id LIMIT ?',params+[limit*4]).fetchall()
  ids.extend(row[0] for row in rows)
  if request.get('prefer_simple'):
   # Add a full-library simplicity retrieval path without rebuilding the frozen
   # index. Group once, not a correlated scan of the unindexed recipe_id column.
   rows=c.execute('SELECT r.id,COUNT(i.food_id) AS n FROM recipes r JOIN ingredients i ON i.recipe_id=r.id WHERE '+where+' GROUP BY r.id ORDER BY n,r.id LIMIT ?',params+[limit*8]).fetchall()
   ids.extend(row[0] for row in rows)
 # Screen before the final cap, so broken sources do not consume every slot.
 from .source_quality import planning_source_check
 candidates=get_recipes(root,list(dict.fromkeys(ids)))
 eligible=[r for r in candidates if planning_source_check(r,request,{'foods':profiles})]
 if request.get('prefer_simple'):
  from .meal_preferences import simplicity_score
  eligible.sort(key=lambda r:(simplicity_score(r),r['id']))
 priority=[]
 for key in required:
  priority.extend(r['id'] for r in [r for r in eligible if key in r['ingredients']][:3])
 for key in foods:
  if profiles[key]['group'] in {'chicken','beef','pork','lamb','duck','fish','shrimp','egg','legume'}:
   priority.extend(r['id'] for r in [r for r in eligible if key in r['ingredients']][:2])
 for group in owned_groups:
  priority.extend(r['id'] for r in [r for r in eligible if r.get('group')==group][:2])
 return list(dict.fromkeys([*priority,*[r['id'] for r in eligible]]))[:max(limit,len(set(required))*3)]

def prepare_candidates(catalog,request,plan=None,*,exclude_ids=None):
 if not runtime(catalog):return
 from .quantified import catalog_digest
 root=db_root(catalog)
 info=metadata(root)
 if (info["dataset_sha256"]!=catalog["runtime_repository"]["dataset_sha256"] or info["schema_version"]!=catalog["runtime_repository"]["policy_version"]):raise ValueError("Runtime data version changed; preserve the saved plan and reload before editing.")
 ids=candidate_ids(root,request,exclude_ids=exclude_ids)
 if plan:ids=list(dict.fromkeys([*ids,*[m['recipe_id'] for m in plan['meals']]]))
 mains=get_recipes(root,ids);sides=[r for r in catalog['recipes'] if r['role']=='vegetable_side']
 if plan:
  saved={r['id']:r for r in catalog['recipes'] if r['id'] in {m['recipe_id'] for m in plan['meals']}}
  mains=[copy.deepcopy(saved.get(r['id'],r)) for r in mains]
 from .reviewed_support import supplement_mains
 supplement=supplement_mains(root,mains,request,catalog,exclude_ids=exclude_ids)
 existing={r['id'] for r in mains};supplement=[r for r in supplement if r['id'] not in existing]
 catalog['recipes']=[*sides,*mains,*supplement];catalog['runtime_candidate_search']=dict(method='whole_repository_inventory_and_required_food_union',retrieved=len(mains),reviewed_supplements=len(supplement),population=catalog['runtime_repository']['recipe_count'],global_optimum_claimed=False)
 catalog['catalog_sha256']=catalog_digest(catalog)

def archive_catalog(root,catalog):
 if not runtime(catalog):return
 from .quantified import catalog_digest
 if catalog['catalog_sha256']!=catalog_digest(catalog):raise ValueError('Invalid runtime catalog snapshot.')
 p=Path(root)/'data/verified/catalog-archive'/(catalog['catalog_sha256']+'.json');p.parent.mkdir(parents=True,exist_ok=True)
 if not p.exists():
  temp=p.with_suffix('.tmp');temp.write_text(pack(catalog)+'\n');os.replace(temp,p)

def model_foods(catalog,text,state):
 if not runtime(catalog):return list(catalog['foods'])
 from .food_lookup import model_candidates
 return model_candidates(catalog,text,state)
