"""Revised M4 end-to-end acceptance; old M4 scripts cover historical meal prep.

Default: offline registered regressions plus a real-catalog/index UI journey with
explicit parser fixtures. --live-model replaces those fixtures with at most three
real self-hosted local requests. All generated conversations live in a temporary project.
"""
import argparse
import copy
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests'), str(ROOT / 'scripts')]
from evaluate_m3_acceptance import RecordedResult
from meal_agent.intent import empty_intent, empty_quantity
from meal_agent.local_parsers import LocalIntentParser
from meal_agent.quantified import load_active_catalog, validate_plan


def check_plan(plan, catalog):
    validate_plan(plan, catalog)
    required = {}
    for meal in plan['meals']:
        for food, amount in meal['ingredients_g'].items():
            required[food] = required.get(food, Decimal(0)) + Decimal(amount)
        for macro, value in meal['nutrition'].items():
            expected = sum(Decimal(g) * Decimal(catalog['foods'][key]['per_100g'][macro]) / 100
                for key, g in meal['ingredients_g'].items())
            assert expected == Decimal(value), 'Nutrient sum disagrees.'
    stock = {i['ingredient']: Decimal(i['quantity']) for i in plan['request']['inventory']}
    for row in plan['ingredient_balance']:
        key = row['ingredient']; need = required.get(key, Decimal(0)); have = stock.get(key, Decimal(0))
        assert Decimal(row['required_g']) == need
        assert Decimal(row['purchase_g']) == max(need-have, Decimal(0))
        assert Decimal(row['from_stock_g']) == min(need, have)
    remaining=dict(stock)
    for meal in sorted(plan['meals'],key=lambda m:m['day']):
        for allocation in meal['allocation']:
            key=allocation['ingredient'];need=Decimal(meal['ingredients_g'][key]);used=min(need,remaining.get(key,Decimal(0)))
            assert Decimal(allocation['from_stock_g'])==used and Decimal(allocation['purchase_g'])==need-used
            remaining[key]=remaining.get(key,Decimal(0))-used
    return {'days': len(plan['meals']), 'recipe_ids': [m['recipe_id'] for m in plan['meals']],
        'independent_nutrition_and_shopping_sums': True}


