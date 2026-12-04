"""Run a prepared, cached annotation job under an explicit Google quota budget.

No proposals are promoted to recipe/nutrient facts. Dry-run is the default.
Each request reserves a conservative token-cost bound before submission; failed
or interrupted calls retain that reservation rather than silently overspend.
"""
import argparse,hashlib,json,os,sys
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from datetime import date,datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from audit_recipenlg import digest

def cost(prompt,output,price):return (prompt*price['input_usd_per_million']+output*price['output_usd_per_million_including_thinking'])/1e6

def validate_reply(data,cases,catalog):
 if not isinstance(data,list) or len(data)!=len(cases):raise ValueError('Incomplete model result set')
 expected={c['case_id']:c for c in cases}
 if {r.get('case_id') for r in data}!=set(expected):raise ValueError('Case IDs differ from the submitted batch')
 rejected=[];validated=[]
 for item in data:
  r=dict(item);c=expected[r['case_id']];reason=None
  allowed={'case_id','fdc_id','portion_id','status','canonical_food','assumptions','reason'}
  if set(r)-allowed:reason='unexpected_fields_or_invented_values'
  elif type(r.get('case_id')) is not int:reason='case_id_must_be_integer'
  elif not isinstance(r.get('assumptions'),list) or any(not isinstance(x,str) for x in r.get('assumptions',[])):reason='invalid_assumptions'
  if reason:
   r.update(structural_validation='rejected',rejection_reason=reason,semantic_approval='pending',recipe_qualification_granted=False);rejected.append(r);continue
  if r.get('status') not in {'exact_reference','declared_default','unresolved'}:reason='invalid_status'
  elif r['status']=='unresolved':
   if r.get('fdc_id') is not None or r.get('portion_id') is not None:reason='unresolved_case_must_not_supply_ids'
  elif r.get('fdc_id') not in c['candidate_ids']:reason='reference_id_outside_source_candidates'
  else:
   f=catalog[r['fdc_id']];pids={p['id'] for p in f['portions']}
   if r.get('portion_id') is not None and r['portion_id'] not in pids:reason='portion_id_outside_selected_source_food'
   elif c['kind']=='mass' and r.get('portion_id') is not None:reason='direct_mass_must_not_invent_an_item_conversion'
   elif c['kind'] in {'volume','count','count_or_unit_unspecified'} and r.get('portion_id') not in pids:reason='no_supported_food_specific_portion'
   elif r['status']=='declared_default' and not r.get('assumptions'):reason='default_assumptions_missing'
  r['structural_validation']='rejected' if reason else 'passed'
  r['rejection_reason']=reason;r['semantic_approval']='pending';r['recipe_qualification_granted']=False
  (rejected if reason else validated).append(r)
 return validated,rejected

