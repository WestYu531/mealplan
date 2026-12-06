"""Normalize units and check same-source recipe variants across full RecipeNLG.

Requires the completed pinned audit and reference inputs. Outputs are evidence
packets for later mass/profile mapping, not an active or qualified recipe release.
"""
import argparse
import ast
from collections import Counter
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import heapq
import io
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
from meal_agent.recipe_recovery import Recovery, methods_digest
from meal_agent.recipenlg_audit import string_list, recipe_identity, explicit_servings, title_key, joined_servings
from audit_recipenlg import MEAL, NON_MEAL, TURKEY, integer, digest


@contextmanager
def compressed_text(path):
    with path.open('wb') as raw:
        with gzip.GzipFile(filename='', fileobj=raw, mode='wb', compresslevel=1, mtime=0) as compressed:
            with io.TextIOWrapper(compressed,encoding='utf-8') as text:
                yield text


def reference_index(root, out, previous):
    import pyarrow.parquet as pq
    db = sqlite3.connect(out/'recipe-reference-variants.sqlite')
    db.execute('PRAGMA synchronous=OFF')
    db.execute('CREATE TABLE variants(source_key TEXT, payload TEXT)')
    counts=Counter()
    def add(key,title,servings,ingredients,quantities,steps,kind,source,row):
        if not key:
            return
        payload={'title_key':title_key(title),'servings':integer(servings),'ingredients':ingredients,
                 'quantities':quantities,'method_hash':methods_digest(steps),'kind':kind,'source':source,'row':row}
        db.execute('INSERT INTO variants VALUES(?,?)',(key,json.dumps(payload,ensure_ascii=False,separators=(',',':'))))
        counts[source]+=1
    refs=previous['reference_inputs']['files']
    for item in refs:
        path=root/item['path']
        if digest(path)!=item['sha256']:
            raise ValueError('Reference changed: '+item['path'])
        if path.suffix=='.parquet':
            n=0
            fields=['recipe_id','title','servings','ingredient_names','ingredient_quantities_raw','instructions']
            for batch in pq.ParquetFile(path).iter_batches(batch_size=32768,columns=fields):
                for r in batch.to_pylist():
                    n+=1
                    add(r['recipe_id'],r['title'],r['servings'],r['ingredient_names'],r['ingredient_quantities_raw'],r['instructions'],'food_names','foodcom',n)
        elif 'culinary-zenodo' in str(path):
            with path.open(encoding='latin-1',newline='') as handle:
                for n,r in enumerate(csv.DictReader(handle,delimiter=';'),1):
                    if None in r or any(v is None for v in r.values()):
                        continue
                    value=r['Servings']
                    try:
                        parsed=ast.literal_eval(value)
                        if isinstance(parsed,list) and parsed:
                            value=parsed[0]
                    except (ValueError,SyntaxError):
                        pass
                    ingredients=string_list(r['Ingredients_Raw'])
                    if ingredients:
                        add(recipe_identity(r['URL']),r['Name'],value,ingredients,[],string_list(r['Instructions']) or [],'full_lines','culinary',n)
        else:
            with path.open(encoding='utf-8-sig',newline='') as handle:
                for n,r in enumerate(csv.DictReader(handle),1):
                    ingredients=[x.strip() for x in r['ingredients'].split(';') if x.strip()]
                    steps=string_list(r['instructions_list']) or ([r['directions']] if r['directions'].strip() else [])
                    add(recipe_identity(r['url']),r['title'],r['servings'],ingredients,[],steps,'full_lines','allrecipes',n)
    db.execute('CREATE INDEX variants_source_key ON variants(source_key)')
    db.commit()
    return db,dict(counts)


