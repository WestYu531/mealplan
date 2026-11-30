# Data setup

Raw datasets and generated indexes are excluded from Git.

Download the recipe data from https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews and place `recipes.parquet` in `data/raw/diet-data-check/`.

USDA food data: https://fdc.nal.usda.gov/download-datasets/ . The initial local sample is Foundation Foods, October 2026. Place the downloaded archive at `data/raw/diet-data-check/usda_sample.zip`, or set `USDA_DATA_PATH` in your local `.env`.

Copy `.env.example` to `.env` and adjust paths as needed. Dataset completeness and field quality must be checked before precise inventory or nutrition calculations.

Verified planning records belong in `data/verified/`. Do not add API keys or personal health information.

The first quantity prototype is generated with `python scripts/build_quantified_catalog.py` into `data/verified/quantified_catalog.json` (ignored by Git). It links 12 selected USDA foods to 10 project-authored gram-based recipes. This is a source/units/arithmetic checked catalog, **not** a claim of kitchen-tested or dietitian-approved meals. Source specifications are under `config/standard_foods.json` and `config/standard_recipes.json`; see `docs/quantified-planning.md`.

## Prepared data

### Source recovery audit

To audit a reproducible random sample of 200 lunch candidates and recover missing
ingredient lines from public source pages, see [docs/source-data-audit.md](../docs/source-data-audit.md).
Outputs go to `data/processed/source-audit/` and remain excluded from Git.
Recovered metadata is kept separate from the quantity catalog until reviewed.

The next standardization stage adds the public USDA SR Legacy food reference
archive and records food-specific portion evidence and unresolved recipe items.
Run `python scripts/download_sr_legacy.py` if it is not downloaded yet, then
`python scripts/standardize_recipe_sample.py`. See
[docs/source-standardization.md](../docs/source-standardization.md).
These reference estimates are review data and do not enlarge the live recipe catalog.

### Forty-dish functional test library

The source-backed, explicitly project-adapted 40-dish fixture set covers chicken,
pork, beef, lamb, duck, salmon/cod, shrimp and vegetable sides, without turkey.
Run `python scripts/fetch_test_recipe_sources.py` then
`python scripts/build_test_recipe_dataset.py`. Read
[docs/test-recipe-dataset.md](../docs/test-recipe-dataset.md) for provenance,
reproduction and the distinction between functional fixtures and validated meals.
Generated data is in `data/processed/test-recipes-v1/` and excluded from Git.

### English Western-style release

The separate 40-dish English Western-style fixture library is generated with
`python scripts/fetch_western_recipe_sources.py` followed by
`python scripts/build_western_recipe_dataset.py`. Read
[docs/western-recipe-dataset.md](../docs/western-recipe-dataset.md) for the pinned
English Wikibooks snapshot, CC BY-SA recipe attribution and testing boundaries.
Outputs are in `data/processed/western-recipes-en-v1/`. The earlier Chinese
fixtures remain intact. Run `python scripts/activate_western_catalog.py` after building
to write the separate `data/verified/western_catalog.json` used by new app requests.
The original `quantified_catalog.json` is retained for legacy saved plans.
Generated catalogs and user plans remain excluded from Git; the authored source
specifications and reconstruction scripts are included.

After installing `requirements-data.txt`, run `python scripts/prepare_recipes.py` from the project root. Outputs are written to `data/processed/foodcom/` and excluded from Git. Field meanings, quality flags and limitations are documented in [docs/data-schema.md](../docs/data-schema.md). Lunch candidates are heuristic, not manually verified meals. No exact quantities or per-serving nutrient basis are inferred.

### Milestone 1 data quality

Run `python scripts/check_western_data.py` (or `--overwrite` to refresh reports).
Reports, validated ingredient dictionary, per-dish pairing gaps and three compiled
staple components are written to `data/processed/western-quality-v1/`.
Blocking errors prevent activation of a new Western catalog. Changed previous
Western catalogs are retained in `data/verified/catalog-archive/` for saved plans.
See [M1 data foundation](../docs/milestone-1-data-foundation.md) for interpretation.
These outputs remain excluded from Git; their authored contracts are under config.


## M4 preparation screening data

The existing 40 dishes are preserved. `config/meal_prep_v1/recipe_reviews.json`
records document-screening status for all dishes and three existing staple
components; it is not kitchen or freezer-quality certification. Guidance and
clickable source provenance are in `config/meal_prep_v1/guidance.json`.

After activating the Western M3 catalog, run:

```sh
python scripts/build_prep_library.py
```

This builds `data/verified/meal_prep_library.json` and a human-readable table at
`data/processed/meal-prep-review-v1/review.md`. Both are local generated data.
No new recipe corpus or API key is required for this build. Source snapshots,
plans, model-test reports and conversations remain excluded from Git. See
[the M4 scope, sources and checks](../docs/milestone-4-meal-prep.md).


## Mother-corpus component addendum (current active catalog)

The base 40-dish release is retained. The current catalog adds eight Food.com
source-inspired cooked vegetable adaptations and four plain staple components:
48 dishes, seven staples and 60 exact USDA food identities. The prep subset is
15 mains, ten cooked sides and seven staples. All added quantities and methods
are explicitly project-authored, not recovered source-measure conversions.

After building the original Western dataset and retaining both USDA archives:

```sh
python scripts/expand_recipe_catalog.py --fetch-sources --activate
```

The four grain profiles come from the existing SR Legacy archive. The large
mother corpus is needed only for optional `--screen-mother` candidate discovery.
Selected source pages must match the pinned ingredient/method evidence before
promotion. Recipe/source changes block activation pending review; no model
fills missing measures. [Current addendum, limits and source links](../docs/catalog-expansion-v2.md).
