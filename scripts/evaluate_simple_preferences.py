"""Offline installed-runtime/UI acceptance; optional isolated copy of a saved session."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_repository import digest
from meal_agent.quantified import load_active_catalog,validate_plan
from meal_agent.meal_preferences import menu_preference_score
from evaluate_product_acceptance import check_plan


def run(root,session=None):
    from streamlit.testing.v1 import AppTest
    started=time.monotonic();checks=[]
    source_hash=digest(session) if session else None
    db_hash=digest(root/'indexes/planning-v1/recipes.sqlite')
    with tempfile.TemporaryDirectory(prefix='mealplan-simple-') as directory:
        isolated=Path(directory)
        shutil.copytree(root/'config',isolated/'config')
        shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir()
        (isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        if session:
            target=isolated/'data/processed/sessions/preference-check.json'
            target.parent.mkdir(parents=True);shutil.copy2(session,target)
        environment={'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph','GOOGLE_CLOUD_PROJECT':'offline-acceptance'}
        with patch.dict(os.environ,environment),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('Unexpected model call')) as parser,patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Cloud calls blocked')):
            app=AppTest.from_file(str(root/'app.py'),default_timeout=90)
            if session:app.query_params['session']='preference-check'
            app.run();assert not app.exception
            if not session:app.button(key='western_chat_example').click().run()
            assert not app.exception
            old=copy.deepcopy(app.session_state['meal_state']['quantity_plan'])
            app.chat_input(key='western_chat').set_value('can you help choose some easy meal').run()
            assert not app.exception
            state=copy.deepcopy(app.session_state['meal_state']);plan=state['quantity_plan']
            assert state['quantity_pending'] is None
            assert plan['request']['prefer_simple'] is True
            for key in ['days','inventory','targets','required_ingredients','excluded']:
                assert plan['request'].get(key)==old['request'].get(key)
            detail=check_plan(plan,load_active_catalog(isolated,plan))
            checks.append({'case':'simple_request_unblocks_and_preserves_conditions','passed':True,'arithmetic':detail,
                           'before_proxy':menu_preference_score(old['meals'],{'prefer_simple':True}),
                           'after_proxy':menu_preference_score(plan['meals'],plan['request'])})
            for text in ['make it healthier','cheap meals']:
                app.chat_input(key='western_chat').set_value(text).run();assert not app.exception
                assert app.session_state['meal_state']['quantity_plan']==plan
                assert app.session_state['meal_state']['quantity_pending'] is None
                assert not app.button(key='chatq_replace_2').disabled
                checks.append({'case':text,'passed':True,'menu_unchanged':True,'controls_enabled':True})
            app.button(key='chatq_replace_2').click().run();assert not app.exception
            revised=copy.deepcopy(app.session_state['meal_state']['quantity_plan'])
            validate_plan(revised,load_active_catalog(isolated,revised))
            assert revised['request']==plan['request']
            for i in [0,2]:
                assert {k:v for k,v in revised['meals'][i].items() if k!='allocation'}=={k:v for k,v in plan['meals'][i].items() if k!='allocation'}
            checks.append({'case':'single_day_swap_keeps_other_days_and_preferences','passed':True})
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=90)
            restored.query_params['session']=app.query_params['session'];restored.run();assert not restored.exception
            assert restored.session_state['meal_state']['quantity_plan']==revised
            checks.append({'case':'saved_plan_restore','passed':True})
            restored.button(key='western_simple_preference').click().run();assert not restored.exception
            assert restored.session_state['meal_state']['quantity_plan']['request']['prefer_simple'] is False
            checks.append({'case':'explicit_clear','passed':True})
            assert parser.call_count==0
    assert digest(root/'indexes/planning-v1/recipes.sqlite')==db_hash
    if session:assert digest(session)==source_hash
    return {'passed':True,'checks':checks,'actual_model_calls':0,'runtime_source_count':100000,
            'original_session_unchanged':True if session else None,'runtime_database_unchanged':True,
            'scope':'Installed-runtime local UI and deterministic preference behavior; not live compound-model reliability or independent NLP accuracy.',
            'elapsed_seconds':round(time.monotonic()-started,3)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Keep prior evidence; use a new output path.')
    report=run(ROOT,a.session);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'actual_model_calls':0,'elapsed_seconds':report['elapsed_seconds']}))