def journey(root, live_model=False, runtime_data=False):
    from streamlit.testing.v1 import AppTest
    catalog = load_active_catalog(root)
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for pattern in ['data/verified/*.json', 'data/processed/sessions/*.json', 'data/processed/quantified-plans/*/plan.json']
        for p in root.glob(pattern)}
    started = time.monotonic()
    rows = []; calls = []; original_parse = LocalIntentParser.parse
    result = {'kind': 'live_model_development_journey' if live_model else 'fixture_parser_development_journey',
        'passed': False, 'steps': rows, 'catalog_sha256': catalog['catalog_sha256']}
    if live_model:
        from dotenv import load_dotenv
        load_dotenv(root / '.env', override=False)
        result['model'] = os.getenv('LLM_MODEL', 'mealplan-qwen3-8b-m1')
    def record(name, detail=None): rows.append({'step': name, 'passed': True, 'detail': detail})
    with tempfile.TemporaryDirectory(prefix='mealplan-product-acceptance-') as folder:
        isolated = Path(folder); shutil.copytree(root / 'config', isolated / 'config')
        (isolated / 'data/verified').mkdir(parents=True)
        for p in (root / 'data/verified').glob('*.json'): shutil.copy(p, isolated / 'data/verified' / p.name)
        (isolated / 'indexes').mkdir();
        if runtime_data:
            (isolated / 'indexes/planning-v1').symlink_to(root / 'indexes/planning-v1', target_is_directory=True)
            (isolated / '.venv-retrieval').symlink_to(root / '.venv-retrieval', target_is_directory=True)
        (isolated / 'indexes/corpus-v1').symlink_to(root / 'indexes/corpus-v1', target_is_directory=True)
        def parse(parser, text, state):
            if len(calls) >= 3: raise AssertionError('Three-request model budget exceeded.')
            calls.append({'query': text, 'actual_cloud_call': False, 'actual_local_model_call': False})
            if live_model:
                saved=parser.client.chat
                def tracked(*args,**kwargs):
                    calls[-1]['actual_local_model_call']=True
                    return saved(*args,**kwargs)
                parser.client.chat=tracked
                try:parsed, usage = original_parse(parser, text, state)
                finally:parser.client.chat=saved
            else:
                q = empty_quantity()
                if len(calls) == 1:
                    q.update(inventory_mode='set', items=[{'ingredient': n, 'operation': 'set', 'quantity': None,
                        'unit': None, 'state': None, 'basis_confirmed': False, 'replaces': None} for n in ['chicken', 'broccoli', 'pasta']])
                    parsed = {**empty_intent('plan'), 'days': 3, 'planning_mode': 'quantified', 'ingredient_context': 'inventory', 'quantity': q}
                elif len(calls) == 2:
                    q.update(inventory_mode='patch', addition_use=True, items=[{'ingredient': catalog['foods']['salmon']['label'],
                        'operation': 'set', 'quantity': '200', 'unit': 'g', 'state': 'raw', 'basis_confirmed': True, 'replaces': None}])
                    parsed = {**empty_intent('plan'), 'planning_mode': 'quantified', 'ingredient_context': 'inventory', 'quantity': q}
                else:
                    q['replacement_component'] = copy.deepcopy(result['component_edit'])
                    parsed = {**empty_intent('replace'), 'replace_day': result['component_day'], 'planning_mode': 'quantified', 'quantity': q}
                usage = {'total_tokens': None}
            calls[-1].update(parsed=parsed, usage=usage)
            return parsed, usage
        try:
            with patch.dict(os.environ, {'MEALPLAN_PROJECT_ROOT': str(isolated), 'MEALPLAN_WORKFLOW': 'langgraph', 'GOOGLE_CLOUD_PROJECT': os.getenv('GOOGLE_CLOUD_PROJECT') or 'offline-acceptance'}), patch('meal_agent.local_parsers.LocalIntentParser.parse', new=parse):
                app = AppTest.from_file(str(root / 'app.py'), default_timeout=60); app.run()
                def healthy(): assert not app.exception, 'UI raised an exception.'
                def send(text):
                    if any(w.key == 'western_chat' for w in app.chat_input): app.chat_input(key='western_chat').set_value(text).run()
                    else:
                        app.text_area(key='western_request').set_value(text)
                        next(b for b in app.button if b.label == 'Send').click().run()
                    healthy()
                send('I have some chicken, broccoli and pasta. Please plan three lunches for one person. I can buy missing ingredients.')
                pending = app.session_state['meal_state'].get('quantity_pending')
                assert pending and not app.session_state['meal_state'].get('quantity_plan'), 'Missing inventory must be clarified.'
                record('Simple language opens inventory confirmation')
                food_keys = {'chicken': 'chicken_breast', 'broccoli': 'broccoli', 'pasta': 'pasta'}
                amounts = {'chicken_breast': 700.0, 'broccoli': 600.0, 'pasta': 300.0}
                from meal_agent.inventory_confirmation import confirmation_rows
                for row in confirmation_rows(pending, catalog):
                    original = row['original']; canonical = row['identity'] or food_keys.get(original)
                    assert canonical in amounts and canonical in row['choices'], 'Initial food row has no expected related choice.'
                    next(w for w in app.selectbox if w.label == 'Specific food for ' + original).set_value(canonical)
                    next(w for w in app.number_input if w.label == 'Amount for ' + original).set_value(amounts[canonical])
                    next(w for w in app.checkbox if w.label == 'For ' + original + ': food type and weighing form confirmed').check()
                next(w for w in app.selectbox if w.label == 'Number of lunches').set_value(3)
                next(b for b in app.button if b.label == 'Confirm and plan').click().run(); healthy()
                state = app.session_state['meal_state']; plan = copy.deepcopy(state['quantity_plan'])
                assert plan and state.get('quantity_pending') is None, 'Confirmed form must finish planning without another model call. '+str({'pending':state.get('quantity_pending'),'errors':[w.value for w in app.error],'warnings':[w.value for w in app.warning],'last':state.get('messages',[])[-2:]})
                assert len(calls) == 1
                catalog=load_active_catalog(isolated,plan)
                record('One form submission produces a measured menu', check_plan(plan, catalog))
                send('I also found 200 g of raw edible farmed Atlantic salmon, without skin or bones. Add it to my stock and use it in at least one lunch; keep my other ingredients and conditions.')
                state = app.session_state['meal_state']; revised = copy.deepcopy(state['quantity_plan'])
                assert state.get('quantity_pending') is None, 'Explicit new-food inclusion must not ask the same confirmation again.'
                assert 'salmon' in revised['request']['required_ingredients'] and any('salmon' in m['ingredients_g'] for m in revised['meals'])
                assert {i['ingredient']: i['quantity'] for i in revised['request']['inventory']} == {**{i['ingredient']: i['quantity'] for i in plan['request']['inventory']}, 'salmon': '200'}
                catalog=load_active_catalog(isolated,revised)
                record('Append an explicitly confirmed food and include it', check_plan(revised, catalog))
                meal = next(m for m in revised['meals'] if m['component_selection']['staple_id'])
                choice = next(c for c in catalog['lunch_composition']['staples'] if c['id'] != meal['component_selection']['staple_id'])
                result.update(component_edit={'role': 'staple', 'id': choice['id']}, component_day=meal['day'])
                send(f"On day {meal['day']}, replace only the separate staple with {choice['title']}. Keep the main, vegetable side, stock and all other conditions.")
                changed = app.session_state['meal_state']['quantity_plan']; assert app.session_state['meal_state'].get('quantity_pending') is None
                updated = next(m for m in changed['meals'] if m['day'] == meal['day'])
                assert updated['component_selection']['staple_id'] == choice['id'] and updated['recipe_id'] == meal['recipe_id']
                assert updated['component_selection']['side_id'] == meal['component_selection']['side_id']
                assert changed['request']['inventory'] == revised['request']['inventory']
                assert all(m == next(n for n in changed['meals'] if n['day'] == m['day']) for m in revised['meals'] if m['day'] != meal['day'])
                catalog=load_active_catalog(isolated,changed)
                record('Replace a staple; preserve other components and days', check_plan(changed, catalog))
                saved_state = copy.deepcopy(app.session_state['meal_state']); session = app.query_params['session']
                saved_path = isolated / 'data/processed/sessions' / (session + '.json'); body = saved_path.read_bytes()
                send('How much protein is in my plan?')
                assert len(calls) == 3 and app.session_state['meal_state'] == saved_state
                record('Nutrition question is read-only and model-free')
                send('What can I cook with chicken and broccoli?')
                assert app.session_state['planner_task'] == 'ideas'
                assert app.session_state['finder_state']['response']['results'] and len(calls) == 3
                app.button(key='finder_return').click().run(); healthy()
                assert app.session_state['meal_state'] == saved_state and saved_path.read_bytes() == body
                record('Full-index discovery and return preserve the measured plan')
                restored = AppTest.from_file(str(root / 'app.py'), default_timeout=60)
                restored.query_params['session'] = session; restored.run()
                assert not restored.exception and restored.session_state['meal_state']['quantity_plan'] == changed
                assert not any(w.label.startswith('Specific food for ') for w in restored.selectbox)
                record('Reload restores the exact menu without repeated food questions')
                result['passed'] = True
        except Exception as exc:
            result.update(error_type=type(exc).__name__, error=str(exc) if isinstance(exc, AssertionError) else 'Operation failed; inspect configuration or the recorded last step.')
        finally:
            result['journey_elapsed_seconds'] = round(time.monotonic() - started, 3)
            result['parser_calls'] = calls
            result['actual_cloud_calls_attempted'] = 0
            result['actual_local_model_calls_attempted'] = sum(c['actual_local_model_call'] for c in calls)
            result['production_files_unchanged'] = all((root / name).is_file() and hashlib.sha256((root / name).read_bytes()).hexdigest() == sha for name, sha in before.items())
            result['passed'] = result['passed'] and result['production_files_unchanged']
    return result


