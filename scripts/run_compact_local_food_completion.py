"""Compact, resumable local-only ingredient annotation with immutable receipts."""
import argparse,hashlib,json,os,sys,time,zipfile,re
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from run_local_food_completion import atomic,sha
from meal_agent.local_food_estimates import validate_proposal,reference_volume_density
PROMPT='''Select nutrition references for recipe ingredients. These are explicitly labeled project proxies, never author facts. Use the supplied candidates only. Preserve animal species, raw/cooked, dry/prepared, packaging medium, dairy fat specification and food type. Plain noodles are NOT a cheese/noodle meal mix. Breakfast cereal is NOT candy. Frozen whipped dessert topping is NOT salad dressing. Ground meat is NOT sausage or meatless substitute. Follow query defaults only where source is unspecified. If no sensible candidate exists, use null. For count units estimate edible grams of ONE item/container, not recipe total; volumes use grams per 240ml cup; masses use 1. Any yield fraction applies only to real refuse/draining, otherwise 1. Prefer supplied USDA portions.
Output ONLY JSON array: [[case_index,candidate_index_or_null,grams_per_unit_or_null,edible_yield_fraction_or_null], ...]. No prose, no extra keys.'''
def run(limit=12000,batch_size=12,resume=None):
 b=ROOT/'data/processed/m5-data'
 if resume is None:
  sem=ROOT/json.loads((b/'latest-semantic-food-candidates.json').read_text())['path']/'cases.json';out=b/datetime.now(timezone.utc).strftime('compact-local-food-job-%Y%m%dT%H%M%S%fZ');out.mkdir();(out/'cases.json').write_bytes(sem.read_bytes());(out/'prompt.txt').write_text(PROMPT)
  prior={}
  if (b/'latest-local-food-job.json').exists():
   old=ROOT/json.loads((b/'latest-local-food-job.json').read_text())['path']/'accepted-proposals.json'
   if old.exists():prior=json.loads(old.read_text());(out/'inherited-proposals.json').write_bytes(old.read_bytes())
  atomic(out/'accepted-proposals.json',prior);atomic(out/'manifest.json',{'cases_sha256':sha(out/'cases.json'),'prompt_sha256':sha(out/'prompt.txt'),'script_sha256':sha(Path(__file__)),'validation_sha256':sha(ROOT/'src/meal_agent/local_food_estimates.py'),'model':json.loads((ROOT/'data/models/qwen3-4b-instruct-2507-4bit/download-provenance.json').read_text()),'paid_api_calls':0});atomic(b/'latest-local-food-job.json',{'path':str(out.relative_to(ROOT))})
 else:out=resume
 manifest=json.loads((out/'manifest.json').read_text());assert manifest['script_sha256']==sha(Path(__file__));assert manifest['validation_sha256']==sha(ROOT/'src/meal_agent/local_food_estimates.py');assert manifest['cases_sha256']==sha(out/'cases.json')
 entries=json.loads((out/'cases.json').read_text())[:limit];accepted=json.loads((out/'accepted-proposals.json').read_text());done=set(accepted);receipts=out/'receipts';receipts.mkdir(exist_ok=True)
 for f in receipts.glob('batch-*.json'):
  for r in json.loads(f.read_text())['results']:done.add(r['mapping_key'])
 cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
 with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
 from mlx_lm import load,generate
 from mlx_lm.sample_utils import make_sampler
 model,tok=load(str(ROOT/'data/models/qwen3-4b-instruct-2507-4bit'));sampler=make_sampler(temp=0);pending=[e for e in entries if e['case']['mapping_key'] not in done];start=time.time()
 for k in range(0,len(pending),batch_size):
  group=pending[k:k+batch_size];inputs=[]
  for i,e in enumerate(group):
   c=e['case'];inputs.append(dict(case_index=i,source_food=c['source_food'],kind=c['kind'],unit=c['unit'] or 'item',source_example=c['source_examples'][0],query_default=e['query'],candidates=[dict(candidate_index=j,description=f['description'],portions=[dict(modifier=p['modifier'],grams=p['gramWeight'],amount=p['amount']) for p in ([] if c['kind'] in {'mass','package_mass'} else f['portions'][:2])]) for j,f in enumerate(e['candidates'])]))
  text=(out/'prompt.txt').read_text()+'\n'+json.dumps(inputs,ensure_ascii=False,separators=(',',':'));request_sha=hashlib.sha256(text.encode()).hexdigest();p=tok.apply_chat_template([{'role':'user','content':text}],tokenize=False,add_generation_prompt=True);ts=time.time()
  raw=generate(model,tok,prompt=p,max_tokens=42*len(group)+40,sampler=sampler,verbose=False)
  try:
   clean=raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip();parsed=json.loads(clean);rows={r[0]:r for r in parsed if isinstance(r,list) and len(r)==4 and type(r[0]) is int};assert len(rows)==len(parsed)
  except Exception:rows={}
  results=[]
  for i,e in enumerate(group):
   c=e['case'];row=rows.get(i);good=None;error='missing_or_invalid_response_row'
   if row and type(row[1]) is int and 0<=row[1]<len(e['candidates']):
    f=foods[e['candidates'][row[1]]['fdc_id']];grams=row[2];fraction=row[3]
    if fraction is None and not re.search(r'\b(drained|rinsed|unpeeled|bone[ -]in|skin[ -]on|whole (?:chicken|fish|duck))\b',c['source_food'],re.I):fraction=1
    unit='cup' if c['kind']=='volume' else (c['unit'] or 'item') if c['kind'] in {'count','count_or_unit_unspecified'} else 'gram'
    if c['kind'] in {'mass','package_mass'}:grams=1
    if c['kind']=='volume':
     d=reference_volume_density(dict(food_text=c['source_food'],unit='cup'),f)
     if d is not None:grams=float(d[0])
    p=dict(case_id=c['case_id'],status='project_estimate',fdc_id=f['fdcId'],unit=unit,grams_per_unit_estimate=grams,edible_fraction_estimate=fraction,assumptions=[f"Project reference proxy: {f['description']}. Proposed edible weight {grams} g per {unit}, yield {fraction}; any inferred specification or size is a project estimate, not an author measurement."],reason='Local source-constrained reference proposal')
    good,error=validate_proposal(p,e,foods)
    if good:good['annotation_method']='compact-local-selection-1'
   elif row and row[1] is None:error='model_unresolved'
   result=dict(mapping_key=c['mapping_key'],case_id=c['case_id'],validated_proposal=good,rejection=error);results.append(result);done.add(c['mapping_key'])
   if good:accepted[c['mapping_key']]=good
  atomic(receipts/('batch-'+request_sha[:20]+'.json'),dict(input=inputs,request_sha256=request_sha,response_text=raw,results=results,elapsed_seconds=round(time.time()-ts,3),paid_api_calls=0));atomic(out/'accepted-proposals.json',accepted)
  status=dict(status='running' if k+batch_size<len(pending) else 'annotation_complete_not_recipe_release',completed=len(done),requested=len(entries),accepted_food_keys=len(accepted),rejected_food_keys=len(done)-len(accepted),pid=os.getpid(),elapsed_this_run_seconds=round(time.time()-start),paid_api_calls=0,recipes_qualified_by_this_stage=0)
  atomic(out/'status.json',status);print(json.dumps(status),flush=True)
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--limit',type=int,default=12000);p.add_argument('--batch-size',type=int,default=12);p.add_argument('--resume',type=Path);a=p.parse_args();run(a.limit,a.batch_size,a.resume)
