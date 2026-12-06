"""Freeze or verify the two runtime data archives. No network or model calls."""
import argparse
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("mealplan-100k-v1.tar.gz", "mealplan-runtime-support-v1.tar.gz")


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def inventory(root=ROOT):
    return {"schema_version": 1, "recipe_records": 100000,
            "packages": [{"name": name, "bytes": (root / "data/delivery" / name).stat().st_size,
                          "sha256": digest(root / "data/delivery" / name)} for name in PACKAGES],
            "excluded": [".env", "credentials", "user sessions", "logs", "raw source corpus", "model weights"],
            "model_manifest_sha256": digest(root / "config/models/qwen3-8b-m1.manifest.json"),
            "notes": "100k standardized source recipes, not 100k individually reviewed Western lunches. Nutrition contains tagged estimates."}


def verify(manifest, root=ROOT):
    if [p["name"] for p in manifest["packages"]] != list(PACKAGES):
        raise ValueError("Unexpected package list")
    for row in manifest["packages"]:
        path = root / "data/delivery" / row["name"]
        if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
            raise ValueError("Data package integrity check failed: " + row["name"])
    if digest(root / "config/models/qwen3-8b-m1.manifest.json") != manifest["model_manifest_sha256"]:
        raise ValueError("Frozen model manifest changed")


def unpack(root=ROOT):
    release = root / "data/delivery/mealplan-100k-v1"
    support = [root / "data/verified/western_catalog.json", root / "data/verified/meal_prep_library.json"]
    # Preserve pre-existing assets rather than silently overwrite a different release.
    if release.exists() or any(p.exists() for p in support):
        raise ValueError("Runtime data already exists; verify it or use a clean checkout before unpacking")
    with tarfile.open(root / "data/delivery" / PACKAGES[0]) as bundle:
        if any(not (n == "mealplan-100k-v1" or n.startswith("mealplan-100k-v1/")) for n in bundle.getnames()):
            raise ValueError("Unexpected release member")
        bundle.extractall(root / "data/delivery", filter="data")
    with tarfile.open(root / "data/delivery" / PACKAGES[1]) as bundle:
        expected = {"data/verified/western_catalog.json", "data/verified/meal_prep_library.json", "manifest.json"}
        if set(bundle.getnames()) != expected:
            raise ValueError("Unexpected runtime support member")
        bundle.extractall(root, members=[m for m in bundle.getmembers() if m.name != "manifest.json"], filter="data")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true", help="Explicitly update the checked-in asset hashes")
    parser.add_argument("--unpack", action="store_true", help="Verify first, then unpack into a CLEAN checkout")
    args = parser.parse_args()
    manifest_path = ROOT / "deploy/data-manifest.json"
    if args.freeze:
        manifest_path.write_text(json.dumps(inventory(), indent=2) + "\n")
    manifest = json.loads(manifest_path.read_text())
    verify(manifest)
    if args.unpack:
        unpack()
    print("Verified both data packages and frozen model manifest; no cloud operations.")


if __name__ == "__main__":
    main()
