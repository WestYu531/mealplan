"""Prepare a complete, cost-visible shared-vocabulary annotation job OFFLINE.

No model calls, masses, nutrients or qualified recipes are generated here.
"""
import argparse,gzip,hashlib,json,math,re,sys,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from meal_agent.volume_standards import identity
from meal_agent.source_standardization import nutrient_profile
from pilot_bulk_food_mapping import PROMPT,SYNONYMS

def words(text):
 irregular={'tomatoes':'tomato','potatoes':'potato','leaves':'leaf','halves':'half'}
 out=set()
 for t in re.findall(r'[a-z]+',text.casefold()):
  t=irregular.get(t,t)
  if len(t)>3 and t.endswith('s') and not t.endswith('ss'):t=t[:-1]
  if t not in {'the','a','and','of','for','with','include','food','usda','program','distribution'}:out.add(t)
 return out

def prepare(vocabulary,food_limit=None):
 priority=[]
 with gzip.open(vocabulary,'rt') as f:
  for raw in f:
   if food_limit is not None and len(priority)>=food_limit:break
   priority.append(json.loads(raw))
 rank={p['mapping_key']:i for i,p in enumerate(priority)};wanted=set(rank);cases={}
 source=ROOT/'data/processed/m5-data/package-standardized-20261203T041735261685Z/source-recipe-batches-package-standardized.jsonl.gz';m=json.loads((source.parent/'manifest.json').read_text());assert digest(source)==m['outputs_sha256'][source.name]
 with gzip.open(source,'rt') as f:
  for raw in f:
   r=json.loads(raw)
   for i in r['package_major_ingredient_nutrition_reference_estimate']['unresolved_major_ingredient_indices']:
    l=r['normalized_ingredients'][i];key=identity(l['food_text']) or 'unparsed:'+l['food_text'].casefold()
    if key not in wanted or not l['quantity_clue']:continue
    # Mass/volume synonyms share the same matching problem; physical count units remain distinct.
    unit=l['unit'] if l['kind'] in {'count','count_or_unit_unspecified'} else None
    k=(key,l['kind'],unit);c=cases.setdefault(k,{'mapping_key':key,'kind':l['kind'],'unit':unit,'units':set(),'source_food':l['food_text'],'source_examples':[],'source_recipe_examples':[],'affected_lines':0})
    c['affected_lines']+=1;c['units'].add(l['unit'])
    if len(c['source_examples'])<2:c['source_examples'].append(l['raw_line']);c['source_recipe_examples'].append({'recipe_id':r['recipe_id'],'title':r['title']})
 p=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/p['source_archive'];assert digest(archive)==p['source_sha256']
 with zipfile.ZipFile(archive) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
 foods=[f for f in foods if not nutrient_profile(f)['missing_macros']];by={f['fdcId']:f for f in foods};docs={fid:words(f['description']) for fid,f in by.items()};df=Counter(t for ts in docs.values() for t in ts);idf={t:math.log((1+len(docs))/(1+n))+1 for t,n in df.items()};index=defaultdict(set)
 for fid,ts in docs.items():
  for t in ts:index[t].add(fid)
 catalog={};candidate_cache={};prepared=[]
 for i,c in enumerate(sorted(cases.values(),key=lambda c:(rank[c['mapping_key']],-c['affected_lines'],c['kind'],str(c['unit'])))):
  key=c['mapping_key']
  if key not in candidate_cache:
   q=words(c['source_food']+' '+SYNONYMS.get(key,''));ids=set().union(*(index.get(t,set()) for t in q));anchor=q-{'chopped','minced','grated','shredded','sliced','diced','finely','coarsely','whole','fresh','medium','large','small','raw','cooked','dried','frozen','dry','canned','packed','drained','boneless','skinless','ground'};ids={fid for fid in ids if not anchor or docs[fid]&anchor};scored=[(sum(idf[t] for t in q&docs[fid])/(1+.02*len(docs[fid])),fid) for fid in ids];candidate_cache[key]=[fid for _,fid in sorted(scored,key=lambda a:(-a[0],a[1]))[:8]]
  ids=candidate_cache[key]
  for fid in ids:
   if fid not in catalog:
    f=by[fid];catalog[fid]={'fdc_id':fid,'description':f['description'],'portions':[{'id':q['id'],'quantity':q['amount'],'form':q['modifier'],'grams':q['gramWeight']} for q in f.get('foodPortions',[])]}
  c['units']=sorted(c['units'],key=str);prepared.append({'case_id':i,**c,'candidate_ids':ids})
 out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('100k-annotation-job-%Y%m%dT%H%M%S%fZ');out.mkdir()
 # Clarify that grouped volume cases can choose a matching base volume portion.
 prompt=PROMPT+'\nCases may group several source units. For volume use a matching food/form base volume portion; conversions will be checked offline. Direct mass/package_mass never needs an invented portion. Uncertainty must remain explicit.\n'
 snapshot=out/'implementation-snapshot/scripts/prepare_100k_annotation_job.py';snapshot.parent.mkdir(parents=True);snapshot.write_bytes(Path(__file__).read_bytes())
 (out/'prompt.txt').write_text(prompt);(out/'job-input.json').write_text(json.dumps({'cases':prepared,'catalog':list(catalog.values())},ensure_ascii=False,indent=2)+'\n')
 pilot=json.loads((ROOT/'data/processed/m5-data/bulk-food-pilot-20261203T044025848991Z/report.json').read_text());u=pilot['usage'];n=pilot['cases'];estimated_input=u['prompt_token_count']/n*len(prepared);estimated_output=(u['total_token_count']-u['prompt_token_count'])/n*len(prepared)
 report={'schema_version':'prepared-source-constrained-100k-job-1','target_qualified_recipes':100000,'food_expression_keys':len(priority),'ingredient_kind_cases':len(prepared),'candidate_reference_foods':len(catalog),'cases_without_candidates':sum(not c['candidate_ids'] for c in prepared),'source_usda_sha256':p['source_sha256'],'input_dataset_sha256':digest(source),'priority_queue_sha256':digest(vocabulary),'script_sha256':digest(Path(__file__)),'input_file_sha256':digest(out/'job-input.json'),'prompt_sha256':digest(out/'prompt.txt'),'model':'gemini-3.8-flash','price_reference':{'url':'https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing','checked_client_date':'2026-12-02','valid_until':'2026-12-31','input_usd_per_million':0.75,'output_usd_per_million_including_thinking':3.75},'pilot_extrapolation_not_guarantee':{'prompt_tokens':round(estimated_input),'output_tokens':round(estimated_output),'estimated_list_price_usd':round((estimated_input*.75+estimated_output*3.75)/1e6,2),'pilot_cases':n},'model_calls':0,'approved_mappings':0,'newly_qualified_recipes':0,'limits':['This prepared job is not a dataset release and does not guarantee 100,000 accepted recipes.','Model calls consume Google Cloud quota; full-run budget must be explicit at execution time.','Generated proposals require food/form, portion, arithmetic and quality checks before application.']}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(q.relative_to(out)):digest(q) for q in out.rglob('*') if q.is_file() and q.name!='manifest.json'}},indent=2)+'\n');print(json.dumps({'output':str(out),'cases':len(prepared),'food_keys':len(priority),'pilot_based_estimate':report['pilot_extrapolation_not_guarantee']}),flush=True);return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--vocabulary',type=Path,required=True);p.add_argument('--food-limit',type=int);a=p.parse_args();prepare(a.vocabulary,a.food_limit)
