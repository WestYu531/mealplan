"""Whole-record recovery using existing caches and an immutable master.

No paid calls. Outputs remain candidates until semantic quality evaluation.
"""
import argparse,gzip,json,sqlite3,sys,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from apply_bulk_food_mappings import load_proposals,previous_nutrition,key,SUMMARY,FIELD,summarize
from meal_agent.cached_profile_transfer import CachedProfileTransfer
from meal_agent.planning_release_audit import blockers
from build_planning_master import source_facts,fingerprint

def run(master,job):
    master=master.resolve();job=job.resolve();proposals,jr,state,receipts,_=load_proposals(job,allow_partial=True)
    cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text());archive=ROOT/cfg['source_archive'];assert digest(archive)==jr['source_usda_sha256']
    with zipfile.ZipFile(archive) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
    transfer=CachedProfileTransfer(proposals,foods);db=sqlite3.connect(master/'master.sqlite');selected=defaultdict(dict);hashes={}
    for rid,path,sha,n,rh in db.execute('SELECT r.recipe_id,v.artifact_path,v.artifact_sha256,v.line_number,v.record_sha256 FROM recipes r JOIN versions v ON r.selected_version=v.version_id WHERE r.facts_conflict=0'):
        selected[path][n]=(rid,rh);hashes[path]=sha
    db.close();out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('cached-transfer-%Y%m%dT%H%M%S%fZ');out.mkdir()
    (out/'annotation-state-snapshot.json').write_text(json.dumps(state,indent=2)+'\n');counts=Counter();failures=Counter();gaps=Counter()
    with compressed_text(out/'recovered-master-candidates.jsonl.gz') as dst:
        for path,wanted in selected.items():
            assert digest(ROOT/path)==hashes[path]
            for n,raw in enumerate(gzip.open(ROOT/path,'rt'),1):
                if n not in wanted:continue
                rid,_=wanted.pop(n);r=json.loads(raw);assert rid==r['recipe_id'];facts=fingerprint(source_facts(r));counts['recipes_processed']+=1
                before=r[SUMMARY]['all_core_and_high_impact_mapped'] and not blockers(r)
                for l in r['normalized_ingredients']:
                    if previous_nutrition(l) or l.get(FIELD,{}).get('status')=='reference_nutrition_estimate_available':continue
                    normalized=key(l)[0]
                    if normalized in {'garlic salt','celery salt','salt seasoned','seasoned salt'}:
                        q=Fraction(l['quantity_rational']) if l['quantity_rational'] else None
                        small=(not l['quantity_clue']) or (l['unit']=='teaspoon' and q<=3) or (l['unit']=='tablespoon' and q<=1) or (l['kind']=='mass' and Fraction(l['source_input_mass_g_rational'])<=10)
                        if small:
                            l.update(original_role_before_seasoning_policy=l['role'],role='ordinary',seasoning_policy='ordinary-salt-blend-small-amount-1',nutrition_omission_note='Ordinary seasoning omitted from major-input subtotal; sodium and minor nutrients are not assumed zero.');counts['ordinary_salt_blend_lines']+=1
                    result=transfer.convert(l,normalized)
                    if result is not None:l[FIELD]=result;counts['new_reference_lines']+=1
                r[SUMMARY]=summarize(r);flags=blockers(r);after=r[SUMMARY]['all_core_and_high_impact_mapped'] and not flags
                r['release_screen_blockers']=flags;r['recovery_stage']='cached-profile-transfer-1'
                counts['screened_reference_complete_before']+=before;counts['screened_reference_complete_after']+=after;counts['newly_screened_reference_complete']+=after and not before
                failures.update(flags)
                for i in r[SUMMARY]['unresolved_major_indices']:gaps[r['normalized_ingredients'][i]['food_text']]+=1
                assert facts==fingerprint(source_facts(r)) and r['final_planning_qualified'] is False
                dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
            assert not wanted
    report=dict(schema_version='cached-profile-transfer-1',counts=dict(counts),screen_blockers=dict(failures),top_remaining_gaps=gaps.most_common(100),master=str(master.relative_to(ROOT)),inputs_sha256=hashes,cached_response_sha256=receipts,completed_annotation_cases=len(state['completed_case_ids']),model_calls=0,newly_qualified_recipes=0,implementation_sha256={p:digest(ROOT/p) for p in ['scripts/apply_cached_profile_transfer.py','src/meal_agent/cached_profile_transfer.py']},limits=['Reference coverage is not final recipe qualification.','Cached food identities still require semantic quality evaluation.','Only compatible source-backed portions are used; uncertain identities and missing main quantities remain unresolved.'])
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(out/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in out.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps(dict(output=str(out),counts=dict(counts))),flush=True);return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('master',type=Path);p.add_argument('job',type=Path);a=p.parse_args();run(a.master,a.job)
