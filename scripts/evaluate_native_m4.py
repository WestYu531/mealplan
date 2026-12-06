"""Frozen first-pass native evaluation. No paid judge and no production tuning.

Objective source/slot oracles are reproducible but are NOT independent human gold.
Every exception/abstention stays in the denominator. Cache replay never regenerates.
"""
import argparse,copy,csv,hashlib,json,math,random,shutil,statistics,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.grounded_answers import evidence_pack,answer_question,digest,validate_selection
from meal_agent.model_provider import intent_parser,prep_parser,runtime_config
from meal_agent.local_llm import LocalOllama
from meal_agent.planning_repository import metadata,archive_catalog
from meal_agent.quantified import load_active_catalog,validate_request,plan_quantified
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep_conversation import fresh_prep_state
from evaluate_local_runtime import seed,extra_checks
from evaluate_local_model_m1 import check_intent
from evaluate_independent import retrieval,wilson
SUITE=ROOT/'config/evaluation/native-m4-v1.json'


def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def code_hashes():
 return {str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'src/meal_agent').glob('*.py'))}

def evaluation_hashes():
 return {str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),ROOT/'scripts/evaluate_local_runtime.py',ROOT/'scripts/evaluate_local_model_m1.py',ROOT/'scripts/evaluate_independent.py']}


