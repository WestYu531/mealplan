import copy
import io
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import Mock
from urllib.error import URLError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from meal_agent.local_llm import LocalOllama,LocalModelError,strict_json


class Reply(io.BytesIO):
    pass


class LocalTransportTests(unittest.TestCase):
    def setUp(self):
        self.config=json.loads((ROOT/"config/local-model-m1.json").read_text())

    def client(self,response):
        client=LocalOllama(self.config)
        client.opener=Mock()
        client.opener.open.return_value=Reply(json.dumps(response).encode())
        return client

    def response(self,content='{"ok":true}',**updates):
        return {"done":True,"done_reason":"stop","message":{"content":content},
                "eval_count":20,"eval_duration":1_000_000_000,**updates}

    def test_external_or_credentialed_endpoints_are_rejected(self):
        for url in ['https://ollama.com','http://example.org','http://127.0.0.1.example.org',
                    'http://user:secret@localhost:11435','http://localhost/api','http://localhost?key=x']:
            with self.subTest(url=url),self.assertRaises(ValueError):
                LocalOllama({**self.config,'base_url':url})

    def test_cloud_names_and_enabled_cloud_mode_are_rejected(self):
        for updates in [{'cloud_inference':True},{'think':True},{'served_model':'qwen3:cloud'},
                        {'served_model':'hf.co/remote/model'}]:
            with self.subTest(updates=updates),self.assertRaises(ValueError):LocalOllama({**self.config,**updates})

    def test_request_uses_schema_and_thinking_off_without_mutating_input(self):
        client=self.client(self.response())
        messages=[{'role':'user','content':'test'}];before=copy.deepcopy(messages)
        schema={'type':'object','properties':{'ok':{'type':'boolean'}}}
        value,metrics=client.chat(messages,schema)
        request=client.opener.open.call_args.args[0];payload=json.loads(request.data)
        self.assertFalse(payload['think']);self.assertFalse(payload['stream'])
        self.assertEqual(payload['format'],schema);self.assertEqual(messages,before)
        self.assertEqual(payload['options']['num_ctx'],16384)
        self.assertEqual(value,{'ok':True});self.assertEqual(metrics['output_tokens_per_second'],20)

    def test_failure_is_one_attempt_with_no_credentials_or_cloud_fallback(self):
        client=LocalOllama(self.config);client.opener=Mock()
        client.opener.open.side_effect=URLError('private-content-must-not-leak')
        with self.assertRaises(LocalModelError) as error:client.chat([{'role':'user','content':'test'}])
        self.assertEqual(client.opener.open.call_count,1)
        self.assertNotIn('private-content',str(error.exception))

    def test_truncation_and_unexpected_thinking_are_rejected(self):
        for response in [self.response(done=False),self.response(done_reason='length'),
                         self.response(message={'content':'{}','thinking':'hidden text'}),
                         self.response(message={'content':''})]:
            with self.subTest(response=response),self.assertRaises(LocalModelError):self.client(response).chat([],{})

    def test_json_is_not_repaired_and_duplicate_or_nonfinite_keys_fail(self):
        for text in ['```json\n{}\n```','{"x":1,"x":2}','{"x":NaN}','{"x":Infinity}','{"x":']:
            with self.subTest(text=text),self.assertRaises(LocalModelError):self.client(self.response(text)).chat([],{})
        self.assertEqual(strict_json('{"x":null}'),{'x':None})

    def test_missing_or_changed_model_digest_fails_preflight(self):
        client=LocalOllama(self.config)
        client.request=Mock(side_effect=[{'version':self.config['runtime_version']},{'models':[{
            'name':self.config['served_model']+':latest','digest':'wrong'}]}])
        with self.assertRaises(LocalModelError):client.preflight()
        self.assertEqual(client.request.call_count,2)

    def test_pinned_quantization_is_checked(self):
        client=LocalOllama(self.config)
        client.request=Mock(side_effect=[{'version':self.config['runtime_version']},{'models':[{
            'name':self.config['served_model']+':latest','digest':self.config['model_digest']}]},
            {'details':{'quantization_level':'F16'}}])
        with self.assertRaises(LocalModelError):client.preflight()

    def test_invalid_server_json_is_sanitized(self):
        client=LocalOllama(self.config);client.opener=Mock()
        client.opener.open.return_value=Reply(b'{private malformed output')
        with self.assertRaises(LocalModelError) as error:client.request('/api/version')
        self.assertNotIn('private',str(error.exception))

    def test_real_unavailable_local_service_fails_without_retry(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        client=LocalOllama({**self.config,'base_url':f'http://127.0.0.1:{port}','request_timeout_seconds':1})
        with self.assertRaises(LocalModelError):client.request('/api/version')


if __name__=='__main__':unittest.main()
