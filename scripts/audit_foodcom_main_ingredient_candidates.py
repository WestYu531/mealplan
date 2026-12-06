"""Food.com candidate counts under the major-ingredient subtotal screen, not activation."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.calculability_audit import amount_parts, normalized
from meal_agent.data_prep import positive_integer, clean_text
from meal_agent.data_coverage import file_digest


def main():
    import pyarrow.parquet as pq
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus-run',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args()
    out=args.output_dir or ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('foodcom-main-candidates-%Y%m%dT%H%M%S%fZ')
    if out.exists() or (ROOT/'data/processed/m5-data').resolve() not in out.resolve().parents:raise ValueError('Choose a new output folder under data/processed/m5-data.')
    raw=ROOT/'data/raw/diet-data-check/recipes.parquet'
    clean=args.corpus_run/'clean/recipes_clean.parquet'
    manifest=json.loads((args.corpus_run/'manifest.json').read_text())
    fingerprints={'raw':file_digest(raw),'clean':file_digest(clean)}
    if fingerprints['raw']!=manifest['input_fingerprints']['data/raw/diet-data-check/recipes.parquet'] or fingerprints['clean']!=manifest['output_sha256']['clean/recipes_clean.parquet']:raise ValueError('Input snapshot mismatch.')
    rules_path=ROOT/'config/main_ingredient_candidate_policy.json';rules=json.loads(rules_path.read_text())
    ordinary=set(rules['ordinary_seasoning_whitelist']);qualifiers=re.compile(rules['qualifier_prefix_pattern']);high=re.compile(rules['high_impact_pattern'])
    tiers={}
    for batch in pq.ParquetFile(clean).iter_batches(columns=['source_recipe_id','lunch_candidate']):
        for row in batch.to_pylist():
            if row['source_recipe_id'] in tiers:raise ValueError('Duplicate retained ID.')
            tiers[row['source_recipe_id']]=row['lunch_candidate']
    counts=Counter();records=[];seen=set()
    for batch in pq.ParquetFile(raw).iter_batches(batch_size=4096,columns=['RecipeId','Name','RecipeIngredientParts','RecipeIngredientQuantities','RecipeServings','RecipeInstructions']):
        for row in batch.to_pylist():
            key=positive_integer(row['RecipeId'])
            if key not in tiers:continue
            if key in seen:raise ValueError('Duplicate raw retained ID.')
            seen.add(key);counts['retained_recipes']+=1
            parts=row['RecipeIngredientParts'] or [];quantities=row['RecipeIngredientQuantities'] or []
            scope=tiers[key];turkey=bool(re.search(r'\bturkey\b',(row['Name'] or '')+' '+' '.join(x for x in parts if isinstance(x,str)),re.I))
            if scope:counts['existing_lunch_candidates']+=1
            if not scope or turkey:continue
            counts['lunch_no_turkey']+=1
            if len(parts)!=len(quantities):counts['blocked_list_mismatch']+=1;continue
            counts['aligned_lunch_no_turkey']+=1
            if not parts or any(not clean_text(x) for x in parts) or positive_integer(row['RecipeServings']) is None or not row['RecipeInstructions'] or any(not clean_text(x) for x in row['RecipeInstructions']):
                counts['blocked_servings_or_fields']+=1;continue
            core=[];seasonings=[];important=[]
            for food_raw,quantity in zip(parts,quantities):
                food=normalized(food_raw);vague=bool(re.search(r'\b(?:to taste|as needed|as desired|optional)\b',food));alternative=bool(re.search(r'\bor\b',food))
                food=re.sub(r'\([^)]*\)','',food).split(',')[0].strip()
                food=re.sub(r'\b(?:to taste|as needed|as desired|optional)\b','',food).strip()
                while qualifiers.match(food):food=qualifiers.sub('',food,count=1)
                role='ordinary' if food in ordinary else 'high_impact' if high.search(food) else 'core_or_unclassified'
                kind,amount,unit=amount_parts(quantity if isinstance(quantity,str) else '')
                known=kind=='number' and not vague and not alternative
                item={'food':food_raw,'raw_quantity':quantity,'role':role,'positive_quantity_available':known,'unit_missing':known and not unit}
                (seasonings if role=='ordinary' else important if role=='high_impact' else core).append(item)
            if not core:counts['blocked_no_core_recognized']+=1;continue
            if any(not item['positive_quantity_available'] for item in core):counts['blocked_core_quantity']+=1;continue
            counts['major_ingredient_quantity_candidates']+=1
            high_unknown=[item for item in important if not item['positive_quantity_available']]
            counts['candidates_high_impact_unknown' if high_unknown else 'candidates_high_impact_quantities_present']+=1
            if any(item['unit_missing'] for item in core):counts['candidates_core_unit_missing']+=1
            records.append({'source_key':f'foodcom:{key}','title':row['Name'],'servings':row['RecipeServings'],'core_or_unclassified':core,'ordinary_seasonings':seasonings,'high_impact':important,'high_impact_unknown':high_unknown,'pairing_status':'equal_original_array_lengths_only_not_source_verified','precise_calculation_ready':False})
    assert seen==set(tiers)
    assert counts['lunch_no_turkey']==counts['blocked_list_mismatch']+counts['blocked_servings_or_fields']+counts['blocked_no_core_recognized']+counts['blocked_core_quantity']+counts['major_ingredient_quantity_candidates']
    assert counts['major_ingredient_quantity_candidates']==counts['candidates_high_impact_unknown']+counts['candidates_high_impact_quantities_present']
    assert fingerprints=={'raw':file_digest(raw),'clean':file_digest(clean)}
    report={'counts':dict(counts),'rules':rules,'input_sha256':fingerprints,'candidate_policy_sha256':file_digest(rules_path),'script_sha256':file_digest(Path(__file__)),
        'scope':'Source quantity clues for later review/estimation only. No LLM completions, mass recovery, food mapping or nutrient calculation.',
        'limits':['Food.com lunch label is its existing exclusion-based heuristic, not the five Allrecipes category hints; the two populations are not directly comparable.',
            'Equal original list lengths do not verify ingredient-quantity pairing.',
            'Unknown source units remain unknown; positive numeric tokens are not gram values.',
            'Ordinary seasoning/major ingredient roles use the same unreviewed keyword policy as the Allrecipes screen.',
            'No Western cuisine or cooking suitability certification; no source recipe or catalog was activated.'],
        'model_calls':0,'mass_estimates_generated':0,'activated_recipes':0}
    out.mkdir(parents=True)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    with (out/'candidate-records.jsonl').open('w') as handle:
        for row in records:handle.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    (out/'manifest.json').write_text(json.dumps({'output_sha256':{p.name:file_digest(p) for p in out.iterdir()}},indent=2)+'\n')
    print(json.dumps({'report':str(out/'report.json'),'counts':dict(counts),'qualified':0}))

if __name__=='__main__':main()
