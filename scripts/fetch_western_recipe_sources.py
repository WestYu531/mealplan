"""Fetch the pinned open English snapshot and reconstruct selected source rows."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest = json.loads((ROOT / "config/western_recipes_en_v1/sources.json").read_text())
    folder = ROOT / "data/raw/western-recipes-en-v1"
    folder.mkdir(parents=True, exist_ok=True)
    archive_path = folder / manifest["upstream_path"]
    if archive_path.exists():
        body = archive_path.read_bytes()
    else:
        url = manifest["sources"][0]["raw_url"]
        prefix = "https://huggingface.co/datasets/gossminn/wikibooks-cookbook/resolve/" + manifest["commit"] + "/"
        if not url.startswith(prefix):
            raise ValueError("Unexpected upstream snapshot URL")
        with urlopen(Request(url, headers={"User-Agent": "MealPlanCourseDataset/1.0"}), timeout=45) as r:
            body = r.read(50_000_001)
        if len(body) > 50_000_000:
            raise ValueError("Snapshot exceeds size limit")
    if hashlib.sha256(body).hexdigest() != manifest["upstream_archive_sha256"]:
        raise ValueError("Upstream snapshot differs from pinned checksum")
    if not archive_path.exists():
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            f.write(body)
            temporary = Path(f.name)
        os.replace(temporary, archive_path)
    by_filename = {r["filename"]: r for r in json.loads(body)}
    destination = folder / "sources"
    destination.mkdir(exist_ok=True)
    for source in manifest["sources"]:
        row = by_filename[source["upstream_record"]]
        if row["recipe_data"]["title"] != source["title"] or row["recipe_data"]["url"] != source["url"]:
            raise ValueError("Source title or attribution URL mismatch")
        text = json.dumps(row, ensure_ascii=False, indent=2) + "\n"
        if hashlib.sha256(text.encode()).hexdigest() != source["sha256"]:
            raise ValueError("Selected source record differs from pinned checksum")
        path = destination / source["local_file"]
        if path.exists() and path.read_text() != text:
            raise ValueError("Existing source record changed; retained without overwrite")
        if not path.exists():
            path.write_text(text)
    print(f"Verified 40 selected English source snapshots from commit {manifest['commit']}")


if __name__ == "__main__":
    main()
