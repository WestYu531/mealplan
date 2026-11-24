# Forty-dish functional test library

This release contains 40 explicitly project-adapted recipe formulations: chicken
6, pork 6, beef 6, lamb 3, duck 3, fish 6, shrimp 4 and vegetable sides 6. There
is no turkey. The fish dishes use Atlantic salmon and Atlantic cod, three each.

The user authorized project adaptations while preferring real recipe references.
All 40 formulations are labelled as adaptations; none is presented as a faithful
reconstruction of a source recipe's missing quantities. The library is functional
test data, not a held-out NLP accuracy benchmark or a kitchen/dietitian-reviewed
production recipe release. There are 34 protein dishes and 6 vegetable sides,
not 40 complete lunches. Main dishes still need a staple and appropriate sides.

## Files and reproduction

Tracked specifications under `config/test_recipes_v1/`:

- `recipes.json`: explicit gram formulations, technique, adaptations and roles.
- `foods.json`: 46 selected USDA identities, exact descriptions, states and
  ingredient-declared allergens. These names are not broad interchangeable foods.
- `sources.json`: 39 HowToCook recipe references pinned to one commit, original
  paths, snapshot hashes and the repository's Unlicense declaration.
- `quantity_cases.json`: eight hand-authored expected gram-accounting cases.

After installing the existing `requirements-data.txt` and downloading the USDA
Foundation and SR Legacy archives described in `data/README.md`, run:

```sh
python scripts/fetch_test_recipe_sources.py
python scripts/build_test_recipe_dataset.py
```

The source fetcher skips matching cached snapshots and refuses changed snapshots.
The builder checks every snapshot and selected USDA description. It stages all
outputs before replacing generated files. By default it refuses existing output;
use `--output-dir` for a new version or `--overwrite` to rebuild intentionally.

Outputs are local and ignored by Git, under `data/processed/test-recipes-v1/`:

- `dataset.json`: complete versioned data, food profiles and recipe provenance.
- `recipes.json`, `foods.json`: split tables for consumers.
- `recipes.csv`, `ingredients.csv`: readable spreadsheet imports.
- `菜谱目录与配方.md`: Chinese index and complete fixture formulations/methods.
- `数据说明.md`, `coverage.json`: scope, coverage and unreviewed boundaries.
- `quantity-case-results.json`: actual versus independently specified gram cases.
- `manifest.json`: hashes of inputs, archives, code and output dataset identity.

The existing `data/verified/quantified_catalog.json` and saved user plans are not
modified. This fixture schema is separate because it includes oils, condiments,
more protein groups, food states and explicit dish roles unsupported by the old
raw/dry-only planner. App integration requires a separate implementation step.

## What is factual and what is authored

Source recipe titles, reference paths, commit and snapshot hashes are recorded
facts. USDA food IDs, descriptions, nutrient values, units and publication dates
are extracted from the downloaded archives. The original HowToCook files are
preserved unchanged under `data/raw/test-recipes-v1/howtocook/`.

Recipe grams, one-dish portion sizes, ingredient choices and simplified methods
are project-authored test inputs. They are not measured kitchen portions, diet
recommendations, or an inference that a vague source amount equals an exact
weight. Source changes such as bone-in meat to edible meat, dried mushrooms to
fresh mushrooms, whole fish to a specified fish species, and omission of beer or
complex sauces are explicitly described. The source black-cod dish is deliberately
adapted to Atlantic cod and does not equate the two fish species.

Nutrition is calculated with Decimal from the selected USDA profiles per 100g,
including all listed oils, butter, sauces and seasoning. General Atwater energy
is used where present, otherwise the explicit legacy kcal field. Missing,
negative or incompatible macro fields fail validation; they are not filled with
zeros. Source recipe estimated calories are never used. Nutrition describes raw,
dry and as-sold edible ingredient inputs, not a laboratory analysis of cooked
food; cooking yield, nutrient retention, discarded water/oil or leftover sauce
are not estimated. Process water is recorded separately and is not a grocery
item or a cooked-yield estimate. No fixed cooking time is claimed as verified.

Allergen fields describe known ingredient presence, including wheat in the
selected shoyu and milk in butter. Empty fields are not allergy-safety claims.

Cooking endpoints are linked to the official
[FoodSafety.gov temperature chart](https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures).
The project uses a conservative 74°C meat endpoint while retaining the official
minimum/rest-time fields for red meat; it does not misattribute 74°C as the
official minimum for whole cuts. Fish uses 63°C and shrimp the official opaque,
pearly/white cooked-flesh criterion. Cooking methods are not kitchen tested.

## Validation

```sh
python -m unittest discover -s tests -p 'test_recipe_dataset.py'
```

Tests use independent numeric oracles, controlled synthetic nutrient profiles,
source-identity/hash tampering, quota/role/species checks, negative/missing macro
rejections and the authored accounting cases. Passing these tests verifies data
boundaries and arithmetic, not recipe taste, health suitability or model accuracy.
