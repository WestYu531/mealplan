import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
import setup_local_model as setup
from evaluate_local_model_m1 import check_unrequested_changes
from meal_agent.intent import empty_intent,empty_quantity


class PinnedLocalSetupTests(unittest.TestCase):
    def test_valid_cached_blob_needs_no_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'blob';path.write_bytes(b'frozen bytes')
            with patch.object(setup,'urlopen') as download:
                setup.verified_blob(path,'https://example.invalid',hashlib.sha256(path.read_bytes()).hexdigest(),12)
            download.assert_not_called()

    def test_corrupt_cached_blob_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'blob';path.write_bytes(b'wrong')
            with patch.object(setup,'urlopen') as download,self.assertRaises(ValueError):
                setup.verified_blob(path,'https://example.invalid','0'*64,5)
            download.assert_not_called();self.assertEqual(path.read_bytes(),b'wrong')

    def test_frozen_model_manifest_matches_declared_identity(self):
        config=json.loads((ROOT/'config/local-model-m1.json').read_text())
        raw=(ROOT/config['frozen_manifest']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),config['model_digest'])
        manifest=json.loads(raw)
        self.assertTrue(any(x['mediaType']=='application/vnd.ollama.image.model' for x in manifest['layers']))

    def test_invalid_manifest_cannot_publish_alias_or_download(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(setup,'ROOT',Path(directory)),patch.object(setup,'urlopen') as download:
            Path(directory,'manifest.json').write_text('{}')
            with self.assertRaises(ValueError):setup.install_frozen_model({'frozen_manifest':'manifest.json','model_digest':'0'*64})
            download.assert_not_called();self.assertFalse(Path(directory,'data').exists())

    def test_lunch_is_explicit_but_people_and_copied_quantities_are_not(self):
        case={'id':'L01','text':'Plan three lunches.','checks':{'days':3}}
        value=empty_intent('plan');value.update(days=3,meal_type='lunch',quantity=empty_quantity())
        self.assertEqual(check_unrequested_changes(value,case),[])
        value['people']=1
        self.assertIn('unrequested_top:people',check_unrequested_changes(value,case))
        value['people']=None;value['quantity']['complete_lunch']=True
        self.assertIn('unrequested_quantity:complete_lunch',check_unrequested_changes(value,case))


if __name__=='__main__':unittest.main()
