"""Stream unmaterialized records from the already pinned source/recovery audit."""
import csv,gzip,json
from .recipenlg_audit import string_list,recipe_identity

def additional_gathered(root,seen):
 policy=json.loads((root/'config/recipe_batch_policy.json').read_text());prior=root/policy['recovery_run'];blocked=set(policy['blocked_reference_statuses']);wanted={}
 for raw in gzip.open(prior/'per-recipe-recovery.jsonl.gz','rt'):
  m=json.loads(raw)
  if m['source']=='Gathered' and m['meal_hint'] and m['source_key'] not in seen and not set(m['reference_statuses'])&blocked:wanted[m['original_csv_record']]=m['source_key']
 source=root/'data/raw/m5-data/recipenlg/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv';sha='f376ee0bb9f99f323761abf6270d453f4eff2002c3625d04cabcf8b57dca0803'
 csv.field_size_limit(10000000)
 with source.open(encoding='utf-8-sig',newline='') as f:
  for n,row in enumerate(csv.DictReader(f),1):
   if n not in wanted:continue
   rid=wanted.pop(n);assert recipe_identity(row['link'])==rid
   yield dict(recipe_id=rid,title=row['title'],source_url=row['link'],source='Gathered',original_csv_record=n,source_snapshot_sha256=sha,ingredients_original=string_list(row['ingredients']),instructions_original=string_list(row['directions']))
 assert not wanted
