"""Screen the existing mother corpus and build a source-checked component addendum.

Raw arrays are only discovery hints. Source household amounts are never guessed
into grams; the approved addendum is explicitly project-authored. No model calls.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import html
import json
import os
import tempfile
from pathlib import Path
import re
import sys
from urllib.robotparser import RobotFileParser

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.catalog_expansion import load_expansion_inputs,expand_catalog,source_evidence
from meal_agent.meal_prep_data import build_library


def screen_mother(root,out):
    import pyarrow.parquet as pq
    file=root/'data/raw/diet-data-check/recipes.parquet';reader=pq.ParquetFile(file)
    buckets={k:[] for k in ['broccoli','carrot','spinach','green_beans','zucchini','cabbage','white_rice','brown_rice','quinoa','couscous']}
    rejected_title=re.compile(r'cake|salad|slaw|cookie|turkey|pudding|bread|muffin|soup|chicken|beef|pork|lamb|pie|shrimp|fish|salmon|stuffed|pizza|dip|smoothie|sprout|liqueur|juice|candy|liquor|breakfast|muesli|sweet potato|jam|chips|asparagus|spaghetti|tortellini|tuna|bacon')
    for batch in reader.iter_batches(batch_size=4096,columns=['RecipeId','Name','RecipeIngredientParts','TotalTime','RecipeServings','RecipeInstructions']):
        for row in batch.to_pylist():
            title=html.unescape(row['Name'] or '');text=title.lower();foods=row['RecipeIngredientParts'] or [];joined=' '.join(foods).lower()
            if not 2<=len(foods)<=8 or not row['RecipeInstructions'] or rejected_title.search(text):continue
            for key in buckets:
                term={'green_beans':'green beans','white_rice':'white rice','brown_rice':'brown rice'}.get(key,key)
                if term not in text or term not in joined and not (key in ['white_rice','brown_rice'] and 'rice' in joined):continue
                if key in ['white_rice','brown_rice','quinoa','couscous'] and len(foods)>5:continue
                if any(x in joined for x in ['frozen','canned','cream cheese','soup mix','cheddar','wine','nuts','cream of']):continue
                score=(not any(x in text for x in ['easy','simple','basic','garlic','steamed','boiled','roast','saute','sauté']),len(foods),len(row['RecipeInstructions']),len(text),int(row['RecipeId']))
                buckets[key].append((score,{'source_recipe_id':int(row['RecipeId']),'title':title,'mother_title_raw':row['Name'],
                    'ingredient_names':foods,'servings_raw':row['RecipeServings'],'total_time_raw':row['TotalTime'],
                    'source_url_status':'constructed_not_verified','production_ready':False}))
    h=hashlib.sha256()
    with file.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    result={'raw_population':reader.metadata.num_rows,'input_sha256':h.hexdigest(),'screening_is_not_source_or_nutrition_validation':True,
        'candidate_counts':{k:len(v) for k,v in buckets.items()},
        'shortlist':{k:[r for _,r in sorted(v,key=lambda x:x[0])[:15]] for k,v in buckets.items()}}
    (out/'mother-screening.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result


def fetch_selected(root):
    from audit_recipe_sources import read_url,AGENT
    from meal_agent.data_audit import extract_source,recipe_objects,normalized_text
    spec=json.loads((root/'config/catalog_expansion_v2/release.json').read_text())
    cache=root/'data/raw/catalog-expansion-v2/sources';cache.mkdir(parents=True,exist_ok=True)
    missing=[s for s in spec['sources'] if not (cache/s['local_file']).exists()]
    if not missing:return
    body,_,_=read_url('https://www.food.com/robots.txt');robots=RobotFileParser();robots.parse(body.splitlines())
    (cache.parent/'robots.txt').write_text(body)
    def fetch(source):
        url=source['url'];dest=cache/source['local_file']
        record={'source_recipe_id':source['source_recipe_id'],'title':source['title'],'ingredient_names':source['mother_ingredient_names']}
        result={'requested_url':url,'source_recipe_id':source['source_recipe_id'],'checked_at_utc':datetime.now(timezone.utc).isoformat()}
        if not robots.can_fetch(AGENT,url):result['status']='robots_disallowed'
        else:
            try:
                page,final,status=read_url(url);result.update(extract_source(page,record,final))
                result.update(final_url=final,http_status=status,page_sha256=hashlib.sha256(page.encode()).hexdigest())
                if result['status']=='source_ingredient_lines_recovered':
                    node=next(r for r in recipe_objects(page) if normalized_text(r.get('name'))==normalized_text(source['title']))
                    result['instructions_source']=node.get('recipeInstructions')
            except Exception as exc:result.update(status='source_unavailable',error_type=type(exc).__name__)
        dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(fetch,missing))


def build(root,out):
    from check_western_data import audit_project
    from meal_agent.complete_lunch import enable_composition
    from meal_agent.western_catalog import adapt_western_dataset
    report,options=audit_project(root)
    if not report['activation_allowed']:raise ValueError('The original M1 data gate blocks expansion.')
    original=json.loads((root/'data/processed/western-recipes-en-v1/dataset.json').read_text())
    base=enable_composition(adapt_western_dataset(original),options['planning_policy'],report['staple_components'])
    spec,refs,snapshots,lexicon=load_expansion_inputs(root)
    catalog=expand_catalog(base,spec,refs,snapshots,lexicon)
    guidance=json.loads((root/'config/meal_prep_v1/guidance.json').read_text())
    reviews=json.loads((root/'config/meal_prep_v1/recipe_reviews.json').read_text())
    prep=build_library(catalog,guidance,reviews)  # Validate both before activation.
    evidence={k:source_evidence(r) for k,r in snapshots.items()}
    (out/'catalog-preview.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n')
    (out/'prep-library-preview.json').write_text(json.dumps(prep,ensure_ascii=False,indent=2)+'\n')
    result={'passed':True,'original_recipes_retained':len(base['recipes']),'recipes':len(catalog['recipes']),
        'foods':len(catalog['foods']),'staple_components':len(catalog['lunch_composition']['staples']),
        'added_sides':len(spec['recipes']),'added_staples':len(spec['staples']),
        'source_identities_verified':len(evidence),'source_servings_or_household_measures_converted':False,
        'kitchen_tested':False,'catalog_sha256':catalog['catalog_sha256'],'prep_library_sha256':prep['library_sha256'],
        'active_prep_counts':{role:sum(r['eligible_for_m4'] and r['role']==role for r in prep['reviews']) for role in ['protein_dish','vegetable_side','staple_component']}}
    (out/'release-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    sources={s['key']:s for s in spec['sources']}
    lines=['# Mother-corpus component expansion','',
        'Candidate discovery uses the retained Food.com mother corpus. Raw ingredient arrays are incomplete discovery hints, not reliable quantities.',
        'All added grams, one-person servings and methods are explicitly project-authored adaptations; no source household measure, seasoning range or yield was guessed into grams.',
        'Source instructions remain in ignored local evidence, not in the authored configuration. Source-page licensing is not relabelled as the adaptation license.','',
        '| Component | Role | Project input grams | Source inspiration |','|---|---|---|---|']
    for row in spec['recipes']+spec['staples']:
        source=sources[row['reference_key']]
        lines.append('| '+' | '.join([row['title'],row['role'],', '.join(k+' '+v+' g' for k,v in row['ingredients_g'].items()),f"[{source['title']}]({source['url']})"])+' |')
    lines+=['','## Verified input nutrition identities','']
    for key in spec['foods']:
        food=catalog['foods'][key];lines.append(f"- [{food['label']} — FDC {food['fdc_id']}]({food['source_url']}); {food['state']} / {food['weight_basis']}.")
    lines+=['','Nutrition is an ingredient-input estimate. Kitchen results, frozen texture, exact duration and bulk capacity remain untested.',
        'Rice-specific handling guidance is embedded in the new prep library; old plans keep their original catalogs/libraries.','']
    (out/'release-report.md').write_text('\n'.join(lines))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screen-mother',action='store_true');parser.add_argument('--fetch-sources',action='store_true')
    parser.add_argument('--activate',action='store_true');parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args();out=args.output_dir or ROOT/'data/processed/catalog-expansion-v2';out.mkdir(parents=True,exist_ok=True)
    if args.screen_mother:screen_mother(ROOT,out)
    if args.fetch_sources:fetch_selected(ROOT)
    result=build(ROOT,out)
    if args.activate:
        from activate_western_catalog import activate
        from meal_agent.meal_prep_data import activate_prep_library,validate_library
        from meal_agent.quantified import load_active_catalog
        paths=[ROOT/'data/verified/western_catalog.json',ROOT/'data/verified/meal_prep_library.json']
        previous={path:path.read_bytes() if path.exists() else None for path in paths}
        if previous[paths[1]] is not None:
            old=json.loads(previous[paths[1]])
            validate_library(old,load_active_catalog(ROOT,old))
        try:
            _,catalog=activate(ROOT);library=activate_prep_library(ROOT)
            if catalog['catalog_sha256']!=result['catalog_sha256'] or library['library_sha256']!=result['prep_library_sha256']:
                raise ValueError('Inputs changed between preview and activation.')
        except Exception:
            # Restore only the two active pointers; all archived versions remain.
            for path,body in previous.items():
                if body is None:path.unlink(missing_ok=True)
                else:
                    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                        f.write(body);staged=f.name
                    os.replace(staged,path)
            raise
        result['activated']=True
    else:result['activated']=False
    (out/'release-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({**result,'report':str(out/'release-report.md')}))


if __name__=='__main__':main()
