"""Search the frozen 100k runtime corpus without promoting estimates to measured facts."""
import json,re,sqlite3,sys,time,subprocess,os,zlib
from pathlib import Path
from .planning_repository import open_db,metadata,available,DB_PATH

METHODS=['bm25','ingredients','semantic','hybrid']

def semantic_available(root):
 p=Path(root)/'indexes/planning-v1/semantic/manifest.json'
 if not p.exists() or not (Path(root)/'.venv-retrieval/bin/python').exists():return False
 return json.loads(p.read_text()).get('dataset_sha256')==metadata(root)['dataset_sha256']

def capabilities(root):
 m=metadata(root)
 return dict(available=True,methods=METHODS if semantic_available(root) else METHODS[:2],recipe_count=m['recipe_count'],
  lunch_candidate_count=m['main_candidates'],dataset='mealplan-100k-v1',quantity_basis='disclosed_project_estimates',source_time_filter_available=False)

def validate_request(request):
 allowed={'query','method','ingredients','required','excluded','limit','lunch_only','max_minutes','category'}
 if not isinstance(request,dict) or set(request)-allowed:raise ValueError('Invalid source-recipe search request.')
 if not isinstance(request.get('query',''),str) or len(request.get('query',''))>4000:raise ValueError('Search text must be at most 4000 characters.')
 if request.get('method','bm25') not in METHODS:raise ValueError('Unknown recipe search method.')
 if type(request.get('limit',5)) is not int or not 1<=request.get('limit',5)<=20:raise ValueError('Choose 1–20 results.')
 if type(request.get('lunch_only',True)) is not bool:raise ValueError('Lunch filter must be true or false.')
 for field in ['ingredients','required','excluded']:
  values=request.get(field,[])
  if not isinstance(values,list) or len(values)>20 or any(not isinstance(x,str) or not x.strip() or len(x)>180 for x in values):raise ValueError('Invalid ingredient conditions.')
 if request.get('max_minutes') is not None:raise ValueError('This source release has no verified cooking-time field. Remove the time limit to search; it has not been silently ignored.')
 if request.get('category') is not None and not isinstance(request['category'],str):raise ValueError('Invalid category.')
 return request

def conditions(request):
 clauses=['1=1'];params=[]
 if request.get('lunch_only',True):clauses.append("r.role='protein_dish'")
 if request.get('category'):clauses.append('r.protein_group=?');params.append(request['category'])
 def pattern(s):return '%'+s.casefold().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
 for term in request.get('required',[]):clauses.append("lower(f.ingredients) LIKE ? ESCAPE '\\'");params.append(pattern(term))
 for term in request.get('excluded',[]):clauses.append("source_contains(f.ingredients||' '||r.title||' '||f.methods, ?)=0");params.append(term)
 return ' AND '.join(clauses),params,pattern

QUERY_STOP={'i','have','some','what','can','cook','with','and','the','a','an','please','recipes','recipe','find','me','for','show','would','like','to'}

def query_terms(request):
 text=request.get('query','') or ' '.join(request.get('ingredients',[]))
 return [w for w in dict.fromkeys(re.findall('[a-z0-9]+',text.casefold())) if w not in QUERY_STOP]


def query_evidence(root,request):
 """Conservative input eligibility, not a dense-score relevance threshold.

 A query needs a recognized positive food/method concept or a token present in
 the source FTS vocabulary. Unsupported vocabulary yields an explicit empty
 response for every method. This can reject semantic-only synonyms with no
 indexed token; it is disclosed rather than pretending to infer their meaning.
 """
 terms=query_terms(request)
 if not terms:return True  # Empty/stopword-only query remains explicit browsing.
 from .recipe_conditions import compile_conditions
 contract=compile_conditions(request)
 if any(contract.get(k) for k in ['foods','specs','methods','formats','required']):return True
 expression=' OR '.join('"'+w+'"' for w in terms[:128])
 with open_db(root) as c:
  return c.execute('SELECT 1 FROM recipe_fts WHERE recipe_fts MATCH ? LIMIT 1',(expression,)).fetchone() is not None


