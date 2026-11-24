"""Build an English Western-style release in its own directory."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.recipe_dataset import compile_dataset
from build_test_recipe_dataset import verify_cases


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inputs(root=ROOT):
    config = root / "config/western_recipes_en_v1"
    spec, foods, sources = [json.loads((config / name).read_text()) for name in ["recipes.json", "foods.json", "sources.json"]]
    references, archives = {}, {}
    for name, path, key in [
        ("foundation", root / "data/raw/diet-data-check/usda_sample.zip", "FoundationFoods"),
        ("sr_legacy", root / "data/raw/diet-data-check/usda_sr_legacy_2018_04.zip", "SRLegacyFoods"),
    ]:
        with zipfile.ZipFile(path) as z:
            member = next(n for n in z.namelist() if n.endswith(".json"))
            rows = json.loads(z.read(member))[key]
        references.update({(name, f["fdcId"]): f for f in rows})
        archives[name] = {"filename": path.name, "member": member, "sha256": digest(path)}
    snapshots = {s["key"]: (root / "data/raw/western-recipes-en-v1/sources" / s["local_file"]).read_text() for s in sources["sources"]}
    return spec, foods, sources, references, snapshots, archives


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", type=Path, default=ROOT / "data/processed/western-recipes-en-v1")
    p.add_argument("--overwrite", action="store_true")
    args = p.parse_args()
    out = args.output_dir.resolve()
    preserved = (ROOT / "data/processed/test-recipes-v1").resolve()
    live = (ROOT / "data/verified").resolve()
    if out == preserved or preserved in out.parents or out == live or live in out.parents:
        p.error("Choose a separate Western dataset folder; preserved/live data cannot be replaced")
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        p.error("Output exists; use a new version folder or explicitly --overwrite")
    spec, food_specs, sources, refs, snapshots, archives = load_inputs()
    dataset = compile_dataset(spec, food_specs, sources, refs, snapshots)
    config = ROOT / "config/western_recipes_en_v1"
    cases = json.loads((config / "quantity_cases.json").read_text())["cases"]
    results = verify_cases(dataset, cases)
    coverage = {"recipes": 40, "foods": len(dataset["foods"]), "language": "en", "cuisine_focus": spec["cuisine_focus"],
                "group_counts": dict(Counter(r["group"] for r in dataset["recipes"])),
                "role_counts": dict(Counter(r["role"] for r in dataset["recipes"])),
                "fish_species_counts": {f: sum(f in r["ingredients_g"] for r in dataset["recipes"]) for f in ["salmon", "cod"]},
                "distinct_source_recipes": len(sources["sources"]), "adapted_recipes": 40,
                "ingredient_rows": sum(len(r["ingredients_g"]) for r in dataset["recipes"]),
                "independent_quantity_cases_passed": len(results), "kitchen_tested_recipes": 0,
                "dietitian_reviewed_recipes": 0, "chinese_dataset_overwritten": False, "live_catalog_replaced": False}
    manifest = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "dataset_sha256": dataset["dataset_sha256"],
                "food_archives": archives, "config_sha256": {f.name: digest(f) for f in sorted(config.glob("*.json"))},
                "calculation_module_sha256": digest(ROOT / "src/meal_agent/recipe_dataset.py"),
                "english_module_sha256": digest(ROOT / "src/meal_agent/western_recipe_data.py"),
                "builder_sha256": digest(Path(__file__)), "upstream_snapshot_commit": sources["commit"],
                "upstream_archive_sha256": sources["upstream_archive_sha256"]}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".western-40-", dir=out) as tmp:
        stage = Path(tmp)
        for name, value in [("dataset.json", dataset), ("recipes.json", dataset["recipes"]), ("foods.json", dataset["foods"]),
                            ("coverage.json", coverage), ("manifest.json", manifest), ("quantity-case-results.json", results),
                            ("source-attribution.json", sources)]:
            dump(stage / name, value)
        fields = ["id", "title", "group", "role", "cuisine_style", "servings", "energy_kcal", "protein_g", "fat_g", "carbohydrate_g", "declared_allergens", "source_url", "recipe_license", "review_status"]
        with (stage / "recipes.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fields)
            w.writeheader()
            for r in dataset["recipes"]:
                w.writerow({**{k: r[k] for k in ["id", "title", "group", "role", "cuisine_style", "review_status"]},
                            "servings": 1, **r["nutrition_per_base_serving"], "declared_allergens": ";".join(r["declared_allergens"]),
                            "source_url": r["reference"]["url"], "recipe_license": "CC-BY-SA-4.0"})
        with (stage / "ingredients.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["recipe_id", "food_id", "description", "edible_input_g", "state", "fdc_id", "source_url", "quantity_origin"])
            for r in dataset["recipes"]:
                for key, grams in r["ingredients_g"].items():
                    food = dataset["foods"][key]
                    w.writerow([r["id"], key, food["label"], grams, food["state"], food["fdc_id"], food["source_url"], r["quantity_origin"]])
        lines = ["# Western Recipe Test Dataset — English", "", "40 distinct Western-style project adaptations: chicken 6, pork 6, beef 6, lamb 3, duck 3, fish 6, shrimp 4 and vegetable sides 6. No turkey. Atlantic salmon and Atlantic cod have three dishes each.", "",
                 "Recipe text and adaptations: CC BY-SA 4.0. Attribution: Wikibooks contributors, via Gosse Minnema's 2024-07-31 cookbook snapshot; each recipe links its original page and contributor history. All test gram amounts, ingredient choices and instructions are disclosed project modifications, not recovered original quantities.", "",
                 "Functional test data only. Not kitchen-tested, dietitian-reviewed, a held-out NLP accuracy benchmark or a library of certified complete lunches. The original Chinese dataset and live app catalog are preserved.", "",
                 "Nutrition sums USDA per-100g reference values over raw/dry/as-sold edible ingredient inputs, including all listed oils and sauces. Cooking yield, nutrient retention, fat left in the pan and discarded sauce are not estimated. A 1 g input is not a measured cooked gram.", "",
                 "## Index", "", "| ID | Recipe | Group | Estimated kcal | Estimated protein g |", "|---|---|---|---:|---:|"]
        for r in dataset["recipes"]:
            n = r["nutrition_per_base_serving"]
            lines.append(f"| {r['id']} | {r['title']} | {r['group']} | {Decimal(n['energy_kcal']):.1f} | {Decimal(n['protein_g']):.1f} |")
        for r in dataset["recipes"]:
            lines += ["", f"## {r['id']} — {r['title']}", "", f"Style: {r['cuisine_style']}. One dish serving; role: {r['role']}. Combine with appropriate additional components when planning lunch.", "",
                      "| Ingredient in its stated form | Edible input g |", "|---|---:|"]
            lines += [f"| {dataset['foods'][key]['label']} | {grams} |" for key, grams in r["ingredients_g"].items()]
            lines += ["", f"Process water: {r['process_water_g']} g. Additional boiling/steaming water is not a shopping item or a cooked-yield estimate.", "", "### Method", ""]
            lines += [f"{i}. {s['text']}" for i, s in enumerate(r["steps"], 1)]
            n = r["nutrition_per_base_serving"]
            lines += ["", f"Estimated input nutrition: {Decimal(n['energy_kcal']):.1f} kcal; protein {Decimal(n['protein_g']):.1f} g; fat {Decimal(n['fat_g']):.1f} g; carbohydrate {Decimal(n['carbohydrate_g']):.1f} g.", "",
                      "Declared ingredient allergens: " + (", ".join(r["declared_allergens"]) or "none listed; not a cross-contact safety certification") + ".", "", "### Disclosed changes", ""]
            lines += ["- " + note for note in r["adaptation_notes"]]
            ref = r["reference"]
            lines += ["", f"Source: [{ref['title']}]({ref['url']}) · [contributor history]({ref['history_url']}) · [CC BY-SA 4.0]({ref['license_url']}). Snapshot SHA-256: `{ref['sha256']}`."]
        (stage / "recipe_catalog.md").write_text("\n".join(lines) + "\n")
        (stage / "LICENSE-RECIPES.md").write_text("# Recipe content license\n\nThe adapted recipe formulations, English recipe text and retained Wikibooks recipe excerpts in this release are shared under Creative Commons Attribution-ShareAlike 4.0 International:\nhttps://creativecommons.org/licenses/by-sa/4.0/\n\nAttribution: Wikibooks contributors; English cookbook snapshot collected by Gosse Minnema (2024-07-31), gossminn/wikibooks-cookbook. Original page URLs and contributor-history links are included in each record and source-attribution.json. All changes are disclosed per recipe. No source images are redistributed.\n\nThis notice is scoped to recipe content in this Western dataset. It does not relicense the project's program code or USDA reference data.\n")
        (stage / "README.md").write_text("# Western English recipe test release\n\nStart with recipe_catalog.md to review all 40 English Western-style recipes. Use dataset.json for complete machine-readable data, recipes.csv for the summary and ingredients.csv for the gram table. See coverage.json for actual counts, source-attribution.json for provenance and LICENSE-RECIPES.md for recipe reuse terms.\n\nAll 40 are explicitly project-adapted functional test formulations. The existing Chinese dataset is retained separately. This release has not replaced the live app catalog. Methods are not kitchen tested, nutrition is an ingredient-input estimate, and dish servings are not certified complete lunches. Declared allergens require actual product-label and cross-contact checks.\n\nRebuild: python scripts/fetch_western_recipe_sources.py then python scripts/build_western_recipe_dataset.py. Existing output requires an explicit --overwrite or a new --output-dir.\n")
        for file in stage.iterdir():
            os.replace(file, out / file.name)
    print(json.dumps({"output": str(out), "dataset_sha256": dataset["dataset_sha256"], **coverage}, indent=2))


if __name__ == "__main__":
    main()
