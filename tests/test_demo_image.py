"""The default `docker build .` target is a self-contained demo reachable from outside the container."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def fetch_module():
    spec = importlib.util.spec_from_file_location("fetch_data", ROOT / "deploy/fetch_data.py")
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def stages():
    blocks, name = {}, None
    for line in (ROOT / "Dockerfile").read_text().splitlines():
        if line.startswith("FROM "):
            name = line.split(" AS ")[-1].strip()
            blocks[name] = []
        elif name:
            blocks[name].append(line)
    return blocks


class DemoImageTests(unittest.TestCase):
    def test_plain_build_targets_demo_stage(self):
        self.assertEqual(list(stages())[-1], "demo")

    def test_demo_listens_outside_container_with_healthcheck(self):
        demo = "\n".join(stages()["demo"])
        self.assertIn("--server.address=0.0.0.0", demo)
        self.assertIn("--server.port=8501", demo)
        self.assertIn("EXPOSE 8501", demo)
        self.assertIn("HEALTHCHECK", demo)
        self.assertIn("USER 10001:10001", demo)

    def test_gpu_app_stage_stays_loopback_only(self):
        app = "\n".join(stages()["app"])
        self.assertIn("--server.address=127.0.0.1", app)
        self.assertIn('ENTRYPOINT ["python", "deploy/container_entry.py"]', app)

    def test_sources_cover_exactly_the_manifest_packages(self):
        manifest = json.loads((ROOT / "deploy/data-manifest.json").read_text())
        sources = json.loads((ROOT / "deploy/data-sources.json").read_text())["packages"]
        self.assertEqual(sorted(sources), sorted(p["name"] for p in manifest["packages"]))
        self.assertTrue(all(url.startswith("https://") for url in sources.values()))

    def test_fetch_rejects_tampered_archive(self):
        module = fetch_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "deploy").mkdir()
            (root / "config/models").mkdir(parents=True)
            model = ROOT / "config/models/qwen3-8b-m1.manifest.json"
            (root / "config/models" / model.name).write_bytes(model.read_bytes())
            packages = [{"name": n, "bytes": 4, "sha256": hashlib.sha256(b"good").hexdigest()} for n in module.PACKAGES]
            (root / "deploy/data-manifest.json").write_text(json.dumps({
                "packages": packages, "model_manifest_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}))
            sources = {n: "https://example.invalid/" + n for n in module.PACKAGES}

            def fake_download(payload):
                return lambda url, target, **_: target.write_bytes(payload)

            with patch.object(module, "download", fake_download(b"good")):
                module.fetch(root, sources)
            for name in module.PACKAGES:
                (root / "data/delivery" / name).unlink()
            with patch.object(module, "download", fake_download(b"evil")), self.assertRaises(ValueError):
                module.fetch(root, sources)

    def test_fetch_rejects_unexpected_source_list(self):
        module = fetch_module()
        with self.assertRaises(ValueError):
            module.fetch(ROOT, {"other.tar.gz": "https://example.invalid/x"})


if __name__ == "__main__":
    unittest.main()
