"""Preparation cannot start cloud resources; data integrity and private service boundaries."""
import importlib.util
import json
from pathlib import Path

import unittest
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "deploy" / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class PreparationTests(unittest.TestCase):
    def test_quota_operations_are_read_only(self):
        calls = module("check_quota").commands({"project":"sample-project", "zone":"us-west1-b"})
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(cmd[3] in {"describe", "list"} for cmd in calls.values()))
        self.assertTrue(all("--project=sample-project" in cmd for cmd in calls.values()))

    def test_units_reject_unsafe_service_identity(self):
        for root, user in [("/srv/project with spaces", "demo"), ("/srv/project%h", "demo"),
                           ("/srv/mealplan", "root"), ("relative", "demo")]:
            with self.subTest(root=root, user=user), self.assertRaises(ValueError):
                module("install_services").units(Path(root), user)

    def test_service_is_unprivileged_and_web_private(self):
        units = module("install_services").units(Path("/srv/mealplan"), "demo")
        self.assertEqual(len(units), 2)
        self.assertTrue(all("User=demo\n" in text and "NoNewPrivileges=true" in text for text in units.values()))
        self.assertIn("--server.address=127.0.0.1", units["mealplan-web.service"])
        self.assertIn("Restart=on-failure", units["mealplan-model.service"])

    def test_asset_verify_rejects_corrupt_archive(self):
        assets = module("data_assets")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data/delivery").mkdir(parents=True)
            (root / "config/models").mkdir(parents=True)
            for name in assets.PACKAGES: (root / "data/delivery" / name).write_bytes(b"original")
            (root / "config/models/qwen3-8b-m1.manifest.json").write_bytes(b"{}")
            manifest = assets.inventory(root)
            assets.verify(manifest, root)
            (root / "data/delivery" / assets.PACKAGES[0]).write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "integrity"): assets.verify(manifest, root)

    def test_unpack_preserves_existing_release(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data/delivery/mealplan-100k-v1").mkdir(parents=True)
            marker = root / "data/delivery/mealplan-100k-v1/user-marker"
            marker.write_text("preserve")
            with self.assertRaisesRegex(ValueError, "already exists"): module("data_assets").unpack(root)
            self.assertEqual(marker.read_text(), "preserve")

    def test_frozen_inventory_contains_only_expected_archives(self):
        manifest = json.loads((ROOT / "deploy/data-manifest.json").read_text())
        self.assertEqual(tuple(p["name"] for p in manifest["packages"]), module("data_assets").PACKAGES)
        self.assertTrue(all(len(p["sha256"]) == 64 and p["bytes"] > 0 for p in manifest["packages"]))

    def test_container_requires_initialized_data(self):
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(FileNotFoundError):
            module("container_entry").validate(Path(temp))

    def test_container_rejects_data_version_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir(); (root / "deploy").mkdir()
            (root / "data/deployment-ready.json").write_text('{"data_manifest_sha256":"wrong"}')
            (root / "deploy/data-manifest.json").write_text('{}')
            with self.assertRaisesRegex(ValueError, "data version"): module("container_entry").validate(root)

    def test_preparation_defaults_do_not_run_installation(self):
        import subprocess, sys
        for cmd in [["bash", "deploy/bootstrap_linux.sh"], [sys.executable, "deploy/install_services.py"]]:
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
            self.assertIn("Plan", result.stdout)


if __name__ == "__main__": unittest.main()
