"""Synthetic source/nutrient evidence for the authored addendum; no downloads."""
import copy
import json
from pathlib import Path

from test_complete_lunch import m3_catalog
from meal_agent.catalog_expansion import expand_catalog,digest,source_evidence

ROOT=Path(__file__).resolve().parents[1]


def inputs():
    base=m3_catalog();spec=json.loads((ROOT/'config/catalog_expansion_v2/release.json').read_text())
    refs={}
    for food in spec['foods'].values():
        refs[(food['source'],food['fdc_id'])]={'fdcId':food['fdc_id'],'description':food['expected_description'],
            'foodNutrients':[{'nutrient':{'id':i,'unitName':unit},'amount':amount} for i,unit,amount in [(1008,'kcal',200),(1003,'g',10),(1004,'g',5),(1005,'g',20)]]}
    snapshots={}
    for source in spec['sources']:
        evidence={'status':'source_ingredient_lines_recovered','source_recipe_id':source['source_recipe_id'],
            'source_title':source['title'],'final_url':source['url'],'ingredient_lines':['Synthetic source ingredient fixture'],
            'yield_raw':'Unconverted synthetic yield','instructions_source':[{'text':'Synthetic source method fixture'}]}
        source['evidence_sha256']=digest(source_evidence(evidence));snapshots[source['key']]=evidence
    lexicon=json.loads((ROOT/'config/western_recipes_en_v1/ingredient_lexicon.json').read_text())
    return base,spec,refs,snapshots,lexicon


def expanded_catalog():return expand_catalog(*inputs())
