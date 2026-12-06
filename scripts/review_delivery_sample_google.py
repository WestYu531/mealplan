"""Source-grounded semantic sample checks under the remaining approved $15 cap.

All requests reserve worst-case cost before dispatch. Unknown failures retain
reservations. No quantities, nutrient values or source facts are changed here.
"""
import argparse,hashlib,json,os,sys,time
from datetime import datetime,timezone,date
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts')]
from run_local_food_completion import atomic
BASE=ROOT/'data/processed/m5-data';BUDGET=BASE/'semantic-review-budget.json';CACHE=BASE/'semantic-review-cache'
MODEL='gemini-3.8-flash';RATE_IN=Decimal('.75');RATE_OUT=Decimal('3.75');LIMIT=Decimal('.32')
PROMPT='''Review source recipe ingredient nutrition mappings. Quantities and same-food named-variety references may be explicitly labeled PROJECT estimates. These are recipe INPUT subtotals, not measured cooked meals. Ordinary missing seasonings, water and non-food section headings are allowed. A core/high_impact ingredient without a reference is NOT allowed. A close same-food variety/brand proxy is allowed; a different food type or species is NOT. Check explicit raw/cooked, dried/prepared, important product type, obvious unit/scale errors, material omissions and plain ingredient vs composite meal mix. Do not reject merely because an unspecified size, brand or portion was standardized. Do not infer clinical accuracy.
Each ingredient row is [index,original_text,role,USDA_reference_description_or_null,edible_grams_or_null,weight_basis_or_null,project_quantity_estimate_boolean].
Return one object per supplied case: {case_index,decision,bad_indices,reason}. decision=pass|fail|uncertain. pass MUST have bad_indices=[] and reason=ok. For errors, list only actual material error indices. Reason codes: ok,wrong_food,wrong_state,wrong_quantity,missing_input,uncertain. These are audit verdicts only; never invent nutrient numbers.'''
SCHEMA={'type':'ARRAY','items':{'type':'OBJECT','properties':{'case_index':{'type':'INTEGER'},'decision':{'type':'STRING','enum':['pass','fail','uncertain']},'bad_indices':{'type':'ARRAY','items':{'type':'INTEGER'}},'reason':{'type':'STRING','enum':['ok','wrong_food','wrong_state','wrong_quantity','missing_input','uncertain']}},'required':['case_index','decision','bad_indices','reason']}}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cost(nin,nout):return (Decimal(nin)*RATE_IN+Decimal(nout)*RATE_OUT)/Decimal(1000000)
def base_spend():
 p=BASE/'100k-annotation-job-20261203T045416421997Z/annotation-results/state.json';state=json.loads(p.read_text());assert state['remaining_cases']==0 and not any(x['status']=='reserved' for x in state['batches']);return Decimal(str(state['charged_or_reserved_usd_estimate']))+Decimal('.03')
def budget():
 existing=json.loads(BUDGET.read_text()) if BUDGET.exists() else dict(limit_usd=str(LIMIT),reserved_or_spent_usd='0',requests=[],base_spend_usd_estimate=str(base_spend()),original_authorized_total_usd='15')
 assert Decimal(existing['limit_usd'])==LIMIT;assert base_spend()+LIMIT<=15
 return existing

def input_recipe(r):
 method=' '.join(r['instructions_original']);method=method if len(method)<=600 else method[:300]+' ... '+method[-300:]
 return dict(title=r['title'],ingredients=[[i,x['original_text'],x['role'],x['nutrition_reference']['description'] if x['nutrition_reference'] else None,x['nutrition_reference']['estimated_edible_grams'] if x['nutrition_reference'] else None,x['nutrition_reference']['weight_basis'] if x['nutrition_reference'] else None,x['quantity_interpretation']['quantity_is_project_estimate']] for i,x in enumerate(r['ingredients'])],method=method)
