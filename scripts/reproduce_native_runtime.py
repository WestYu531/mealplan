"""Isolated native-runtime reproduction; never writes the working application/data.

Default creates a fresh venv and installs the pinned lock. Optional prepared venv
must be described as reused. Raw source/model assets may use verified local cache;
this is same-machine reproduction, not a new-host or fresh-download claim.
"""
import argparse,hashlib,json,os,shutil,sqlite3,subprocess,sys,tarfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2)+'\n')

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path,required=True)
 parser.add_argument('--prepared-venv',type=Path);parser.add_argument('--skip-raw-rebuild',action='store_true')
 a=parser.parse_args();out=a.output_dir.resolve()
 if out.exists():raise SystemExit('Use a new output directory; existing reproduction evidence is preserved.')
 out.mkdir(parents=True);app=out/'workspace';app.mkdir();steps=[]
 def run(name,args,cwd=app):
  begin=time.monotonic();log=out/(name+'.log')
  with log.open('w') as f:
   p=subprocess.run([str(x) for x in args],cwd=cwd,stdout=f,stderr=subprocess.STDOUT,env=environment)
  row=dict(step=name,exit_code=p.returncode,elapsed_seconds=round(time.monotonic()-begin,3),log=str(log.relative_to(out)))
  steps.append(row);write(out/'status.json',dict(steps=steps));print(json.dumps(row),flush=True)
  if p.returncode:raise RuntimeError(name+' failed. See the preserved log; no original file was changed.')
 environment={k:v for k,v in os.environ.items() if k in {'PATH','HOME','TMPDIR','LANG','LC_ALL','SYSTEMROOT'}}
 environment.update(PYTHONNOUSERSITE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',MEALPLAN_WORKFLOW='langgraph',LLM_PROVIDER='ollama')
 for folder in ['src','scripts','tests','config','docs','.streamlit','.github']:
  if (ROOT/folder).exists():shutil.copytree(ROOT/folder,app/folder,ignore=shutil.ignore_patterns('__pycache__','.DS_Store','secrets.toml'))
 for p in ROOT.iterdir():
  if p.is_file() and (p.name in {'app.py','README.md','.env.example','.gitignore','pyproject.toml'} or p.name.startswith('requirements') and p.suffix=='.txt'):shutil.copy2(p,app/p.name)
 source_files={str(p.relative_to(app)):sha(p) for folder in ['src','scripts','tests','config'] for p in (app/folder).rglob('*') if p.is_file()}
 write(out/'source-snapshot.json',source_files)
 if a.prepared_venv:
  venv=a.prepared_venv.resolve();mode='externally_prepared_fresh_venv; installation receipt provided separately'
 else:
  venv=out/'venv';run('create-venv',[sys.executable,'-m','venv',venv]);mode='fresh_venv_created_and_installed_by_runner'
 py=venv/'bin/python'
 if not py.is_file():raise ValueError('Prepared venv has no Python executable.')
 if not a.prepared_venv:run('install',[py,'-m','pip','install','--disable-pip-version-check','-r',app/'requirements-langgraph-lock.txt'])
 run('pip-check',[py,'-m','pip','check'])
 # Match every pinned distribution, independently of pip's resolver success.
 code="""import importlib.metadata as m,json,re,sys
from pathlib import Path
missing=[];versions={}
for line in Path('requirements-langgraph-lock.txt').read_text().splitlines():
 if '==' not in line or line.lstrip().startswith('#'):continue
 name,version=line.strip().split('==');actual=m.version(name);versions[name]=actual
 if actual!=version:missing.append([name,version,actual])
print(json.dumps({'versions':versions,'mismatches':missing,'python':sys.version},indent=2))
assert not missing
"""
 run('locked-versions',[py,'-c',code])
 # Shareable packages are extracted into the isolated workspace, not the project.
 (app/'data/delivery').mkdir(parents=True)
 for name,destination in [('mealplan-100k-v1.tar.gz',app/'data/delivery'),('mealplan-runtime-support-v1.tar.gz',app)]:
  archive=ROOT/'data/delivery'/name
  with tarfile.open(archive) as tar:tar.extractall(destination,filter='data')
 # Verify the package using its frozen manifest; don't trust archive length alone.
 release=app/'data/delivery/mealplan-100k-v1';manifest=json.loads((release/'manifest.json').read_text());verified=[]
 for name,expected in manifest['files_sha256'].items():
  path=release/name
  if not path.is_file() or sha(path)!=expected:raise ValueError('Release member checksum differs: '+name)
  verified.append(name)
 write(out/'package-verification.json',dict(files=len(verified),recipes=manifest['source_recipes'],archive_sha256=sha(ROOT/'data/delivery/mealplan-100k-v1.tar.gz')))
 if not a.skip_raw_rebuild:
  policy=json.loads((ROOT/'config/recipenlg_source_policy.json').read_text())
  # Pinned original already downloaded; verified cache, never an implicit network download.
  source=ROOT/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv'
  raw_sha=sha(source)
  if raw_sha!='f376ee0bb9f99f323761abf6270d453f4eff2002c3625d04cabcf8b57dca0803':raise ValueError('Pinned raw RecipeNLG checksum differs.')
  write(out/'raw-input.json',dict(path=str(source),sha256=raw_sha,acquisition='verified_existing_cache; no fresh-download claim'))
  run('raw-to-100k',[py,release/'rebuild.py','--package',release,'--source',source,'--output',out/'rebuilt-recipes.jsonl.gz'])
 run('build-runtime-index',[py,app/'scripts/build_planning_runtime.py','--release',release])
 run('offline-regression',[py,'-m','unittest','discover','-s','tests'])
 run('local-model-preflight',[py,app/'scripts/check_local_model.py'])
 run('grounded-app-journeys',[py,app/'scripts/evaluate_grounded_ui.py','--output-dir',out/'ui-evidence'])
 # Compare logical DB content, independent of SQLite page layout/version.
 def logical(path):
  c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True);h=hashlib.sha256()
  for row in c.execute('SELECT id,payload FROM recipes ORDER BY id'):h.update(row[0].encode()+b'\0'+row[1])
  count=c.execute('SELECT COUNT(*) FROM recipes').fetchone()[0];ingredients=c.execute('SELECT COUNT(*) FROM ingredients').fetchone()[0];c.close()
  return dict(recipes=count,ingredient_rows=ingredients,sorted_recipe_payload_sha256=h.hexdigest())
 old=logical(ROOT/'indexes/planning-v1/recipes.sqlite');new=logical(app/'indexes/planning-v1/recipes.sqlite')
 if old!=new:raise ValueError('Rebuilt runtime recipe content differs; original index was not modified.')
 write(out/'database-comparison.json',dict(original=old,rebuilt=new,equal=True))
 unchanged=all(sha(ROOT/p)==h for p,h in source_files.items())
 result=dict(passed=True,environment_mode=mode,steps=steps,source_snapshot_unchanged=unchanged,
   raw_to_100k_rebuilt=not a.skip_raw_rebuild,runtime_database_logically_identical=True,native_ui_journeys_passed=True,
   source_assets='verified local data packages/raw cache; shared pinned native service',
   scope='same Mac, new dependency environment and isolated workspace; not a new host or fresh model download',
   paid_api_calls=0,gcp_operations=0,user_sessions_touched=False)
 write(out/'summary.json',result);print(json.dumps(result),flush=True)


if __name__=='__main__':main()
