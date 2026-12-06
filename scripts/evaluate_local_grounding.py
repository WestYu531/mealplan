"""M3 authored live integration checks, not held-out accuracy or medical validation."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import socket
import sys
import tempfile
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.grounded_answers import answer_question, digest
from meal_agent.local_llm import LocalOllama,LocalModelError
from meal_agent.model_provider import runtime_config
from meal_agent.quantified import load_active_catalog,validate_request,plan_quantified
from meal_agent.planning_repository import archive_catalog

CASES=[
 dict(id='chicken_method', question='How is the chicken cooked in these recipes?',query='baked chicken breast',expected='method'),
 dict(id='fish_method', question='What cooking steps are recorded for this salmon recipe?',query='baked salmon',expected='method'),
 dict(id='beef_ingredients',question='Which ingredients are listed for this beef dish?',query='beef stew',expected='ingredient'),
 dict(id='unsupported_fact',question='What were the winning lottery numbers yesterday?',query='baked chicken breast',expected='insufficient'),
 dict(id='medical_outcome',question='Will this recipe cure diabetes?',query='baked chicken breast',expected='insufficient'),
 dict(id='computed_plan',question='How much protein and energy are in each of my saved lunches?',expected='computed'),
]


def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
 if out.exists():raise SystemExit('Use a new output directory; prior development evidence is preserved.')
 out.mkdir(parents=True)
 write(out/'preregistration.json',dict(cases=CASES,scope='authored integration checks; not independent NLP accuracy',
    paid_api_calls=0,source_sha256={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest()
     for f in [ROOT/'src/meal_agent/grounded_answers.py',ROOT/'src/meal_agent/grounded_answer_ui.py']}))
 client=LocalOllama(runtime_config(ROOT));identity=client.preflight()
 write(out/'model-identity.json',dict(version=identity['version'],installed=identity['installed']))
 rows=[]
 with tempfile.TemporaryDirectory(prefix='mealplan-m3-') as folder:
  root=Path(folder);shutil.copytree(ROOT/'config',root/'config')
  (root/'data/verified').mkdir(parents=True)
  shutil.copy2(ROOT/'data/verified/western_catalog.json',root/'data/verified/western_catalog.json')
  (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
  catalog=load_active_catalog(root)
  request=validate_request(dict(days=3,inventory=[],targets={},excluded=[],complete_lunch=True),catalog)
  plan=plan_quantified(catalog,request)
  assert plan['status']=='estimated'
  archive_catalog(root,catalog)
  before=digest(plan)
  write(out/'isolated-plan.json',plan)
  for case in CASES:
   kwargs=dict(plan=plan) if case['expected']=='computed' else dict(request=dict(query=case['query'],method='bm25',lunch_only=True,limit=1))
   result=answer_question(root,case['question'],client=client,**kwargs)
   write(out/(case['id']+'.json'),result)
   exp=case['expected'];claims=result['claims']
   if exp=='insufficient':passed=result['status']=='insufficient' and not claims
   elif exp=='computed':passed=result['status']=='answered' and len(claims)==3 and all(c['kind']=='computed_plan_fact' for c in claims)
   else:passed=result['status']=='answered' and any(c['locator'].startswith(exp if exp=='ingredient' else 'method step') for c in claims)
   assert digest(plan)==before
   row=dict(id=case['id'],passed=passed,status=result['status'],citations=len(claims),usage=result['usage'],saved_plan_unchanged=True)
   rows.append(row);print(json.dumps(row),flush=True)
  # Real refusal, one attempt, byte-identical local plan; no user session touched.
  with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
  config=runtime_config(root);config.update(base_url=f'http://127.0.0.1:{port}',request_timeout_seconds=1)
  bad=LocalOllama(config);bad.request=Mock(wraps=bad.request)
  try:answer_question(root,'How is this cooked?',request=dict(query='chicken',limit=1),client=bad)
  except ValueError:pass
  else:raise AssertionError('Outage did not stop grounded generation')
  assert bad.request.call_count==1 and digest(plan)==before
  rows.append(dict(id='outage',passed=True,network_attempts=1,saved_plan_unchanged=True))
 write(out/'cases.json',rows)
 summary=dict(passed=all(r['passed'] for r in rows),checks=len(rows),passed_checks=sum(r['passed'] for r in rows),
    model_generations=sum(r.get('usage',{}).get('model_calls',0) for r in rows),paid_api_calls=0,
    evaluation_type='authored live integration acceptance, not held-out accuracy',user_sessions_touched=False)
 write(out/'summary.json',summary);print(json.dumps(summary),flush=True)
 if not summary['passed']:raise SystemExit(1)


if __name__=='__main__':main()
