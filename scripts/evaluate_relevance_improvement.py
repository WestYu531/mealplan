"""Frozen before/after source-relevance capture; preserve every first result."""
import argparse,hashlib,json,sys,time,random
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.discovery_service import execute_search
from meal_agent.planning_repository import digest,metadata

def capture(root,out,contract,phase,code_root=None):
 out=Path(out);out.mkdir(parents=True,exist_ok=True);dest=out/(phase+'.json')
 if dest.exists():raise ValueError('Keep the first result; choose a new experiment for a rerun.')
 code_root=Path(code_root or root)
 snapshot={str(p.relative_to(code_root)):digest(p) for p in sorted((code_root/'src/meal_agent').glob('*.py'))}
 frozen=dict(contract_sha256=digest(contract),production_code_sha256=snapshot,dataset_sha256=metadata(root)['dataset_sha256'])
 (out/(phase+'-snapshot.json')).write_text(json.dumps(frozen,indent=2))
 c=json.loads(Path(contract).read_text());results=[]
 for q in c['queries']:
  req={k:v for k,v in q.items() if k!='id'};req.update(method='bm25',limit=c['k']);t=time.monotonic()
  try: row=dict(query_id=q['id'],query=q['query'],response=execute_search(root,req))
  except Exception as exc:row=dict(query_id=q['id'],query=q['query'],error_type=type(exc).__name__,error=str(exc))
  row['elapsed_seconds']=time.monotonic()-t;results.append(row)
  print(json.dumps({'phase':phase,'query_id':q['id'],'completed':len(results),'error':row.get('error_type')}),flush=True)
  # Incremental evidence survives interruption; no individual retry.
  (out/(phase+'-partial.json')).write_text(json.dumps(results,indent=2))
 dest.write_text(json.dumps(results,indent=2));return results

def pool(out):
 out=Path(out);dest=out/'ai-review'
 if dest.exists():raise ValueError('Keep the existing blind pool.')
 dest.mkdir();pairs={}
 for phase in ['before','after']:
  for q in json.loads((out/(phase+'.json')).read_text()):
   for r in q.get('response',{}).get('results',[]):
    pairs.setdefault((q['query_id'],r['recipe_id']),dict(query_id=q['query_id'],query=q['query'],recipe_id=r['recipe_id'],title=r['title'],ingredients=r['ingredient_names'],instructions=r['instructions'],source_url=r['source_url'],quantity_basis=r.get('quantity_basis'),source_attribution=r.get('source_attribution')))
 rows=list(pairs.values());random.Random(61204026).shuffle(rows)
 for i,r in enumerate(rows,1):r['blind_id']='F%04d'%i
 (dest/'input.json').write_text(json.dumps(rows,indent=2));(dest/'judgments.json').write_text('{}\n')
 (dest/'protocol.json').write_text(json.dumps(dict(kind='AI-assisted full-query source relevance; no human gold',blinded_to=['phase','method','rank','automatic_flags'],rubric='Frozen original 0/1/2 full-query rubric; short returns count as missing positions in P@5.',pooled_pairs=len(rows)),indent=2))
 return dict(pairs=len(rows))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--contract',type=Path,default=ROOT/'config/evaluation/relevance-v2.json');p.add_argument('--stage',choices=['capture','pool'],required=True);p.add_argument('--phase',choices=['before','after'],default='after');p.add_argument('--code-root',type=Path,help='Optional separate checkout supplying src/ for the original baseline. Data still comes from this project.');a=p.parse_args()
 if a.code_root:
  if not (a.code_root/'src/meal_agent').is_dir():p.error('Code checkout needs src/meal_agent')
  sys.path.insert(0,str(a.code_root/'src'))
  for key in list(sys.modules):
   if key.startswith('meal_agent'):del sys.modules[key]
  from meal_agent.discovery_service import execute_search
  from meal_agent.planning_repository import metadata
 result=capture(ROOT,a.output_dir,a.contract,a.phase,code_root=a.code_root) if a.stage=='capture' else pool(a.output_dir)
 if isinstance(result,dict):print(json.dumps(result))