def run(folder,budget=None,execute=False,workers=4):
 report=json.loads((folder/'report.json').read_text());inp=folder/'job-input.json';prompt_path=folder/'prompt.txt'
 if digest(inp)!=report['input_file_sha256'] or digest(prompt_path)!=report['prompt_sha256']:raise ValueError('Prepared input or prompt has changed')
 job=json.loads(inp.read_text());cases=job['cases'];catalog={f['fdc_id']:f for f in job['catalog']};price=report['price_reference'];prompt=prompt_path.read_text()
 if not execute:
  print(json.dumps({'mode':'dry_run_no_model_calls','prepared_cases':len(cases),'food_keys':report['food_expression_keys'],'pilot_based_price_estimate':report['pilot_extrapolation_not_guarantee'],'explicit_budget_required_before_execute':True,'newly_qualified_recipes':0},indent=2));return
 if budget is None or budget<=0:raise ValueError('Supply a positive --budget-usd before making billable model requests')
 if date.today().isoformat()>price['valid_until']:raise ValueError('Recorded pricing has expired; verify pricing before a paid run')
 out=folder/'annotation-results';out.mkdir(exist_ok=True);statepath=out/'state.json'
 state=json.loads(statepath.read_text()) if statepath.exists() else {'schema_version':'budgeted-annotation-execution-1','job_input_sha256':digest(inp),'prompt_sha256':digest(prompt_path),'runner_sha256':digest(Path(__file__)),'charged_or_reserved_usd_estimate':0.0,'completed_case_ids':[],'batches':[],'approved_mappings':0,'newly_qualified_recipes':0}
 if state['job_input_sha256']!=digest(inp) or state['prompt_sha256']!=digest(prompt_path):raise ValueError('Existing checkpoint belongs to another input')
 if state.get('runner_sha256')!=digest(Path(__file__)):raise ValueError('Runner changed since checkpoint; review before resuming')
 if any(b['status']=='reserved' for b in state['batches']):raise ValueError('An earlier request has unknown billing/completion status. Inspect its reservation before resuming; it will not be silently retried.')
 state['budget_usd']=budget
 def save():statepath.write_text(json.dumps(state,indent=2)+'\n')
 from dotenv import load_dotenv
 import google.auth
 from google import genai
 from google.genai import types
 load_dotenv(ROOT/'.env',override=False);credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform']);completed=set(state['completed_case_ids']);pending=[c for c in cases if c['case_id'] not in completed]
 if workers<1 or workers>8:raise ValueError('Use 1–8 workers')
 batches=[pending[i:i+12] for i in range(0,len(pending),12)];next_batch=0;budget_stopped=False;failed=0
 def submit_batch(pool,client,batch):
  nonlocal budget_stopped
  ids={fid for c in batch for fid in c['candidate_ids']};text=prompt+'\n'+json.dumps({'cases':batch,'catalog':[catalog[fid] for fid in sorted(ids)]},ensure_ascii=False);maxout=8192
  reserved=cost(len(text.encode('utf-8'))+1024,maxout,price)
  if state['charged_or_reserved_usd_estimate']+reserved>budget:budget_stopped=True;return None
  index=len(state['batches']);entry={'batch_index':index,'case_ids':[c['case_id'] for c in batch],'request_sha256':hashlib.sha256(text.encode()).hexdigest(),'status':'reserved','reserved_usd':reserved,'started_utc':datetime.now(timezone.utc).isoformat()};state['batches'].append(entry);state['charged_or_reserved_usd_estimate']+=reserved;save()
  future=pool.submit(client.models.generate_content,model=report['model'],contents=text,config=types.GenerateContentConfig(temperature=0,max_output_tokens=maxout,response_mime_type='application/json',thinking_config=types.ThinkingConfig(thinking_level='LOW')))
  return future,entry,batch
 with genai.Client(vertexai=True,project=os.environ['GOOGLE_CLOUD_PROJECT'],location=os.getenv('GOOGLE_CLOUD_LOCATION','global'),credentials=credentials,http_options=types.HttpOptions(api_version='v1',timeout=60000,retry_options=types.HttpRetryOptions(attempts=1))) as client,ThreadPoolExecutor(max_workers=workers) as pool:
  active={}
  while next_batch<len(batches) or active:
   while not budget_stopped and next_batch<len(batches) and len(active)<workers:
    submitted=submit_batch(pool,client,batches[next_batch])
    if submitted is None:break
    future,entry,batch=submitted;active[future]=(entry,batch);next_batch+=1
   if not active:break
   done,_=wait(active,return_when=FIRST_COMPLETED)
   for future in done:
    entry,batch=active.pop(future);index=entry['batch_index']
    try:response=future.result()
    except Exception as e:
     failed+=1;entry.update(status='request_failed_billing_unknown',error_type=type(e).__name__,api_code=getattr(e,'code',None));save()
     if failed>=3:budget_stopped=True
     print(json.dumps({'failed_requests':failed,'completed_cases':len(completed),'cost_or_reservations_usd':round(state['charged_or_reserved_usd_estimate'],4)}),flush=True);continue
    u=response.usage_metadata;prompt_tokens=u.prompt_token_count or 0;output_tokens=max(0,(u.total_token_count or 0)-prompt_tokens);actual=cost(prompt_tokens,output_tokens,price);raw=response.text or '';record={'batch_index':index,'model_version':getattr(response,'model_version',None),'usage':u.model_dump(mode='json'),'response_text':raw,'list_price_estimate_usd':actual}
    try:valid,rejected=validate_reply(json.loads(raw),batch,catalog);record.update(validated_proposals=valid,rejected_proposals=rejected,status='recorded_not_approved')
    except Exception as e:record.update(status='response_needs_review',error=type(e).__name__)
    path=out/f'batch-{index:05d}.json';path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');entry.update(status=record['status'],response_sha256=digest(path),actual_list_price_estimate_usd=actual);state['charged_or_reserved_usd_estimate']+=actual-entry['reserved_usd'];completed.update(c['case_id'] for c in batch);state['completed_case_ids']=sorted(completed);save()
    if len(completed)%120==0 or len(completed)==len(cases):print(json.dumps({'completed_cases':len(completed),'cost_estimate_usd':round(state['charged_or_reserved_usd_estimate'],4)}),flush=True)
 state.update(status='annotation_pass_complete_not_qualified' if len(completed)==len(cases) else 'budget_or_request_limit_reached',remaining_cases=len(cases)-len(completed));save();print(json.dumps({'status':state['status'],'cases':len(completed),'cost_estimate_usd':state['charged_or_reserved_usd_estimate'],'newly_qualified_recipes':0}),flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);p.add_argument('--execute',action='store_true');p.add_argument('--budget-usd',type=float);p.add_argument('--workers',type=int,default=4);a=p.parse_args();run(a.folder,a.budget_usd,a.execute,a.workers)
