"""One entry point for a checksum-pinned raw-to-candidate-data reproduction.

The workspace starts without processed data. Source caches may be reused after
full hash checks. Production catalogs and application credentials are not copied.
"""
import argparse,hashlib,importlib.metadata,json,os,platform,shutil,subprocess,sys,tempfile,urllib.request
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from download_recipenlg import digest

def policy():return json.loads((ROOT/'config/data_reproduction_v1.json').read_text())
def steps(p):
 o=p['outputs'];args=lambda name,*extra:[name,*extra]
 return [
 ('foodcom',args('prepare_corpus.py','--input','data/raw/diet-data-check/recipes.parquet','--output-dir',o['foodcom'])),
 ('allrecipes_candidates',args('audit_main_ingredient_candidates.py','--output-dir',o['allrecipes_candidates'])),
 ('audit',args('audit_recipenlg.py','--output-dir',o['audit'])),
 ('historical_prior',args('rebuild_historical_prior_candidates.py','--allrecipes-details',o['allrecipes_candidates']+'/per-recipe.jsonl','--output',o['audit']+'/prior-candidate-evidence.json')),
 ('validate_audit',args('validate_recipenlg_audit.py',o['audit'])),
 ('recovery',args('recover_recipe_evidence.py','--output-dir',o['recovery'])),
 ('validate_recovery',args('validate_recipe_recovery.py',o['recovery'])),
 ('batches',args('build_recipe_batch_candidates.py','--output-dir',o['batches'])),
 ('validate_batches',args('validate_recipe_batches.py',o['batches'])),
 ('count_table',args('build_count_standards.py')),
 ('count',args('apply_count_standards.py','--output-dir',o['count'])),
 ('validate_count',args('validate_count_standards.py',o['count'])),
 ('volume_table',args('build_volume_standards.py')),
 ('volume',args('apply_volume_standards.py','--output-dir',o['volume'])),
 ('validate_volume',args('validate_volume_standards.py',o['volume'])),
 ('cohort',args('reconcile_candidate_cohorts.py','--output-dir',o['cohort']))]

def verified(path,item):return path.is_file() and path.stat().st_size==item['bytes'] and digest(path)==item['sha256']
def preflight(p):
 issues=[];inputs=[]
 for item in p['inputs']:
  path=ROOT/item['path'];ok=verified(path,item);inputs.append({'id':item['id'],'path':item['path'],'verified':ok,'download_available':bool(item.get('url'))})
  if not ok:issues.append('Missing or mismatched source: '+item['id'])
 if '.'.join(platform.python_version_tuple()[:2])!=p['python']:issues.append('Use Python '+p['python'])
 for name,v in p['dependency_versions'].items():
  try:actual=importlib.metadata.version(name)
  except importlib.metadata.PackageNotFoundError:actual=None
  if actual!=v:issues.append(f'{name}: expected {v}, installed {actual}')
 return {'inputs':inputs,'issues':issues,'ready':not issues,'source_bytes_total':sum(x['bytes'] for x in p['inputs'])}

def download(item,target,workspace):
 if not item.get('url'):raise ValueError('Obtain '+item['path']+' manually from '+item['manual_source_page']+'; automatic account/login access is not attempted.')
 if target.exists():raise ValueError('Mismatched cached input was not overwritten: '+str(target))
 if item['id']=='recipenlg':
  sys.path.insert(0,str(workspace/'scripts'))
  from download_recipenlg import obtain
  obtain(root=workspace);return
 target.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(dir=target.parent,delete=False,suffix='.partial') as f:
  temporary=Path(f.name);n=0
  try:
   with urllib.request.urlopen(urllib.request.Request(item['url'],headers={'User-Agent':'MealPlanCourseReproduction/1.0'}),timeout=60) as response:
    while b:=response.read(1024*1024):
     n+=len(b)
     if n>item['bytes']:raise ValueError('Download exceeds pinned size')
     f.write(b)
   f.close()
   if not verified(temporary,item):raise ValueError('Downloaded source checksum/size differs from release')
   temporary.replace(target)
  finally:
   if temporary.exists():temporary.unlink()

