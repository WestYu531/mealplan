"""Existing project formulations complement, but never rewrite, the source corpus."""
import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=8)
def _read(path, stamp):
    from .quantified import load_catalog
    return load_catalog(path)

def catalog(root):
    p=Path(root)/'data/verified/western_catalog.json'
    if not p.is_file():return None
    return copy.deepcopy(_read(str(p.resolve()),p.stat().st_mtime_ns))

def recipes(root):
    base=catalog(root)
    if base is None:return []
    result=[]
    for original in base['recipes']:
        r=copy.deepcopy(original)
        names=[str(g)+' g '+base['foods'][k]['label'] for k,g in r['ingredients'].items()]
        r.update(original_ingredients=names,source_ingredient_evidence=[dict(original=n,role='project_formulation') for n in names],
                 source_dataset='mealplan-reviewed-formulations',quantity_basis='project_authored_formulation',
                 support_catalog_sha256=base['catalog_sha256'])
        formulation_hash=hashlib.sha256(json.dumps(dict(title=r['title'],ingredients=names,steps=r['steps']),sort_keys=True).encode()).hexdigest()
        r['reference'].update(corpus_record=None,source_text_sha256=formulation_hash)
        result.append(r)
    return result

def search_ids(root,request):
    from .recipe_conditions import compatible_candidates
    from .planning_repository import tokens
    rows=recipes(root)
    if request.get('lunch_only',True):rows=[r for r in rows if r['role']=='protein_dish']
    if request.get('category'):rows=[r for r in rows if r['group']==request['category']]
    from .planning_discovery import query_terms
    words=set(query_terms(request))
    # Supplements must have actual query evidence, not fill an empty search with
    # arbitrary reviewed mains. Known positive concepts can match via aliases.
    from .recipe_conditions import compile_conditions
    contract=compile_conditions(request)
    positive=any(contract.get(k) for k in ['foods','specs','methods','formats','required'])
    if words and not positive:
        rows=[r for r in rows if words & set(tokens(r['title']+' '+' '.join(r['original_ingredients'])))]
    rows.sort(key=lambda r:(-len(words & set(tokens(r['title']+' '+' '.join(r['original_ingredients'])))),r['id']))
    ids,_=compatible_candidates(rows,request)
    return ids

def supplement_mains(root,source_mains,request,runtime_catalog,*,exclude_ids=None):
    """Fill real coverage gaps, without making reviewed recipes mandatory."""
    banned=set(exclude_ids or [])
    have={k for r in source_mains if r['id'] not in banned for k in r['ingredients']}
    required=set(request.get('required_ingredients',[]))
    stock={i['ingredient'] for i in request.get('inventory',[]) if float(i['quantity'])>0}
    primary={'chicken','beef','pork','lamb','duck','fish','shrimp','egg','legume'}
    missing=required-have
    missing|={k for k in stock-have if runtime_catalog['foods'][k]['group'] in primary}
    groups=set(request.get('protein_groups',[]))
    needed_groups=groups-{r['group'] for r in source_mains if r['id'] not in banned}
    if not missing and not needed_groups and sum(r['id'] not in banned for r in source_mains)>=request['days']:return []
    rows=[r for r in recipes(root) if r['role']=='protein_dish' and r['id'] not in banned
          and (not groups or r['group'] in groups)
          and not set(r['ingredients']) & set(request.get('excluded',[]))]
    rows.sort(key=lambda r:(-len(missing & set(r['ingredients'])),-int(r['group'] in needed_groups),-len(stock & set(r['ingredients'])),r['id']))
    chosen=[]
    for r in rows:
        if missing or needed_groups:
            if not (missing & set(r['ingredients']) or r['group'] in needed_groups):continue
        # Every reference must retain its exact installed nutrient profile.
        base=catalog(root)
        if any(k not in runtime_catalog['foods'] or any(base['foods'][k][f]!=runtime_catalog['foods'][k][f] for f in ['fdc_id','per_100g','state']) for k in r['ingredients']):
            raise ValueError('Reviewed formulation food references differ from the source runtime; preserve the saved menu.')
        chosen.append(r)
        if len(chosen)>=8:break
    return chosen
