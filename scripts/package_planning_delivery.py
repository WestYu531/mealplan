"""Publish exactly 100k only after structural and sampled semantic review gates."""
import argparse,copy,gzip,hashlib,json,shutil,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts')]
from run_local_food_completion import atomic,sha
from recover_recipe_evidence import compressed_text
from render_delivery_report import run as render_profile

def run(selection,output):
 validation=json.loads((selection/'independent-validation.json').read_text());review=json.loads((selection/'semantic-review/report.json').read_text());input_sha=sha(selection/'recipe-candidates.jsonl.gz')
 assert validation['status']=='passed_structural_checks' and validation['candidate_sha256']==input_sha and validation['counts']['recipes_checked']==100000
 assert review['status']=='completed' and review['reviewed']==review['requested'] and review['reviewed']>=300 and review['failed']==0 and review['uncertain']==0 and review['format_errors']==0,'Semantic review must have no outstanding flagged sample records'
 assert review['sample_sha256']==sha(selection/'semantic-review-sample.jsonl')
 if output.exists():raise ValueError('Preserve existing delivery output')
 output.mkdir(parents=True);foods={};roles=Counter();basis=Counter();prescriptions=0;estimated=0;ids=[];categories=Counter()
 with compressed_text(output/'recipes.jsonl.gz') as dst,compressed_text(output/'frozen-annotations.jsonl.gz') as ann:
  for raw in gzip.open(selection/'recipe-candidates.jsonl.gz','rt'):
   r=json.loads(raw);r['qualification_status']='released_project_standardized_recipe';r['dataset_contract']='mealplan-research-input-estimates-1';r['schema_version']='mealplan-standardized-recipe-1'
   for ingredient in r['ingredients']:
    for old,new in [('source_quantity_rational','interpreted_quantity_rational'),('source_unit','interpreted_unit'),('source_measure_kind','interpreted_measure_kind')]:ingredient[new]=ingredient.pop(old)
    reference=ingredient['nutrition_reference']
    if reference and reference.get('model_case_id'):
     reference['raw_annotation_notes_not_verified_as_author_facts']=reference.get('assumptions',[])
     reference['assumptions']=['Food profile is a USDA nutrition-reference proxy, not an assertion of the original author brand or unspecified variety.', 'Edible input weight '+reference['estimated_edible_grams']+' g, basis '+reference['weight_basis']+'. Source text and explicit project quantity choices remain separate.']
   decision=[{k:x[k] for k in ['project_food_text','role','interpreted_quantity_rational','interpreted_unit','interpreted_measure_kind','quantity_interpretation','nutrition_reference']} for x in r['ingredients']]
   fingerprint=hashlib.sha256(json.dumps(decision,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest();r['project_annotation_sha256']=fingerprint;r['project_version_id']=hashlib.sha256((r['recipe_id']+'|'+fingerprint).encode()).hexdigest()
   roles.update(r['meal_component_roles']);prescribed=False
   for x in r['ingredients']:
    ref=x['nutrition_reference']
    if not ref:continue
    foods[str(ref['fdc_id'])]={k:ref[k] for k in ['description','food_category','per_100g']};basis[ref['weight_basis']]+=1;estimated+=ref['weight_is_estimate'];categories[ref['food_category']]+=1
    prescribed|=ref['weight_basis']=='bounded_minor_material_project_dose'
   prescriptions+=prescribed;ids.append(r['recipe_id']);dst.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
   a=copy.deepcopy(r)
   for k in ['title','ingredients_original','instructions_original','estimated_batch_input_nutrients','estimated_batch_input_mass_g']:a.pop(k)
   for x in a['ingredients']:
    x.pop('original_text');ref=x['nutrition_reference']
    if ref:
     for k in ['description','food_category','source_url','per_100g','nutrients','estimated_edible_grams']:ref.pop(k)
   ann.write(json.dumps(a,ensure_ascii=False,sort_keys=True)+'\n')
 assert len(ids)==len(set(ids))==100000
 atomic(output/'recipe-order.json',ids);atomic(output/'usda-used-foods.json',foods)
 atomic(output/'quality-report.json',dict(released_source_recipes=100000,distinct_source_ids=len(set(ids)),structural_validation=validation,candidate_selection=json.loads((selection/'report.json').read_text()),compiler_provenance=json.loads((selection.parent/'report.json').read_text()),sampled_semantic_review={k:v for k,v in review.items() if k!='results'},review_limits='Source-constrained Google-model-assisted sample review is not independent expert nutrition validation or a clinical accuracy estimate. The fixed acceptance sample is at least 300 records; diagnostic reviews and subsequent exclusions are separately retained.',meal_roles=dict(roles),food_categories=dict(categories),weight_bases=dict(basis),estimated_weight_input_count=estimated,recipes_with_one_bounded_missing_quantity=prescriptions,nutrition_scope='Major recipe input subtotal using USDA proxies and disclosed project weights; ordinary omitted seasonings are not assumed zero.',external_original_webpages_all_live_checked=False))
 (output/'release-tooling-snapshot').mkdir()
 for name in ['select_planning_delivery.py','validate_planning_delivery.py','review_delivery_sample_google.py','package_planning_delivery.py','finalize_frozen_100k.py','render_delivery_report.py']:
  shutil.copyfile(ROOT/'scripts'/name,output/'release-tooling-snapshot'/name)
 shutil.copytree(selection.parent/'implementation-snapshot',output/'compiler-implementation-snapshot');shutil.copyfile(selection.parent/'implementation-lock.json',output/'compiler-implementation-lock.json');shutil.copyfile(selection/'semantic-review-sample.jsonl',output/'semantic-review-sample.jsonl');shutil.copyfile(ROOT/'scripts/rebuild_delivery_from_annotations.py',output/'rebuild.py');shutil.copytree(selection/'semantic-review',output/'semantic-review');shutil.copyfile(selection/'independent-validation.json',output/'independent-validation.json')
 readme='''# MealPlan: 100,000 project-standardized source recipes

This is an educational research dataset. Each row is one distinct original source recipe, with original title, ingredient text, instructions and source link retained. Food variants, household weights, nominal package sizes and at most one bounded missing minor quantity may be explicit project adaptations. These are not author measurements. Macro totals describe estimated recipe INPUTS, not measured finished meals or medical nutrition values. Ordinary omitted seasonings are not treated as zero; sodium and micronutrient targets are unsupported.

## Files
- `recipes.jsonl.gz`: exactly 100,000 English-corpus source recipes, ingredient references, weights, methods, citations and estimated input macros.
- `frozen-annotations.jsonl.gz`: frozen decisions needed for deterministic reconstruction without another model call.
- `usda-used-foods.json`: pinned USDA reference subset used for the macro calculations.
- `quality-report.json`, `independent-validation.json`, `semantic-review/`: actual checks and explicitly labeled automated review.
- `manifest.json`: file checksums.

## Quantity fields
`original_text` is preserved author text. `interpreted_quantity_rational`, `interpreted_unit` and `interpreted_measure_kind` describe the parsed/project interpretation, not a claim of author measurements. `quantity_interpretation` identifies source ranges, project choices and missing-quantity prescriptions. `estimated_edible_grams_rational` is the frozen weight used for macro calculation.

## Quality evaluation
Every selected row is checked against the original corpus and every macro equation is recalculated from the pinned USDA reference. A deterministic hash-selected sample of at least 300 source recipes is additionally reviewed against source text by the Google model, after injected error controls. Flagged ingredient/reference pairs are excluded across the selection and replacement records are reviewed. This is automated sample evaluation, not a guarantee of error-free data or expert nutrition certification. See the actual reviewed count and results in quality-report.json; exploratory diagnostic failures are not counted as successful release checks.

## Rebuild
Use Python 3.10+ with the standard library only:

```
python rebuild.py --package . --source /path/to/RecipeNLG_dataset.csv --output rebuilt.jsonl.gz
```

The script checks source facts, reattaches the original text, recomputes all macro values from the frozen USDA subset, and requires a byte-identical result. The source snapshot is RecipeNLG mirror `innovate-data/RecipeNLG`, revision `e04795278ab2d38327d891ba978f401e124087b6`, CSV SHA256 `f376ee0bb9f99f323761abf6270d453f4eff2002c3625d04cabcf8b57dca0803`. Pinned download: https://huggingface.co/datasets/innovate-data/RecipeNLG/resolve/e04795278ab2d38327d891ba978f401e124087b6/RecipeNLG_dataset.csv . Obtain and use it subject to RecipeNLG's terms. Mirror identity with the author's separate archive has not been established. Do not silently substitute another version.

## Sources and access
RecipeNLG: https://recipenlg.cs.put.poznan.pl/dataset and https://aclanthology.org/2020.inlg-1.4/ . Its terms restrict use to non-commercial research/education; colleagues receiving access must agree to those terms. This local delivery is not a claim of unrestricted public redistribution rights. USDA SR Legacy: https://fdc.nal.usda.gov/ . The pinned archive SHA256 is `0fe8ae486a2c8eb42cb96413f058deb51863a46c8fb8eeb4b1fb45006dd338ef`.

Original source URLs and USDA food-detail URLs are retained for inspection. Not every original website has been checked for present-day availability. Original text is also preserved locally, with corpus row references and hashes, so factual provenance remains inspectable if an external page disappears.

## Limits
Food reference proxies, counts, density, draining yields and missing-quantity adaptations introduce uncertainty. Cooking water loss, fat/ethanol retention, measured cooked yields and exact original servings are not established by this dataset. A 600-kcal scaling factor is a project mathematical portion choice, not an author serving claim. Food-category and duplicate checks do not prove every possible culinary or semantic error absent. This dataset supports an estimated meal-planning prototype; it does not establish medical precision.
'''
 (output/'README.md').write_text(readme)
 render_profile(output)
 atomic(output/'manifest.json',dict(status='release_built_reproduction_check_pending',source_recipes=100000,parent_candidate_sha256=input_sha,files_sha256={str(p.relative_to(output)):sha(p) for p in output.rglob('*') if p.is_file() and p.name!='manifest.json'}))
 print(json.dumps({'output':str(output),'recipes':100000,'reproduction_check':'pending'}),flush=True);return output
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('selection',type=Path);p.add_argument('output',type=Path);a=p.parse_args();run(a.selection,a.output)