def run(p,folder,allow_download=False):
 if folder.exists() or (ROOT/'data/processed/m5-data').resolve() not in folder.resolve().parents:raise ValueError('Choose a NEW folder under data/processed/m5-data')
 environment=preflight(p)
 # A source may be absent when explicitly downloading; environment requirements remain strict.
 package_issues=[x for x in environment['issues'] if not x.startswith('Missing or mismatched source:')]
 if package_issues:raise ValueError('; '.join(package_issues))
 if not allow_download and not environment['ready']:raise ValueError('; '.join(environment['issues']))
 for item in p['inputs']:
  if not verified(ROOT/item['path'],item) and not item.get('url'):raise ValueError('Manual source required: '+item['path']+' from '+item['manual_source_page'])
 folder.mkdir(parents=True);w=folder/'workspace';w.mkdir();logs=folder/'logs';logs.mkdir()
 for name in ['src','scripts','config']:
  shutil.copytree(ROOT/name,w/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 # Audits only hash these fixtures to prove they do not activate/modify catalogs.
 # They are intentionally not copied from ignored local product data.
 for name in ['western_catalog.json','meal_prep_library.json']:
  f=w/'data/verified'/name;f.parent.mkdir(parents=True,exist_ok=True)
  f.write_text('{"reproduction_protection_fixture":true,"not_a_planning_catalog":true}\n')
 files={str(f.relative_to(w)):digest(f) for name in ['src','scripts','config'] for f in (w/name).rglob('*') if f.is_file()}
 state={'schema_version':'raw-data-reproduction-run-1','status':'running','started_utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'dependency_versions':p['dependency_versions'],'initial_processed_directories':[],'source_inputs':[],'code_snapshot_sha256':files,'steps':[],'qualified_new_recipes':0,'model_calls':0}
 save=lambda:(folder/'run.json').write_text(json.dumps(state,indent=2)+'\n')
 save()
 try:
  for item in p['inputs']:
   src=ROOT/item['path'];target=w/item['path'];target.parent.mkdir(parents=True,exist_ok=True)
   cached=verified(src,item)
   if cached:
    # Separate copy: replay tools cannot mutate the original source through a link.
    shutil.copyfile(src,target)
   elif allow_download:download(item,target,w)
   else:raise ValueError('Source unavailable: '+item['id'])
   assert verified(target,item)
   state['source_inputs'].append({'id':item['id'],'path':item['path'],'sha256':item['sha256'],'acquisition':'verified_local_raw_cache_copy' if cached else 'downloaded_and_hash_verified'});save()
  env=dict(os.environ);env.pop('PYTHONPATH',None);env.pop('PYTHONHOME',None);env.pop('RECIPE_DATA_PATH',None);env['PYTHONNOUSERSITE']='1';env['PYTHONHASHSEED']='0'
  for name,argv in steps(p):
   command=[sys.executable,str(w/'scripts'/argv[0]),*argv[1:]]
   entry={'stage':name,'arguments':argv,'status':'running','started_utc':datetime.now(timezone.utc).isoformat()};state['steps'].append(entry);save();print(json.dumps({'stage':name,'status':'running','log':str(logs/(name+'.log'))}),flush=True)
   with (logs/(name+'.log')).open('w') as f:subprocess.run(command,cwd=w,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
   entry.update(status='passed',finished_utc=datetime.now(timezone.utc).isoformat(),log_sha256=digest(logs/(name+'.log')));save()
  o=p['outputs'];read=lambda k:json.loads((w/o[k]/'report.json').read_text())
  actual={'historical_union':read('cohort')['historical_union']['unique_union'],'batches':read('batches')['counts']['materialized_unique_batches'],'count_lines_converted':read('count')['counts']['count_lines_converted'],'volume_lines_converted':read('volume')['counts']['volume_lines_converted'],'direct_mass_lines_nutrient_matched':read('volume')['counts']['direct_mass_lines_nutrient_matched'],'all_major_reference_estimates':read('volume')['counts']['recipes_all_major_nutrition_reference_estimates_available']}
  assert actual==p['expected_counts'],actual
  # Validate original raw caches and every code/config snapshot after the replay.
  assert files=={str(f.relative_to(w)):digest(f) for name in ['src','scripts','config'] for f in (w/name).rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'}
  for item in p['inputs']:
   assert verified(w/item['path'],item)
   if (ROOT/item['path']).exists():assert verified(ROOT/item['path'],item)
  state.update(status='passed',actual_counts=actual,finished_utc=datetime.now(timezone.utc).isoformat(),limits=['Clean processed-data workspace replay with pinned current dependencies; not a newly installed virtual environment.','Raw files may be verified cache copies; public download availability and Kaggle login are not established by cached replay.','No human accuracy/cuisine/near-duplicate certification or production activation.'])
  state['final_output_manifest_sha256']=digest(w/o['volume']/'manifest.json');save();print(json.dumps({'status':'passed','run':str(folder/'run.json'),'counts':actual}),flush=True)
 except BaseException as e:
  state.update(status='failed',error=type(e).__name__+': '+str(e));save();raise

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=['plan','preflight','run'],nargs='?',default='preflight');parser.add_argument('--output-dir',type=Path);parser.add_argument('--download-missing',action='store_true');a=parser.parse_args();p=policy()
 if a.mode=='plan':print(json.dumps({'inputs':p['inputs'],'steps':[{'stage':n,'arguments':v} for n,v in steps(p)],'expected_counts':p['expected_counts']},indent=2))
 elif a.mode=='preflight':
  r=preflight(p);print(json.dumps(r,indent=2));sys.exit(0 if r['ready'] else 1)
 else:run(p,a.output_dir or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('raw-reproduction-%Y%m%dT%H%M%S%fZ'),a.download_missing)
