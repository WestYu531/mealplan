"""Local pinned Potion vectors for the exact 100k runtime dataset."""
import json,os,tempfile
from pathlib import Path
import numpy as np
from .planning_repository import open_db,metadata,digest
from .planning_discovery import lexical_ids,conditions
from .semantic_retrieval import load_model,normalized_vectors,validate_policy

def assets(root):
 policy=validate_policy(json.loads((Path(root)/'config/corpus_semantic_policy.json').read_text()));model=Path(root)/'indexes/corpus-v1/models/potion-base-8M'/policy['model_revision'];return policy,model

def build(root):
 root=Path(root).resolve();out=root/'indexes/planning-v1/semantic';m=metadata(root)
 if out.exists():raise ValueError('Preserve existing semantic data; build a new version explicitly.')
 policy,path=assets(root);model=load_model(path,policy)
 with tempfile.TemporaryDirectory(prefix='.source-vectors-',dir=out.parent) as tmp:
  stage=Path(tmp);v=np.lib.format.open_memmap(stage/'vectors.npy',mode='w+',dtype='float32',shape=(m['recipe_count'],256));ids=[];offset=0
  with open_db(root) as c:
   cursor=c.execute('SELECT recipe_id,title,ingredients,methods FROM recipe_fts ORDER BY rowid')
   while rows:=cursor.fetchmany(512):
    text=['Title: '+r[1]+'\nIngredients: '+r[2]+'\nMethod: '+r[3][:1200] for r in rows];embedded,valid=normalized_vectors(model.encode(text,normalize=True,max_length=policy['max_tokens']),256)
    v[offset:offset+len(rows)]=embedded;ids.extend(r[0] for r in rows);offset+=len(rows)
  assert offset==m['recipe_count'];v.flush();del v
  (stage/'ids.json').write_text(json.dumps(ids));report=dict(dataset_sha256=m['dataset_sha256'],recipe_count=offset,model_id=policy['model_id'],model_revision=policy['model_revision'],representation='Title, ingredients, first 1200 method characters, then 384-token cap; static mean embeddings.',policy=policy,files_sha256={f.name:digest(f) for f in stage.iterdir()});(stage/'manifest.json').write_text(json.dumps(report,indent=2));os.rename(stage,out)
 return dict(indexed=offset,model_calls=0,model_id=policy['model_id'])

def ranked_ids(root,request):
 root=Path(root);folder=root/'indexes/planning-v1/semantic';info=json.loads((folder/'manifest.json').read_text());m=metadata(root)
 if info['dataset_sha256']!=m['dataset_sha256']:raise ValueError('Semantic/source versions differ.')
 for name,h in info['files_sha256'].items():
  if digest(folder/name)!=h:raise ValueError('Semantic index checksum mismatch.')
 policy,path=assets(root)
 if info['model_revision']!=policy['model_revision'] or info['model_id']!=policy['model_id']:raise ValueError('Pinned semantic model version differs.')
 model=load_model(path,policy);query=request.get('query','') or ' '.join(request.get('ingredients',[]));q,_=normalized_vectors(model.encode([query],normalize=True,max_length=policy['max_tokens']),256)
 if not np.isfinite(q).all() or np.linalg.norm(q[0])==0:raise ValueError('Query has no nonzero local embedding; no fallback applied.')
 ids=json.loads((folder/'ids.json').read_text());vectors=np.load(folder/'vectors.npy',mmap_mode='r',allow_pickle=False)
 if vectors.shape!=(m['recipe_count'],256) or len(ids)!=m['recipe_count'] or len(set(ids))!=len(ids):raise ValueError('Semantic array shape/order is inconsistent.')
 where,params,_=conditions(request)
 with open_db(root) as c:allowed={r[0] for r in c.execute('SELECT r.id FROM recipes r JOIN recipe_fts f ON f.rowid=r.rowid WHERE '+where,params)}
 positions=np.array([i for i,k in enumerate(ids) if k in allowed and np.linalg.norm(vectors[i])>0],dtype=np.int64)
 scores=vectors[positions]@q[0] if len(positions) else np.array([]);order=sorted(range(len(positions)),key=lambda i:(-float(scores[i]),ids[int(positions[i])]))[:600];dense=[ids[int(positions[i])] for i in order]
 if request.get('method')=='semantic':return dense
 lexical=[i for i,_ in lexical_ids(root,{**request,'method':'bm25'},limit=600)];rrf={}
 for ranking in [dense,lexical]:
  for rank,k in enumerate(ranking,1):rrf[k]=rrf.get(k,0)+1/(60+rank)
 return sorted(rrf,key=lambda k:(-rrf[k],k))
