"""Audited source-inspired additions; the original 40-dish release is preserved."""
import copy
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse

from .quantified import catalog_digest,validate_catalog,number,text_number
from .recipe_dataset import calculate_nutrition,QUANTITY_ORIGIN
from .source_standardization import nutrient_profile
from .western_data_quality import validate_lexicon


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def source_evidence(record):
    if record.get('status')!='source_ingredient_lines_recovered':raise ValueError('A selected source was not recovered.')
    value={k:record[k] for k in ['source_recipe_id','source_title','final_url','ingredient_lines','yield_raw','instructions_source']}
    if not value['ingredient_lines'] or not value['instructions_source']:raise ValueError('Missing original ingredient or method evidence.')
    return value


def reference(source):
    return {'key':source['key'],'title':source['title'],'url':source['url'],'sha256':source['evidence_sha256'],
        'source_recipe_id':source['source_recipe_id'],'publisher':'Food.com','verified_on':source['verified_on'],
        'license_scope':'project_adaptation_only','license_url':'https://creativecommons.org/licenses/by-sa/4.0/',
        'source_license':'not_verified_source_text_not_redistributed',
        'formulation_path':'config/catalog_expansion_v2/release.json'}


def expand_catalog(base,spec,references,snapshots,base_lexicon):
    validate_catalog(base)
    if (spec.get('schema_version')!='mealplan-catalog-expansion-1' or spec.get('release_id')!='western-components-v2'
            or base.get('catalog_family')!=spec['base_family'] or 'catalog_expansion' in base):
        raise ValueError('Expansion requires the original audited Western base, not an already-expanded or unrelated catalog.')
    count=spec['expected_counts']
    if (len(base['recipes'])!=count['base_recipes'] or len(base['foods'])!=count['base_foods']
            or len(base['lunch_composition']['staples'])!=count['base_staples']
            or len(spec['recipes'])!=count['added_sides'] or len(spec['foods'])!=count['added_foods']
            or len(spec['staples'])!=count['added_staples']):
        raise ValueError('Unexpected base/addition counts; review the release contract.')
    catalog=copy.deepcopy(base);sources={};used_sources=[]
    for item in spec['sources']:
        if item['key'] in sources:raise ValueError('Duplicate source key.')
        evidence=source_evidence(snapshots[item['key']])
        if (evidence['source_recipe_id']!=item['source_recipe_id'] or evidence['source_title']!=item['title']
                or evidence['final_url']!=item['url'] or digest(evidence)!=item['evidence_sha256']
                or urlparse(item['url']).hostname!='www.food.com'
                or item['source_license']!='not_verified_source_text_not_redistributed'):
            raise ValueError('Selected source identity, evidence or license scope changed: '+item['key'])
        sources[item['key']]=item
    lexicon=copy.deepcopy(base_lexicon)
    for key,food in spec['foods'].items():
        if key in catalog['foods']:raise ValueError('An extension cannot overwrite an existing food profile.')
        record=references[(food['source'],food['fdc_id'])]
        if food['source']!='sr_legacy' or record['description']!=food['expected_description'] or food['state']!='dry':
            raise ValueError('New dry grain identity does not match its pinned USDA record.')
        profile=nutrient_profile(record)
        if profile['missing_macros']:raise ValueError('Missing or wrong-unit grain nutrient values; no zero filling allowed.')
        catalog['foods'][key]={**copy.deepcopy(food),**profile,'source_description':record['description'],
            'source_url':f"https://fdc.nal.usda.gov/food-details/{food['fdc_id']}/nutrients",
            'publication_date':record.get('publicationDate','')}
        lexicon['foods'][key]={'canonical_name':food['aliases'][0],'aliases':food['aliases'][:],'state':'dry',
            'weight_basis':'dry grams','basis_confirmation_required':True,'method_mention_terms':[key.split('_')[0]]}
    rice=next(c for c in lexicon['categories'] if c['id']=='rice')
    rice['aliases']=[a for a in rice['aliases'] if a not in ['brown rice','white rice','糙米']]
    rice['aliases']+=['dry rice','干米','生大米']
    lexicon['categories'] += [
        {'id':'white_rice','aliases':['white rice','dry white rice','白米'],'candidate_food_ids':['rice_white'],
         'question':'Is this unenriched regular long-grain white rice? Confirm that exact food version and its dry edible weight; cooked rice cannot be converted.','requires_clarification':True},
        {'id':'brown_rice','aliases':['brown rice','dry brown rice','糙米'],'candidate_food_ids':['rice_brown'],
         'question':'Is this long-grain brown rice in uncooked dry form? Confirm the exact version and dry edible weight.','requires_clarification':True}]
    rice.update(candidate_food_ids=['rice_white','rice_brown'],question='Which exact dry rice: unenriched long-grain white rice or long-grain brown rice? Confirm the food version and edible dry weight; cooked rice cannot be converted.')
    # Existing broad rice names remain clarification categories, not exact IDs.
    validate_lexicon(lexicon,catalog['foods'])
    catalog['ingredient_lexicon']=lexicon
    existing_ids={r['id'] for r in catalog['recipes']}
    formulations={digest(r['ingredients']) for r in catalog['recipes']}
    for row in spec['recipes']:
        if row['id'] in existing_ids or row['role']!='vegetable_side' or row['group']!='vegetable' or row['base_servings']!=1:
            raise ValueError('Added recipes must be distinct one-serving vegetable sides.')
        if row['quantity_origin']!=QUANTITY_ORIGIN or row['kitchen_tested'] is not False or len(row['adaptation_notes'])<3:
            raise ValueError('Undisclosed adaptation or kitchen-review overclaim.')
        if not row['ingredients_g'] or any(k not in catalog['foods'] or number(v)<=0 or number(v)>2000 for k,v in row['ingredients_g'].items()):
            raise ValueError('Unknown ingredient or invalid input grams.')
        if any(catalog['foods'][k]['group'] in ['chicken','pork','beef','lamb','duck','fish','shrimp','egg'] for k in row['ingredients_g']):
            raise ValueError('An added vegetable side contains an undeclared protein ingredient.')
        form=digest(row['ingredients_g'])
        if form in formulations:raise ValueError('Duplicate formulation under another title.')
        formulations.add(form);existing_ids.add(row['id'])
        if len(row['instructions'])<2:raise ValueError('Incomplete project method.')
        source=sources[row['reference_key']];used_sources.append(row['reference_key'])
        catalog['recipes'].append({'id':row['id'],'title':row['title'],'role':'vegetable_side','group':'vegetable',
            'base_servings':1,'ingredients':copy.deepcopy(row['ingredients_g']),'steps':row['instructions'][:],
            'reference':reference(source),'declared_allergens':sorted({a for k in row['ingredients_g'] for a in catalog['foods'][k]['declared_allergens']}),
            'adaptation_notes':row['adaptation_notes'][:],'process_water_g':row['process_water_g'],
            'safety':{'source_url':catalog['safety_source'],'project_target_celsius':None,'instruction':'Wash produce and cook as described; follow the separately cited leftover handling rules when preparing ahead.'},
            'quantity_origin':QUANTITY_ORIGIN,'nutrition_per_base_serving':calculate_nutrition(row['ingredients_g'],catalog['foods'])})
    policy=catalog['lunch_composition']['policy']
    for key in spec['foods']:policy['staple_minimum_input_g'][key]='40'
    staple_ids={s['id'] for s in catalog['lunch_composition']['staples']}
    for row in spec['staples']:
        if row['id'] in staple_ids or row['base_servings']!=1 or row['quantity_origin']!=QUANTITY_ORIGIN:
            raise ValueError('Invalid or duplicate added staple.')
        staple_ids.add(row['id']);source=sources[row['reference_key']];used_sources.append(row['reference_key'])
        item=copy.deepcopy(row);item['reference']=reference(source)
        item.update(nutrition_per_base_serving=calculate_nutrition(item['ingredients_g'],catalog['foods']),
            declared_allergens=sorted({a for k in item['ingredients_g'] for a in catalog['foods'][k]['declared_allergens']}),
            food_references={k:{'fdc_id':catalog['foods'][k]['fdc_id'],'url':catalog['foods'][k]['source_url'],
                'state':catalog['foods'][k]['state'],'weight_basis':catalog['foods'][k]['weight_basis']} for k in item['ingredients_g']},is_complete_lunch=False)
        catalog['lunch_composition']['staples'].append(item)
    if len(used_sources)!=len(set(used_sources)) or set(used_sources)!=sources.keys():raise ValueError('Each added component must use a distinct reviewed source.')
    catalog['catalog_expansion']={'release_id':spec['release_id'],'base_catalog_sha256':base['catalog_sha256'],
        'spec_sha256':digest(spec),'source_evidence_sha256':{k:s['evidence_sha256'] for k,s in sources.items()},
        'raw_ingredient_arrays_used_as_quantities':False,'source_household_measures_converted':False,
        'recipe_content_license_scope':spec['license_scope'],'kitchen_tested':False}
    catalog['catalog_sha256']=catalog_digest(catalog)
    return validate_catalog(catalog)


def load_expansion_inputs(root,references=None):
    root=Path(root);spec=json.loads((root/'config/catalog_expansion_v2/release.json').read_text())
    if references is None:
        import sys
        sys.path.insert(0,str(root/'scripts'))
        from build_western_recipe_dataset import load_inputs
        *_,references,_snapshots,_archives=load_inputs(root)
    snapshots={s['key']:json.loads((root/'data/raw/catalog-expansion-v2/sources'/s['local_file']).read_text()) for s in spec['sources']}
    lexicon=json.loads((root/'config/western_recipes_en_v1/ingredient_lexicon.json').read_text())
    return spec,references,snapshots,lexicon
