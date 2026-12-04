"""Frozen support packages never overwrite unrelated catalogs or extract paths."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from runtime_support import package,install
from prep_fixture import fixture,write_fixture

class RuntimeSupportTests(unittest.TestCase):
    def test_fresh_install_and_existing_conflict(self):
        catalog,library,_=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';write_fixture(source,catalog,library)
            archive=root/'support.tar.gz';manifest=package(source,archive)
            dest=root/'fresh';install(dest,archive)
            self.assertEqual(json.loads((dest/'data/verified/western_catalog.json').read_text()),catalog)
            install(dest,archive,verify_only=True)
            target=dest/'data/verified/western_catalog.json';target.write_text('{}')
            with self.assertRaisesRegex(ValueError,'existing catalog'):install(dest,archive)
            self.assertEqual(target.read_text(),'{}')

    def test_missing_checksum_rejected_before_writing(self):
        import io,tarfile
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=root/'bad.tar.gz'
            files={'manifest.json':b'{"schema_version":"mealplan-runtime-support-1","files_sha256":{}}','data/verified/western_catalog.json':b'{}','data/verified/meal_prep_library.json':b'{}'}
            with tarfile.open(archive,'w:gz') as tar:
                for name,body in files.items():
                    entry=tarfile.TarInfo(name);entry.size=len(body);tar.addfile(entry,io.BytesIO(body))
            with self.assertRaisesRegex(ValueError,'manifest'):install(root/'fresh',archive)
            self.assertFalse((root/'fresh').exists())
