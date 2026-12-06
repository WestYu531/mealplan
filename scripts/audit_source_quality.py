"""Rebuild rule-screened source quality evidence without changing the 100k release."""
import argparse,hashlib,json,sys,zlib
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.planning_repository import open_db,metadata,digest
from meal_agent.source_quality import assess,VERSION

def audit(root,out):
 out=Path(out)
 if out.exists():raise ValueError('Preserve prior audits; choose a new output directory.')
 out.mkdir(parents=True);counts=Counter();examples={};m=metadata(root)
 with (out/'recipe-quality.jsonl').open('w') as f,open_db(root) as c:
  for row in c.execute('SELECT id,role,payload FROM recipes ORDER BY id'):
   recipe=json.loads(zlib.decompress(row['payload']));q=assess(recipe)
   counts['recipes']+=1;counts['rule_screened_eligible']+=q['automatic_planning_eligible']
   counts['main_candidates_before_quality']+=row['role']=='protein_dish'
   counts['rule_screened_main_candidates']+=row['role']=='protein_dish' and q['automatic_planning_eligible']
   for flag in q['flags']:
    counts[flag]+=1;examples.setdefault(flag,[])
    if len(examples[flag])<8:examples[flag].append(dict(recipe_id=row['id'],title=recipe['title'],source_url=recipe['reference']['url']))
   f.write(json.dumps(dict(recipe_id=row['id'],**q),sort_keys=True)+'\n')
 report=dict(policy_version=VERSION,source_dataset_sha256=m['dataset_sha256'],policy_code_sha256=digest(ROOT/'src/meal_agent/source_quality.py'),counts=dict(counts),examples=examples,quality_rows_sha256=digest(out/'recipe-quality.jsonl'),paid_model_calls=0,limitations=['Heuristic source screening, not human or kitchen verification.','Unlisted-food detection covers named material families, not every ingredient/allergen.','The immutable 100k release and estimates are unchanged; rule-screened eligible counts differ from released row count.'])
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();print(json.dumps(audit(a.root,a.output_dir),indent=2))
