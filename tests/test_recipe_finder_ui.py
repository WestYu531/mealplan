"""M4 AppTest flows over an isolated real index; no model calls or user-plan writes."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from test_corpus_retrieval import fixture
from meal_agent.corpus_retrieval import build_index
from meal_agent.retrieval import load_aliases
from western_fixture import catalog_fixture
from meal_agent.discovery_service import execute_search, DiscoveryUnavailable


class RecipeFinderUITests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.AppTest = AppTest
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'config', self.root / 'config')
        (self.root / 'data/verified').mkdir(parents=True)
        (self.root / 'data/verified/western_catalog.json').write_text(json.dumps(catalog_fixture()))
        corpus = fixture(self.root / 'corpus')
        aliases = load_aliases(self.root / 'config/ingredient_aliases.json', self.root / 'config/retrieval_aliases.json')
        build_index(corpus, self.root / 'indexes/corpus-v1/lexical.sqlite', aliases,
            json.loads((self.root / 'config/corpus_retrieval_policy.json').read_text()))
        self.environment = patch.dict(os.environ, {'MEALPLAN_PROJECT_ROOT': str(self.root), 'GOOGLE_CLOUD_PROJECT': 'offline-test'})
        self.environment.start()
        self.parser = patch('meal_agent.local_parsers.LocalIntentParser.parse', side_effect=AssertionError('Unexpected paid model call'))
        self.model = self.parser.start()

    def tearDown(self):
        self.parser.stop()
        self.environment.stop()
        self.temp.cleanup()

    def app(self, mode=None):
        app = self.AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30)
        if mode: app.query_params['mode'] = mode
        app.run()
        self.assertEqual([e.message for e in app.exception], [])
        return app

    def find(self, app, text='chicken broccoli', pantry='chicken breast, broccoli'):
        app.text_area(key='finder_query').set_value(text)
        app.text_input(key='finder_ingredients').set_value(pantry)
        next(b for b in app.button if b.label == 'Find recipes').click().run()
        self.assertEqual([e.message for e in app.exception], [])

    def demo(self, app):
        app.button(key='western_chat_example').click().run()
        self.assertEqual([e.message for e in app.exception], [])
        return copy.deepcopy(app.session_state['meal_state'])

    def test_one_planner_entry_and_legacy_recipe_link(self):
        app = self.app()
        self.assertEqual(app.session_state['planner_task'], 'plan')
        self.assertNotIn('Find recipes', app.radio(key='planning_workspace').options)
        self.assertTrue(app.button(key='western_chat_example'))
        app.radio(key='planner_task').set_value('ideas').run()
        self.assertTrue(app.text_area(key='finder_query'))
        self.assertEqual(app.session_state['planning_workspace'], '对话规划')
        app.button(key='finder_return').click().run()
        self.assertEqual(app.session_state['planner_task'], 'plan')
        legacy = self.app('recipes')
        self.assertEqual(legacy.session_state['planning_workspace'], '对话规划')
        self.assertEqual(legacy.session_state['planner_task'], 'ideas')
        self.assertNotIn('mode', legacy.query_params)
        self.model.assert_not_called()

    def test_task_switch_retains_search_draft_results_and_pending_planner_state(self):
        app = self.app()
        before = self.demo(app)
        path = self.root / 'data/processed/sessions' / (app.query_params['session'] + '.json')
        saved = path.read_bytes()
        app.button(key='western_open_finder').click().run()
        self.find(app)
        response = copy.deepcopy(app.session_state['finder_state']['response'])
        self.find(app, 'vegan salmon')
        app.radio(key='planner_task').set_value('plan').run()
        self.assertEqual(app.session_state['meal_state'], before)
        self.assertEqual(path.read_bytes(), saved)
        app.radio(key='planner_task').set_value('ideas').run()
        self.assertEqual(app.session_state['finder_state']['response'], response)
        self.assertEqual(app.text_area(key='finder_query').value, 'vegan salmon')
        self.assertEqual(app.session_state['meal_state'], before)
        self.model.assert_not_called()

    def test_search_cards_sources_and_rerender_do_not_repeat_search(self):
        app = self.app('recipes')
        with patch('meal_agent.recipe_finder_ui.execute_search', wraps=execute_search) as search:
            self.find(app, 'chicken broccoli under 30 minutes without peanuts')
            self.assertEqual(search.call_count, 1)
            response = app.session_state['finder_state']['response']
            self.assertEqual(response['filters']['max_reported_minutes'], 30)
            self.assertEqual(response['filters']['excluded_source_text_terms'], ['peanuts'])
            self.assertTrue(response['results'])
            self.assertTrue(app.get('link_button'))
            self.assertTrue(app.get('download_button'))
            app.run()
            self.assertEqual(search.call_count, 1)
        self.model.assert_not_called()

    def test_chat_routes_to_real_discovery_without_overwriting_measured_plan(self):
        app = self.app()
        before = self.demo(app)
        session = app.query_params['session']
        path = self.root / 'data/processed/sessions' / (session + '.json')
        saved = path.read_bytes()
        app.chat_input(key='western_chat').set_value('Find recipes with chicken and broccoli under 30 minutes').run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.session_state['planning_workspace'], '对话规划')
        self.assertEqual(app.query_params['view'], 'ideas')
        self.assertTrue(app.session_state['finder_state']['response']['results'])
        self.assertEqual(app.session_state['meal_state'], before)
        self.assertEqual(path.read_bytes(), saved)
        app.button(key='finder_return').click().run()
        self.assertEqual(app.session_state['meal_state'], before)
        self.model.assert_not_called()

    def test_recipe_ideas_from_empty_planner_and_pending_handoff_return(self):
        app = self.app()
        app.text_area(key='western_request').set_value('What can I cook with chicken and broccoli?')
        next(b for b in app.button if b.label == 'Send').click().run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.session_state['planner_task'], 'ideas')
        self.assertTrue(app.session_state['finder_state']['response']['results'])
        self.find(app)
        app.checkbox(key='finder_owned').check()
        app.button(key='finder_to_plan').click().run()
        self.assertEqual([e.message for e in app.exception], [])
        pending = copy.deepcopy(app.session_state['meal_state'])
        self.assertTrue(pending['quantity_pending'])
        app.radio(key='planner_task').set_value('ideas').run()
        app.chat_input(key='finder_chat').set_value('Go back to my plan').run()
        self.assertEqual(app.session_state['planner_task'], 'plan')
        self.assertEqual(app.session_state['meal_state'], pending)
        self.model.assert_not_called()

    def test_nutrition_and_prep_question_is_read_only_not_an_inventory_loop(self):
        app = self.app()
        before = self.demo(app)
        path = self.root / 'data/processed/sessions' / (app.query_params['session'] + '.json')
        body = path.read_bytes()
        app.chat_input(key='western_chat').set_value('How do I prep all three lunches on Sunday? Do I hit my protein target?').run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.session_state['meal_state'], before)
        self.assertEqual(path.read_bytes(), body)
        self.assertTrue(app.button(key='western_open_prep'))
        self.assertTrue(any('No per-lunch protein bounds' in item.value for item in app.markdown))
        self.assertFalse(any('Confirm your ingredients' in item.value for item in app.subheader))
        self.model.assert_not_called()

    def test_failed_or_unsupported_search_retains_results_and_never_relaxes_request(self):
        app = self.app('recipes')
        self.find(app)
        previous = copy.deepcopy(app.session_state['finder_state']['response'])
        with patch('meal_agent.recipe_finder_ui.execute_search', side_effect=DiscoveryUnavailable('Search unavailable.')) as search:
            self.find(app, 'salmon lemon')
            self.assertEqual(search.call_count, 1)
        self.assertEqual(app.session_state['finder_state']['response'], previous)
        self.assertTrue(app.button(key='finder_to_plan').disabled)
        with patch('meal_agent.recipe_finder_ui.execute_search') as search:
            self.find(app, 'vegan recipes with 35 g protein')
            search.assert_not_called()
        self.assertEqual(app.session_state['finder_state']['response'], previous)
        self.model.assert_not_called()

    def test_multiturn_filters_cached_steps_and_failure_are_transactional(self):
        app = self.app('recipes')
        with patch('meal_agent.recipe_finder_ui.execute_search', wraps=execute_search) as search:
            self.find(app, 'chicken broccoli under 30 minutes without peanuts')
            for text in ['Make it under 20 minutes', 'Also avoid mushrooms', 'Remove the time limit', 'Allow mushrooms again']:
                app.chat_input(key='finder_chat').set_value(text).run()
                self.assertEqual([e.message for e in app.exception], [])
            request = copy.deepcopy(app.session_state['finder_state']['request'])
            self.assertEqual(request['query'], 'chicken broccoli')
            self.assertEqual(request['excluded'], ['peanuts'])
            self.assertIsNone(request['max_minutes'])
            self.assertEqual(search.call_count, 5)
            app.chat_input(key='finder_chat').set_value('How do I cook the first one?').run()
            self.assertEqual([e.message for e in app.exception], [])
            self.assertEqual(search.call_count, 5)
            self.assertIn('Original source: https://www.food.com/', app.session_state['finder_state']['messages'][-1]['text'])
            self.assertEqual(app.session_state['finder_state']['request'], request)
        with patch('meal_agent.recipe_finder_ui.execute_search', side_effect=DiscoveryUnavailable('Search unavailable.')):
            app.chat_input(key='finder_chat').set_value('Actually salmon instead').run()
        self.assertEqual(app.session_state['finder_state']['request'], request)
        self.assertEqual(app.session_state['finder_state']['response']['results'][0]['recipe_id'],
            app.session_state['finder_state']['selected_recipe_id'])
        self.model.assert_not_called()

    def test_pantry_change_resets_ownership_and_time_change_resets_scope_acceptance(self):
        app = self.app('recipes')
        self.find(app, 'chicken broccoli under 30 minutes')
        app.checkbox(key='finder_owned').check().run()
        app.checkbox(key='finder_accept_scope').check().run()
        app.number_input(key='finder_minutes').set_value(20.0)
        next(b for b in app.button if b.label == 'Find recipes').click().run()
        self.assertFalse(app.checkbox(key='finder_accept_scope').value)
        self.assertTrue(app.checkbox(key='finder_owned').value)
        self.find(app, 'broccoli', pantry='broccoli')
        self.assertFalse(app.checkbox(key='finder_owned').value)
        app.chat_input(key='finder_chat').set_value('I also have chicken').run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertFalse(app.checkbox(key='finder_owned').value)
        app.chat_input(key='finder_chat').set_value('My pantry is chicken and broccoli').run()
        self.assertTrue(app.checkbox(key='finder_owned').value)
        self.model.assert_not_called()

    def test_pantry_handoff_is_a_new_unconfirmed_plan_and_old_session_is_retained(self):
        app = self.app()
        before = self.demo(app)
        old_name = app.query_params['session']
        path = self.root / 'data/processed/sessions' / (old_name + '.json')
        saved = path.read_bytes()
        app.button(key='western_open_finder').click().run()
        self.find(app)
        app.checkbox(key='finder_owned').check()
        app.button(key='finder_to_plan').click().run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertNotEqual(app.query_params['session'], old_name)
        self.assertEqual(path.read_bytes(), saved)
        new = app.session_state['meal_state']
        self.assertIsNone(new['quantity_plan'])
        self.assertTrue(new['quantity_pending'])
        self.assertTrue(all(i.get('quantity') is None for i in new['quantity_pending']['items']))
        self.assertEqual(before['quantity_plan'], json.loads(path.read_text())['quantity_plan'])
        self.model.assert_not_called()


if __name__ == '__main__': unittest.main()
