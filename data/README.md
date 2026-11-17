# Data setup

Raw datasets and generated indexes are excluded from Git.

Download the recipe data from https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews and place `recipes.parquet` in `data/raw/diet-data-check/`.

USDA food data: https://fdc.nal.usda.gov/download-datasets/ . The initial local sample is Foundation Foods, October 2026. Place the downloaded archive at `data/raw/diet-data-check/usda_sample.zip`, or set `USDA_DATA_PATH` in your local `.env`.

Copy `.env.example` to `.env` and adjust paths as needed. Dataset completeness and field quality must be checked before precise inventory or nutrition calculations.

Verified planning records belong in `data/verified/`. Do not add API keys or personal health information.
