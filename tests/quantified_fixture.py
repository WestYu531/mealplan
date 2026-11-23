"""Synthetic arithmetic fixtures only; these nutrient values are not real food data."""
import copy
import json
from pathlib import Path

from meal_agent.quantified import catalog_digest

ROOT = Path(__file__).resolve().parents[1]


def catalog_fixture():
    specs = json.loads((ROOT / "config/standard_foods.json").read_text())
    recipes = json.loads((ROOT / "config/standard_recipes.json").read_text())
    values = {
        "chicken_breast_raw": (100, 20, 2, 0), "chicken_thigh_raw": (150, 18, 8, 0),
        "beef_ground_raw": (180, 18, 12, 0), "brown_rice_dry": (300, 6, 2, 60),
        "white_rice_dry": (350, 7, 1, 80), "pasta_dry": (350, 14, 2, 70),
        "broccoli_raw": (30, 3, "0.5", 5), "carrot_raw": (40, 1, 0, 10),
        "tomato_grape_raw": (20, 1, 0, 4), "onion_raw": (40, 1, 0, 8),
        "potato_raw": (80, 2, 0, 18), "lentils_dry": (350, 24, 2, 60),
    }
    foods = {}
    for key, spec in specs.items():
        foods[key] = {**copy.deepcopy(spec), "source_description": "SYNTHETIC TEST VALUES NOT FOR FOOD GUIDANCE",
                      "source_url": "https://example.com/synthetic-test", "nutrient_refs": {},
                      "per_100g": dict(zip(["energy_kcal", "protein_g", "fat_g", "carbohydrate_g"], map(str, values[key])))}
    result = {**recipes, "foods": foods, "source": {"documentation": "https://example.com/synthetic-test"},
              "review_status": "synthetic_unit_test_fixture_only"}
    result["catalog_sha256"] = catalog_digest(result)
    return result
