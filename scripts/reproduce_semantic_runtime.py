"""Optional isolated static-vector rebuild after reproduce_native_runtime.py.

Uses a fresh locked retrieval environment and verified cached model files, not a
fresh download. No original environment/index is changed.
"""
import argparse,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,required=True);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--app-python',type=Path);a=p.parse_args()
 app=a.workspace.resolve();out=a.output_dir.resolve()
 if out.exists() or (app/'.venv-retrieval').exists() or (app/'indexes/planning-v1/semantic').exists():raise SystemExit('Use an isolated workspace with no previous semantic build and a new output directory.')
 if not (app/'indexes/planning-v1/recipes.sqlite').is_file():raise ValueError('Build the isolated runtime database first.')
 out.mkdir(parents=True);env={k:v for k,v in os.environ.items() if k in {'PATH','HOME','TMPDIR','LANG','LC_ALL'}}
 env.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONNOUSERSITE='1');steps=[]
 def run(name,args):
  start=time.monotonic()
  with (out/(name+'.log')).open('w') as f:r=subprocess.run([str(x) for x in args],cwd=app,env=env,stdout=f,stderr=subprocess.STDOUT)
  row=dict(step=name,exit_code=r.returncode,elapsed_seconds=round(time.monotonic()-start,3));steps.append(row);print(json.dumps(row),flush=True)
  if r.returncode:raise RuntimeError(name+' failed; preserved log at '+str(out))
 venv=app/'.venv-retrieval';run('create-venv',[sys.executable,'-m','venv',venv]);py=venv/'bin/python'
 run('install',[py,'-m','pip','install','--disable-pip-version-check','-r',app/'requirements-semantic-lock.txt'])
 run('pip-check',[py,'-m','pip','check'])
 policy=json.loads((app/'config/corpus_semantic_policy.json').read_text());revision=policy['model_revision']
 source=ROOT/'indexes/corpus-v1/models/potion-base-8M'/revision
 for name,h in policy['model_files_sha256'].items():
  if sha(source/name)!=h:raise ValueError('Pinned cached embedding model checksum differs.')
 dest=app/'indexes/corpus-v1/models/potion-base-8M'/revision;shutil.copytree(source,dest)
 run('build',[py,app/'scripts/build_planning_vectors.py'])
 actual=app/'indexes/planning-v1/semantic';old=ROOT/'indexes/planning-v1/semantic'
 matches={name:sha(actual/name)==sha(old/name) for name in ['vectors.npy','ids.json']}
 if not all(matches.values()):raise ValueError('Semantic rebuild is not byte-identical on this environment; inspect both preserved versions.')
 # Exercise the worker boundary from the new app dependency environment too.
 code="""import json,sys
from pathlib import Path
sys.path.insert(0,'src')
from meal_agent.discovery_service import execute_search
root=Path.cwd();out=[]
for method in ['ingredients','bm25','semantic','hybrid']:
 r=execute_search(root,dict(query='salmon with lemon and dill',ingredients=['salmon','lemon','dill'],method=method,limit=5))
 out.append({'method':method,'recipes':[x['recipe_id'] for x in r['results']]})
print(json.dumps(out,indent=2))
"""
 # The source environment contains the app dependencies; static-vector workers
 # use the fresh .venv-retrieval above, with their own pinned versions.
 app_py=a.app_python.resolve() if a.app_python else app.parent/'venv/bin/python'
 if not app_py.exists():app_py=Path(sys.executable)
 run('worker-methods',[app_py,'-c',code])
 result=dict(passed=True,steps=steps,files_byte_identical=matches,model_source='SHA-verified existing cache',
  runtime_environment='fresh pinned retrieval venv',paid_api_calls=0,gcp_operations=0)
 (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)


if __name__=='__main__':main()
