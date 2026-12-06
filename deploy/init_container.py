"""One-time bootstrap of isolated Docker bind directories. Never overwrites an existing release."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from setup_local_model import install_frozen_model
from data_assets import verify, unpack


def main():
    verify(json.loads((ROOT / "deploy/data-manifest.json").read_text()), ROOT)
    unpack(ROOT)
    install_frozen_model(json.loads((ROOT / "config/local-model-m1.json").read_text()))
    subprocess.run([sys.executable, str(ROOT / "scripts/build_planning_runtime.py"), "--release",
                    str(ROOT / "data/delivery/mealplan-100k-v1")], check=True)
    (ROOT / "data/deployment-ready.json").write_text(json.dumps({
        "model_digest": "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41",
        "data_manifest_sha256": __import__('hashlib').sha256((ROOT / "deploy/data-manifest.json").read_bytes()).hexdigest()
    }, indent=2) + "\n")
    print("Container assets initialized. Preserve runtime/ on rebuilds and restarts.")


if __name__ == "__main__":
    main()
