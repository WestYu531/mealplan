"""Consolidate existing recipe stages by source ID, without new model calls.

Each version references an immutable, hashed input row. Conflicting author
facts are retained as separate versions and blocked from release. The master
is a work queue, not an assertion that all rows are qualified recipes.
"""
import argparse,gzip,hashlib,json,sqlite3,sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from apply_bulk_food_mappings import SUMMARY
from meal_agent.planning_release_audit import blockers

def source_facts(r):
    return {k:r.get(k) for k in ['title','source_url','ingredients_original','instructions_original']}

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def assess(r):
    s=r[SUMMARY];missing=s['unresolved_major_indices'];flags=blockers(r)
    unknown=sum(not r['normalized_ingredients'][i]['quantity_clue'] for i in missing)
    if flags:priority='D'
    elif s['all_core_and_high_impact_mapped']:priority='A'
    elif not unknown and len(missing)<=2:priority='B'
    elif unknown<=2 and len(missing)<=4:priority='C'
    else:priority='D'
    return dict(priority=priority,missing_major_count=len(missing),unknown_major_quantity_count=unknown,
                screen_blockers=flags,reference_complete=s['all_core_and_high_impact_mapped'],
                missing_foods=[r['normalized_ingredients'][i]['food_text'] for i in missing],
                final_planning_qualified=False)

def run(bulk,quantities,extra=None):
    bulk=bulk.resolve();quantities=quantities.resolve()
    for folder in [bulk,quantities]:assert (folder/'validation.json').is_file(),str(folder)
    inputs=[bulk/'source-recipe-batches-bulk-reference.jsonl.gz',quantities/'quantity-choice-reference-candidates.jsonl.gz']
    if extra is not None:inputs.append(extra.resolve())
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('planning-master-%Y%m%dT%H%M%S%fZ');out.mkdir()
    db=sqlite3.connect(out/'master.sqlite');db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''CREATE TABLE recipes(recipe_id TEXT PRIMARY KEY,title TEXT,source_url TEXT,source_facts_json TEXT,source_facts_sha256 TEXT,selected_version INTEGER,status_json TEXT,facts_conflict INTEGER DEFAULT 0);
