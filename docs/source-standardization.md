# Source recipe standardization

This stage works on the recovered source sample, not the live 10-recipe catalog.
It makes missing evidence visible before any recipe is added to production.

## Reproduce

Install `requirements-data.txt` and complete the 200-record source audit first.
The existing Foundation Foods archive is also required (see `data/README.md`).
Download the additional official SR Legacy archive (no API key):

```sh
python scripts/download_sr_legacy.py
python scripts/standardize_recipe_sample.py
```

If the archive already exists, skip the download. Outputs are under
`data/processed/source-standardization/batch-001/` and are ignored by Git.
Use another `--output-dir` or explicitly `--overwrite` to rebuild outputs.

The official [USDA download page](https://fdc.nal.usda.gov/download-datasets/)
provides the SR Legacy April 2018 JSON release. Its 7,793 foods complement the
424 Foundation records in the existing local snapshot. This is **reference
food coverage**, not a count of verified recipes or supported user foods.

## Evidence and matching

`config/source_food_mappings.json` pins each selected food to its source type,
FDC ID, expected original description, aliases and food state. These are agent
checked reference mappings, not dietitian or kitchen review. Exact curated
identities are matched after removing explicit quantity/unit/size/preparation
tokens. There is no fuzzy search or LLM-generated mapping. Unexpected FDC
descriptions and aliases shared by different foods fail the build.

Per-100g values must come from explicit source nutrient fields with compatible
units. Missing macros are not zero-filled. Energy uses general Atwater when
present, otherwise legacy energy; the selected nutrient IDs are preserved.

Explicit mass quantities use exact mass conversions. Household measures require
the **same food's own portion record with matching preparation**. Unsized onions
are not assigned a medium-onion weight; diced vegetables are not assigned a
chopped-vegetable weight. Duplicate portion records that agree on grams per
unit are accepted together; conflicting records remain unresolved. The
[USDA documentation](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/)
explains that portion weights are food/data-type specific and can be used with
the nutrient values per 100g.

Every household measure conversion remains a reference estimate. The recipe's
measure convention and actual edible weight still need verification; the result
is not a precise measurement of a user's food. Numbers are serialized to six
decimal places for reproducibility, not as a claim of measurement precision.

Cooked/canned/drained/smoked qualifiers, packaging, alternatives, ranges and
unbounded seasoning are blocked. Generic vegetable oil is not silently made
olive oil. Dijon is not made yellow mustard. A canned item's package net weight
is not treated as its drained edible weight. Literal source lines are retained.

## Outputs

- `food-reference.sqlite`: searchable descriptions, explicit macro fields and
  portion records for both downloaded food datasets. This index is not used by
  the live app as a permission to accept arbitrary food names.
- `curated-food-references.json`: selected records and all their portion evidence.
- `standardized-recipes.json`: all 194 review candidates, per-ingredient evidence,
  gaps and review status. `recipe_nutrition` remains null and `production_ready`
  remains false; this stage deliberately does not certify full recipes.
- `priority-review.json`: up to 15 meal candidates with exact serving counts,
  ranked by reference coverage to reduce the next review workload.
- `ingredient-review.csv`: all source ingredient rows with blank human decisions
  and confirmation fields, rather than fabricated approval labels.
- `manifest.json`: input/archive/rule/engine hashes and coverage counts.
- `standardization-report.md`: Chinese report and the remaining blockers.

Title rules flag likely components, desserts or sauces for review. They are not
an assessment that a dish is nutritionally balanced, suitable for storing, or a
complete lunch. Priority ranking is about review effort, not health value.

## Production gate

Before a source-derived recipe can join the live catalog, all ingredients need
verified identity, quantity, edible raw/dry/prepared basis, and matching nutrient
records; servings and cooking steps must be checked, optional variants must be
explicit, and recipe suitability must be reviewed. The current live catalog only
supports raw/dry inputs. This staging format also holds pantry/prepared/frozen
references, so it cannot be copied into the live catalog without implementation
and validation of those states. Existing plans and their catalog hashes remain
untouched by these scripts.
