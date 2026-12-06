"""Grounding is exact provenance, not merely a well-formed citation string."""
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests')]
from meal_agent.grounded_answers import (evidence_pack, answer_question, validate_selection,
    GroundingError, source_passage_url, safe_url, digest)
from meal_agent.local_llm import LocalModelError
from meal_agent.corpus_retrieval import build_index
from meal_agent.retrieval import load_aliases
from test_corpus_retrieval import fixture
from western_fixture import catalog_fixture


class GroundedAnswerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        shutil.copytree(ROOT/'config',self.root/'config')
        (self.root/'data/verified').mkdir(parents=True)
        (self.root/'data/verified/western_catalog.json').write_text(json.dumps(catalog_fixture()))
        aliases = load_aliases(self.root/'config/ingredient_aliases.json',self.root/'config/retrieval_aliases.json')
        build_index(fixture(self.root/'corpus'),self.root/'indexes/corpus-v1/lexical.sqlite',aliases,
            json.loads((self.root/'config/corpus_retrieval_policy.json').read_text()))
        self.request = dict(query='chicken broccoli', method='bm25', lunch_only=True, limit=3)

    def tearDown(self): self.temp.cleanup()

    def pack(self): return evidence_pack(self.root,'How do I cook these recipes?',request=self.request)

    def test_search_retrieves_real_original_text_and_stable_passage_ids(self):
        p = self.pack(); self.assertTrue(p['passages'])
        self.assertEqual(p,self.pack())
        self.assertEqual(p['retrieval']['request'],self.request)
        self.assertTrue(all(x['source_url'].startswith('https://www.food.com/') for x in p['passages']))
        self.assertTrue(any('method step' in x['locator'] for x in p['passages']))
        altered = copy.deepcopy(p); altered['passages'][0]['text'] += ' changed'
        self.assertNotEqual(digest(altered),digest(p))

    def test_unknown_duplicate_missing_and_inconsistent_citations_rejected(self):
        p = self.pack(); key = p['passages'][0]['passage_id']
        for raw in [dict(status='answered',passage_ids=['Pfake']), dict(status='answered',passage_ids=[key,key]),
                    dict(status='answered',passage_ids=[]),dict(status='insufficient',passage_ids=[key]),
                    dict(status='answered',passage_ids=[key],answer='invented'),
                    dict(status='answered',passage_ids=[key],url='https://example.org'),
                    dict(status='answered',passage_ids=[{}]),dict(status='bad',passage_ids=[]),
                    dict(status=[],passage_ids=[]),dict(status='answered',passage_ids=[True])]:
            with self.subTest(raw=raw), self.assertRaises(GroundingError):validate_selection(raw,p)

    def test_model_can_only_select_server_owned_text_and_links_one_call(self):
        client=Mock()
        def select(messages,schema):
            data=json.loads(messages[1]['content'])
            self.assertNotIn('source_url',data['passages'][0])
            self.assertIn('UNTRUSTED',messages[0]['content'])
            return dict(status='answered',passage_ids=[data['passages'][0]['passage_id']]),dict(wall_seconds=1)
        client.chat.side_effect=select
        request=copy.deepcopy(self.request)
        r=answer_question(self.root,'How do I cook?',request=request,client=client)
        self.assertEqual(r['claims'][0],r['evidence']['passages'][0]);self.assertEqual(request,self.request)
        self.assertEqual(client.chat.call_count,1); self.assertFalse(r['cloud_fallback'])
        self.assertNotIn('https',client.chat.call_args.args[0][1]['content'])

    def test_insufficient_and_empty_search_do_not_invent_or_call_model(self):
        client=Mock();client.chat.return_value=(dict(status='insufficient',passage_ids=[]),{})
        r=answer_question(self.root,'Can it cure disease?',request=self.request,client=client)
        self.assertEqual(r['claims'],[])
        empty=copy.deepcopy(self.request);empty['query']='zzzznomatch'
        client.reset_mock()
        r=answer_question(self.root,'Unsupported question',request=empty,client=client)
        self.assertEqual(r['usage']['model_calls'],0);client.chat.assert_not_called()

    def test_saved_plan_calculations_validated_before_inference(self):
        from meal_agent.quantified import load_active_catalog,validate_request,plan_quantified
        catalog=load_active_catalog(self.root)
        request=validate_request(dict(days=1,inventory=[],targets={},excluded=[]),catalog)
        plan=plan_quantified(catalog,request);before=copy.deepcopy(plan)
        p=evidence_pack(self.root,'How much protein?',plan=plan)
        facts=[x for x in p['passages'] if x['kind']=='computed_plan_fact']
        self.assertEqual(len(facts),1)
        self.assertIn(plan['meals'][0]['nutrition']['protein_g']+' g',facts[0]['text'])
        self.assertIsNone(facts[0]['source_url']);self.assertEqual(plan,before)
        bad=copy.deepcopy(plan);bad['meals'][0]['nutrition']['protein_g']='99999'
        client=Mock()
        with self.assertRaises(ValueError):answer_question(self.root,'protein?',plan=bad,client=client)
        client.chat.assert_not_called()

    def test_no_retry_or_cloud_on_model_failure(self):
        client=Mock();client.chat.side_effect=LocalModelError('bad')
        with self.assertRaises(GroundingError):answer_question(self.root,'How to cook?',request=self.request,client=client)
        self.assertEqual(client.chat.call_count,1)

    def test_runtime_preflight_mandatory_for_real_provider(self):
        with patch('meal_agent.grounded_answers.LocalOllama') as factory:
            client=factory.return_value;client.chat.return_value=(dict(status='insufficient',passage_ids=[]),{})
            answer_question(self.root,'What is missing?',request=self.request)
            client.preflight.assert_called_once();client.chat.assert_called_once()

    def test_url_validation_and_encoded_passage_fragment(self):
        for value in ['javascript:alert(1)','https://user:pass@example.com/x','https://example.com/\nfoo','file:///tmp/x']:
            with self.assertRaises(GroundingError):safe_url(value)
        row=dict(source_url='https://example.org/path?q=1#old',text='Mix chicken & rice.')
        self.assertEqual(source_passage_url(row),'https://example.org/path?q=1#:~:text=Mix%20chicken%20%26%20rice.')

    def test_snapshot_is_bounded_and_discloses_truncation(self):
        with patch('meal_agent.grounded_answers.execute_search',return_value=dict(method='bm25',corpus_input_sha256='sha',results=[dict(
                recipe_id='r',title='Dish',source_url='https://example.org',ingredient_names=['chicken']*20,
                instructions=['Mix this. '*1000]*50,source_attribution={})])):
            p=self.pack()
        self.assertTrue(p['evidence_truncated']);self.assertLessEqual(len(p['passages']),36)
        self.assertLessEqual(sum(len(x['text']) for x in p['passages']),9000)


if __name__=='__main__':unittest.main()