CREATE TABLE versions(version_id INTEGER PRIMARY KEY,recipe_id TEXT,artifact_path TEXT,artifact_sha256 TEXT,line_number INTEGER,record_sha256 TEXT,source_facts_sha256 TEXT,status_json TEXT,UNIQUE(artifact_path,line_number));
CREATE TABLE historical_membership(recipe_id TEXT PRIMARY KEY,evidence_json TEXT);
CREATE INDEX versions_recipe ON versions(recipe_id);''')
    counts=Counter();input_hashes={}
    for path in inputs:
        sha=digest(path);m=json.loads((path.parent/'manifest.json').read_text());assert sha==m['outputs_sha256'][path.name]
        rel=str(path.relative_to(ROOT));input_hashes[rel]=sha
        for number,raw in enumerate(gzip.open(path,'rt'),1):
            r=json.loads(raw);rid=r['recipe_id'];facts=source_facts(r);fh=fingerprint(facts);status=assess(r);sj=json.dumps(status,sort_keys=True)
            cur=db.execute('INSERT INTO versions(recipe_id,artifact_path,artifact_sha256,line_number,record_sha256,source_facts_sha256,status_json) VALUES(?,?,?,?,?,?,?)',(rid,rel,sha,number,hashlib.sha256(raw.encode()).hexdigest(),fh,sj));vid=cur.lastrowid
            previous=db.execute('SELECT source_facts_sha256,status_json FROM recipes WHERE recipe_id=?',(rid,)).fetchone()
            if previous is None:
                db.execute('INSERT INTO recipes(recipe_id,title,source_url,source_facts_json,source_facts_sha256,selected_version,status_json) VALUES(?,?,?,?,?,?,?)',(rid,r['title'],r['source_url'],json.dumps(facts,ensure_ascii=False),fh,vid,sj));counts['unique_materialized_recipe_ids']+=1
            else:
                counts['overlapping_recipe_versions']+=1
                if previous[0]!=fh:
                    db.execute('UPDATE recipes SET facts_conflict=1 WHERE recipe_id=?',(rid,));counts['source_fact_conflict_versions']+=1
                else:
                    old=json.loads(previous[1])
                    if (status['priority'],status['missing_major_count'],status['unknown_major_quantity_count'])<(old['priority'],old['missing_major_count'],old['unknown_major_quantity_count']):
                        db.execute('UPDATE recipes SET selected_version=?,status_json=? WHERE recipe_id=?',(vid,sj,rid));counts['existing_records_improved']+=1
            counts['version_rows']+=1
            if counts['version_rows']%10000==0:db.commit()
    historical=ROOT/'data/processed/m5-data/cohort-reconciliation-20261203T033348738253Z/historical-cohort-status.jsonl.gz'
    h=digest(historical);hm=json.loads((historical.parent/'manifest.json').read_text());assert h==hm['outputs_sha256'][historical.name];input_hashes[str(historical.relative_to(ROOT))]=h
    for raw in gzip.open(historical,'rt'):
        r=json.loads(raw);db.execute('INSERT INTO historical_membership VALUES(?,?)',(r['source_key'],raw));counts['historical_cohort_ids']+=1
    counts['historical_ids_linked_to_materialized_master']=db.execute('SELECT count(*) FROM historical_membership JOIN recipes USING(recipe_id)').fetchone()[0]
    counts['historical_ids_needing_source_materialization']=counts['historical_cohort_ids']-counts['historical_ids_linked_to_materialized_master']
    priorities=Counter();gaps=Counter();complete=0
    with (out/'work-queue.jsonl').open('w') as queue:
        for rid,vid,sj,conflict in db.execute('SELECT recipe_id,selected_version,status_json,facts_conflict FROM recipes ORDER BY recipe_id'):
            s=json.loads(sj)
            if conflict:s.update(priority='D',screen_blockers=s['screen_blockers']+['source_fact_version_conflict'])
            priorities[s['priority']]+=1;gaps.update(set(s['missing_foods']));complete+=s['reference_complete'] and not s['screen_blockers']
            queue.write(json.dumps(dict(recipe_id=rid,selected_version=vid,**s),ensure_ascii=False)+'\n')
    assert sum(priorities.values())==counts['unique_materialized_recipe_ids']
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert db.execute('SELECT count(*) FROM recipes r LEFT JOIN versions v ON r.selected_version=v.version_id WHERE v.version_id IS NULL OR r.recipe_id!=v.recipe_id').fetchone()[0]==0
    db.commit();db.execute('PRAGMA wal_checkpoint(TRUNCATE)');db.execute('PRAGMA journal_mode=DELETE');db.close()
    result=dict(schema_version='planning-master-1',target_qualified_recipes=100000,counts=dict(counts),work_priorities=dict(priorities),
                screened_reference_complete_before_near_dedup_and_quality_review=complete,top_shared_gaps=gaps.most_common(100),inputs_sha256=input_hashes,
                model_calls=0,newly_qualified_recipes=0,script_sha256=digest(Path(__file__)),
                limits=['Master rows are candidates, not final qualified recipes.','Versions retain references and hashes to immutable full records; include those artifacts when distributing the master.',
                        'Historical-only records are tracked separately and never inflated into the materialized recipe count.',
                        'Priority A still needs semantic quality evaluation and near-duplicate controls.'])
    snapshot=out/'implementation-snapshot/scripts/build_planning_master.py';snapshot.parent.mkdir(parents=True,exist_ok=True);snapshot.write_bytes(Path(__file__).read_bytes())
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (out/'validation.json').write_text(json.dumps(dict(sqlite_integrity='ok',selected_version_foreign_keys_valid=True,source_fact_conflicts_retained=True,input_hashes_verified=True,priority_total_matches_unique_ids=True),indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}},indent=2)+'\n')
    print(json.dumps(dict(output=str(out),counts=dict(counts),priorities=dict(priorities),screened_complete=complete)),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bulk',type=Path);p.add_argument('quantities',type=Path);a=p.parse_args();run(a.bulk,a.quantities)
