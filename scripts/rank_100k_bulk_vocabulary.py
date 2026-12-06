"""Rank joint whole-recipe coverage by shared unresolved food vocabulary.

Conditional coverage is NOT qualification. This avoids planning 94,775 unrelated
long-tail recipe repairs when a shared food dictionary can cover many recipes.
"""
import gzip,json,sys,hashlib,bisect
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from audit_recipenlg import digest
from meal_agent.volume_standards import identity
from recover_recipe_evidence import compressed_text
from datetime import datetime,timezone

def run():
 source=ROOT/'data/processed/m5-data/package-standardized-20261203T041735261685Z/source-recipe-batches-package-standardized.jsonl.gz';manifest=json.loads((source.parent/'manifest.json').read_text());assert digest(source)==manifest['outputs_sha256'][source.name]
 records=[];freq=Counter();examples={};complete=blocked=0
 with gzip.open(source,'rt') as f:
  for raw in f:
   r=json.loads(raw);s=r['package_major_ingredient_nutrition_reference_estimate'];indices=s['unresolved_major_ingredient_indices']
   if s['all_core_and_high_impact_mapped']:complete+=1;continue
   lines=[r['normalized_ingredients'][i] for i in indices]
   if any(not l['quantity_clue'] for l in lines):blocked+=1;continue
   keys=tuple(sorted({identity(l['food_text']) or 'unparsed:'+l['food_text'].casefold() for l in lines}));freq.update(keys);records.append((r['recipe_id'],keys))
   for l in lines:
    key=identity(l['food_text']) or 'unparsed:'+l['food_text'].casefold();e=examples.setdefault(key,{'foods':[],'lines':[],'kinds':Counter(),'units':Counter()});e['kinds'][l['kind']]+=1;e['units'][str(l['unit'])]+=1
    if l['food_text'] not in e['foods'] and len(e['foods'])<3:e['foods'].append(l['food_text'])
    if l['raw_line'] not in e['lines'] and len(e['lines'])<3:e['lines'].append(l['raw_line'])
 ranked=sorted(freq,key=lambda k:(-freq[k],k));ranks={k:i+1 for i,k in enumerate(ranked)};needed=100000-complete
 maxranks=sorted(max(ranks[k] for k in keys) for _,keys in records);n=maxranks[needed-1];coverage=complete+bisect.bisect_right(maxranks,n)
 out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('100k-bulk-vocabulary-%Y%m%dT%H%M%S%fZ');out.mkdir()
 with compressed_text(out/'priority-foods.jsonl.gz') as f:
  for i,key in enumerate(ranked[:n],1):
   e=examples[key];f.write(json.dumps({'priority':i,'mapping_key':key,'recipes_affected':freq[key],**e,'kinds':dict(e['kinds']),'units':dict(e['units']),'mapping_status':'pending_not_qualified'},ensure_ascii=False,sort_keys=True)+'\n')
 curve={str(k):complete+bisect.bisect_right(maxranks,k) for k in [50,100,250,500,1000,2000,5000,10000,n]}
 report={'schema_version':'shared-vocabulary-100k-frontier-1','target':100000,'baseline_reference_complete':complete,'quantity_ready_incomplete_recipes':len(records),'quantity_or_alternative_blocked_recipes':blocked,'unresolved_vocabulary_size':len(ranked),'priority_food_cases_to_conditional_100k':n,'conditional_reference_complete_if_all_priority_cases_resolved':coverage,'conditional_coverage_curve':curve,'input_sha256':digest(source),'script_sha256':digest(Path(__file__)),'newly_qualified_recipes':0,'limits':'This is a work prioritization bound. Food identity, form and source conversion evidence must actually pass; coverage is not assumed to be achievable just by name matching.'}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps({'output':str(out),**report}),flush=True)
if __name__=='__main__':run()