def lexical_ids(root,request,limit=20):
 where,params,pattern=conditions(request);method=request.get('method','bm25');query=request.get('query','') or ' '.join(request.get('ingredients',[]));terms=re.findall('[a-z0-9]+',query.casefold())
 stop={'i','have','some','what','can','cook','with','and','the','a','an','please','recipes','recipe','find','me','for'};terms=[x for x in terms if x not in stop]
 with open_db(root) as c:
  if method=='ingredients' and request.get('ingredients'):
   names=request['ingredients'];score='+'.join("(lower(f.ingredients) LIKE ? ESCAPE '\\')" for _ in names)
   rows=c.execute('SELECT r.id,('+score+') AS hits FROM recipes r JOIN recipe_fts f ON f.rowid=r.rowid WHERE '+where+' ORDER BY hits DESC,r.id LIMIT ?',[pattern(x) for x in names]+params+[limit]).fetchall()
  elif terms:
   expression=' OR '.join('"'+x+'"' for x in dict.fromkeys(terms));rows=c.execute('SELECT r.id,bm25(recipe_fts) AS rank FROM recipe_fts JOIN recipes r ON r.rowid=recipe_fts.rowid WHERE recipe_fts MATCH ? AND '+where.replace('f.','recipe_fts.')+' ORDER BY rank,r.id LIMIT ?',[expression]+params+[limit]).fetchall()
  else:rows=c.execute('SELECT r.id,0 FROM recipes r JOIN recipe_fts f ON f.rowid=r.rowid WHERE '+where+' ORDER BY r.id LIMIT ?',params+[limit]).fetchall()
 return [(r[0],float(r[1])) for r in rows if not (method=='ingredients' and request.get('ingredients')) or r[1]>0]

def constrained_lexical_ids(root,request,limit=600):
 """Add a conjunctive recall branch before bounded source checks.

 OR-only BM25 may bury a recipe containing all three requested foods beneath
 hundreds containing only the most distinctive one. This branch searches the
 whole index for named concepts together. Original source checks remain final.
 """
 from .recipe_conditions import compile_conditions,FOODS,SPECS
 contract=compile_conditions(request)
 if contract['needs_clarification']:raise ValueError('Choose one ingredient/dish alternative; OR conditions need confirmation.')
 groups=[]
 for key in contract['foods']:
  groups.append(FOODS[key])
 for key in contract['specs']:
  groups.append(SPECS[key])
 groups.extend([[term] for term in contract['required']])
 if not groups:return []
 def expression(term):
  # Prefixes supply simple plurals in the release's unicode61 tokenizer.
  words=re.findall('[a-z0-9]+',term.casefold())
  return '('+' AND '.join('"'+w+'"*' for w in words)+')'
 expr=' AND '.join('('+' OR '.join(expression(a) for a in aliases)+')' for aliases in groups)
 where,params,_=conditions(request)
 with open_db(root) as c:
  rows=c.execute('SELECT r.id FROM recipe_fts JOIN recipes r ON r.rowid=recipe_fts.rowid WHERE recipe_fts MATCH ? AND '+where.replace('f.','recipe_fts.')+' ORDER BY bm25(recipe_fts),r.id LIMIT ?',[expr,*params,limit]).fetchall()
 return [r[0] for r in rows]

def rank_query_union(root,ids,request):
 """Rank the expanded union by the COMPLETE query, never the recall subset."""
 if not ids:return []
 terms=re.findall('[a-z0-9]+',request.get('query','').casefold())
 if not terms:return ids
 expression=' OR '.join('"'+x+'"' for x in dict.fromkeys(terms))
 with open_db(root) as c:
  rows=c.execute('SELECT r.id FROM recipe_fts JOIN recipes r ON r.rowid=recipe_fts.rowid WHERE recipe_fts MATCH ? AND r.id IN ('+','.join('?' for _ in ids)+') ORDER BY bm25(recipe_fts),r.id',[expression,*ids]).fetchall()
 return [r[0] for r in rows]

def rows_for(root,ids,request):
 from .planning_repository import get_recipes
 result=[]
 for rank,r in enumerate(get_recipes(root,ids),1):
  names=[x['original'] for x in r['source_ingredient_evidence'] if x['role']!='metadata'];canonical=[x.casefold() for x in names];text=' '.join(canonical)
  reviewed=r.get('source_dataset')=='mealplan-reviewed-formulations'
  result.append(dict(recipe_id=r['id'],title=r['title'],source_url=r['reference']['url'],source_url_status='original_corpus_url_not_live_checked',
   source_attribution=dict(author_name='MealPlan project team (adaptation)' if reviewed else None,corpus='MealPlan reviewed formulations' if reviewed else 'RecipeNLG',corpus_record=r['reference']['corpus_record'],source_text_sha256=r['reference']['source_text_sha256']),
   ingredient_names=names,canonical_ingredient_names=canonical,instructions=r['steps'],matched_inventory_ingredients=[x for x in request.get('ingredients',[]) if x.casefold() in text],
   total_minutes=None,category=r['group'],lunch_candidate=r['role']=='protein_dish',score=1.0/rank,
   capability_tier='retrieval_only',precise_calculation_ready=False,nutrition_verified=False,ingredient_quantities_verified=False,meal_prep_reviewed=False,
   planning_adapter_available=True,quantity_basis='project_authored_formulation' if reviewed else 'project_input_estimates',quality_flags=(['Explicit project adaptation; displayed grams and methods are project-authored, not the original author recipe.'] if reviewed else ['Source methods preserved; runtime amounts are project portions.'])+['Nutrition and household weights are estimates.','Cooking time, freezer suitability and allergen safety are not verified.']))
 return result

