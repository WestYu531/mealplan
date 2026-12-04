"""Frozen local-model-assisted review; not expert or independent-model truth."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from run_local_food_completion import atomic
PROMPT='''Audit nutrition-reference mapping for recipe INPUTS. Labeled standard sizes, close same-food variety/brand proxies and one bounded minor missing-quantity prescription are allowed. Estimates alone are not failures. A proxy must remain the SAME food type: tilapia mapped to beef is always a failure. A core or high_impact input with a null reference is a failure. Reject different foods/species, raw vs explicitly cooked, dry vs prepared, plain food vs composite dinner mix, omitted material inputs, or order-of-magnitude unit/weight errors. Ordinary omitted seasonings, water and non-food headings are allowed. Never claim clinical accuracy.
FORMAT ONLY: a JSON array of rows [case_index,decision,bad_ingredient_indices,reason_code]. Decision must be "pass", "fail" or "uncertain". Reason is one code: "ok", "wrong_food", "wrong_state", "wrong_unit", "missing_input", "uncertain". For a pass, bad_ingredient_indices MUST be [] and reason MUST be "ok". For a fail, list only actual incorrect material-input indices. Do not list ordinary missing seasonings as errors. NO dictionaries and NO explanations.
Format/logic examples: source chicken breast matched to salmon -> [[0,"fail",[0],"wrong_food"]]. Source 2 tablespoons olive oil matched to 27 g olive oil -> [[0,"pass",[],"ok"]]. These are examples, not the cases to review. Return one row for EVERY supplied case.'''

def parsed_rows(raw):
 text=raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
 try:items=json.loads(text)
 except json.JSONDecodeError:
  # Recover complete JSON items only; a truncated/missing item is retried.
  if not text.startswith('['):return {}
  items=[];pos=1;decoder=json.JSONDecoder()
  while pos<len(text):
   while pos<len(text) and text[pos] in ' \r\n\t,':pos+=1
   if pos==len(text) or text[pos]==']':break
   try:item,end=decoder.raw_decode(text,pos)
   except json.JSONDecodeError:break
   items.append(item);pos=end
 if isinstance(items,dict):items=items.get('results',[items])
 if not isinstance(items,list):return {}
 rows={}
 for x in items:
  if isinstance(x,dict):
   x=[x.get('case_index'),x.get('decision',x.get('status',x.get('pass'))),x.get('bad_ingredient_indices',x.get('bad_indices')),x.get('reason_code',x.get('short reason',x.get('reason','')))]
  if not isinstance(x,list) or len(x)!=4 or type(x[0]) is not int or x[0] in rows:continue
  rows[x[0]]=x
 return rows

def valid(row,recipe):
 return bool(row and row[1] in {'pass','fail','uncertain'} and isinstance(row[2],list) and all(type(i) is int and 0<=i<len(recipe['ingredients']) for i in row[2]) and isinstance(row[3],str) and (row[1]!='pass' or (row[2]==[] and row[3]=='ok')) and (row[1]!='fail' or row[3]!='ok'))

def run(build,limit=500,batch_size=1):
 sample=build/'semantic-review-sample.jsonl';recipes=[json.loads(l) for l in sample.open()][:limit];out=build/'semantic-review';out.mkdir(exist_ok=True)
 manifest=dict(sample_sha256=hashlib.sha256(sample.read_bytes()).hexdigest(),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),reviewer_model=json.loads((ROOT/'data/models/qwen3-4b-instruct-2507-4bit/download-provenance.json').read_text()),method='local_model_assisted_not_human_or_independent_model',paid_api_calls=0)
 if (out/'manifest.json').exists():
  previous=json.loads((out/'manifest.json').read_text());assert previous['script_sha256']==manifest['script_sha256'] and previous['sample_sha256']==manifest['sample_sha256'],'Preserve the previous review and use a new selection for a changed reviewer.'
 else:atomic(out/'manifest.json',manifest);(out/'prompt.txt').write_text(PROMPT)
 from mlx_lm import load,generate
 from mlx_lm.sample_utils import make_sampler
 model,tok=load(str(ROOT/'data/models/qwen3-4b-instruct-2507-4bit'));sampler=make_sampler(temp=0);results=[]
 def infer(inputs,max_tokens):
  text=PROMPT+'\nCASES:\n'+json.dumps(inputs,ensure_ascii=False,separators=(',',':'))+'\nReturn JSON array rows only; one short reason CODE, not prose.'
  p=tok.apply_chat_template([{'role':'user','content':text}],tokenize=False,add_generation_prompt=True)
  return generate(model,tok,prompt=p,max_tokens=max_tokens,sampler=sampler,verbose=False)
 for start in range(0,len(recipes),batch_size):
  dst=out/f'batch-{start:04d}.json'
  if dst.exists():results+=json.loads(dst.read_text())['results'];continue
  group=recipes[start:start+batch_size];inputs=[]
  for j,r in enumerate(group):
   method=' '.join(r['instructions_original']);method=method if len(method)<=1100 else method[:550]+' ... '+method[-550:]
   inputs.append(dict(case_index=j,title=r['title'],ingredients=[dict(index=i,source=x['original_text'],role=x['role'],reference=x['nutrition_reference']['description'] if x['nutrition_reference'] else None,grams=x['nutrition_reference']['estimated_edible_grams'] if x['nutrition_reference'] else None,weight_basis=x['nutrition_reference']['weight_basis'] if x['nutrition_reference'] else None,quantity_estimated=x['quantity_interpretation']['quantity_is_project_estimate']) for i,x in enumerate(r['ingredients'])],method=method))
  raw=infer(inputs,80*len(group)+80);rows=parsed_rows(raw);retries=[];batch=[]
  for j,r in enumerate(group):
   x=rows.get(j)
   if not valid(x,r):
    for attempt in range(2):
     single=dict(inputs[j],case_index=0);response=infer([single],600);rr=parsed_rows(response);candidate=rr.get(0)
     retries.append(dict(case_index=j,attempt=attempt,input=single,response_text=response))
     if valid(candidate,r):x=[j]+candidate[1:];break
   good=valid(x,r)
   result=dict(recipe_id=r['recipe_id'],decision=x[1] if good else 'uncertain',bad_indices=x[2] if good else [],reason=x[3] if good else 'Invalid reviewer response',format_valid=good,flagged_pairs=[dict(source=r['ingredients'][i]['project_food_text'],fdc_id=r['ingredients'][i]['nutrition_reference']['fdc_id']) for i in (x[2] if good else []) if r['ingredients'][i]['nutrition_reference']]);batch.append(result)
  atomic(dst,dict(input=inputs,response_text=raw,retries=retries,results=batch));results+=batch;atomic(out/'status.json',dict(reviewed=len(results),requested=len(recipes),passed=sum(x['decision']=='pass' for x in results),format_errors=sum(not x.get('format_valid',False) for x in results)));print(json.dumps(dict(reviewed=len(results),requested=len(recipes))),flush=True)
 summary=dict(status='completed',reviewed=len(results),passed=sum(x['decision']=='pass' for x in results),failed=sum(x['decision']=='fail' for x in results),uncertain=sum(x['decision']=='uncertain' for x in results),format_errors=sum(not x.get('format_valid',False) for x in results),method='local_model_assisted_not_expert_ground_truth',sample_sha256=manifest['sample_sha256'],paid_api_calls=0,results=results)
 atomic(out/'report.json',summary);return summary
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('--limit',type=int,default=500);p.add_argument('--batch-size',type=int,default=1);a=p.parse_args();run(a.build,a.limit,a.batch_size)
