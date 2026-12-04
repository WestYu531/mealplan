"""Offline acceptance of the installed 100k runtime, without paid model calls.

Validates every adapted record, representative menu operations and the actual
Streamlit flow. This establishes mechanical integration, not NLP relevance or
kitchen/nutrition accuracy of estimated source annotations.
"""
import argparse
import copy
from decimal import Decimal
import gzip
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from unittest.mock import patch
import zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_repository import open_db,metadata,digest,load_runtime_catalog
from meal_agent.quantified import load_active_catalog,plan_quantified,replace_quantified,validate_plan
from meal_agent.quantified_storage import save_quantified,load_quantified
from meal_agent.meal_prep_data import load_prep_library
from meal_agent.discovery_service import execute_search
from evaluate_product_acceptance import journey,check_plan


def audit(root):
    catalog=load_runtime_catalog(root);info=metadata(root);count=0;main_count=0
    source=root/'data/delivery/mealplan-100k-v1/recipes.jsonl.gz'
    assert digest(source)==info['dataset_sha256']
    with open_db(root) as c,gzip.open(source,'rt') as lines:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        for line in lines:
            original=json.loads(line)
            row=c.execute('SELECT payload,role,protein_group FROM recipes WHERE id=?',(original['recipe_id'],)).fetchone()
            assert row is not None
            r=json.loads(zlib.decompress(row[0]));count+=1
            assert r['steps']==original['instructions_original']
            assert r['original_ingredients']==original['ingredients_original']
            assert r['title']==original['title'] and r['reference']['url']==original['source_url']
            assert r['source_annotation_sha256']==original['project_annotation_sha256']
            assert r['reference']['source_text_sha256']==original['source_text_sha256']
            assert r['meal_prep_reviewed'] is False
            energy=sum(Decimal(g)*Decimal(catalog['foods'][k]['per_100g']['energy_kcal'])/100 for k,g in r['ingredients'].items())
            assert abs(energy-400)<Decimal('.002')
            assert all(Decimal(g)>0 for g in r['ingredients'].values())
            main_count+=row[1]=='protein_dish'
    assert count==info['recipe_count']==100000 and main_count==info['main_candidates']
    return {'recipes_verified':count,'main_candidates':main_count,'original_methods_ingredients_sources_preserved':True,'runtime_project_portion_equations_checked':count}


def operations(root):
    steps=[]
    with tempfile.TemporaryDirectory(prefix='mealplan-runtime-') as tmp:
        isolated=Path(tmp);shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        catalog=load_active_catalog(isolated)
        req={'days':3,'inventory':[{'ingredient':k,'quantity':g,'unit':'g'} for k,g in [('chicken_breast','700'),('broccoli','600'),('pasta','300')]],'complete_lunch':True,'required_ingredients':['chicken_breast']}
        plan=plan_quantified(catalog,req);steps.append({'step':'three_day_menu','detail':check_plan(plan,catalog)})
        old=copy.deepcopy(plan)
        swapped=replace_quantified(catalog,plan,1)
        assert swapped['status']=='replaced'
        plan=swapped['plan'];check_plan(plan,catalog)
        assert all({k:v for k,v in m.items() if k!='allocation'}=={k:v for k,v in plan['meals'][i].items() if k!='allocation'} for i,m in enumerate(old['meals']) if i>0)
        steps.append({'step':'main_swap_preserves_other_days'})
        name,_=save_quantified(isolated,plan,catalog);assert load_quantified(isolated,name)==plan
        steps.append({'step':'saved_source_catalog_restores'})
        for group,food in [('beef','beef_ground'),('lamb','lamb_ground'),('fish','salmon'),('shrimp','shrimp'),('pork','pork_tenderloin')]:
            if food not in catalog['foods']:continue
            c=load_active_catalog(isolated)
            request={'days':1,'inventory':[{'ingredient':food,'quantity':'200','unit':'g'}],'complete_lunch':True,'protein_groups':[group],'required_ingredients':[food],'targets':{'protein_g':{'min':'15'}},'allow_portion_adjustment':True}
            p=plan_quantified(c,request);check_plan(p,c);assert any(food in m['ingredients_g'] for m in p['meals'])
            steps.append({'step':'required_food_and_protein_target','group':group})
        c=load_active_catalog(isolated)
        denied=plan_quantified(c,{**req,'required_ingredients':['chicken_breast'],'excluded':['chicken_breast']})
        assert denied['status']=='search_limited';steps.append({'step':'conflict_not_relaxed_or_globally_declared_impossible'})
        prep_catalog,library=load_prep_library(isolated)
        assert len(prep_catalog['recipes'])==50 and not prep_catalog.get('runtime_repository')
        from meal_agent.meal_prep import plan_meal_prep,validate_prep_plan
        prep_request=json.loads((root/'config/examples/meal_prep_request.json').read_text())
        prep=plan_meal_prep(prep_catalog,library,prep_request)
        validate_prep_plan(prep,prep_catalog,library);assert len(prep['meals'])==5
        steps.append({'step':'five_day_prep_uses_separately_reviewed_catalog','validated_lunches':5})
    for method in ['bm25','ingredients','semantic','hybrid']:
        result=execute_search(root,{'method':method,'query':'chicken broccoli','ingredients':['chicken','broccoli'],'required':['chicken'],'excluded':['salmon'],'limit':3})
        assert len(result['results'])==3
        assert result['corpus_input_sha256']==metadata(root)['dataset_sha256']
        assert all(r['source_url'].startswith(('http://','https://')) and r['instructions'] for r in result['results'])
        steps.append({'step':'source_search','method':method,'elapsed_seconds':result['application_elapsed_seconds']})
    return steps


