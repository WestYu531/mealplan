"""Versioned project document screening, separate from kitchen validation."""
import copy
import hashlib
import json
from pathlib import Path

from .quantified import load_active_catalog
from .storage import save_session


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def library_digest(library):
    return digest({k:v for k,v in library.items() if k!='library_sha256'})


def formulation(recipe):
    return digest({k:recipe[k] for k in ['id','title','ingredients','steps','base_servings']})


def validate_library(library,catalog):
    if (library.get('schema_version')!='mealprep-library-1'
            or library.get('library_sha256')!=library_digest(library)
            or library.get('catalog_sha256')!=catalog['catalog_sha256']
            or 'lunch_composition' not in catalog):
        raise ValueError('The meal-prep library and recipe catalog versions do not match. Rebuild or restore their original versions.')
    guidance=library['guidance'];policy=guidance['policy']
    if (guidance['schema_version']!='mealprep-guidance-1'
            or policy['fridge_max_c']!=4 or policy['freezer_max_c']!=-18
            or policy['reheat_min_c']!=74 or policy['project_fridge_max_hours']!=72
            or policy['cool_within_minutes']!=120 or policy['hot_ambient_cool_within_minutes']!=60
            or policy['hot_ambient_above_c']!=32 or policy['max_plan_days']!=5
            or policy['max_servings_per_cooking_run']!=1):
        raise ValueError('Unreviewed storage, reheat or batch policy. Do not relax the safety gate.')
    sources={s['id']:s for s in guidance['sources']}
    expected_sources={'FS_STEPS','FS_STORAGE','FS_LEFTOVERS','NCHFP_QUALITY'}
    if 'rice_food_ids' in policy:
        if (policy['rice_food_ids']!=['rice_white','rice_brown'] or policy.get('rice_cool_within_minutes')!=60
                or not set(policy['rice_food_ids'])<=catalog['foods'].keys()):
            raise ValueError('Unreviewed rice food identities or chilling policy.')
        expected_sources|={'USU_RICE','UCCE_RICE'}
    if len(sources)!=len(guidance['sources']) or set(sources)!=expected_sources:
        raise ValueError('Required guidance sources are missing or duplicated.')
    for source in sources.values():
        if not source['url'].startswith('https://') or not source['checked_on'] or not source['notes']:
            raise ValueError('Missing guidance provenance.')
    recipes={r['id']:r for r in catalog['recipes']}
    staples={r['id']:r for r in catalog['lunch_composition']['staples']}
    reviews=library['reviews'];seen=set()
    for row in reviews:
        key=row['id']
        if key in seen:raise ValueError('Duplicate prep review.')
        seen.add(key)
        if key in recipes:
            expected=formulation(recipes[key]);role=recipes[key]['role']
        elif key in staples:
            item=staples[key];expected=digest({k:item[k] for k in ['ingredients_g','instructions','base_servings']});role=item['role']
        else:raise ValueError('Unknown reviewed recipe.')
        if row['formulation_sha256']!=expected or row['role']!=role:
            raise ValueError('Recipe formulation changed after prep screening: '+key)
        if (type(row['eligible_for_m4']) is not bool or row['kitchen_tested'] is not False
                or row['freezer_quality']!='not_kitchen_tested'
                or row['assessment_origin']!='project_authored_document_review_not_source_author_endorsement'):
            raise ValueError('Review must not overclaim kitchen/freezer validation.')
        if row['eligible_for_m4']:
            if row['status']!='project_screened_candidate' or not row['required_equipment']:
                raise ValueError('An active prep candidate needs an explicit project screening and equipment list.')
            if any(e not in ['hob','oven','grill_pan'] for e in row['required_equipment']):
                raise ValueError('Unsupported preparation equipment.')
        for ref in row['storage_rule_sources']+row['quality_rule_sources']:
            if ref not in sources:raise ValueError('Unknown review source.')
        if not row['reason'] or row['batch_capacity']!='unknown_use_individual_portion_runs':
            raise ValueError('Missing review rationale or unverified batch claim.')
    if seen!=recipes.keys()|staples.keys():
        raise ValueError('Every existing dish and staple needs a screening record, including unknowns.')
    return library


def build_library(catalog,guidance,review_spec):
    if review_spec.get('schema_version')!='mealprep-reviews-1':raise ValueError('Wrong prep review version.')
    library={'schema_version':'mealprep-library-1','catalog_sha256':catalog['catalog_sha256'],
        'guidance':copy.deepcopy(guidance),'reviews':copy.deepcopy(review_spec['reviews']),
        'scope':review_spec['scope'],'reviewed_on':review_spec['reviewed_on']}
    library['library_sha256']=library_digest(library)
    return validate_library(library,catalog)


def activate_prep_library(root):
    root=Path(root)
    from .quantified import load_catalog
    catalog=load_catalog(root/"data/verified/western_catalog.json")
    if catalog.get('m5_release'):
        raise ValueError('M5 is active. Rebuild its catalog and preparation library together with scripts/build_m5_release.py --activate.')
    folder=root/'config/meal_prep_v1'
    guidance=json.loads((folder/'guidance.json').read_text())
    reviews=json.loads((folder/'recipe_reviews.json').read_text())
    library=build_library(catalog,guidance,reviews)
    destination=root/'data/verified/meal_prep_library.json'
    if destination.exists():
        prior=json.loads(destination.read_text())
        old_catalog=load_active_catalog(root,prior)
        validate_library(prior,old_catalog)
        archive=destination.parent/'meal-prep-archive'/(prior['library_sha256']+'.json')
        if archive.exists() and json.loads(archive.read_text())!=prior:raise ValueError('Conflicting archived prep library.')
        if not archive.exists():save_session(archive,prior)
    save_session(destination,library)
    return library


def load_prep_library(root,plan=None):
    root=Path(root)
    if plan:catalog=load_active_catalog(root,plan)
    else:
        from .quantified import load_catalog
        catalog=load_catalog(root/"data/verified/western_catalog.json")
    candidates=[root/'data/verified/meal_prep_library.json']
    if plan:
        key=plan.get('prep_library_sha256')
        import re
        if not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid prep library fingerprint.')
        candidates.insert(0,root/'data/verified/meal-prep-archive'/(key+'.json'))
    for path in candidates:
        if not path.exists():continue
        try:library=json.loads(path.read_text())
        except ValueError:
            if plan:continue
            raise
        if plan and library.get('library_sha256')!=plan['prep_library_sha256']:continue
        return catalog,validate_library(library,catalog)
    raise ValueError('No matching meal-prep library. Run scripts/build_prep_library.py or restore the saved library archive.')


def review_markdown(library):
    sources={s['id']:s for s in library['guidance']['sources']}
    rows=library['reviews']
    lines=['# M4 preparation data screening','',library['scope'],'',
        'This is authored document screening, not a kitchen, freezer-quality or microbial validation.',
        '', '| Dish/component | Role | M4 use | Equipment | Reason |','|---|---|---|---|---|']
    for row in rows:
        lines.append('| '+' | '.join([row['title'],row['role'],'Candidate' if row['eligible_for_m4'] else 'Pending; ordinary planning retained',', '.join(row['required_equipment']) or 'not established',row['reason']])+' |')
    lines+=['','## Guidance','']+[f"- [{s['title']}]({s['url']}) — checked {s['checked_on']}. {s['notes']}" for s in sources.values()]
    lines+=['','The 72-hour refrigerated planning bound is a conservative project choice within the general three-to-four-day guidance. No exact task durations, larger-batch cooking capacity or sensory quality is asserted.','']
    return '\n'.join(lines)
