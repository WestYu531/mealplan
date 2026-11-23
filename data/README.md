# Data setup

Raw datasets and generated indexes are excluded from Git.

Download the recipe data from https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews and place `recipes.parquet` in `data/raw/diet-data-check/`.

USDA food data: https://fdc.nal.usda.gov/download-datasets/ . The initial local sample is Foundation Foods, October 2026. Place the downloaded archive at `data/raw/diet-data-check/usda_sample.zip`, or set `USDA_DATA_PATH` in your local `.env`.

Copy `.env.example` to `.env` and adjust paths as needed. Dataset completeness and field quality must be checked before precise inventory or nutrition calculations.

Verified planning records belong in `data/verified/`. Do not add API keys or personal health information.

The first quantity prototype is generated with `python scripts/build_quantified_catalog.py` into `data/verified/quantified_catalog.json` (ignored by Git). It links 12 selected USDA foods to 10 project-authored gram-based recipes. This is a source/units/arithmetic checked catalog, **not** a claim of kitchen-tested or dietitian-approved meals. Source specifications are under `config/standard_foods.json` and `config/standard_recipes.json`; see `docs/quantified-planning.md`.

## Prepared data

After installing `requirements-data.txt`, run `python scripts/prepare_recipes.py` from the project root. Outputs are written to `data/processed/foodcom/` and excluded from Git. Field meanings, quality flags and limitations are documented in [docs/data-schema.md](../docs/data-schema.md). Lunch candidates are heuristic, not manually verified meals. No exact quantities or per-serving nutrient basis are inferred.
