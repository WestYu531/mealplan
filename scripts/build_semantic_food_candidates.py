"""Retrieve food-class-aware USDA candidates with pinned local embeddings.

No cloud API. The output is a proposal candidate catalog, never a release.
"""
import json,sys,zipfile,hashlib,gzip
from collections import Counter,defaultdict
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))

def run():
    import numpy as np
    from fastembed import TextEmbedding
    job=ROOT/'data/processed/m5-data/100k-annotation-job-20261203T045416421997Z'
    original=json.loads((job/'job-input.json').read_text());hints=json.loads((ROOT/'config/nutrition_proxy_hints_v1.json').read_text())['hints']
    cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/cfg['source_archive']
    with zipfile.ZipFile(archive) as z:foods=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']
    foods=sorted(foods,key=lambda f:f['fdcId']);model=TextEmbedding(model_name='BAAI/bge-small-en-v1.5',cache_dir=str(ROOT/'data/models/food-embeddings'),threads=4)
    cache=ROOT/'data/models/food-embeddings/usda-sr-legacy-embeddings.npy';cache.parent.mkdir(parents=True,exist_ok=True)
    if cache.exists():matrix=np.load(cache)
    else:
        docs=[f['description']+'; food category: '+f.get('foodCategory',{}).get('description','') for f in foods]
        matrix=np.array(list(model.embed(docs,batch_size=64)),dtype=np.float32);np.save(cache,matrix)
    assert matrix.shape[0]==len(foods);matrix/=np.maximum(np.linalg.norm(matrix,axis=1,keepdims=True),1e-12)
    def mapping_identity(text):return ' '.join(sorted(w for w in __import__('re').findall('[a-z0-9]+',text.casefold()) if w not in {'finely','coarsely','fresh','freshly','divided'}))
    ptr=json.loads((ROOT/'data/processed/m5-data/latest-planning-master.json').read_text())
    source=ROOT/ptr['cached_unit_transfer']/'recovered-master-candidates.jsonl.gz'
    grouped={};frequency=Counter();singles=Counter()
    for raw in gzip.open(source,'rt'):
        recipe=json.loads(raw);indices=recipe['bulk_main_ingredient_reference_summary']['unresolved_major_indices'];recipe_keys=set()
        for i in indices:
            line=recipe['normalized_ingredients'][i]
            if line['quantity_rational'] is None or line['kind'] not in {'volume','mass','package_mass','count','count_or_unit_unspecified'}:continue
            k=mapping_identity(line['food_text']);recipe_keys.add(k);kind=(line['kind'],line['unit'] if line['kind'] in {'count','count_or_unit_unspecified'} else None)
            g=grouped.setdefault(k,{})
            if kind not in g:g[kind]=dict(mapping_key=k,kind=line['kind'],unit=kind[1],units=[],source_food=line['food_text'],source_examples=[],source_recipe_examples=[],affected_lines=0)
            c=g[kind];c['affected_lines']+=1
            if line['unit'] not in c['units']:c['units'].append(line['unit'])
            if len(c['source_examples'])<2 and line['raw_line'] not in c['source_examples']:
                c['source_examples'].append(line['raw_line']);c['source_recipe_examples'].append(dict(recipe_id=recipe['recipe_id'],title=recipe['title'],instruction_context=' '.join(recipe['instructions_original'])[:500]))
        frequency.update(recipe_keys)
        if len(recipe_keys)==1:singles[next(iter(recipe_keys))]+=1
    ranked=sorted(grouped,key=lambda k:(-singles[k],-frequency[k],k))[:12000]
    cases=[]
    for k in ranked:
        c=max(grouped[k].values(),key=lambda c:c['affected_lines']);c['case_id']=int(hashlib.sha256(k.encode()).hexdigest()[:12],16)
        c['other_source_measure_kinds']=[dict(kind=x['kind'],unit=x['unit'],affected_lines=x['affected_lines']) for x in grouped[k].values()]
        cases.append(c)
    queries=[hints.get(c['source_food'].casefold(),c['source_food']) for c in cases]
    # Query hints may be attached to normalized word order as well.
    def identity(t):return ' '.join(sorted(__import__('re').findall('[a-z0-9]+',t.casefold())))
    normalized={identity(k):v for k,v in hints.items()}
    queries=[normalized.get(c['mapping_key'],q) for c,q in zip(cases,queries)]
    queries=[q+' canned contents' if c['unit']=='can' and 'canned' not in q else q for c,q in zip(cases,queries)]
    queries=[__import__('re').sub(r'\bstock\b','broth',q,flags=__import__('re').I) for q in queries]
    queries=['whole chicken raw meat and skin edible portion' if c['source_food'].strip().casefold()=='chicken' and c['kind'] in {'count','count_or_unit_unspecified'} else q for c,q in zip(cases,queries)]
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('semantic-food-candidates-%Y%m%dT%H%M%S%fZ');out.mkdir()
    results=[]
    for start in range(0,len(cases),128):
        query=np.array(list(model.query_embed(queries[start:start+128],batch_size=64)),dtype=np.float32)
        query/=np.maximum(np.linalg.norm(query,axis=1,keepdims=True),1e-12);scores=query@matrix.T
        for offset,row in enumerate(scores):
            case=cases[start+offset];ranked=np.argsort(-row);selected=[];source=case['source_food'].casefold()
            for j in ranked:
                f=foods[int(j)];desc=f['description'].casefold()
                if not any(t in source for t in ['low fat','low-fat','nonfat','fat free','fat-free','reduced fat','light','diet']) and any(t in desc for t in ['low fat','low-fat','nonfat','fat free','fat-free','reduced fat']):continue
                if 'cool whip' in source and not ('whipped topping' in desc or 'dessert topping' in desc):continue
                if 'rice krispies' in source and not desc.startswith('cereals ready-to-eat'):continue
                if source=='rice' and not ('rice, white' in desc and ('raw' in desc or 'uncooked' in desc)):continue
                selected.append(dict(fdc_id=f['fdcId'],description=f['description'],category=f.get('foodCategory',{}).get('description'),score=float(row[j]),portions=[dict(id=p['id'],amount=p['amount'],modifier=p['modifier'],gramWeight=p['gramWeight']) for p in f.get('foodPortions',[])]))
                if len(selected)==8:break
            results.append(dict(case=case,query=queries[start+offset],candidates=selected))
        print(json.dumps({'retrieved_food_keys':len(results),'total':len(cases)}),flush=True)
    (out/'cases.json').write_text(json.dumps(results,ensure_ascii=False)+'\n')
    (out/'report.json').write_text(json.dumps(dict(food_keys=len(results),embedding_model='BAAI/bge-small-en-v1.5',paid_api_calls=0,newly_qualified_recipes=0,source_usda_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),query_hints_sha256=hashlib.sha256((ROOT/'config/nutrition_proxy_hints_v1.json').read_bytes()).hexdigest(),embedding_cache_sha256=hashlib.sha256(cache.read_bytes()).hexdigest()),indent=2)+'\n')
    (ROOT/'data/processed/m5-data/latest-semantic-food-candidates.json').write_text(json.dumps({'path':str(out.relative_to(ROOT))},indent=2)+'\n');print('OUTPUT',out,flush=True)
if __name__=='__main__':run()
