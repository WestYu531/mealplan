"""Offline actual-runtime goal confirmation and presentation acceptance."""
import argparse,copy,json,os,shutil,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_repository import digest
from meal_agent.quantified import load_active_catalog
from meal_agent.view_model import meal_card,shopping_items
from meal_agent.health_guidance import comparison_proposal,applied_to_menu
from evaluate_product_acceptance import check_plan


def run(root,session):
    from streamlit.testing.v1 import AppTest
    started=time.monotonic();checks=[];source_hash=digest(session)
    with tempfile.TemporaryDirectory(prefix='mealplan-health-goal-') as directory:
        isolated=Path(directory);shutil.copytree(root/'config',isolated/'config')
        shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        path=isolated/'data/processed/sessions/check.json';path.parent.mkdir(parents=True);shutil.copy2(session,path)
        env={'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph','GOOGLE_CLOUD_PROJECT':'offline-acceptance'}
        with patch.dict(os.environ,env),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('No model calls allowed')) as parser,patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Cloud calls blocked')):
            app=AppTest.from_file(str(root/'app.py'),default_timeout=90);app.query_params['session']='check';app.run();assert not app.exception
            before=copy.deepcopy(app.session_state['meal_state']['quantity_plan'])
            app.chat_input(key='western_chat').set_value('my health purpose is losing fat, can you recommend me these days lunch').run();assert not app.exception
            state=copy.deepcopy(app.session_state['meal_state'])
            assert state['health_goal']['status']=='needs_confirmation' and state['quantity_plan']==before
            assert any('has not been updated' in x.value for x in app.info)
            assert not app.button(key='chatq_replace_2').disabled
            checks.append({'case':'purpose_saved_with_old_menu_clearly_labeled','passed':True})
            app.chat_input(key='western_chat').set_value("I don't know").run();assert not app.exception
            assert app.session_state['meal_state']['health_goal']==state['health_goal']
            checks.append({'case':'unknown_numbers_receive_guidance_without_a_model_or_repeated_blocker','passed':True})
            app.radio(key='health_goal_mode').set_value('Help me choose a direction').run();assert not app.exception
            proposal=comparison_proposal(state['health_goal'])
            assert app.number_input(key='health_energy_compare').value==proposal['energy_max']
            assert app.session_state['meal_state']['quantity_plan']==before
            app.checkbox(key='health_goal_keep_protein').check().run();assert not app.exception
            assert app.number_input(key='health_protein_compare_keep').value==proposal['protein_min']
            app.checkbox(key='health_adjust_compare').check()
            next(b for b in app.button if b.label=='Confirm targets and replan').click().run();assert not app.exception
            applied=copy.deepcopy(app.session_state['meal_state']);plan=applied['quantity_plan'];req=plan['request']
            assert applied_to_menu(applied),app.session_state.get('western_notice')
            assert req['targets']['energy_kcal']['max']==str(proposal['energy_max'])
            assert req['targets']['protein_g']['min']==str(proposal['protein_min'])
            for key in ['days','inventory','required_ingredients','excluded','prefer_simple']:
                assert req.get(key)==before['request'].get(key)
            detail=check_plan(plan,load_active_catalog(isolated,plan))
            checks.append({'case':'review_then_confirm_relative_targets_and_replan','passed':True,'proposal':proposal,'arithmetic':detail})
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=90);restored.query_params['session']='check';restored.run();assert not restored.exception
            assert restored.session_state['meal_state']['quantity_plan']==plan
            assert restored.session_state['meal_state']['health_goal']==applied['health_goal']
            checks.append({'case':'reload_retains_purpose_confirmation_and_menu','passed':True})
            catalog=load_active_catalog(isolated,plan);original=copy.deepcopy(catalog['foods'])
            names=[i['name'] for m in plan['meals'] for i in meal_card(m,catalog)['ingredients']]+[i['name'] for i in shopping_items(plan,catalog)]
            assert all('FDC' not in s and 'USDA' not in s and 'Food Distribution Program' not in s for s in names)
            used={k for m in plan['meals'] for k in m['ingredients_g']}
            assert all(catalog['foods'][k]['source_url'].startswith('https://') and catalog['foods'][k]['fdc_id'] for k in used)
            assert catalog['foods']==original
            checks.append({'case':'short_display_names_keep_complete_reference_data','passed':True,'display_name_count':len(names)})
            restored.button(key='health_goal_clear').click().run();assert not restored.exception
            assert restored.session_state['meal_state']['health_goal']['status']=='dismissed'
            assert restored.session_state['meal_state']['quantity_plan']==plan
            checks.append({'case':'clear_guidance_preserves_confirmed_nutrient_targets','passed':True})
            assert parser.call_count==0
    assert digest(session)==source_hash
    return {'passed':True,'checks':checks,'actual_model_calls':0,'original_session_unchanged':True,
            'scope':'Local goal guidance and explicit user-confirmed relative lunch targets; not personal intake advice or a weight-loss outcome evaluation.',
            'elapsed_seconds':round(time.monotonic()-started,3)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Preserve earlier evidence; choose a new output path.')
    result=run(ROOT,a.session);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'passed':True,'checks':len(result['checks']),'actual_model_calls':0,'elapsed_seconds':result['elapsed_seconds']}))
