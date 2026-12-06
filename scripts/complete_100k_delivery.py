"""Continue frozen local annotation, compile, validate, review and rebuild a 100k delivery.

Cloud sample review uses the shared approved budget. No git writes or active application catalog changes. Never emits
completion unless the 100k package has a byte-identical source reconstruction.
"""
import argparse,json,os,signal,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from run_local_food_completion import atomic,sha
BASE=ROOT/'data/processed/m5-data';PYTHON=ROOT/'.venv-langgraph/bin/python';LOCAL=ROOT/'.venv-data-local/bin/python'
def alive(pid,needle=None):
 try:
  p=subprocess.run(['ps','-p',str(pid),'-o','stat=','-o','command='],capture_output=True,text=True);return p.returncode==0 and not p.stdout.strip().startswith('Z') and (needle is None or needle in p.stdout)
 except Exception:return False

def worker():
 ptr=json.loads((BASE/'latest-local-food-job.json').read_text());folder=ROOT/ptr['path'];s=json.loads((folder/'status.json').read_text()) if (folder/'status.json').exists() else {};runner=json.loads((BASE/'local-food-runner.json').read_text()) if (BASE/'local-food-runner.json').exists() else {};return folder,s,runner

def start_worker(folder):
 log=BASE/'compact-local-food-completion.log';p=subprocess.Popen([str(LOCAL),str(ROOT/'scripts/run_compact_local_food_completion.py'),'--resume',str(folder)],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log.open('ab'),stderr=subprocess.STDOUT,start_new_session=True);atomic(BASE/'local-food-runner.json',dict(pid=p.pid,log=str(log),paid_api_calls=0));return p.pid

