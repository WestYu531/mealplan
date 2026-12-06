"""Rollback selection, graph/legacy parity and failure boundaries; no paid calls."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.conversation import new_state
from meal_agent.intent import IntentResponseError, empty_intent, empty_quantity
from meal_agent.quantified import plan_quantified, validate_plan
from meal_agent.quantified_storage import save_quantified
from meal_agent.service import execute_turn, graph_available, resolve_workflow
from meal_agent.storage import load_session, save_session
from western_fixture import catalog_fixture
from test_western_chat import intent, item

GRAPH = graph_available()


def comparable(value):
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items() if k not in
                ['workflow_engine', 'workflow_trace', 'quantity_plan_path', 'quantity_plan_id', 'plan_path']}
    if isinstance(value, list):
        return [comparable(v) for v in value]
    return value


class WorkflowSelectionTests(unittest.TestCase):
    def test_original_implementation_is_byte_identical_to_the_backup(self):
        # Fixed baseline content hash, independently recorded before integration.
        import zipfile
        legacy = ROOT / 'src/meal_agent/legacy_service.py'
        expected = 'bbb1b5a6f068addb22b3c496c73c9534eaf18715055c03f022d7fb6724068904'
        self.assertEqual(hashlib.sha256(legacy.read_bytes()).hexdigest(), expected)

    def test_auto_and_explicit_rollback_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {'MEALPLAN_WORKFLOW': 'auto'}):
                with patch('meal_agent.service.graph_available', return_value=True):
                    self.assertEqual(resolve_workflow(folder), 'langgraph')
                    self.assertEqual(resolve_workflow(folder, 'legacy'), 'legacy')
                with patch('meal_agent.service.graph_available', return_value=False):
                    self.assertEqual(resolve_workflow(folder), 'legacy')
                    with self.assertRaises(ValueError): resolve_workflow(folder, 'langgraph')

    def test_invalid_selection_fails_before_a_model_or_session_write(self):
        with tempfile.TemporaryDirectory() as folder:
            parser = MagicMock()
            path = Path(folder) / 'session.json'
            with self.assertRaises(ValueError):
                execute_turn('Hello', new_state(), parser, None, {}, folder, path, workflow='typo')
            parser.parse.assert_not_called()
            self.assertFalse(path.exists())

    def test_environment_variable_overrides_local_config(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / '.env').write_text('MEALPLAN_WORKFLOW=langgraph\n')
            with patch.dict(os.environ, {'MEALPLAN_WORKFLOW': 'legacy'}):
                self.assertEqual(resolve_workflow(folder), 'legacy')


@unittest.skipUnless(GRAPH, 'Install requirements-langgraph.txt to exercise the graph runtime')
class GraphWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.catalog = catalog_fixture()
        for name in ['legacy', 'graph']:
            root = self.root / name
            (root / 'data/verified').mkdir(parents=True)
            (root / 'data/verified/western_catalog.json').write_text(json.dumps(self.catalog))

    def tearDown(self): self.temporary.cleanup()

    def turn(self, backend, state, parsed=None, text='Test request', parser=None):
        root = self.root / ('graph' if backend == 'langgraph' else 'legacy')
        return execute_turn(text, state, parser, None, {}, root,
                            root / 'data/processed/sessions/test.json', direct_intent=parsed, workflow=backend)

    def ready(self):
        state = new_state()
        state.update(active_mode='quantified', conversation_family='western_en_v2', language='en')
        state['quantity_plan'] = plan_quantified(self.catalog, {'days': 3,
            'inventory': [{'ingredient': 'beef_sirloin', 'quantity': '500', 'unit': 'g'},
                          {'ingredient': 'lamb_cubes', 'quantity': '400', 'unit': 'g'}]})
        return state

    def test_complete_authored_conversation_has_identical_business_results(self):
        cases = [
            intent({'inventory_mode': 'set', 'items': [item('beef', '500', 'g'), item('lamb', '400', 'g')]}, days=3, ingredient_context='inventory'),
            intent({'inventory_mode': 'patch', 'items': [item('top sirloin', form='raw', basis=True, replaces='beef'),
                    item('boneless lamb cubes', form='raw', basis=True, replaces='lamb')]}),
            intent({'inventory_mode': 'patch', 'items': [item('cod', '1', 'piece')]}, ingredient_context='inventory'),
            intent({'inventory_mode': 'patch', 'items': [item('Atlantic cod', '200', 'g', 'raw', True, replaces='cod')]}),
            intent({'addition_use': True}),
            intent({'protein_groups': ['beef', 'lamb']}),
            intent({'protein_groups': []}),
            intent(days=2),
            intent({'replacement_groups': ['fish']}, action='replace', replace_day=2),
            intent({'excluded_add': ['Atlantic cod']}),
            intent({'required_remove': ['Atlantic cod']}),
            intent({'inventory_mode': 'patch', 'addition_use': False, 'items': [item('spinach', '200', 'g', 'raw', True)]}),
            intent({'inventory_mode': 'patch', 'items': [item('top sirloin', '100', 'g', operation='add')]}),
            intent(max_minutes=20), intent(days=3), intent(clear_time_limit=True), empty_intent('show'),
        ]
        states = {'legacy': new_state(), 'langgraph': new_state()}
        for index, parsed in enumerate(cases):
            with self.subTest(turn=index):
                results = {name: self.turn(name, state, parsed) for name, state in states.items()}
                # The retained legacy service keeps its original wording. New
                # stage/presentation metadata must not mask business differences.
                def business(value):
                    value=copy.deepcopy(value);value.pop('message',None)
                    value['state'].pop('messages',None)
                    if value['state'].get('quantity_pending'):
                        value['state']['quantity_pending'].pop('measurement_requested',None)
                    return comparable(value)
                self.assertEqual(business(results['legacy']),business(results['langgraph']))
                for name, result in results.items():
                    states[name] = result['state']
                    path = self.root / ('graph' if name == 'langgraph' else 'legacy') / 'data/processed/sessions/test.json'
                    self.assertEqual(load_session(path, {}), result['state'])
                    if result['state'].get('quantity_plan'): validate_plan(result['state']['quantity_plan'], self.catalog)
                trace = results['langgraph']['workflow_trace']
                self.assertEqual(trace[:3], ['validate_input', 'parse_intent', 'apply_quantified_edit'])
                self.assertEqual(trace[-1], 'publish_plan' if results['langgraph'].get('quantity_changed') else 'save_pending')

    def test_exactly_one_parse_and_one_stock_addition_without_node_retries(self):
        state = self.ready()
        parser = MagicMock()
        parser.parse.return_value = (intent({'inventory_mode': 'patch', 'items': [item('top sirloin', '200', 'g', operation='add')]}), {'total_tokens': 10})
        result = self.turn('langgraph', state, parser=parser)
        parser.parse.assert_called_once()
        self.assertEqual(result['workflow_trace'].count('parse_intent'), 1)
        stock = {i['ingredient']: i['quantity'] for i in result['state']['quantity_plan']['request']['inventory']}
        self.assertEqual(stock['beef_sirloin'], '700')
        self.assertEqual(result['usage'], {'total_tokens': 10})
        self.assertEqual(state['quantity_plan']['request']['inventory'][0]['quantity'], '500')

    def test_direct_show_and_swap_need_no_model(self):
        state = self.ready()
        parser = MagicMock()
        shown = self.turn('langgraph', state, text='/show', parser=parser)
        self.assertEqual(shown['status'], 'shown')
        self.assertEqual(shown['workflow_trace'][-1], 'save_pending')
        swapped = self.turn('langgraph', state, empty_intent('replace') | {'replace_day': 2}, parser=parser)
        self.assertEqual(swapped['status'], 'replaced')
        parser.parse.assert_not_called()

    def test_parser_failure_never_falls_back_or_changes_previous_session(self):
        state = self.ready()
        root = self.root / 'graph';path = root / 'data/processed/sessions/test.json'
        save_session(path, state);before = path.read_bytes();original = copy.deepcopy(state)
        parser = MagicMock()
        def fail(text, model_state):
            model_state['messages'].append({'role': 'user', 'text': 'must not escape the parse node'})
            raise IntentResponseError('Incomplete response')
        parser.parse.side_effect = fail
        with patch('meal_agent.legacy_service.execute_turn') as fallback:
            with self.assertRaises(IntentResponseError): self.turn('langgraph', state, parser=parser)
            fallback.assert_not_called()
        parser.parse.assert_called_once()
        self.assertEqual(state, original);self.assertEqual(path.read_bytes(), before)
        self.assertFalse((root / 'data/processed/quantified-plans').exists())

    def test_invalid_intent_or_input_is_rejected_before_business_side_effects(self):
        parser = MagicMock()
        parser.parse.return_value = ({'intent': 'plan'}, None)
        with self.assertRaises(ValueError): self.turn('langgraph', new_state(), parser=parser)
        self.assertFalse((self.root / 'graph/data/processed/sessions/test.json').exists())
        parser.reset_mock()
        with self.assertRaises(ValueError): self.turn('langgraph', new_state(), text='', parser=parser)
        parser.parse.assert_not_called()

    def test_invalid_calculation_is_blocked_by_graph_validation_before_publish(self):
        from meal_agent import graph_workflow
        state = self.ready()
        malformed = copy.deepcopy(state)
        malformed['quantity_plan']['meals'][0]['nutrition']['energy_kcal'] = '0'
        forged = {'state': malformed, 'status': 'planned', 'message': 'Invalid tool output',
                  'plan_changed': False, 'quantity_changed': True, 'change': None}
        with patch.object(graph_workflow, 'handle_quantity_intent', return_value=forged), \
             patch.object(graph_workflow, 'save_quantified') as publish:
            with self.assertRaises(ValueError): self.turn('langgraph', state, intent(days=2))
            publish.assert_not_called()
        self.assertFalse((self.root / 'graph/data/processed/sessions/test.json').exists())

    def test_failed_session_save_removes_only_new_artifacts_and_keeps_old_menu(self):
        from meal_agent import graph_workflow
        state = self.ready();root = self.root / 'graph'
        name, old_path = save_quantified(root, state['quantity_plan'], self.catalog)
        state.update(quantity_plan_id=name, quantity_plan_path=str(old_path / 'plan.json'))
        path = root / 'data/processed/sessions/test.json';save_session(path, state)
        before = path.read_bytes();menu_before = (old_path / 'plan.json').read_bytes()
        with patch.object(graph_workflow, 'save_session', side_effect=OSError('Simulated pre-commit write failure')):
            with self.assertRaises(OSError): self.turn('langgraph', state, intent(days=2))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual((old_path / 'plan.json').read_bytes(), menu_before)
        self.assertEqual([p.name for p in old_path.parent.iterdir()], [name])
        recovered = self.turn('legacy', load_session(path, {}), intent(days=2))
        self.assertEqual(recovered['status'], 'planned')
        self.assertEqual(recovered['state']['quantity_plan']['request']['days'], 2)

    def test_switch_backends_during_a_pending_question_preserves_inventory(self):
        first = self.turn('langgraph', self.ready(), intent({'inventory_mode': 'patch', 'items': [item('spinach', '200', 'g', 'raw', True)]}))
        self.assertEqual(first['status'], 'planned')
        self.assertIsNone(first['state']['quantity_pending'])
        second = self.turn('legacy', first['state'], intent({'addition_use': True}))
        self.assertEqual(second['status'], 'planned')
        third = self.turn('langgraph', second['state'], intent(days=2))
        self.assertIn('spinach', third['state']['quantity_plan']['request']['required_ingredients'])
        self.assertTrue(any('spinach' in m['ingredients_g'] for m in third['state']['quantity_plan']['meals']))

    def test_sqlite_connection_is_runtime_context_not_serialized_state(self):
        import sqlite3
        from test_planning import recipe
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE ingredients (name TEXT PRIMARY KEY)')
        connection.execute('INSERT INTO ingredients VALUES (?)', ('beef',))
        record = recipe('fixture', ['beef'], title='Beef Skillet')
        def search(connection_arg, names, aliases, limit, max_minutes):
            self.assertIs(connection_arg, connection)
            return {'query_ingredients': names, 'unrecognized_ingredients': [], 'results': [record]}
        parsed = empty_intent('plan') | {'planning_mode': 'types', 'ingredients': ['beef'], 'days': 1, 'ingredient_context': 'inventory'}
        root = self.root / 'graph'
        try:
            with patch('meal_agent.planning.search', side_effect=search):
                result = execute_turn('Use legacy types', new_state(), None, connection, {}, root,
                    root / 'data/processed/sessions/types.json', direct_intent=parsed, workflow='langgraph')
            self.assertEqual(result['status'], 'planned')
            self.assertIn('apply_type_edit', result['workflow_trace'])
            self.assertEqual(load_session(root / 'data/processed/sessions/types.json', {}), result['state'])
        finally: connection.close()


if __name__ == '__main__': unittest.main()
