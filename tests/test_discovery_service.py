"""Discovery boundary rejects invented qualification and unsafe worker failures."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from test_corpus_retrieval import fixture
from meal_agent.corpus_retrieval import build_index
from meal_agent.retrieval import load_aliases
from meal_agent.discovery_service import execute_search, validate_request, validate_response, DiscoveryUnavailable


class DiscoveryServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        corpus = fixture(self.root / 'corpus')
        aliases = load_aliases(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/retrieval_aliases.json')
        policy = json.loads((ROOT / 'config/corpus_retrieval_policy.json').read_text())
        build_index(corpus, self.root / 'indexes/corpus-v1/lexical.sqlite', aliases, policy)
        self.request = {'query': 'chicken broccoli', 'method': 'bm25', 'ingredients': ['chicken breast', 'broccoli'], 'limit': 5}

    def tearDown(self): self.temp.cleanup()

    def test_local_result_keeps_citations_flags_and_capability(self):
        response = execute_search(self.root, self.request)
        self.assertTrue(response['results'])
        self.assertEqual(response['results'][0]['capability_tier'], 'retrieval_only')
        self.assertIn('source_attribution', response['results'][0])
        self.assertGreater(response['application_elapsed_seconds'], 0)

    def test_false_calculation_eligibility_or_wrong_conditions_are_rejected(self):
        response = execute_search(self.root, self.request)
        build, normalized = validate_request(self.root, self.request)
        changed = copy.deepcopy(response)
        changed['results'][0]['nutrition_verified'] = True
        with self.assertRaises(DiscoveryUnavailable): validate_response(changed, self.request, build, normalized)
        changed = copy.deepcopy(response)
        changed['filters']['lunch_only'] = False
        with self.assertRaises(DiscoveryUnavailable): validate_response(changed, self.request, build, normalized)

    def test_worker_timeout_does_not_fallback_or_disclose_errors(self):
        with patch('meal_agent.discovery_service.capabilities', return_value={'methods': ['hybrid']}), patch('meal_agent.discovery_service.subprocess.run', side_effect=subprocess.TimeoutExpired('private command', 45)) as run:
            with self.assertRaises(DiscoveryUnavailable) as caught:
                execute_search(self.root, {**self.request, 'method': 'hybrid'})
        self.assertEqual(run.call_count, 1)
        self.assertNotIn('private command', str(caught.exception))


if __name__ == '__main__': unittest.main()