def form_journey(root):
    from streamlit.testing.v1 import AppTest
    with tempfile.TemporaryDirectory(prefix='mealplan-runtime-form-') as tmp:
        isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(isolated)}):
            app=AppTest.from_file(str(root/'app.py'),default_timeout=60);app.query_params['mode']='quantified';app.run();assert not app.exception
            app.button(key='w_browse').click().run();assert not app.exception
            assert any(w.key=='w_source_browse_query' for w in app.text_input)
            app.button(key='w_example').click().run();app.button(key='w_generate').click().run();assert not app.exception
            plan=copy.deepcopy(app.session_state['q_plan']);check_plan(plan,load_active_catalog(isolated,plan));assert plan['source_dataset_sha256']==metadata(root)['dataset_sha256']
            name=app.query_params['qplan']
            restore=AppTest.from_file(str(root/'app.py'),default_timeout=60);restore.query_params.update(mode='quantified',qplan=name);restore.run()
            assert not restore.exception and restore.session_state['q_plan']==plan
            restore.radio(key='planning_workspace').set_value('五天备餐').run();assert not restore.exception
    return {'portion_form_generate_restore':True,'five_day_workspace_opens':True}


def run(root):
    before={str(p):digest(p) for p in [root/'data/verified/western_catalog.json',root/'data/verified/meal_prep_library.json',root/'data/delivery/mealplan-100k-v1/manifest.json']}
    started=time.monotonic();report={'passed':False,'actual_paid_model_calls':0,'scope':'Mechanical runtime integration; parser fixtures, not live Gemini or held-out NLP accuracy.'}
    try:
        report['full_record_audit']=audit(root)
        report['operations']=operations(root)
        report['forms']=form_journey(root)
        report['chat_journey']=journey(root,runtime_data=True)
        assert report['chat_journey']['passed'],report['chat_journey'].get('error')
        assert all(digest(Path(p))==sha for p,sha in before.items())
        report['production_catalogs_and_release_unchanged']=True;report['passed']=True
    except Exception as exc:
        import traceback
        report.update(error_type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc())
    finally:
        report['elapsed_seconds']=round(time.monotonic()-started,3)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Preserve previous acceptance evidence; select a new output file.')
    report=run(ROOT);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');print(json.dumps({k:report.get(k) for k in ['passed','elapsed_seconds','error_type','error','actual_paid_model_calls']}));raise SystemExit(0 if report['passed'] else 2)