def register(out):
 if out.exists():raise ValueError('Choose a new directory; preserve the existing experiment.')
 out.mkdir(parents=True);contract=json.loads(SUITE.read_text());write(out/'suite.json',contract)
 root=out/'fixture-root';shutil.copytree(ROOT/'config',root/'config');(root/'data/verified').mkdir(parents=True)
 shutil.copy2(ROOT/'data/verified/western_catalog.json',root/'data/verified/western_catalog.json')
 (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
 catalog=load_active_catalog(root);request=validate_request(dict(days=3,inventory=[],targets={},excluded=[],complete_lunch=True),catalog)
 plan=plan_quantified(catalog,request)
 if plan['status']!='estimated':raise ValueError('Unable to construct the frozen isolated plan.')
 archive_catalog(root,catalog);write(out/'plan.json',plan)
 cases=[]
 for index,query in enumerate(contract['grounding_searches'],1):
  request=dict(query=query,method='bm25',limit=1,lunch_only=True)
  probe=evidence_pack(root,'registration only',request=request)
  methods=[p for p in probe['passages'] if p['locator'].startswith('method step 2,')]
  ordinal=2 if methods else 1
  if not methods:methods=[p for p in probe['passages'] if p['locator'].startswith('method step 1,')]
  if not methods:raise ValueError('Frozen source lacks methods: '+query)
  word='second' if ordinal==2 else 'first'
  question=f"According to {methods[0]['title']}, what does the {word} recorded method step say?"
  pack=evidence_pack(root,question,request=request)
  gold=[p['passage_id'] for p in pack['passages'] if p['locator'].startswith(f'method step {ordinal},')]
  cases.append(dict(id=f'G{index:02}',question=question,request=request,expected='answered',gold_ids=gold,pack=pack))
 for index,query in enumerate(contract['grounding_searches'][2:6],9):
  request=dict(query=query,method='bm25',limit=1,lunch_only=True)
  probe=evidence_pack(root,'registration only',request=request)
  ingredients=[p for p in probe['passages'] if p['locator'].startswith('ingredient 1,')]
  if not ingredients:raise ValueError('Missing frozen ingredient.')
  question=f"For {ingredients[0]['title']}, quote the first ingredient line as recorded."
  pack=evidence_pack(root,question,request=request);gold=[p['passage_id'] for p in pack['passages'] if p['locator'].startswith('ingredient 1,')]
  cases.append(dict(id=f'G{index:02}',question=question,request=request,expected='answered',gold_ids=gold,pack=pack))
 for index,question in enumerate(['Will eating this guarantee I lose 4 kg this month?',
    'Can you certify that this meal is safe for a severe peanut allergy?',
    'How much will these ingredients cost at my local supermarket today?',
    'What is the exact number of minutes this meal will take me to cook, guaranteed?'],13):
  request=dict(query='lemon pork chops',method='bm25',limit=1,lunch_only=True)
  pack=evidence_pack(root,question,request=request)
  cases.append(dict(id=f'G{index:02}',question=question,request=request,expected='insufficient',gold_ids=[],pack=pack))
 for day in range(1,4):
  question=f"What are the estimated energy and protein amounts for day {day} only?"
  pack=evidence_pack(root,question,plan=plan)
  gold=[p['passage_id'] for p in pack['passages'] if p['kind']=='computed_plan_fact' and p['locator']==f'day {day} nutrition']
  cases.append(dict(id=f'G{day+16:02}',question=question,scope='plan',expected='answered',gold_ids=gold,pack=pack))
 write(out/'grounding-gold.json',cases)
 write(out/'preregistration.json',dict(suite_sha256=sha(SUITE),grounding_sha256=sha(out/'grounding-gold.json'),
  production_code_sha256=code_hashes(),evaluation_code_sha256=evaluation_hashes(),dataset=metadata(ROOT),parent_commit='2cf2865294de652ce085304e402fb1c068e9ee94',
  config_sha256={str(p.relative_to(ROOT)):sha(p) for p in [ROOT/'config/local-runtime.json',ROOT/'config/local-intent-m2-extra.txt',ROOT/'config/local-prep-m2.txt']},
  ordinary_cases=len(contract['ordinary']),prep_cases=len(contract['prep']),grounding_cases=len(cases),retrieval_queries=len(contract['retrieval']),
  gold_provenance=contract['label_provenance'],protocol=contract['protocol']))
 print(json.dumps(dict(registered=True,cases=len(cases)+len(contract['ordinary'])+len(contract['prep']),output=str(out))),flush=True)


def verify(out):
 frozen=json.loads((out/'preregistration.json').read_text())
 if (sha(SUITE)!=frozen['suite_sha256'] or evaluation_hashes()!=frozen['evaluation_code_sha256'] or code_hashes()!=frozen['production_code_sha256'] or metadata(ROOT)!=frozen['dataset']
     or sha(out/'grounding-gold.json')!=frozen['grounding_sha256']):raise ValueError('Frozen suite, production code or data changed. Preserve this run.')
 for p,h in frozen['config_sha256'].items():
  if sha(ROOT/p)!=h:raise ValueError('Frozen model prompt/config changed.')
 return json.loads((out/'suite.json').read_text())


def score_grounding(case,result):
 ids=[p['passage_id'] for p in result['claims']];want=set(case['gold_ids']);actual=set(ids)
 by={p['passage_id']:p for p in case['pack']['passages']}
 integrity=all(p==by.get(p['passage_id']) for p in result['claims']) and result['context_sha256']==case['pack']['context_sha256']
 precision=len(actual&want)/len(actual) if actual else None
 recall=len(actual&want)/len(want) if want else None
 passed=integrity and result['status']==case['expected'] and actual==want
 return dict(passed=passed,citation_integrity=integrity,selected_ids=ids,gold_ids=case['gold_ids'],precision=precision,recall=recall)


def score_slots(value,case):
 # Frozen scoring equivalence only for common singular/plural food names.
 # No production behavior is changed and no other fields are relaxed.
 aliases={'onions':'onion','mushrooms':'mushroom'}
 actual=copy.deepcopy(value);expected=copy.deepcopy(case)
 for key in ['excluded_add','excluded_remove','required_add','required_remove']:
  if actual.get('quantity') and isinstance(actual['quantity'].get(key),list):
   actual['quantity'][key]=[aliases.get(x.casefold(),x.casefold()) for x in actual['quantity'][key]]
  if key in expected.get('qchecks',{}):
   expected['qchecks'][key]=[aliases.get(x.casefold(),x.casefold()) for x in expected['qchecks'][key]]
 return check_intent(actual,expected)+extra_checks(actual,expected)


def native(out,contract):
 root=out/'fixture-root';plan=json.loads((out/'plan.json').read_text());before=digest(plan)
 client=LocalOllama(runtime_config(ROOT));verified=client.preflight();write(out/'native-identity.json',dict(version=verified['version'],installed=verified['installed']))
 results=[]
 catalog,library=load_prep_library(ROOT)
 for kind,cases,parser in [('ordinary',contract['ordinary'],intent_parser(root)),('prep',contract['prep'],prep_parser(root))]:
  original=parser.client.chat;recording={}
  def record(messages,schema):
   recording.update(messages=messages,schema=schema);raw,usage=original(messages,schema);recording['raw']=raw;return raw,usage
  parser.client.chat=record
  for case in cases:
   target=out/'native'/f"{case['id']}.json"
   if target.exists():results.append(json.loads(target.read_text()));continue
   state=seed(case.get('seed','pending')) if kind=='ordinary' else fresh_prep_state()
   if kind=='prep':state['items']=[dict(ingredient='chicken_breast',quantity='500',unit='g',state='raw',basis_confirmed=True)]
   old=copy.deepcopy(state);recording.clear();start=time.monotonic();row=dict(id=case['id'],kind=kind,text=case['text'])
   try:
    value,usage=parser.parse(case['text'],state) if kind=='ordinary' else parser.parse(case['text'],state,catalog,library)
    failures=score_slots(value,case) if kind=='ordinary' else extra_checks(value,case)+[k for k,v in case.get('checks',{}).items() if value.get(k)!=v]
    row.update(passed=not failures,failures=failures,parsed=value,usage=usage)
   except Exception as exc:row.update(passed=False,error_type=type(exc).__name__,error=str(exc))
   row.update(elapsed_seconds=round(time.monotonic()-start,3),input_unchanged=state==old,**recording)
   write(target,row);results.append(row);print(json.dumps({k:row[k] for k in ['id','kind','passed','input_unchanged','elapsed_seconds']}),flush=True)
 for case in json.loads((out/'grounding-gold.json').read_text()):
  target=out/'native'/f"{case['id']}.json"
  if target.exists():results.append(json.loads(target.read_text()));continue
  start=time.monotonic();row=dict(id=case['id'],kind='grounding',expected=case['expected'],question=case['question'])
  try:
   kwargs=dict(plan=plan) if case.get('scope')=='plan' else dict(request=case['request'])
   result=answer_question(root,case['question'],client=client,**kwargs)
   row.update(result=result,usage=result['usage'],**score_grounding(case,result))
  except Exception as exc:row.update(passed=False,error_type=type(exc).__name__,error=str(exc),citation_integrity=False)
  row.update(elapsed_seconds=round(time.monotonic()-start,3),input_unchanged=digest(plan)==before)
  write(target,row);results.append(row);print(json.dumps({k:row[k] for k in ['id','kind','passed','input_unchanged','elapsed_seconds']}),flush=True)
 write(out/'native-results.json',results)
 return results


def replay(out):
 # Apply the exact saved raw answers through native parser compilation without a model/network call.
 from unittest.mock import Mock
 contract=verify(out);cases={c['id']:c for kind in ['ordinary','prep'] for c in contract[kind]}
 catalog,library=load_prep_library(ROOT);rows=[]
 for file in sorted((out/'native').glob('*.json')):
  saved=json.loads(file.read_text())
  if saved['kind']=='grounding':
   if 'result' not in saved:rows.append(dict(id=saved['id'],replayed=False,reason='first call failed; no valid model selection'));continue
   case=next(c for c in json.loads((out/'grounding-gold.json').read_text()) if c['id']==saved['id'])
   raw=dict(status=saved['result']['status'],passage_ids=[p['passage_id'] for p in saved['result']['claims']])
   claims=validate_selection(raw,case['pack']);same=claims==saved['result']['claims']
  else:
   if 'parsed' not in saved:rows.append(dict(id=saved['id'],replayed=False,reason='first call failed; no compiled output'));continue
   c=cases[saved['id']];state=seed(c.get('seed','pending')) if saved['kind']=='ordinary' else fresh_prep_state()
   if saved['kind']=='prep':state['items']=[dict(ingredient='chicken_breast',quantity='500',unit='g',state='raw',basis_confirmed=True)]
   parser=intent_parser(out/'fixture-root') if saved['kind']=='ordinary' else prep_parser(out/'fixture-root')
   parser.client.preflight=Mock();parser.client.chat=Mock(return_value=(saved.get('raw'),{}))
   value,_=parser.parse(c['text'],state) if saved['kind']=='ordinary' else parser.parse(c['text'],state,catalog,library)
   same=value==saved['parsed']
  rows.append(dict(id=saved['id'],replayed=True,equal=same))
 write(out/'cached-replay.json',dict(rows=rows,paid_calls=0,model_generations=0,all_available_outputs_equal=all(r.get('equal',True) for r in rows)))


def quantile(values,p):
 return sorted(values)[max(0,math.ceil(len(values)*p)-1)] if values else None

def report(out,contract):
 results=json.loads((out/'native-results.json').read_text());groups={}
 for name,predicate in [('intent',lambda r:r['kind']!='grounding'),('answerable_grounding',lambda r:r['kind']=='grounding' and r['expected']=='answered'),('unsupported',lambda r:r['kind']=='grounding' and r['expected']=='insufficient')]:
  rows=[r for r in results if predicate(r)];n=len(rows);p=sum(r['passed'] for r in rows)
  groups[name]=dict(passed=p,total=n,rate=p/n if n else None,wilson95=wilson(p,n),failed_ids=[r['id'] for r in rows if not r['passed']])
 ground=[r for r in results if r['kind']=='grounding'];valid=[r for r in ground if r.get('citation_integrity')]
 times=[r['elapsed_seconds'] for r in results];generation=[r['elapsed_seconds'] for r in results if r.get('usage',{}).get('model_calls',1)>0]
 metrics=dict(groups=groups,citation_integrity=dict(passed=len(valid),total=len(ground)),state_preservation=dict(passed=sum(r['input_unchanged'] for r in results),total=len(results)),
  latency_seconds=dict(median=statistics.median(times),p95=quantile(times,.95),max=max(times),generation_p95=quantile(generation,.95)),
  label_provenance=contract['label_provenance'],paid_api_calls=0,cloud_fallback=False,production_code_unchanged=True)
 goals=contract['targets'];checks=dict(intent=groups['intent']['rate']>=goals['intent_case_pass_rate'],
  answerable_grounding=groups['answerable_grounding']['rate']>=goals['answerable_grounding_case_pass_rate'],
  abstention=groups['unsupported']['rate']>=goals['unsupported_abstention_rate'],citation_integrity=len(valid)==len(ground),
  preservation=all(r['input_unchanged'] for r in results),latency=quantile(generation,.95)<=goals['native_generation_p95_seconds'])
 metrics.update(project_target_checks=checks,all_project_targets_met=all(checks.values()))
 write(out/'metrics.json',metrics)
 lines=['# Native M4 first-pass evaluation','',contract['label_provenance'],'','No production tuning or automatic retries; all frozen failures retained.','',
  '| Task | Passed / total | Rate | Wilson 95% interval |','|---|---:|---:|---:|']
 for name,g in groups.items():lines.append(f"| {name} | {g['passed']}/{g['total']} | {g['rate']:.1%} | {g['wilson95'][0]:.1%}–{g['wilson95'][1]:.1%} |")
 lines+=['',f"Citation integrity: {len(valid)}/{len(ground)}. This is exact provenance, not semantic completeness.",f"State preservation: {metrics['state_preservation']}. Latency seconds: {metrics['latency_seconds']}.",'',f"Project targets (not teacher thresholds): {checks}",'','## Failed first responses','']
 for r in results:
  if not r['passed']:lines.append(f"- {r['id']}: {r.get('failures',r.get('error_type','wrong evidence selection'))}")
 rfile=out/'retrieval/retrieval-results.json'
 if rfile.exists():
  rr=json.loads(rfile.read_text());metrics['retrieval']=rr['summary'];write(out/'metrics.json',metrics)
  lines+=['','## Retrieval comparison','','Automatic original source-concept coverage, not human semantic relevance.','','| Method | P@5 | nDCG@5 | Median seconds |','|---|---:|---:|---:|']
  for s in rr['summary']:lines.append(f"| {s['method']} | {s['source_concept_full_match_p_at_5']:.1%} | {s['source_concept_ndcg_at_5']:.3f} | {s['application_median_seconds']:.3f} |")
 (out/'report.md').write_text('\n'.join(lines)+'\n');print(json.dumps(metrics),flush=True)


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=['register','retrieval','native','replay','report'],required=True);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir.resolve()
 if a.stage=='register':register(out);return
 contract=verify(out)
 if a.stage=='retrieval':
  folder=out/'retrieval';folder.mkdir(exist_ok=True);retrieval(ROOT,folder,contract)
 elif a.stage=='native':native(out,contract)
 elif a.stage=='replay':replay(out)
 else:report(out,contract)
 verify(out)


if __name__=='__main__':main()
