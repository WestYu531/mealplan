"""Reproduce candidate counts under the major-ingredient subtotal standard; no activation."""
import sys,csv,json,re,hashlib,argparse
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root/'src'),str(root/'scripts')]
from meal_agent.allrecipes_audit import LineAuditor,number,instructions,digest_row
from audit_allrecipes import group_rows
policy=json.loads((root/'config/allrecipes_audit_policy.json').read_text())
path=root/'data/raw/m5-data/allrecipes'/policy['revision']/'recipe.csv'
assert hashlib.sha256(path.read_bytes()).hexdigest()==policy['expected_sha256']
with path.open(encoding='utf-8-sig',newline='') as f:raw=list(csv.DictReader(f))
groups,invalid=group_rows(raw);parser=LineAuditor(policy,{})
screen_path=root/'config/main_ingredient_candidate_policy.json'
screen=json.loads(screen_path.read_text())
ordinary=set(screen['ordinary_seasoning_whitelist'])
qualifiers=re.compile(screen['qualifier_prefix_pattern'])
high=re.compile(screen['high_impact_pattern'])
quantified=set(screen['quantified_line_kinds'])
counts=Counter();details=[]
for key,g in groups.items():
 row=min(g['variants'],key=digest_row);lines=[parser.analyze(x.strip()) for x in row['ingredients'].split(';') if x.strip()]
 scope=row['category'] in policy['planning_category_hints']
 turkey=bool(re.search(r'\bturkey\b',row['title']+' '+row['ingredients'],re.I))
 core=[];seasonings=[];important=[]
 for line in lines:
  food=re.sub(r'\([^)]*\)','',line['food_text']).split(',')[0].strip()
  food=re.sub(r'\b(?:to taste|as needed|as desired|optional)\b','',food).strip()
  while qualifiers.match(food):food=qualifiers.sub('',food,count=1)
  role='ordinary' if food in ordinary else 'high_impact' if high.search(food) else 'core_or_unclassified'
  known=line['kind'] in quantified and bool(line['food_text']) and not line['alternative'] and not line['vague_or_optional']
  item={'raw':line['raw_line'],'role':role,'quantity_kind':line['kind'],'quantity_available':known}
  (seasonings if role=='ordinary' else important if role=='high_impact' else core).append(item)
 base=bool(row['title'].strip() and lines and number(row['servings'],integer=True) and (instructions(row['instructions_list']) or row['directions'].strip()))
 missing=[x for x in core if not x['quantity_available']]
 eligible=base and bool(core) and not missing and not turkey
 high_unknown=[x for x in important if not x['quantity_available']]
 counts['unique_recipes']+=1;counts['turkey_excluded']+=turkey
 if scope:counts['planning_category_recipes']+=1
 if scope and not turkey:counts['planning_category_no_turkey']+=1
 if eligible:
  counts['all_category_main_quantity_candidates']+=1
  if scope:
   counts['planning_category_main_quantity_candidates']+=1
   counts['planning_candidates_high_impact_unknown' if high_unknown else 'planning_candidates_high_impact_quantities_present']+=1
 elif scope and not turkey:
  counts['planning_candidates_blocked_missing_core_quantity']+=bool(missing)
  counts['planning_candidates_no_core_recognized']+=not core
 details.append({'source_key':key,'title':row['title'],'category':row['category'],'planning_hint':scope,'turkey_excluded':turkey,'main_quantity_candidate':eligible,'core_or_unclassified':core,'ordinary_seasonings':seasonings,'high_impact':important,'high_impact_unknown':high_unknown,'precise_calculation_ready':False})
args_parser=argparse.ArgumentParser(description=__doc__)
args_parser.add_argument('--output-dir',type=Path)
args=args_parser.parse_args()
out=args.output_dir or root/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('main-ingredient-candidates-%Y%m%dT%H%M%S%fZ')
if out.exists() or (root/'data/processed/m5-data').resolve() not in out.resolve().parents:
 raise ValueError('Choose a new output folder under data/processed/m5-data.')
assert counts['planning_category_no_turkey']==counts['planning_category_main_quantity_candidates']+counts['planning_candidates_blocked_missing_core_quantity']+counts['planning_candidates_no_core_recognized']
assert counts['planning_category_main_quantity_candidates']==counts['planning_candidates_high_impact_quantities_present']+counts['planning_candidates_high_impact_unknown']
report={'schema_version':screen['schema_version'],'counts':dict(counts),'policy':screen,'source':policy,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'candidate_policy_sha256':hashlib.sha256(screen_path.read_bytes()).hexdigest(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'activated_recipes':0,'model_calls':0,'mass_estimates_generated':0,'nutritional_calculations':0,'candidates_are_not_qualified_recipes':True}
out.mkdir(parents=True)
(out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
with (out/'per-recipe.jsonl').open('w') as handle:
 for row in details:handle.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
(out/'manifest.json').write_text(json.dumps({'output_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()}},indent=2)+'\n')
print(json.dumps({'counts':dict(counts),'report':str(out/'report.json'),'qualified':0}))