def run(build,limit=500,batch_size=20,control=False):
 build=build.resolve()
 if date.today().isoformat()>'2026-12-31':raise ValueError('Reverify model pricing before further paid calls')
 sample=build/'semantic-review-sample.jsonl';recipes=[json.loads(x) for x in sample.open()];recipes=(recipes if control else sorted(recipes,key=lambda r:hashlib.sha256(('review-order-1|'+r['recipe_id']).encode()).hexdigest()))[:limit];out=build/'semantic-review';out.mkdir(exist_ok=True);CACHE.mkdir(exist_ok=True)
 manifest=dict(model=MODEL,sample_sha256=digest(sample),prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(),script_sha256=digest(Path(__file__)),method='source_constrained_model_assisted_not_expert_ground_truth',price_reference={'url':'https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing','checked_client_date':'2026-12-03','valid_until':'2026-12-31','input_usd_per_million':str(RATE_IN),'output_usd_per_million_including_thinking':str(RATE_OUT)},shared_additional_budget_usd=str(LIMIT),approved_total_usd='15',control_only=control)
 if (out/'manifest.json').exists():
  old=json.loads((out/'manifest.json').read_text());assert old['script_sha256']==manifest['script_sha256'] and old['sample_sha256']==manifest['sample_sha256']
 else:atomic(out/'manifest.json',manifest);(out/'prompt.txt').write_text(PROMPT)
 from dotenv import load_dotenv
 import google.auth
 from google import genai
 from google.genai import types
 load_dotenv(ROOT/'.env',override=False);credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
 jobs=[];results={};details={}
 for r in recipes:
  data=input_recipe(r);key=hashlib.sha256(json.dumps([MODEL,manifest['prompt_sha256'],r['source_text_sha256'],data],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest();details[r['recipe_id']]=(r,data,key);p=CACHE/(key+'.json')
  if p.exists() and not control:results[r['recipe_id']]=json.loads(p.read_text())['result']
  else:jobs.append((r,data,key))
 state=budget();price_warning=False;maxout=1024
 with genai.Client(vertexai=True,project=os.environ['GOOGLE_CLOUD_PROJECT'],location=os.getenv('GOOGLE_CLOUD_LOCATION','global'),credentials=credentials,http_options=types.HttpOptions(api_version='v1',timeout=60000,retry_options=types.HttpRetryOptions(attempts=1))) as client:
  for start in range(0,len(jobs),batch_size):
   group=jobs[start:start+batch_size];inputs=[dict(case_index=j,**d) for j,(_,d,_) in enumerate(group)];text=PROMPT+'\n'+json.dumps(inputs,ensure_ascii=False,separators=(',',':'));reserved=cost(len(text.encode('utf-8'))+2048,maxout);state=budget()
   if Decimal(state['reserved_or_spent_usd'])+reserved>LIMIT:break
   index=len(state['requests']);entry=dict(index=index,status='reserved',request_sha256=hashlib.sha256(text.encode()).hexdigest(),reserved_usd=str(reserved),started_utc=datetime.now(timezone.utc).isoformat(),output=str(out.relative_to(ROOT)),recipe_ids=[r['recipe_id'] for r,_,_ in group]);state['requests'].append(entry);state['reserved_or_spent_usd']=str(Decimal(state['reserved_or_spent_usd'])+reserved);atomic(BUDGET,state)
   receipt=dict(input=inputs,request_sha256=entry['request_sha256'],reserved_usd=str(reserved),model=MODEL)
   try:
    response=client.models.generate_content(model=MODEL,contents=text,config=types.GenerateContentConfig(max_output_tokens=maxout,response_mime_type='application/json',response_schema=SCHEMA,thinking_config=types.ThinkingConfig(thinking_level='LOW')))
    u=response.usage_metadata;raw=response.text or '';receipt.update(response_text=raw,usage=u.model_dump(mode='json') if u else None,model_version=getattr(response,'model_version',None))
    if u and u.prompt_token_count is not None and u.total_token_count is not None:
     actual=cost(u.prompt_token_count,max(0,u.total_token_count-u.prompt_token_count));receipt['actual_list_price_estimate_usd']=str(actual);state['reserved_or_spent_usd']=str(Decimal(state['reserved_or_spent_usd'])+actual-reserved);entry.update(status='recorded',actual_usd_estimate=str(actual))
    else:entry['status']='recorded_usage_missing_reservation_retained'
    try:parsed=json.loads(raw);rows={x['case_index']:x for x in parsed if isinstance(x,dict)};assert len(rows)==len(parsed)
    except Exception:rows={}
    recorded=[]
    for j,(r,_,key) in enumerate(group):
     x=rows.get(j);valid=bool(x and x.get('decision') in {'pass','fail','uncertain'} and isinstance(x.get('bad_indices'),list) and all(type(i) is int and 0<=i<len(r['ingredients']) for i in x['bad_indices']) and (x['decision']!='pass' or (x['bad_indices']==[] and x['reason']=='ok')))
     if not valid:continue
     result=dict(recipe_id=r['recipe_id'],decision=x['decision'],bad_indices=x['bad_indices'],reason=x['reason'],format_valid=True,flagged_pairs=[dict(source=r['ingredients'][i]['project_food_text'],fdc_id=r['ingredients'][i]['nutrition_reference']['fdc_id']) for i in x['bad_indices'] if r['ingredients'][i]['nutrition_reference']]);results[r['recipe_id']]=result;recorded.append(result)
     if not control:atomic(CACHE/(key+'.json'),dict(input_sha256=key,model=MODEL,prompt_sha256=manifest['prompt_sha256'],result=result,receipt=str((out/f'request-{index:04d}.json').relative_to(ROOT))))
    receipt['results']=recorded
   except Exception as e:
    entry.update(status='request_failed_billing_unknown',error_type=type(e).__name__);receipt.update(error_type=type(e).__name__)
   path=out/f'request-{index:04d}.json';atomic(path,receipt);entry['receipt_sha256']=digest(path);atomic(BUDGET,state)
   status=dict(reviewed=len(results),requested=len(recipes),shared_additional_spend_or_reservation_usd=state['reserved_or_spent_usd'],combined_spend_or_reservation_usd=str(base_spend()+Decimal(state['reserved_or_spent_usd'])));atomic(out/'status.json',status);print(json.dumps(status),flush=True)
   if entry['status']=='request_failed_billing_unknown':break
 ordered=[results[r['recipe_id']] for r in recipes if r['recipe_id'] in results];missing=[r['recipe_id'] for r in recipes if r['recipe_id'] not in results];summary=dict(status='completed' if not missing else 'incomplete_budget_or_response',reviewed=len(ordered),requested=len(recipes),passed=sum(x['decision']=='pass' for x in ordered),failed=sum(x['decision']=='fail' for x in ordered),uncertain=sum(x['decision']=='uncertain' for x in ordered),format_errors=len(missing),unreviewed_recipe_ids=missing,method='source_constrained_model_assisted_not_expert_ground_truth',model=MODEL,sample_sha256=digest(sample),shared_additional_spend_or_reservation_usd=budget()['reserved_or_spent_usd'],results=ordered)
 atomic(out/'report.json',summary);return summary
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('--limit',type=int,default=500);p.add_argument('--batch-size',type=int,default=20);p.add_argument('--control-only',action='store_true');a=p.parse_args();run(a.build,a.limit,a.batch_size,a.control_only)
