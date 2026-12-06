"""Dense filtering/ranking and fusion regressions without downloading a model."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
from meal_agent.semantic_retrieval import exact_topk, rrf, normalized_vectors, representation, eligibility, validate_policy
from meal_agent.corpus_retrieval import build_index, open_index, metadata
from meal_agent.retrieval import load_aliases
from test_corpus_retrieval import fixture


class DenseMathTests(unittest.TestCase):
    def test_cosine_uses_only_eligible_positions_and_stable_ties(self):
        values = np.array([[1, 0], [1, 0], [0, 1]], dtype=np.float32)
        ids = np.array([20, 10, 30])
        self.assertEqual(exact_topk(values, ids, [1, 0], [0, 1, 2], 1)[0][0], 10)
        self.assertEqual(exact_topk(values, ids, [1, 0], [2], 1)[0][0], 30)
        self.assertEqual(exact_topk(values, ids, [1, 0], [], 5), [])
        with self.assertRaises(ValueError): exact_topk(values, ids, [0, 0], [0], 1)
        with self.assertRaises(ValueError): exact_topk(values, ids, [float('nan'), 0], [0], 1)

    def test_normalization_keeps_zero_vectors_explicit_and_rejects_nonfinite(self):
        values, valid = normalized_vectors([[3, 4], [0, 0]], 2)
        np.testing.assert_allclose(values[0], [0.6, 0.8])
        self.assertEqual(valid.tolist(), [True, False])
        with self.assertRaises(ValueError): normalized_vectors([[1, float('inf')]], 2)

    def test_rrf_uses_ranks_and_does_not_invent_missing_list_contributions(self):
        result = rrf({'bm25': [10, 20], 'semantic': [20, 30]})
        self.assertEqual(result[0][0], 20)
        self.assertAlmostEqual(result[0][1], 1 / 62 + 1 / 61)
        self.assertEqual(result[1][0], 10)
        self.assertEqual(result[1][2], {'bm25': 1})
        self.assertAlmostEqual(result[1][1], 1 / 61)
        with self.assertRaises(ValueError): rrf({'bad': [1, 1]})

    def test_representation_preserves_food_identity_and_declares_text_bounds(self):
        policy = json.loads((ROOT / 'config/corpus_semantic_policy.json').read_text())
        text = representation(['Chicken rice', 'cooked rice\nchicken broth', 'Chicken', 'D' * 500, 'M' * 900], policy)
        self.assertIn('cooked rice, chicken broth', text)
        self.assertIn('D' * 400, text)
        self.assertNotIn('D' * 401, text)
        self.assertNotIn('M' * 801, text)
        bad = copy.deepcopy(policy)
        bad['model_revision'] = 'main'
        with self.assertRaises(ValueError): validate_policy(bad)


class SemanticFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        corpus = fixture(root / 'corpus')
        cls.index = root / 'lexical.sqlite'
        aliases = load_aliases(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/retrieval_aliases.json')
        policy = json.loads((ROOT / 'config/corpus_retrieval_policy.json').read_text())
        build_index(corpus, cls.index, aliases, policy)

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def positions(self, **options):
        connection = open_index(self.index)
        try:
            ids = np.array([1, 2, 3, 4, 5], dtype=np.int64)
            lunch = np.array([True, True, True, False, True])
            valid = np.array([True, True, False, True, True])
            positions, *_ = eligibility(connection, ids, lunch, valid, metadata(connection), 'chicken', **options)
            return ids[positions].tolist()
        finally: connection.close()

    def test_default_scope_and_zero_vectors_are_respected(self):
        self.assertEqual(self.positions(), [1, 2, 5])
        self.assertEqual(self.positions(lunch_only=False), [1, 2, 4, 5])

    def test_filters_precede_vector_topk_and_match_the_lexical_contract(self):
        self.assertEqual(self.positions(max_minutes=20), [1, 2])
        self.assertEqual(self.positions(required=['chicken breast'], excluded=['peanut']), [1])
        self.assertEqual(self.positions(required=['imaginary food']), [])
        self.assertEqual(self.positions(lunch_only=False, category='Dessert'), [4])


if __name__ == '__main__': unittest.main()
