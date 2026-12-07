"""Download, verify, unpack and index the pinned data release for the self-contained demo image.

Used by the Dockerfile `demo` stage so that `docker build .` needs no manual data step.
Every archive is checked against deploy/data-manifest.json (size + SHA-256) before it is
unpacked; a mismatch stops the build. No model calls are made.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy"))
from data_assets import PACKAGES, unpack, verify  # noqa: E402


def download(url, target, attempts=3, timeout=120):
    partial = target.with_name(target.name + ".part")
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as source, partial.open("wb") as sink:
                shutil.copyfileobj(source, sink, 1024 * 1024)
            partial.replace(target)
            return
        except OSError as exc:
            partial.unlink(missing_ok=True)
            if attempt == attempts:
                raise RuntimeError(f"Download failed for {target.name}: {exc}") from exc
            time.sleep(5 * attempt)


def fetch(root=ROOT, sources=None):
    root = Path(root)
    manifest = json.loads((root / "deploy/data-manifest.json").read_text())
    sources = sources or json.loads((root / "deploy/data-sources.json").read_text())["packages"]
    if sorted(sources) != sorted(PACKAGES):
        raise ValueError("data-sources.json must list exactly the manifest packages")
    delivery = root / "data/delivery"
    delivery.mkdir(parents=True, exist_ok=True)
    for name in PACKAGES:
        if not (delivery / name).exists():
            download(sources[name], delivery / name)
    verify(manifest, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cleanup", action="store_true",
                        help="Delete archives and the unpacked release after the runtime DB is built")
    args = parser.parse_args()
    fetch()
    unpack(ROOT)
    subprocess.run([sys.executable, str(ROOT / "scripts/build_planning_runtime.py"), "--release",
                    str(ROOT / "data/delivery/mealplan-100k-v1")], check=True)
    if args.cleanup:
        shutil.rmtree(ROOT / "data/delivery")
    print("Demo data verified, unpacked and indexed.")


if __name__ == "__main__":
    main()
