"""The acceptance harness never treats local replay as a fresh model call."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.intent import empty_intent,empty_quantity
from western_fixture import catalog_fixture
from test_western_chat import item,intent
spec=importlib.util.spec_from_file_location('m2_acceptance_script',ROOT/'scripts/evaluate_m2_acceptance.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


class M2AcceptanceRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.catalog=catalog_fixture();(self.root/'data/verified').mkdir(parents=True)
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(self.catalog))
        self.prior={'kind':'authored_m2_live_acceptance_not_nlp_accuracy','language':'en','model':'test-model',
                    'catalog_sha256':self.catalog['catalog_sha256'],'results':[]}
        parsed=[intent({'replacement_groups':['fish']},action='replace'),intent(action='replace',replace_day=2)]
        for index in range(2):
            query,expected,_=runner.ENGLISH[index]
            self.prior['results'].append({'query':query,'expected_status':expected,'passed':True,'parsed_intent':parsed[index]})
        self.path=self.root/'prior.json';self.path.write_text(json.dumps(self.prior))
    def tearDown(self):self.tmp.cleanup()

    def test_resume_reconstructs_the_verified_prefix_locally_without_model_calls(self):
        model=MagicMock();model.model='test-model'
        third=intent({'inventory_mode':'patch','addition_use':False,'items':[item('spinach','200','g','raw',True)],
                      'replacement_groups':['fish']},action='replace',replace_day=1,ingredient_context='inventory')
        model.parse.side_effect=[(third,{'total_tokens':10}),RuntimeError('Simulated provider failure')]
        with patch.object(runner,'ROOT',self.root),patch('meal_agent.intent.GeminiIntentParser',return_value=model),patch('sys.stdout',new_callable=io.StringIO):
            result=runner.live_report('en','legacy',self.path)
        self.assertEqual(model.parse.call_count,2)
        self.assertFalse(result['passed'])
        self.assertEqual(result['new_model_calls'],2)
        self.assertTrue(all(row['replayed_locally_from_prior_pass'] for row in result['results'][:2]))
        self.assertTrue(result['results'][2]['passed'])
        self.assertFalse(result['results'][3]['passed'])
        self.assertNotIn('replayed_locally_from_prior_pass',result['results'][2])

    def test_inconsistent_resume_prefix_is_rejected_before_any_new_model_request(self):
        self.prior['results'][0]['query']='Not the authored query'
        self.path.write_text(json.dumps(self.prior));model=MagicMock();model.model='test-model'
        with patch.object(runner,'ROOT',self.root),patch('meal_agent.intent.GeminiIntentParser',return_value=model):
            with self.assertRaises(ValueError):runner.live_report('en','legacy',self.path)
        model.parse.assert_not_called()

    def test_empty_requirement_matrix_cannot_report_success(self):
        folder=self.root/'config/acceptance';folder.mkdir(parents=True)
        (folder/'milestone2.json').write_text(json.dumps({'requirements':[]}))
        with patch.object(runner,'ROOT',self.root):
            with self.assertRaises(ValueError):runner.functional_report()


if __name__=='__main__':unittest.main()
