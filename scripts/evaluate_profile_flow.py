"""Four-goal/four-input actual-runtime UI acceptance, with all paid calls blocked."""
import argparse,copy,json,os,shutil,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_repository import digest
from meal_agent.quantified import load_active_catalog
from meal_agent.health_guidance import applied_to_menu
from evaluate_product_acceptance import check_plan


def run(root,session):
    from streamlit.testing.v1 import AppTest
    started=time.monotonic();original_hash=digest(session);checks=[]
    with tempfile.TemporaryDirectory(prefix='mealplan-profile-') as directory:
        isolated=Path(directory);shutil.copytree(root/'config',isolated/'config')
        shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        path=isolated/'data/processed/sessions/check.json';path.parent.mkdir(parents=True);shutil.copy2(session,path)
        env={'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph','GOOGLE_CLOUD_PROJECT':'offline-acceptance'}
        with patch.dict(os.environ,env),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('No model call expected')) as parser,patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Paid requests blocked')):
            app=AppTest.from_file(str(root/'app.py'),default_timeout=90);app.query_params['session']='check';app.run();assert not app.exception
            initial=copy.deepcopy(app.session_state['meal_state']['quantity_plan'])
            for goal in ['fat_loss','maintenance','muscle_gain']:
                app.radio(key='health_selected_goal').set_value(goal).run();assert not app.exception
                before=copy.deepcopy(app.session_state['meal_state']['quantity_plan'])
                assert len([w for w in app.number_input if w.key.startswith('health_profile_')])==3
                app.selectbox(key='health_profile_sex').set_value('male')
                app.number_input(key='health_profile_age').set_value(30)
                app.number_input(key='health_profile_height').set_value(175.0)
                app.number_input(key='health_profile_weight').set_value(70.0)
                assert app.session_state['meal_state']['quantity_plan']==before
                next(b for b in app.button if b.label=='Recommend lunches').click().run();assert not app.exception
                state=copy.deepcopy(app.session_state['meal_state']);plan=state['quantity_plan'];request=plan['request']
                assert applied_to_menu(state),app.session_state.get('western_notice')
                assert state['health_goal']['purpose']==goal
                assert set(state['nutrition_profile'])=={'sex','age','height_cm','weight_kg'}
                for k in ['days','inventory','required_ingredients','excluded','prefer_simple']:
                    assert request.get(k)==initial['request'].get(k)
                detail=check_plan(plan,load_active_catalog(isolated,plan))
                checks.append({'goal':goal,'passed':True,'targets':request['targets'],'arithmetic':detail,'profile_input_count':4})
            app.radio(key='health_selected_goal').set_value('eat_well').run();assert not app.exception
            assert not any(w.key.startswith('health_profile_') for w in app.number_input)
            app.button(key='health_eat_well').click().run();assert not app.exception
            state=copy.deepcopy(app.session_state['meal_state']);plan=state['quantity_plan']
            assert applied_to_menu(state) and state['health_goal']['purpose']=='eat_well'
            assert plan['request']['targets']==initial['request']['targets']
            assert plan['request']['inventory']==initial['request']['inventory']
            checks.append({'goal':'eat_well','passed':True,'no_profile_requested':True,'prior_manual_targets_preserved':True})
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=90);restored.query_params['session']='check';restored.run();assert not restored.exception
            assert restored.session_state['meal_state']['quantity_plan']==plan
            assert restored.session_state['meal_state']['nutrition_profile']==state['nutrition_profile']
            checks.append({'case':'reload_retains_profile_goal_and_menu','passed':True})
            assert parser.call_count==0
    assert digest(session)==original_hash
    return {'passed':True,'checks':checks,'actual_model_calls':0,'original_session_unchanged':True,
            'scope':'Local versioned profile estimates and deterministic menus; no measured activity, clinical validation or body-composition outcome claim.',
            'elapsed_seconds':round(time.monotonic()-started,3)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Keep old evidence; use a new output path.')
    result=run(ROOT,a.session);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'passed':True,'checks':len(result['checks']),'actual_model_calls':0,'elapsed_seconds':result['elapsed_seconds']}))
