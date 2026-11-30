"""Synthetic nutrient/source inputs with real authored recipe screening."""
import copy
import json
from pathlib import Path

from expansion_fixture import expanded_catalog
from meal_agent.meal_prep_data import build_library
from meal_agent.meal_prep import validate_prep_request,make_prep_plan
from meal_agent.complete_lunch import compose_complete

ROOT=Path(__file__).resolve().parents[1]


def fixture():
    catalog=expanded_catalog();folder=ROOT/'config/meal_prep_v1'
    library=build_library(catalog,json.loads((folder/'guidance.json').read_text()),json.loads((folder/'recipe_reviews.json').read_text()))
    request=json.loads((ROOT/'config/examples/meal_prep_request.json').read_text())
    request['lunch']['targets']={}
    return catalog,library,request


def seeded_plan(catalog,library,request):
    request=validate_prep_request(request,catalog)
    recipes={r['id']:r for r in catalog['recipes']};meals=[]
    for day,key in enumerate(['C02','C02','C06','C06','P02'],1):
        meal=compose_complete(recipes['western:'+key],'1',catalog,request['lunch'],{'staple_id':'ST01','side_id':'western:V01'})
        meals.append({**meal,'day':day})
    return make_prep_plan(meals,request,catalog,library)


def write_fixture(root,catalog,library):
    folder=Path(root)/'data/verified';folder.mkdir(parents=True,exist_ok=True)
    (folder/'western_catalog.json').write_text(json.dumps(catalog))
    (folder/'meal_prep_library.json').write_text(json.dumps(library))
