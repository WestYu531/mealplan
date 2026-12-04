"""Bounded Gemini pilot for source-constrained USDA ingredient matching proposals.

Outputs are cached proposals, not approved mappings, weights or qualified recipes.
No nutrient numbers or invented portion weights are accepted from the model.
"""
import argparse,gzip,hashlib,json,math,os,re,sys,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from audit_recipenlg import digest
from meal_agent.volume_standards import identity
from meal_agent.source_standardization import nutrient_profile

PROMPT='''You match public recipe ingredient cases to a supplied fixed USDA catalog. Return a JSON array, exactly one result per case_id.
Each result: {"case_id":int,"fdc_id":int or null,"portion_id":int or null,"status":"exact_reference"|"declared_default"|"unresolved","canonical_food":str,"assumptions":[str],"reason":str}.
Only choose fdc_id from that case's candidate_ids, and portion_id from that selected food's supplied portions. Never invent IDs, masses, nutrients, conversion factors or identities.
An explicit cooked/raw, drained, fat percentage, milk-fat, fruit/vegetable species, cheese type or density-relevant preparation must not be silently discarded. If unsupported return unresolved. Dijon is not yellow mustard and garlic salt is not pure garlic powder or table salt.
For absent attributes a plausible generic reference may be proposed only as declared_default with explicit assumptions, never as an observed source fact. Recipe-specified generic alternatives are not resolved here.
For direct mass, choose compatible edible-food profile and portion_id=null. Bone/skin/gross-versus-edible ambiguity must return unresolved.
For volume, portion must match source food form and volume unit or be convertible within volume units; chopped/minced/whole/grated are not interchangeable without explicit valid source evidence. For item/package counts require a portion describing the same count/package type. A numeric prefix without a recognized food-specific count is not a weight.
If a case cannot be supported, return unresolved with null IDs. No best-guess forced matches. This is a proposal-only pilot, not approval.
'''
SYNONYMS={'hamburger':'beef ground raw','soda':'leavening baking soda','nuts chopped':'nuts walnuts chopped','broth chicken':'soup chicken broth','dijon mustard':'mustard dijon','cheese velveeta':'cheese pasteurized process american'}
def tokens(s):return set(re.findall(r'[a-z]+',s.casefold()))
def run(vocabulary,limit=24):
 if limit<1 or limit>24:raise ValueError('Pilot is bounded to 1–24 food keys, not an unbounded billable run')
 out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('bulk-food-pilot-%Y%m%dT%H%M%S%fZ');out.mkdir()
 priority=[]
 with gzip.open(vocabulary,'rt') as f:
  for raw in f:
   if len(priority)>=limit:break
   priority.append(json.loads(raw))
 wanted={r['mapping_key']:r for r in priority};cases={}
 source=ROOT/'data/processed/m5-data/package-standardized-20261203T041735261685Z/source-recipe-batches-package-standardized.jsonl.gz'
 with gzip.open(source,'rt') as f:
  for raw in f:
   r=json.loads(raw)
   for i in r['package_major_ingredient_nutrition_reference_estimate']['unresolved_major_ingredient_indices']:
    l=r['normalized_ingredients'][i];key=identity(l['food_text']) or 'unparsed:'+l['food_text'].casefold()
    if key not in wanted or not l['quantity_clue']:continue
    k=(key,l['kind'],l['unit']);entry=cases.setdefault(k,{'mapping_key':key,'kind':l['kind'],'unit':l['unit'],'source_food':l['food_text'],'source_examples':[],'affected_lines':0})
    entry['affected_lines']+=1
    if len(entry['source_examples'])<2:entry['source_examples'].append(l['raw_line'])
 policy=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/policy['source_archive'];assert digest(archive)==policy['source_sha256']
 with zipfile.ZipFile(archive) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
 foods=[f for f in foods if not nutrient_profile(f)['missing_macros']];docs={f['fdcId']:tokens(f['description']) for f in foods};df=Counter(t for ts in docs.values() for t in ts);idf={t:math.log((1+len(docs))/(1+n))+1 for t,n in df.items()}
 selected=sorted(cases.values(),key=lambda c:(-wanted[c['mapping_key']]['recipes_affected'],c['mapping_key'],c['kind'],str(c['unit'])))[:48]
 catalog={};by_id={f['fdcId']:f for f in foods};requests=[]
 for i,c in enumerate(selected):
  q=tokens(c['source_food']+' '+SYNONYMS.get(c['mapping_key'],''));scores=[]
  for fid,ts in docs.items():
   overlap=q&ts
   if overlap:scores.append((sum(idf[t] for t in overlap)/(1+.02*len(ts)),fid))
  candidate_ids=[fid for _,fid in sorted(scores,key=lambda p:(-p[0],p[1]))[:8]]
  for fid in candidate_ids:
   f=by_id[fid];portions=f.get('foodPortions',[])
   # All source portions retained; no weights generated by a language model.
   catalog[fid]={'fdc_id':fid,'description':f['description'],'portions':[{'id':p['id'],'quantity':p['amount'],'form':p['modifier'],'grams':p['gramWeight']} for p in portions]}
  requests.append({'case_id':i,**c,'candidate_ids':candidate_ids})
 (out/'input.json').write_text(json.dumps({'cases':requests,'catalog':list(catalog.values())},ensure_ascii=False,indent=2)+'\n');(out/'prompt.txt').write_text(PROMPT)
 from dotenv import load_dotenv
 from google import genai
 from google.genai import types
 import google.auth
 load_dotenv(ROOT/'.env',override=False);credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform']);model=os.getenv('LLM_MODEL','gemini-3.8-flash');usage=Counter();results=[];batches=[]
 with genai.Client(vertexai=True,project=os.environ['GOOGLE_CLOUD_PROJECT'],location=os.getenv('GOOGLE_CLOUD_LOCATION','global'),credentials=credentials,http_options=types.HttpOptions(api_version='v1',timeout=60000,retry_options=types.HttpRetryOptions(attempts=1))) as client:
  for start in range(0,len(requests),12):
   items=requests[start:start+12];ids={fid for c in items for fid in c['candidate_ids']};payload={'cases':items,'catalog':[catalog[fid] for fid in sorted(ids)]}
   response=client.models.generate_content(model=model,contents=PROMPT+'\n'+json.dumps(payload,ensure_ascii=False),config=types.GenerateContentConfig(temperature=0,max_output_tokens=8192,response_mime_type='application/json',thinking_config=types.ThinkingConfig(thinking_level='LOW')))
   data=json.loads(response.text);assert isinstance(data,list) and len(data)==len(items);expected={c['case_id']:c for c in items};assert {r['case_id'] for r in data}==set(expected)
   for r in data:
    c=expected[r['case_id']];assert r['status'] in ['exact_reference','declared_default','unresolved']
    if r['status']=='unresolved':assert r['fdc_id'] is None and r['portion_id'] is None
    else:
     assert r['fdc_id'] in c['candidate_ids'];pids={p['id'] for p in catalog[r['fdc_id']]['portions']};assert r['portion_id'] is None or r['portion_id'] in pids
     if c['kind']=='mass':assert r['portion_id'] is None
     elif c['kind'] in ['volume','count','count_or_unit_unspecified']:assert r['portion_id'] in pids
     if r['status']=='declared_default':assert r['assumptions']
   results+=data;u=response.usage_metadata
   for attr in ['prompt_token_count','candidates_token_count','thoughts_token_count','total_token_count']:usage[attr]+=getattr(u,attr,None) or 0
   batches.append({'case_ids':sorted(expected),'model_version':getattr(response,'model_version',None),'usage':u.model_dump(mode='json'),'response':data});(out/'responses.json').write_text(json.dumps(batches,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'cases_completed':len(results),'usage':dict(usage)}),flush=True)
 report={'schema_version':'bounded-source-constrained-food-pilot-1','food_keys_requested':limit,'cases':len(requests),'statuses':dict(Counter(r['status'] for r in results)),'usage':dict(usage),'model':model,'source_usda_sha256':policy['source_sha256'],'input_dataset_sha256':digest(source),'priority_queue_sha256':digest(vocabulary),'script_sha256':digest(Path(__file__)),'prompt_sha256':digest(out/'prompt.txt'),'newly_qualified_recipes':0,'approved_mappings':0,'limits':['Source-constrained model proposals only, not accepted food matches or validated conversion weights.','Structural ID checks do not establish semantic food/form correctness.','Teacher reproduction must use a validated frozen mapping release, not assume repeated model generation is deterministic.']}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps({'output':str(out),'report':report}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--vocabulary',type=Path,required=True);p.add_argument('--food-limit',type=int,default=24);a=p.parse_args();run(a.vocabulary,a.food_limit)
