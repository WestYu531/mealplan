"""Recover source-specified ranges/optional amounts without inventing missing food.

Scans preserved source text for deduplicated, meal-hinted Gathered records.
No live model calls or release qualification. Existing datasets stay immutable.
"""
import csv,gzip,json,sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from audit_recipenlg import digest
from recover_recipe_evidence import compressed_text
from meal_agent.planning_quantity_normalization import PlanningRecovery as Recovery
from meal_agent.recipenlg_audit import string_list,recipe_identity
from meal_agent.source_quantity_choices_v2 import interpretation

def run():
    policy=json.loads((ROOT/'config/recipe_batch_policy.json').read_text());prior=ROOT/policy['recovery_run'];report=json.loads((prior/'report.json').read_text())
    recovery_policy=json.loads((ROOT/'config/recipe_recovery_policy.json').read_text())
    old=json.loads((ROOT/recovery_policy['previous_audit']/'report.json').read_text());sp=old['source_policy']
    source=ROOT/'data/raw/m5-data/recipenlg'/sp['revision']/sp['filename'];assert digest(source)==report['source_sha256']
    meta=prior/'per-recipe-recovery.jsonl.gz';manifest=json.loads((prior/'manifest.json').read_text());assert digest(meta)==manifest['outputs_sha256'][meta.name]
    selected={};counts=Counter();reasons=Counter()
    for raw in gzip.open(meta,'rt'):
        r=json.loads(raw)
        if r['source']!='Gathered' or not r['meal_hint'] or set(r['reference_statuses'])&set(policy['blocked_reference_statuses']):continue
        counts['source_consistent_gathered_meal_candidates']+=1
        if r['core_quantity_clues'] and not r['unknown_high_impact']:
            counts['already_main_quantity_ready']+=1;continue
        selected[r['original_csv_record']]=r['source_key']
    counts['quantity_blocked_candidates_examined']=len(selected)
    parser=Recovery(recovery_policy,json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('source-quantity-choices-v2-%Y%m%dT%H%M%S%fZ');out.mkdir()
    examples=[];csv.field_size_limit(10000000)
    with source.open(encoding='utf-8-sig',newline='') as handle,compressed_text(out/'recovered-source-candidates.jsonl.gz') as dst:
        for n,row in enumerate(csv.DictReader(handle),1):
            if n not in selected:continue
            assert recipe_identity(row['link'])==selected.pop(n)
            ingredients=string_list(row['ingredients']);choices=[interpretation(x,parser) for x in ingredients]
            major=[x for x in choices if x['interpreted_quantity']['role'] in {'core','high_impact'}]
            if not major or not any(x['interpreted_quantity']['role']=='core' for x in major):continue
            if not all(x['interpreted_quantity']['quantity_clue'] for x in major):continue
            recovered=[x for x in major if x['recovered_quantity_clue']]
            if not recovered and not any(x['project_choices'] for x in choices):continue
            counts['new_whole_recipe_quantity_ready_candidates']+=1
            for x in recovered:reasons.update(x['project_choices'])
            packet=dict(recipe_id=recipe_identity(row['link']),title=row['title'],source_url=row['link'],source='Gathered',original_csv_record=n,
                ingredients_original=ingredients,instructions_original=string_list(row['directions']),quantity_interpretations=choices,
                source_snapshot_sha256=report['source_sha256'],nutrition_mapping='pending',final_planning_qualified=False)
            dst.write(json.dumps(packet,ensure_ascii=False,sort_keys=True)+'\n')
            if len(examples)<50:examples.append(dict(recipe_id=packet['recipe_id'],title=row['title'],recovered_lines=[dict(original=x['original_raw_line'],interpretation=x['interpreted_text'],choices=x['project_choices'],source_range=x['source_range']) for x in recovered]))
    assert not selected
    files=['scripts/audit_source_quantity_choices_v2.py','scripts/check_source_quantity_choices.py','src/meal_agent/source_quantity_choices.py','src/meal_agent/source_quantity_choices_v2.py','src/meal_agent/planning_quantity_normalization.py','src/meal_agent/recipe_recovery.py','config/recipe_batch_policy.json','config/recipe_recovery_policy.json','config/main_ingredient_candidate_policy.json']
    hashes={}
    for name in files:
        p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes());hashes[name]=digest(p)
    result=dict(schema_version='source-quantity-choice-audit-1',counts=dict(counts),recovery_reasons=dict(reasons),source_sha256=report['source_sha256'],
        recovery_input_sha256=digest(meta),implementation_sha256=hashes,model_calls=0,newly_qualified_recipes=0,
        limits=['Quantity recovery only. Food profile, density, edible yields, nutrition, cuisine and near duplicates still need evaluation.',
                'Numerical source ranges use a declared midpoint estimate; optional quantified inputs remain included.',
                'True missing main-ingredient amounts and material ingredient alternatives remain unresolved.',
                'No existing source, active catalog, recipe count or nutrition fact is overwritten.'])
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n');(out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'outputs_sha256':{str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}},indent=2)+'\n')
    print(json.dumps(dict(output=str(out),**result)),flush=True)
    return out
if __name__=='__main__':run()
