"""Check whether unmatched historical IDs were removed by exact-content dedup."""
import argparse,gzip,json,sqlite3,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from audit_recipenlg import digest

def run(cohort,index,output):
 if output.exists():raise ValueError('Use a new evidence output path')
 ids=[]
 with gzip.open(cohort,'rt') as f:
  for raw in f:
   r=json.loads(raw)
   if r['reconciliation_status']=='not_in_recipenlg_deduplicated_recovery':ids.append(r['source_key'])
 db=sqlite3.connect(index.resolve().as_uri()+'?mode=ro',uri=True);counts=Counter();rows=[]
 for key in ids:
  match=db.execute('SELECT s.original_row,c.original_row FROM source_ids s JOIN contents c ON c.content_hash=s.content_hash WHERE s.source_key=?',(key,)).fetchone()
  reason='no_complete_source_id_in_index' if match is None else 'exact_content_duplicate_of_another_source' if match[0]!=match[1] else 'unexpected_unique_record_missing_from_recovery'
  counts[reason]+=1;rows.append({'source_key':key,'reason':reason,'source_row':match[0] if match else None,'canonical_content_row':match[1] if match else None})
 db.close();assert sum(counts.values())==len(ids)
 result={'schema_version':'historical-source-index-trace-1','counts':dict(counts),'rows':rows,'cohort_sha256':digest(cohort),'index_sha256':digest(index),'script_sha256':digest(Path(__file__)),'limit':'No complete source ID in this index does not distinguish an absent raw source from an incomplete source record. No ingredient data was invented and no ID was promoted.'}
 output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'output':str(output),'counts':dict(counts)}))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cohort',type=Path,required=True);p.add_argument('--index',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.cohort,a.index,a.output)
