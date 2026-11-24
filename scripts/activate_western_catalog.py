"""Publish the Western catalog separately; preserve the original catalog/plans."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.western_catalog import adapt_western_dataset
from meal_agent.storage import save_session


def main():
    dataset = json.loads((ROOT / "data/processed/western-recipes-en-v1/dataset.json").read_text())
    catalog = adapt_western_dataset(dataset)
    destination = ROOT / "data/verified/western_catalog.json"
    save_session(destination, catalog)
    print(json.dumps({"recipes": len(catalog["recipes"]), "foods": len(catalog["foods"]), "output": str(destination), "catalog_sha256": catalog["catalog_sha256"]}))


if __name__ == "__main__":
    main()