def command(args,log):
 with log.open('ab') as f:p=subprocess.Popen([str(x) for x in args],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
 while p.poll() is None:time.sleep(5)
 if p.returncode:raise RuntimeError('Command failed; inspect '+str(log))

def run(minimum_buffer=100000,initial_build=None,compiled_food_cases=None):
 statefile=BASE/'100k-delivery-pipeline-state.json';lock=BASE/'100k-delivery-pipeline.lock'
 if lock.exists() and alive(int(lock.read_text().strip()),'complete_100k_delivery.py'):raise RuntimeError('A delivery pipeline is already running')
 lock.write_text(str(os.getpid()));exclusions={'recipe_ids':[],'food_pairs':[]};last_annotations=-1;cycles=0;output=ROOT/'data/delivery/mealplan-100k-v1'
 def status(phase,**kw):
  s=dict(status=phase,target_source_recipes=100000,pid=os.getpid(),paid_api_calls_by_pipeline=len(json.loads((BASE/'semantic-review-budget.json').read_text()).get('requests',[])) if (BASE/'semantic-review-budget.json').exists() else 0,updated_at=datetime.now(timezone.utc).isoformat(),**kw);atomic(statefile,s);print(json.dumps(s),flush=True)
 try:
  existing=json.loads((BASE/'delivery-compiler-runner.json').read_text()) if (BASE/'delivery-compiler-runner.json').exists() else {}
  while existing.get('pid') and alive(existing['pid'],'compile_planning_delivery.py'):
   status('waiting_for_existing_compiler',compiler_pid=existing['pid']);time.sleep(30)
  while True:
   folder,s,runner=worker();count=s.get('completed',0);finished=s.get('status')=='annotation_complete_not_recipe_release'
   if last_annotations>=0 and not finished and count-last_annotations<500:
    if not alive(runner.get('pid',0),'run_compact_local_food_completion.py'):start_worker(folder)
    status('annotating_remaining_food_keys',completed_food_cases=count,accepted_food_keys=s.get('accepted_food_keys',0),previous_build_food_cases=last_annotations);time.sleep(30);continue
   if not finished and not alive(runner.get('pid',0),'run_compact_local_food_completion.py'):start_worker(folder)
   cycles+=1
   if initial_build is not None:
    build=initial_build;count=compiled_food_cases if compiled_food_cases is not None else count;initial_build=None
   else:
    status('compiling_whole_recipes',cycle=cycles,completed_food_cases=count)
    command([PYTHON,ROOT/'scripts/compile_planning_delivery.py'],BASE/f'pipeline-compile-{cycles:03d}.log');build=ROOT/json.loads((BASE/'latest-delivery-build.json').read_text())['path']
   last_annotations=count;report=json.loads((build/'report.json').read_text());available=report['counts']['whole_recipe_candidates_written']
   if not report.get('implementation_unchanged_during_run'):raise RuntimeError('Implementation changed while compiler was running; preserve candidate and rebuild with a frozen implementation')
   status('compiled_candidates',whole_recipe_candidates=available,build=str(build),completed_food_cases=count)
   if available<minimum_buffer:
    if finished:status('incomplete_annotation_exhausted',whole_recipe_candidates=available,missing_to_target=max(0,100000-available));return
    continue
   # Stop only our local annotation worker so the semantic review has the GPU.
   folder,s,runner=worker()
   if alive(runner.get('pid',0),'run_compact_local_food_completion.py'):
    os.kill(runner['pid'],signal.SIGTERM)
    while alive(runner['pid'],'run_compact_local_food_completion.py'):time.sleep(1)
   for attempt in range(8):
    ex=build/f'review-exclusions-{attempt:02d}.json';atomic(ex,exclusions)
    command([PYTHON,ROOT/'scripts/select_planning_delivery.py',build,'--exclusions',ex],BASE/'pipeline-selection.log')
    import hashlib
    selection=build/('selection-'+hashlib.sha256(json.dumps(exclusions,sort_keys=True).encode()).hexdigest()[:12]);sr=json.loads((selection/'report.json').read_text())
    if not sr['target_met']:break
    status('validating_100000_selected_recipes',selection=str(selection),attempt=attempt)
    command([PYTHON,ROOT/'scripts/validate_planning_delivery.py',selection],BASE/'pipeline-validation.log');v=json.loads((selection/'independent-validation.json').read_text())
    if v['status']!='passed_structural_checks':raise RuntimeError('Independent structural validation failed: '+json.dumps(v['errors']))
    status('reviewing_semantic_sample',selection=str(selection),sample_size=300)
    command([PYTHON,ROOT/'scripts/review_delivery_sample_google.py',selection,'--limit','300'],BASE/'pipeline-semantic-review.log');review=json.loads((selection/'semantic-review/report.json').read_text())
    if review.get('format_errors'):raise RuntimeError('Semantic sample review incomplete or invalid under the shared budget; do not exclude recipes for infrastructure errors')
    bad=[r for r in review['results'] if r['decision']!='pass']
    if not bad:
     status('packaging_100000_recipes',selection=str(selection));command([PYTHON,ROOT/'scripts/package_planning_delivery.py',selection,output],BASE/'pipeline-package.log')
     status('checking_source_reconstruction',output=str(output));raw=ROOT/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv';rebuilt=output/'reproduction-check.jsonl.gz'
     command([PYTHON,output/'rebuild.py','--package',output,'--source',raw,'--output',rebuilt],output/'reproduction-check.log')
     m=json.loads((output/'manifest.json').read_text());assert sha(rebuilt)==m['files_sha256']['recipes.jsonl.gz'];m.update(status='complete_100000_source_recipes_reproduction_passed',reproduction_byte_identical=True,files_sha256={str(p.relative_to(output)):sha(p) for p in output.rglob('*') if p.is_file() and p.name!='manifest.json'});atomic(output/'manifest.json',m)
     status('complete',delivered_source_recipes=100000,output=str(output),reproduction_byte_identical=True);return
    for r in bad:
     exclusions['recipe_ids'].append(r['recipe_id'])
     for p in r['flagged_pairs']:exclusions['food_pairs'].append([p['source'],p['fdc_id']])
    exclusions['recipe_ids']=sorted(set(exclusions['recipe_ids']));exclusions['food_pairs']=[list(x) for x in sorted(set(tuple(x) for x in exclusions['food_pairs']))]
    atomic(BASE/'100k-semantic-exclusions.json',exclusions);status('removing_flagged_mapping_pairs',flagged_sample_recipes=len(bad),excluded_pairs=len(exclusions['food_pairs']))
   folder,s,runner=worker()
   if s.get('status')=='annotation_complete_not_recipe_release':status('incomplete_quality_gate',last_build=str(build),whole_recipe_candidates=available);return
   if not alive(runner.get('pid',0),'run_compact_local_food_completion.py'):start_worker(folder)
 except Exception as e:
  status('failed_not_delivered',error=str(e));raise
 finally:
  if lock.exists() and lock.read_text().strip()==str(os.getpid()):lock.unlink()
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--minimum-buffer',type=int,default=100000);p.add_argument('--initial-build',type=Path);p.add_argument('--compiled-food-cases',type=int);a=p.parse_args();run(a.minimum_buffer,a.initial_build,a.compiled_food_cases)
