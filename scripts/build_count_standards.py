"""Build the versioned per-item weight table from pinned USDA SR portions."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.source_standardization import nutrient_profile


def catalog_digest(catalog):
    return hashlib.sha256(json.dumps({k:v for k,v in catalog.items() if k!='catalog_sha256'},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def build(output=None,replace=False):
    definition_path=ROOT/'config/count_standards_v1.json'
    definition=json.loads(definition_path.read_text())
    source=ROOT/definition['source_archive']
    if hashlib.sha256(source.read_bytes()).hexdigest()!=definition['source_sha256']:
        raise ValueError('USDA source checksum does not match the pinned definition')
    with zipfile.ZipFile(source) as archive:
        member=next(n for n in archive.namelist() if n.endswith('.json'))
        foods=json.loads(archive.read(member))['SRLegacyFoods']
    assert len(foods)==definition['food_count_expected']
    by_id={x['fdcId']:x for x in foods}
    standards=[]
    def portion(food,identifier):
        selected=[p for p in food.get('foodPortions',[]) if p['id']==identifier]
        if len(selected)!=1:
            raise ValueError('Portion not uniquely found in selected food: '+str(identifier))
        p=selected[0]
        amount=Fraction(str(p.get('amount',p.get('value'))))
        grams=Fraction(str(p['gramWeight']))
        assert amount>0 and grams>0
        return {'grams_per_count_rational':str(grams/amount),'source_kind':'USDA_food_portion',
                'portion_id':identifier,'modifier':p['modifier'],'reference_amount':str(amount),
                'reference_grams':str(grams),'reference_fdc_id':food['fdcId']}
    for rule in definition['rules']:
        food=by_id[rule['fdc_id']]
        resolved={**rule,'reference_description':food['description'],
                  'reference_url':f"https://fdc.nal.usda.gov/food-details/{food['fdcId']}/nutrients",
                  'weights_by_size':{size:portion(food,p) for size,p in rule['sizes'].items()},
                  'weights_by_measure':{unit:portion(food,p) for unit,p in rule.get('measure_portions',{}).items()},
                  'reference_nutrients':nutrient_profile(food)}
        assert rule['default_size'] in resolved['weights_by_size']
        for unit,project in rule.get('derived_measures',{}).items():
            resolved['weights_by_measure'][unit]={'grams_per_count_rational':str(Fraction(project['grams'])),
                'source_kind':'project_count_convention','reason':project['reason'],
                'reference_fdc_id':food['fdcId']}
        standards.append(resolved)
    assert len({r['id'] for r in standards})==len(standards)
    result={'schema_version':definition['schema_version'],'source_archive':definition['source_archive'],
            'source_sha256':definition['source_sha256'],'source_url':definition['source_url'],
            'definition_sha256':hashlib.sha256(definition_path.read_bytes()).hexdigest(),
            'default_rule':definition['default_rule'],'precedence':definition['precedence'],
            'fallback_size_multipliers':definition['fallback_size_multipliers'],
            'dozen_multiplier':definition['dozen_multiplier'],'half_item_multiplier':definition['half_item_multiplier'],
            'standards':standards}
    result['catalog_sha256']=catalog_digest(result)
    output=output or ROOT/'config/count_weight_standards.json'
    text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if output.exists() and output.read_text()!=text and not replace:
        raise ValueError('Existing table differs; use --replace explicitly to rebuild this generated table')
    output.write_text(text)
    print(json.dumps({'output':str(output),'standards':len(standards),'catalog_sha256':result['catalog_sha256']},ensure_ascii=False))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--replace',action='store_true')
    args=parser.parse_args()
    build(args.output,args.replace)
