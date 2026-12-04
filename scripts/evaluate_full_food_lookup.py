"""Actual full-registry context, blocked-session recovery and measured UI flow."""
import argparse,copy,json,os,shutil,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.planning_repository import digest,model_foods
from meal_agent.quantified import load_active_catalog
from meal_agent.food_lookup import lookup_foods
from meal_agent.inventory_confirmation import confirmation_rows
from meal_agent.service import execute_turn
from evaluate_product_acceptance import check_plan


def run(root,session):
    from streamlit.testing.v1 import AppTest
    started=time.monotonic();original=digest(session);checks=[]
    with tempfile.TemporaryDirectory(prefix='mealplan-food-registry-') as directory:
        isolated=Path(directory);shutil.copytree(root/'config',isolated/'config')
        shutil.copytree(root/'data/verified',isolated/'data/verified')
        (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
        path=isolated/'data/processed/sessions/check.json';path.parent.mkdir(parents=True);shutil.copy2(session,path)
        c=load_active_catalog(isolated)
        covered={name:lookup_foods(name,c['foods']) for name in ['lettuce','corn','cucumbers','peas','oats','mushrooms','spinach','carrots','rice','chicken','eggplant','green beans','potatoes','lentils','mackerel']}
        assert all(covered.values()),covered
        checks.append({'case':'generic_full_registry_lookup','passed':True,'foods':{k:len(v) for k,v in covered.items()},'profiles_searched':len(c['foods'])})
        keys=model_foods(c,'chicken, rice, lettuce, corn',{})
        assert set(covered['lettuce']) & set(keys) and set(covered['corn']) & set(keys)
        checks.append({'case':'each_single_word_has_model_candidates','passed':True,'shortlist_size':len(keys)})
        env={'MEALPLAN_PROJECT_ROOT':str(isolated),'MEALPLAN_WORKFLOW':'langgraph','GOOGLE_CLOUD_PROJECT':'offline-acceptance'}
        with patch.dict(os.environ,env),patch('meal_agent.intent.GeminiIntentParser.parse',side_effect=AssertionError('Literal lists must not call model')) as parser,patch('google.genai.models.Models.generate_content',side_effect=AssertionError('Cloud calls blocked')):
            app=AppTest.from_file(str(root/'app.py'),default_timeout=90);app.query_params['session']='check';app.run();assert not app.exception
            assert app.button(key='western_full_food_recheck')
            app.button(key='western_full_food_recheck').click().run();assert not app.exception
            pending=copy.deepcopy(app.session_state['meal_state']['quantity_pending'])
            assert not pending['unsupported_constraints']
            rows=confirmation_rows(pending,c)
            assert {r['original'] for r in rows}=={'chicken','rice','lettuce','corn'}
            assert all(r['choices'] for r in rows)
            assert all(r['quantity'] is None and not r['basis_confirmed'] for r in rows)
            checks.append({'case':'saved_false_absence_recovers_to_four_unconfirmed_rows','passed':True})
            chosen=[]
            for row in rows:
                options=row['choices']
                key=next((k for k in options if k=='chicken_breast'),None) or next((k for k in options if c['foods'][k]['state']=='raw'),None) or options[0]
                chosen.append(key)
                next(w for w in app.selectbox if w.label=='Specific food for '+row['original']).set_value(key)
                next(w for w in app.number_input if w.label=='Amount for '+row['original']).set_value(400.0)
                next(w for w in app.checkbox if w.label=='For '+row['original']+': food type and weighing form confirmed').check()
            next(w for w in app.selectbox if w.label=='Number of lunches').set_value(3)
            next(w for w in app.checkbox if w.label=='Use each listed ingredient at least once').check()
            next(b for b in app.button if b.label=='Confirm and plan').click().run();assert not app.exception
            state=copy.deepcopy(app.session_state['meal_state']);plan=state['quantity_plan']
            assert plan and state['quantity_pending'] is None,app.session_state.get('western_notice')
            assert set(chosen) <= {k for m in plan['meals'] for k in m['ingredients_g']}
            detail=check_plan(plan,load_active_catalog(isolated,plan))
            checks.append({'case':'single_form_submission_plans_three_lunches_using_all_four_foods','passed':True,'selected_profiles':chosen,'arithmetic':detail})
            restored=AppTest.from_file(str(root/'app.py'),default_timeout=90);restored.query_params['session']='check';restored.run();assert not restored.exception
            assert restored.session_state['meal_state']['quantity_plan']==plan
            assert not restored.button(key='chatq_replace_2').disabled
            checks.append({'case':'reload_keeps_menu_without_repeated_food_questions','passed':True})
            result=execute_turn('chicken, moonroot',state,None,None,{},isolated,path,workflow='langgraph')
            assert not result['quantity_changed'] and result['state']['quantity_plan']==plan
            assert any(i['ingredient']=='moonroot' for i in result['state']['quantity_pending']['items'])
            checks.append({'case':'unknown_food_not_dropped_or_fabricated','passed':True})
            assert parser.call_count==0
    assert digest(session)==original
    return {'passed':True,'checks':checks,'actual_model_calls':0,'original_session_unchanged':True,
            'scope':'Actual-runtime registry and deterministic UI operations; not held-out NLP accuracy or proof of every possible menu.',
            'elapsed_seconds':round(time.monotonic()-started,3)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Preserve prior evidence; choose a new output file.')
    result=run(ROOT,a.session);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'passed':True,'checks':len(result['checks']),'actual_model_calls':0,'elapsed_seconds':result['elapsed_seconds']}))
