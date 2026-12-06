"""Refuse silent small-catalog fallback when the Docker runtime has not been initialized."""
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def validate(root=ROOT):
    ready = json.loads((root / "data/deployment-ready.json").read_text())
    expected = hashlib.sha256((root / "deploy/data-manifest.json").read_bytes()).hexdigest()
    if ready.get("data_manifest_sha256") != expected:
        raise ValueError("Container data version does not match this image")
    config = json.loads((root / "config/local-model-m1.json").read_text())
    if ready.get("model_digest") != config["model_digest"]:
        raise ValueError("Container model version mismatch")
    with sqlite3.connect((root / "indexes/planning-v1/recipes.sqlite").as_uri() + "?mode=ro", uri=True) as conn:
        if conn.execute("select count(*) from recipes").fetchone()[0] != 100000:
            raise ValueError("Runtime requires the complete 100k recipe index")


def main():
    validate()
    if len(sys.argv) < 2:
        raise SystemExit("A service command is required")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
