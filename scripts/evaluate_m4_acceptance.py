"""Offline six-group M4 acceptance plus source-backed five-day scenarios."""
import argparse
from datetime import datetime
from decimal import Decimal
import io
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests'),str(ROOT/'scripts')]
from evaluate_m3_acceptance import RecordedResult
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.meal_prep import plan_meal_prep,validate_prep_plan
from meal_agent.quantified import MACROS


def source_probe(root):
    catalog,library=load_prep_library(root)
    request=json.loads((root/'config/examples/meal_prep_request.json').read_text())
    cases=[]
    for mode in ['variety','moderate','few_batches','split_week_no_freezer']:
        r=json.loads(json.dumps(request))
        if mode=='split_week_no_freezer':
            r.update(strategy='split_week',freezer=False,second_prep_start='2026-12-02T18:00',second_prep_end='2026-12-02T20:00',future_supply_confirmed=True)
        else:r['repetition']=mode
        plan=plan_meal_prep(catalog,library,r)
        if plan['status']!='estimated':raise ValueError('Source-backed scenario did not produce a plan: '+mode)
        validate_prep_plan(plan,catalog,library)
        for macro in MACROS:
            expected=sum((Decimal(g)*Decimal(catalog['foods'][k]['per_100g'][macro])/100 for m in plan['meals'] for k,g in m['ingredients_g'].items()),Decimal(0))
            if expected!=Decimal(plan['total_nutrition'][macro]):raise ValueError('Independent whole-week nutrient sum failed.')
        amounts={}
        for batch in plan['batches']:
            for key,value in batch['total_ingredients_g'].items():amounts[key]=amounts.get(key,Decimal(0))+Decimal(value)
        if amounts!={r['ingredient']:Decimal(r['required_g']) for r in plan['ingredient_balance']}:raise ValueError('Batch and shopping amounts disagree.')
        cases.append({'name':mode,'passed':True,'plan':plan})
    return {'passed':True,'catalog_sha256':catalog['catalog_sha256'],'library_sha256':library['library_sha256'],
        'reviewed_records':len(library['reviews']),'candidate_counts':{role:sum(r['eligible_for_m4'] and r['role']==role for r in library['reviews']) for role in ['protein_dish','vegetable_side','staple_component']},
        'targets_are_functional_test_inputs_not_dietary_advice':True,'scenarios':cases}


def run(root=ROOT):
    registry=json.loads((root/'config/acceptance/milestone4.json').read_text());groups=registry['requirements']
    if {g['id'] for g in groups}!={f'M4-{i}' for i in range(1,7)} or len(groups)!=6:raise ValueError('All six distinct M4 requirements are required.')
    names=[n for g in groups for n in g['tests']]
    if not names or any(not g['tests'] for g in groups) or len(set(names))!=len(names):raise ValueError('Missing or duplicated acceptance cases.')
    stream=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=RecordedResult).run(suite)
    rows=[{'id':g['id'],'description':g['description'],'passed':all(result.records.get(n)=='passed' for n in g['tests']),
        'tests':[{'name':n,'result':result.records.get(n,'not_run')} for n in g['tests']]} for g in groups]
    report={'kind':'authored_offline_m4_acceptance_not_heldout_nlp_accuracy','scope':registry['scope'],'model_calls':0,
        'requirements':rows,'tests_run':result.testsRun,'test_output':stream.getvalue(),'passed':all(r['passed'] for r in rows)}
    try:report['source_backed_probe']=source_probe(root)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        report['source_backed_probe']={'passed':False,'error':str(exc)};report['passed']=False
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path);args=parser.parse_args()
    folder=args.output_dir or ROOT/'data/processed/evaluation'/datetime.now().strftime('m4-acceptance-%Y%m%d-%H%M%S')
    if folder.exists():parser.error('Choose a new report directory; previous reports are retained.')
    report=run();folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':report['passed'],'tests_run':report['tests_run'],'model_calls':0,'report':str(folder/'report.json')}))
    return 0 if report['passed'] else 2


if __name__=='__main__':raise SystemExit(main())
