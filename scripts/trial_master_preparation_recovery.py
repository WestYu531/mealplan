"""A fixed 1,000-recipe A/B/C trial using existing source-backed proxies.

Coverage is an automated outcome, not an independently measured accuracy rate.
"""
import gzip,hashlib,heapq,json,sqlite3,sys
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from apply_bulk_food_mappings import SUMMARY,FIELD,previous_nutrition,summarize
from build_planning_master import source_facts,fingerprint
from meal_agent.preparation_proxy import PreparationProxy
from meal_agent.planning_release_audit import blockers

def run():
    master=ROOT/json.loads((ROOT/'data/processed/m5-data/latest-planning-master.json').read_text())['master']
    assert (master/'validation.json').is_file()
    db=sqlite3.connect(master/'master.sqlite');samples={p:[] for p in 'ABC'};sizes={'A':200,'B':400,'C':400}
    for rid,vid,sj,conflict in db.execute('SELECT recipe_id,selected_version,status_json,facts_conflict FROM recipes'):
        p=json.loads(sj)['priority']
        if p not in samples or conflict:continue
        value=-int(hashlib.sha256(('trial-20261203:'+rid).encode()).hexdigest(),16);entry=(value,rid,vid)
        if len(samples[p])<sizes[p]:heapq.heappush(samples[p],entry)
        elif entry>samples[p][0]:heapq.heapreplace(samples[p],entry)
    selected=defaultdict(dict);hashes={}
    for p,rows in samples.items():
        assert len(rows)==sizes[p]
        for _,rid,vid in rows:
            path,h,n,rh=db.execute('SELECT artifact_path,artifact_sha256,line_number,record_sha256 FROM versions WHERE version_id=?',(vid,)).fetchone()
            selected[path][n]=(rid,p,rh);hashes[path]=h
    db.close();proxy=PreparationProxy(ROOT)
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('master-recovery-trial-%Y%m%dT%H%M%S%fZ');out.mkdir();counts={p:Counter() for p in samples};review=[]
    with compressed_text(out/'trial-recipes.jsonl.gz') as dst:
        for path,wanted in selected.items():
            assert digest(ROOT/path)==hashes[path]
            for n,raw in enumerate(gzip.open(ROOT/path,'rt'),1):
                if n not in wanted:continue
                rid,p,h=wanted.pop(n);assert hashlib.sha256(raw.encode()).hexdigest()==h
                r=json.loads(raw);assert r['recipe_id']==rid;facts=fingerprint(source_facts(r));c=counts[p];c['recipes']+=1;before=r[SUMMARY]['all_core_and_high_impact_mapped'] and not blockers(r);c['reference_complete_before']+=before;changed=[]
                for i,l in enumerate(r['normalized_ingredients']):
                    if previous_nutrition(l) or l.get(FIELD,{}).get('status')=='reference_nutrition_estimate_available':continue
                    result=proxy.convert(l)
                    if result is not None:l[FIELD]=result;changed.append(i);c['new_proxy_lines']+=1
                r[SUMMARY]=summarize(r);after=r[SUMMARY]['all_core_and_high_impact_mapped'] and not blockers(r)
                c['reference_complete_after']+=after;c['newly_reference_complete']+=after and not before
                assert facts==fingerprint(source_facts(r)) and r['final_planning_qualified'] is False
                packet=dict(stratum=p,original_artifact=path,original_line_number=n,recipe=r,new_proxy_indices=changed,quality_verdict=None)
                dst.write(json.dumps(packet,ensure_ascii=False,sort_keys=True)+'\n')
                if changed:review.append(dict(recipe_id=rid,title=r['title'],changes=[dict(original=r['normalized_ingredients'][i]['raw_line'],reference=r['normalized_ingredients'][i][FIELD]) for i in changed],verdict=None))
            assert not wanted
    report=dict(schema_version='master-recovery-trial-1',stratum_counts={p:dict(c) for p,c in counts.items()},master=str(master.relative_to(ROOT)),inputs_sha256=hashes,selection_seed='trial-20261203',model_calls=0,newly_qualified_recipes=0,implementation_sha256={p:digest(ROOT/p) for p in ['scripts/trial_master_preparation_recovery.py','src/meal_agent/preparation_proxy.py']},limits=['Stratified coverage trial; not a corpus-wide accuracy or final qualification claim.','Shape proxies preserve food and state descriptors, but their density approximation requires quality evaluation.'])
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');(out/'proxy-review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps(dict(output=str(out),**report)),flush=True)
if __name__=='__main__':run()
