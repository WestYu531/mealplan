"""Offline M3 acceptance: registered regressions plus active source-backed data.

No model, network, production conversation writes or VM startup. Reports are
local generated artifacts, not training data or held-out NLP accuracy results.
"""
import argparse
from datetime import datetime
from decimal import Decimal
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from meal_agent.quantified import load_active_catalog,validate_request,plan_quantified,validate_plan,MACROS
from meal_agent.complete_lunch import meal_options


def source_backed_probe(root):
    catalog=load_active_catalog(root)
    if 'lunch_composition' not in catalog:
        raise ValueError('Activate the checked M3 catalog first: scripts/activate_western_catalog.py')
    request=validate_request({'days':1,'complete_lunch':True},catalog)
    mains=[r for r in catalog['recipes'] if r['role']=='protein_dish']
    extension=catalog.get('m5_release')
    if extension and (extension.get('release_id')!='m5-coverage-v1' or extension.get('added_main_ids')!=['western:M501','western:M502']):
        raise ValueError('Unrecognized M5 extension; update the acceptance contract explicitly.')
    expected_mains=36 if extension else 34
    if len(mains)!=expected_mains: raise ValueError('Unexpected main-dish count for this release.')
    results=[]
    for recipe in mains:
        choices=list(meal_options(recipe,'1',catalog,request))
        if not choices: raise ValueError('No complete base-portion lunch for '+recipe['id'])
        for meal in choices:
            for macro in MACROS:
                actual=sum((Decimal(g)*Decimal(catalog['foods'][k]['per_100g'][macro])/100 for k,g in meal['ingredients_g'].items()),Decimal(0))
                if actual!=Decimal(meal['nutrition'][macro]):
                    raise ValueError('Whole-lunch arithmetic mismatch: '+recipe['id'])
        results.append({'main_id':recipe['id'],'base_portion_combinations':len(choices),'arithmetic_passed':True})
    started=time.monotonic()
    plan=plan_quantified(catalog,{'days':3,'complete_lunch':True,'inventory':[],
        'targets':{'energy_kcal':{'min':'400','max':'750'},'protein_g':{'min':'30'}}})
    duration=time.monotonic()-started
    if plan['status']!='estimated': raise ValueError('Source-backed three-day functional target scenario failed.')
    validate_plan(plan,catalog)
    return {'passed':True,'catalog_sha256':catalog['catalog_sha256'],'main_count':len(mains),
        'base_portion_combinations':sum(r['base_portion_combinations'] for r in results),
        'mains':results,'example_targets_are_test_inputs_not_recommendations':True,
        'three_day_plan':plan,'local_planner_seconds':round(duration,4),'model_calls':0}


class RecordedResult(unittest.TextTestResult):
    def __init__(self,*args,**kwargs): super().__init__(*args,**kwargs);self.records={}
    def addSuccess(self,test): super().addSuccess(test);self.records[test.id()]='passed'
    def addSkip(self,test,reason):super().addSkip(test,reason);self.records[test.id()]='skipped'
    def addFailure(self,test,err):super().addFailure(test,err);self.records[test.id()]='failed'
    def addError(self,test,err):super().addError(test,err);self.records[test.id()]='error'


def run(root=ROOT):
    registry=json.loads((root/'config/acceptance/milestone3.json').read_text())
    requirements=registry['requirements']
    if {r['id'] for r in requirements}!={f'M3-{i}' for i in range(1,7)}:
        raise ValueError('The six M3 requirements must all be present.')
    names=[n for r in requirements for n in r['tests']]
    if not names or any(not r['tests'] for r in requirements) or len(set(names))!=len(names):
        raise ValueError('The acceptance registry is empty or duplicated.')
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=RecordedResult).run(suite)
    groups=[{'id':r['id'],'description':r['description'],'passed':all(result.records.get(n)=='passed' for n in r['tests']),
             'tests':[{'name':n,'result':result.records.get(n,'not_run')} for n in r['tests']]} for r in requirements]
    report={'kind':'authored_offline_m3_acceptance_not_heldout_nlp_accuracy','model_calls':0,
        'scope':registry['scope'],'requirements':groups,'tests_run':result.testsRun,
        'test_output':stream.getvalue(),'passed':all(g['passed'] for g in groups)}
    try:
        report['source_backed_probe']=source_backed_probe(root)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        report['source_backed_probe']={'passed':False,'error':str(exc)}
        report['passed']=False
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args()
    destination=args.output_dir or ROOT/'data/processed/evaluation'/datetime.now().strftime('m3-acceptance-%Y%m%d-%H%M%S')
    if destination.exists(): parser.error('Choose a new output directory; prior reports are retained.')
    report=run()
    destination.mkdir(parents=True)
    (destination/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':report['passed'],'tests_run':report['tests_run'],'model_calls':0,'report':str(destination/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