def search(root,request,worker=False):
 started=time.monotonic();request=validate_request(request);method=request.get('method','bm25');m=metadata(root)
 if method in {'semantic','hybrid'} and not worker and not semantic_available(root):raise ValueError('The semantic index for this data version is not ready; no fallback was applied.')
 covered=query_evidence(root,request)
 if covered and method in {'semantic','hybrid'} and not worker:
  if not semantic_available(root):raise ValueError('The semantic index for this data version is not ready; no fallback was applied.')
  env={k:v for k,v in os.environ.items() if k in {'PATH','LANG','LC_ALL','TMPDIR','SYSTEMROOT','TEMP','TMP'}};env.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONNOUSERSITE='1')
  p=subprocess.run([str(Path(root)/'.venv-retrieval/bin/python'),str(Path(__file__).resolve().parents[2]/'scripts/planning_discovery_worker.py'),'--root',str(root)],input=json.dumps(request),capture_output=True,text=True,timeout=45,env=env)
  if p.returncode:raise ValueError('Source recipe semantic search failed; saved plans are retained and no fallback was applied.')
  data=json.loads(p.stdout);data['application_elapsed_seconds']=round(time.monotonic()-started,6);return data
 if not covered:ranked=[]
 elif method in {'semantic','hybrid'}:
  from .planning_vectors import ranked_ids
  ranked=ranked_ids(root,request)
 else:
  base=[x[0] for x in lexical_ids(root,request,limit=600)]
  ranked=rank_query_union(root,list(dict.fromkeys([*constrained_lexical_ids(root,request),*base])),request) if method=='bm25' else base
 from .planning_repository import get_recipes
 from .recipe_conditions import compatible_candidates
 ranked,screening=compatible_candidates(get_recipes(root,ranked),request)
 supplement=[]
 if covered and len(ranked)<request.get('limit',5):
  from .reviewed_support import search_ids,recipes as reviewed_recipes
  supplement=[k for k in search_ids(root,request) if k not in ranked][:request.get('limit',5)-len(ranked)]
  ranked.extend(supplement)
  alternatives=[r for r in reviewed_recipes(root) if (not request.get('lunch_only',True) or r['role']=='protein_dish') and (not request.get('category') or r['group']==request['category'])]
  _,reviewed_screen=compatible_candidates(alternatives,request)
  choices=reviewed_screen.get('alternatives_requiring_change',[])+screening.get('alternatives_requiring_change',[])
  screening['alternatives_requiring_change']=list({x['recipe_id']:x for x in choices}.values())[:3]
 rows=rows_for(root,ranked[:request.get('limit',5)],request)
 result=dict(schema_version='source-runtime-search-1',method=method,corpus_input_sha256=m['dataset_sha256'],results=rows,
  inventory_ingredients=request.get('ingredients',[]),filters=dict(lunch_only=request.get('lunch_only',True),max_reported_minutes=None,required_exact_ingredients=request.get('required',[]),excluded_source_text_terms=request.get('excluded',[]),source_category=request.get('category')),
  elapsed_seconds=round(time.monotonic()-started,6),dataset='mealplan-100k-v1',quantity_basis='project_input_estimates')
 result['condition_screening']=screening
 result['reviewed_formulation_supplements']=len(supplement)
 result['query_vocabulary_covered']=covered
 result['query_eligibility_policy']='recognized positive source concept or at least one indexed query token; semantic-only out-of-vocabulary synonyms may be rejected'
 result['result_status']='matched' if len(rows)==request.get('limit',5) else 'limited_matches'
 result['message']=('Results passed supported source-text checks; amounts remain estimates.' if result['result_status']=='matched' else
  'Fewer compatible recipes were found in the bounded search pool. No supported condition was relaxed. Simplify a condition explicitly or choose a different ingredient; this is not proof the full library has no match.')
 if not covered:result['message']='No positive query concept or query token was found in the indexed recipe vocabulary. Use a dish or ingredient name; no unrelated recipes were substituted. Semantic-only out-of-vocabulary synonyms are not inferred.'
 result['application_elapsed_seconds']=result['elapsed_seconds'];return result