def run(root=ROOT,output=None):
    policy_path=root/'config/recipe_recovery_policy.json'
    policy=json.loads(policy_path.read_text())
    previous_dir=root/policy['previous_audit']
    previous=json.loads((previous_dir/'report.json').read_text())
    previous_manifest=json.loads((previous_dir/'manifest.json').read_text())
    index_path=previous_dir/'identity-index.sqlite'
    assert digest(index_path)==previous_manifest['outputs_sha256']['identity-index.sqlite']
    source_policy=previous['source_policy']
    source=root/'data/raw/m5-data/recipenlg'/source_policy['revision']/source_policy['filename']
    assert digest(source)==source_policy['expected_sha256']
    output=output or root/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('recipe-recovery-%Y%m%dT%H%M%S%fZ')
    if output.exists() or (root/'data/processed/m5-data').resolve() not in output.resolve().parents:
        raise ValueError('Choose a new output under data/processed/m5-data')
    protected=[root/'data/verified/western_catalog.json',root/'data/verified/meal_prep_library.json']
    before={str(p.relative_to(root)):digest(p) for p in protected}
    output.mkdir(parents=True)
    for name in ['scripts/recover_recipe_evidence.py','src/meal_agent/recipe_recovery.py','src/meal_agent/recipenlg_audit.py','src/meal_agent/allrecipes_audit.py','scripts/audit_recipenlg.py','config/recipe_recovery_policy.json','config/main_ingredient_candidate_policy.json','config/allrecipes_audit_policy.json']:
        target=output/'implementation-snapshot'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((root/name).read_bytes())
    rows_to_keep=bytearray(previous['counts']['raw_rows']+1)
    db=sqlite3.connect(f'file:{index_path}?mode=ro',uri=True)
    for (n,) in db.execute('SELECT original_row FROM contents'):
        rows_to_keep[n]=1
    db.close()
    prior={}
    with gzip.open(previous_dir/'quantity-and-yield-candidates.jsonl.gz','rt',encoding='utf-8') as handle:
        for line in handle:
            r=json.loads(line)
            prior[r['source_key']]=r['quantity_screen']['core_explicit_units']
    db,reference_counts=reference_index(root,output,previous)
    screen_policy=json.loads((root/'config/main_ingredient_candidate_policy.json').read_text())
    recovery=Recovery(policy,screen_policy)
    old_units=set()
    old_policy=json.loads((root/'config/allrecipes_audit_policy.json').read_text())
    for field in ['mass_units','volume_units','count_units']:
        old_units.update(old_policy[field])
    counts=Counter()
    by_source={}
    compare_counts=Counter()
    alias_counts=Counter()
    sample=[]
    candidate_keys=set()
    csv.field_size_limit(10000000)
    with source.open(encoding='utf-8-sig',newline='') as handle, compressed_text(output/'per-recipe-recovery.jsonl.gz') as decisions, compressed_text(output/'normalized-candidates.jsonl.gz') as packets:
        for n,row in enumerate(csv.DictReader(handle),1):
            counts['raw_rows_scanned']+=1
            if not rows_to_keep[n]:
                continue
            key=recipe_identity(row['link'])
            lines=string_list(row['ingredients'])
            steps=string_list(row['directions'])
            if not key or not lines or not steps:
                raise ValueError('Previously retained record no longer parses')
            counts['deduplicated_complete_records']+=1
            label=row['source']
            tally=by_source.setdefault(label,Counter())
            tally['deduplicated_complete_records']+=1
            normalized=recovery.recipe(lines)
            parsed=normalized['parsed_lines']
            restored=[x for x in parsed if x['unit_alias'] and x['unit_alias'].rstrip('.') not in old_units and not x['unit_ambiguous']]
            for x in restored:
                alias_counts[x['unit_alias']]+=1
            counts['unit_alias_normalized_lines']+=len(restored)
            counts['recipes_with_unit_alias_normalization']+=bool(restored)
            counts['direct_source_input_mass_lines']+=normalized['source_input_mass_lines']
            counts['package_gross_mass_lines']+=normalized['package_gross_mass_lines']
            counts['ambiguous_unit_lines_unresolved']+=normalized['ambiguous_unit_lines']
            refs=[json.loads(x[0]) for x in db.execute('SELECT payload FROM variants WHERE source_key=?',(key,))]
            comparisons=[recovery.compare(row['title'],lines,r,legacy=label=='Recipes1M',steps=steps) for r in refs]
            compare_counts.update(c['status'] for c in comparisons)
            strong=[c for c in comparisons if c['numeric_quantities_agree']]
            strong_values={c['servings'] for c in strong if c['servings'] is not None}
            explicit=explicit_servings(steps)
            strict_conflict=explicit['conflict'] or len(strong_values)>1 or (explicit['servings'] is not None and strong_values and strong_values!={explicit['servings']})
            servings=None if strict_conflict else explicit['servings'] or (next(iter(strong_values)) if strong_values else None)
            old_join=joined_servings(key,row['title'],{key:[(r['title_key'],r['servings'],r['source']) for r in refs]})
            provisional_conflict=explicit['conflict'] or old_join['reference_conflict'] or (explicit['servings'] is not None and old_join['servings'] is not None and explicit['servings']!=old_join['servings'])
            provisional=None if provisional_conflict else explicit['servings'] or old_join['servings']
            turkey=bool(TURKEY.search(row['title']+' '+' '.join(lines)))
            meal=bool(MEAL.search(row['title']+' '+' '.join(lines))) and not NON_MEAL.search(row['title']) and not turkey
            broad=bool(meal and normalized['core_quantity_clues'] and provisional is not None)
            # Legacy input amounts remain unverified unless all ordered quantities
            # can be crosschecked against source metadata. Proposals do not pass.
            legacy_unverified=label=='Recipes1M' and not strong
            mapping=bool(meal and normalized['core_quantity_clues'] and servings is not None and not legacy_unverified)
            counts['source_id_reference_matches']+=bool(refs)
            counts['ordered_ingredient_identity_matches']+=any(c['ingredient_identity_agrees'] for c in comparisons)
            counts['ordered_identity_and_numeric_quantity_matches']+=bool(strong)
            counts['partial_reference_name_recovery_and_full_quantity_matches']+=any(c['partial_reference_names_recovered'] and c['numeric_quantities_agree'] for c in comparisons)
            counts['strong_comparison_and_method_text_matches']+=any(c['numeric_quantities_agree'] and c['method_text_exact'] for c in comparisons)
            counts['reference_array_alignment_unavailable_recipes']+=any(c['status']=='reference_quantity_alignment_unavailable' for c in comparisons)
            counts['legacy_fraction_repair_proposal_recipes']+=any(c['fraction_damage_proposals'] for c in comparisons)
            counts['strict_serving_conflicts']+=bool(strict_conflict)
            counts['yield_evidence_after_ingredient_and_quantity_check']+=servings is not None
            counts['meal_quantity_provisional_yield_candidates']+=broad
            counts['eligible_to_attempt_mass_and_profile_mapping']+=mapping
            counts['mapping_candidates_all_core_units_recognized']+=mapping and normalized['core_units_recognized']
            counts['mapping_candidates_no_unknown_high_impact']+=mapping and not normalized['unknown_high_impact']
            tally['meal_quantity_provisional_yield_candidates']+=broad
            tally['eligible_to_attempt_mass_and_profile_mapping']+=mapping
            tally['mapping_candidates_all_core_units_recognized']+=mapping and normalized['core_units_recognized']
            if key in prior:
                counts['previous_meal_candidates_rechecked']+=1
                counts['previous_meal_candidates_core_units_after_normalization']+=normalized['core_units_recognized']
                counts['previous_meal_candidates_core_units_newly_recognized']+=normalized['core_units_recognized'] and not prior[key]
                counts['previous_meal_candidates_missing_stricter_yield_evidence']+=servings is None
            small={'source_key':key,'original_csv_record':n,'source':label,'unit_alias_lines':len(restored),
                   'core_quantity_clues':normalized['core_quantity_clues'],'core_units_recognized':normalized['core_units_recognized'],
                   'reference_statuses':[c['status'] for c in comparisons], 'servings_after_comparison':servings,
                   'servings_provisional':provisional,'meal_hint':bool(meal),'broad_candidate':broad,
                   'eligible_for_mass_mapping':mapping,'legacy_amounts_unverified':bool(legacy_unverified),
                   'unknown_high_impact':normalized['unknown_high_impact'],'precise_calculation_ready':False}
            decisions.write(json.dumps(small,ensure_ascii=False,sort_keys=True)+'\n')
            if broad or mapping:
                candidate_keys.add(key)
                packet={**small,'title':row['title'],'source_url':row['link'],'ingredients_original':lines,
                        'normalized_ingredients':parsed,'steps_original':steps,'explicit_servings':explicit,
                        'reference_comparisons':comparisons,'form_and_recipe_version_review_required':True,
                        'nutrition_scope_if_high_impact_missing':'main_ingredient_subtotal_only'}
                packets.write(json.dumps(packet,ensure_ascii=False,sort_keys=True)+'\n')
            score=int(hashlib.sha256(('6120|'+key).encode()).hexdigest(),16)
            entry=(-score,key,{**small,'title':row['title'],'ingredients_original':lines,'normalized_ingredients':parsed,'reference_comparisons':comparisons})
            if len(sample)<1000:
                heapq.heappush(sample,entry)
            elif score < -sample[0][0]:
                heapq.heapreplace(sample,entry)
            if n%100000==0:
                progress={'raw_rows':n,'complete_records':counts['deduplicated_complete_records'],'mapping_candidates':counts['eligible_to_attempt_mass_and_profile_mapping']}
                (output/'progress.json').write_text(json.dumps(progress,sort_keys=True)+'\n')
                print(json.dumps(progress),flush=True)
    db.close()
    assert counts['raw_rows_scanned']==previous['counts']['raw_rows']
    assert counts['deduplicated_complete_records']==previous['counts']['unique_source_and_exact_content']
    assert before=={str(p.relative_to(root)):digest(p) for p in protected}
    report={'schema_version':policy['schema_version'],'qualified_recipe_goal':100000,'counts':dict(counts),
            'counts_by_source':{k:dict(v) for k,v in by_source.items()},'reference_comparison_statuses':dict(compare_counts),
            'normalized_aliases':dict(alias_counts.most_common()),'reference_rows':reference_counts,
            'source_sha256':source_policy['expected_sha256'],'previous_audit_report_sha256':digest(previous_dir/'report.json'),
            'policy_sha256':digest(policy_path),'implementation_sha256':{name:digest(root/name) for name in ['scripts/recover_recipe_evidence.py','src/meal_agent/recipe_recovery.py','src/meal_agent/recipenlg_audit.py','src/meal_agent/allrecipes_audit.py','scripts/audit_recipenlg.py']},
            'dependency_policy_sha256':{name:digest(root/'config'/name) for name in ['main_ingredient_candidate_policy.json','allrecipes_audit_policy.json']},
            'protected_active_hashes':before,'qualified_new_recipes':0,'activated_recipes':0,'model_calls':0,
            'candidate_source_key_count':len(candidate_keys),'scope':policy['scope'],
            'limits':['Mass values are source-input or gross package mass, not certified edible mass.',
                      'No volume/count density conversion, USDA mapping, nutrition calculation or LLM estimate was made.',
                      'Matching ordered identities and numbers is evidence, not certification of cooking form, package size or recipe version.',
                      'Legacy slash-loss cases are proposals only, not automatic numeric corrections.',
                      'Provisional yield candidates may fail stricter ingredient comparison; they are not qualified.',
                      'Meal keyword rules are unchanged from the prior audit and are not Western-cuisine or lunch certification.',
                      'The 100000 high-quality planning-recipe goal remains unachieved.']}
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (output/'candidate-source-keys.json').write_text(json.dumps(sorted(candidate_keys))+'\n')
    (output/'review-sample-1000.json').write_text(json.dumps([x[2] for x in sorted(sample,key=lambda x:(-x[0],x[1]))],ensure_ascii=False,indent=2)+'\n')
    lines=['# Recipe unit and source-variant recovery','','These are normalization/evidence outputs, not a qualified planning release.','','| Check | Count |','|---|---:|']
    lines += [f'| {k} | {v:,} |' for k,v in counts.items()]
    lines += ['','## Limits','']+['- '+x for x in report['limits']]
    (output/'report.md').write_text('\n'.join(lines)+'\n')
    (output/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in output.iterdir() if p.is_file() and p.name not in ['manifest.json','progress.json']}},indent=2)+'\n')
    print(json.dumps({'report':str(output/'report.md'),'counts':dict(counts),'by_source':report['counts_by_source'],'qualified_new_recipes':0}),flush=True)
    return output,report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args()
    run(output=args.output_dir)
