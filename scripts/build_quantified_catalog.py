#!/usr/bin/env python3
"""Extract source-backed macro profiles; never fill missing nutrient values."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.storage import save_session


def build(source, foods_path, recipes_path):
    foods_spec = json.loads(foods_path.read_text())
    recipes = json.loads(recipes_path.read_text())
    with zipfile.ZipFile(source) as archive:
        member = next(name for name in archive.namelist() if name.endswith(".json"))
        raw = json.loads(archive.read(member))["FoundationFoods"]
    by_id = {food["fdcId"]: food for food in raw}
    foods = {}
    for identifier, spec in foods_spec.items():
        food = by_id[spec["fdc_id"]]
        nutrients = {item["nutrient"]["id"]: item for item in food["foodNutrients"]}
        energy_id = next((n for n in [2047, 1008] if n in nutrients), None)
        if energy_id is None:
            raise ValueError(f"{identifier}: no supported kcal energy value")
        mapping = {"energy_kcal": energy_id, "protein_g": 1003, "fat_g": 1004, "carbohydrate_g": 1005}
        profile, refs = {}, {}
        for key, nutrient_id in mapping.items():
            item = nutrients.get(nutrient_id)
            expected = "kcal" if key == "energy_kcal" else "g"
            if item is None or item.get("amount") is None or item["nutrient"]["unitName"].lower() != expected:
                raise ValueError(f"{identifier}: missing or incompatible {key}")
            profile[key] = str(item["amount"])
            refs[key] = {"nutrient_id": nutrient_id, "unit": expected, "name": item["nutrient"]["name"]}
        foods[identifier] = {**spec, "source_description": food["description"], "per_100g": profile,
                             "nutrient_refs": refs, "source_url": f"https://fdc.nal.usda.gov/food-details/{spec['fdc_id']}/nutrients",
                             "source_publication_date": food.get("publicationDate"), "weight_basis": "edible input grams; declared raw or dry state"}
    payload = {**recipes, "foods": foods, "source": {"dataset": member,
               "archive_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
               "foods_spec_sha256": hashlib.sha256(foods_path.read_bytes()).hexdigest(),
               "recipes_spec_sha256": hashlib.sha256(recipes_path.read_bytes()).hexdigest(),
               "nutrient_basis": "per 100 g of the selected USDA food in its stated form",
               "documentation": "https://fdc.nal.usda.gov/Foundation_Foods_Documentation/"}}
    payload["catalog_sha256"] = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/raw/diet-data-check/usda_sample.zip")
    parser.add_argument("--output", type=Path, default=ROOT / "data/verified/quantified_catalog.json")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        if args.output.exists() and not args.overwrite:
            raise ValueError("Catalog exists; use --overwrite only when rebuilding intentionally")
        catalog = build(args.source, ROOT / "config/standard_foods.json", ROOT / "config/standard_recipes.json")
        from meal_agent.quantified import validate_catalog
        validate_catalog(catalog)
        save_session(args.output, catalog)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"foods": len(catalog["foods"]), "recipes": len(catalog["recipes"]), "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
