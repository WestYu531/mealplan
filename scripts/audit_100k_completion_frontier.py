"""Measure whole-recipe gaps and select a deterministic bulk-work frontier.

This script NEVER grants qualification or invents masses/nutrients. Potential
coverage is explicitly conditional on resolving every remaining input correctly.
"""
import argparse,gzip,hashlib,json,sys
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from meal_agent.volume_standards import identity
from recover_recipe_evidence import compressed_text
INPUT='data/processed/m5-data/package-standardized-20261203T041735261685Z/source-recipe-batches-package-standardized.jsonl.gz'
TARGET=100000

def run(output=None):
 source=ROOT/INPUT;prior=json.loads((source.parent/'report.json').read_text());manifest=json.loads((source.parent/'manifest.json').read_text());assert digest(source)==manifest['outputs_sha256'][source.name]
 assert json.loads((source.parent/'validation.json').read_text())['all_old_source_fields_and_estimates_preserved']
 out=output or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('100k-frontier-%Y%m%dT%H%M%S%fZ')
 if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Use a new m5-data output directory')
 out.mkdir(parents=True);counts=Counter();food_counts=Counter();kinds=Counter();blockers=Counter();vocab={};eligible=[];unresolved_by_recipe=[]
 with gzip.open(source,'rt') as f:
  for raw in f:
   r=json.loads(raw);s=r['package_major_ingredient_nutrition_reference_estimate'];counts['source_recipes']+=1
   if s['all_core_and_high_impact_mapped']:counts['already_reference_complete']+=1;continue
   missing=[];blocked=False;types=Counter()
   for i in s['unresolved_major_ingredient_indices']:
    l=r['normalized_ingredients'][i];kinds[l['kind']]+=1
    # No known food/quantity is fabricated to increase the target count.
    if not l['quantity_clue']:blocked=True;blockers['missing_vague_or_alternative_quantity']+=1
    key=identity(l['food_text']) or 'unparsed:'+l['food_text'].casefold();missing.append(key);types[l['kind']]+=1
    entry=vocab.setdefault(key,{'food_text_examples':[],'source_line_examples':[],'kinds':Counter(),'quantity_unresolved_occurrences':0})
    entry['kinds'][l['kind']]+=1;entry['quantity_unresolved_occurrences']+=not l['quantity_clue']
    if l['food_text'] not in entry['food_text_examples'] and len(entry['food_text_examples'])<3:entry['food_text_examples'].append(l['food_text'])
    if l['raw_line'] not in entry['source_line_examples'] and len(entry['source_line_examples'])<3:entry['source_line_examples'].append(l['raw_line'])
   keys=tuple(sorted(set(missing)));food_counts.update(keys)
   if blocked:counts['recipes_needing_quantity_or_alternative_resolution']+=1
   else:eligible.append((r['recipe_id'],keys));counts['recipes_with_quantity_clues_for_all_remaining_inputs']+=1
   unresolved_by_recipe.append((r['recipe_id'],keys,blocked))
 assert counts['source_recipes']==342806 and counts['already_reference_complete']==5225
 # Prefer records with fewer distinct gaps and globally reusable food names.
 # A joint frontier is a work queue, not a claim that those foods can all be mapped.
 eligible.sort(key=lambda x:(len(x[1]),-sum(food_counts[k] for k in x[1]),hashlib.sha256(x[0].encode()).hexdigest()))
 needed=TARGET-counts['already_reference_complete'];front=eligible[:needed];vocabulary=set(k for _,keys in front for k in keys)
 selected_counts=Counter(k for _,keys in front for k in keys)
 potential=counts['already_reference_complete']+sum(set(keys)<=vocabulary for _,keys in eligible)
 hist=Counter(len(keys) for _,keys in front)
 with compressed_text(out/'bulk-mapping-work-queue.jsonl.gz') as f:
  for key,n in sorted(selected_counts.items(),key=lambda x:(-x[1],x[0])):
   entry=vocab[key];f.write(json.dumps({'mapping_key':key,'frontier_recipes_affected':n,'all_candidates_affected':food_counts[key],**entry,'kinds':dict(entry['kinds']),'mapping_status':'not_resolved','nutrients_invented':False},ensure_ascii=False,sort_keys=True)+'\n')
 with compressed_text(out/'frontier-source-ids.jsonl.gz') as f:
  for key,missing in front:f.write(json.dumps({'recipe_id':key,'remaining_mapping_keys':list(missing),'status':'pending_mapping_not_qualified'},ensure_ascii=False,sort_keys=True)+'\n')
 report={'schema_version':'100k-completion-frontier-1','target_independent_qualified_recipes':TARGET,'counts':dict(counts),'current_qualified_new_recipes':0,'frontier_pending_recipes':len(front),'distinct_mapping_keys_in_frontier':len(vocabulary),'frontier_missing_mapping_histogram':dict(sorted(hist.items())),'conditional_reference_coverage_if_all_frontier_mappings_valid':potential,'unresolved_input_kinds':dict(kinds.most_common()),'input_dataset':INPUT,'input_sha256':digest(source),'script_sha256':digest(Path(__file__)),'model_calls':0,'limits':['Frontier records and potential coverage are NOT newly qualified data.','All remaining food/form/weight conversions must be supported; this queue does not assume they are resolvable.','Quantity-known is not edible-mass-known or nutrient-profile-known.','Western meal suitability, duplicate controls and accuracy checks still apply.']}
 (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 (out/'report.md').write_text('# 100,000-recipe completion frontier\n\nThe target is 100,000 independent usable recipes, not raw rows or ingredient conversions.\n\n| Check | Count |\n|---|---:|\n'+'\n'.join(f'| {k} | {v:,} |' for k,v in counts.items())+f'\n| Pending frontier records | {len(front):,} |\n| Distinct unresolved mapping keys in frontier | {len(vocabulary):,} |\n\n'+'\n'.join('- '+x for x in report['limits'])+'\n')
 (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps({'output':str(out),'counts':dict(counts),'frontier_pending_recipes':len(front),'distinct_mapping_keys':len(vocabulary),'qualified_new_recipes':0}));return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);run(p.parse_args().output_dir)