def run(root=ROOT, live_model=False, runtime_data=False):
    registry = json.loads((root / 'config/acceptance/product-m4.json').read_text())
    names = [n for group in registry['requirements'] for n in group['tests']]
    if len(set(names)) != len(names) or any(not group['tests'] for group in registry['requirements']): raise ValueError('Acceptance cases must be unique and nonempty.')
    stream = io.StringIO(); result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=RecordedResult).run(unittest.defaultTestLoader.loadTestsFromNames(names))
    groups = [{**g, 'passed': all(result.records.get(n) == 'passed' for n in g['tests'])} for g in registry['requirements']]
    probe = journey(root, live_model, runtime_data)
    return {'scope': 'Revised M4 development acceptance, not held-out NLP accuracy or kitchen validation',
        'passed': all(g['passed'] for g in groups) and probe['passed'], 'requirements': groups,
        'implementation_sha256': {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [root / 'scripts/evaluate_product_acceptance.py', root / 'config/acceptance/product-m4.json']},
        'test_results': result.records, 'tests_run': result.testsRun, 'test_output': stream.getvalue(), 'source_catalog_ui_journey': probe}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-data', action='store_true', help='Exercise the installed 100k runtime index in the isolated UI journey.')
    parser.add_argument('--live-model', action='store_true', help='At most three real Google requests, no automatic retry.')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    folder = args.output_dir or ROOT / 'data/processed/retrieval-v1' / datetime.now(timezone.utc).strftime('product-acceptance-%Y%m%dT%H%M%SZ')
    if folder.exists(): parser.error('Choose a new directory; existing evidence is retained.')
    report = run(live_model=args.live_model, runtime_data=args.runtime_data); folder.mkdir(parents=True)
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'passed': report['passed'], 'registered_tests': report['tests_run'], 'journey_steps': len(report['source_catalog_ui_journey']['steps']),
        'actual_cloud_calls_attempted': report['source_catalog_ui_journey']['actual_cloud_calls_attempted'], 'report': str(folder / 'report.json')}))
    return 0 if report['passed'] else 2

if __name__ == '__main__': raise SystemExit(main())
