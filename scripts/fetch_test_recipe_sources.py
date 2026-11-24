"""Fetch pinned, checksummed HowToCook source snapshots for the 40-dish fixtures."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    spec = json.loads((ROOT / "config/test_recipes_v1/sources.json").read_text())
    destination = ROOT / "data/raw/test-recipes-v1/howtocook"
    destination.mkdir(parents=True, exist_ok=True)
    for source in spec["sources"]:
        path = destination / source["local_file"]
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
                raise ValueError("Existing source differs from pinned version: " + str(path))
            continue
        url = source["raw_url"]
        prefix = "https://raw.githubusercontent.com/Anduin2017/HowToCook/" + source["commit"] + "/"
        if not url.startswith(prefix):
            raise ValueError("Source must be a pinned public recipe URL")
        with urlopen(Request(url, headers={"User-Agent": "MealPlanCourseDataAudit/1.0"}), timeout=20) as response:
            body = response.read(2_000_001)
        if len(body) > 2_000_000 or hashlib.sha256(body).hexdigest() != source["sha256"]:
            raise ValueError("Source response hash or size mismatch: " + source["key"])
        with tempfile.NamedTemporaryFile(dir=destination, delete=False) as f:
            f.write(body)
            temporary = Path(f.name)
        os.replace(temporary, path)
    (destination / "manifest.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    print(f"Ready: {len(spec['sources'])} pinned recipe source snapshots")


if __name__ == "__main__":
    main()
