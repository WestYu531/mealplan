# Milestone 1 — Western data foundation

## Outcome

The 40 Western dishes remain 34 protein mains and six vegetable sides, backed
by 56 selected USDA profiles and 365 ingredient rows. The offline release gate
checks source identity, snapshot hashes, raw/dry/as-sold edible gram forms,
servings, explicit project adaptations, allergens, macro arithmetic, and an exact
rebuild from the retained sources. Activation refuses a blocking report.

A pass permits ingredient-input calculation, not a claim of recovered original
quantities, a kitchen-tested recipe, cooked nutrition, or balanced lunches.

## Run

After downloading the sources and building the Western dataset:

```sh
python scripts/check_western_data.py
# Repeat after data edits:
python scripts/check_western_data.py --overwrite
python scripts/activate_western_catalog.py
```

The checker makes no model or network calls. It needs the two pinned USDA ZIPs,
40 retained recipe snapshots, generated dataset and authored configurations.
A fresh clone must first follow `docs/western-recipe-dataset.md`.

Exit status 0 means the release gate passed. Status 2 means blocking or missing
inputs; inspect the report or `input-error.json`. Do not treat a console command
that returned a nonzero status as successful data verification. A failed rerun
with missing inputs removes prior PASS outputs, avoiding stale results.
Existing reports require `--overwrite` or a separate output directory.

## Authored data contracts

All files are under `config/western_recipes_en_v1/`:

| File | Purpose |
|---|---|
| `data_contract.json` | Release counts and exact USDA archive checksums |
| `ingredient_lexicon.json` | All 56 foods: canonical names, aliases, input forms, and 14 clarification categories |
| `planning_policy.json` | Explicit engineering rules for component presence |
| `staple_components.json` | Three project-authored plain staple portions using existing USDA foods |
| `recipes.json` | The 40 adapted dishes and methods |
| `foods.json`, `sources.json` | Exact food mappings and original recipe provenance |

`classify_ingredient` returns `exact`, `clarification_required`,
`unsupported_form`, or `unknown`. A category never returns a confirmed food ID
or stock amount. Even an exact match still needs confirmation of quantity,
unit and weighing form in a conversation. Categories with one candidate still
ask about the food version, e.g. farmed Atlantic salmon or 90/10 ground beef.
Rice has no supported profile in this release; its category has no candidates
and asks the user to choose a supported staple or add a verified profile.

This dictionary is the M2 input contract. M2 now uses it in new English Western
conversations; the earlier ingredient-type compatibility chat retains its original
alias handling. See `milestone-2-western-chat.md` for the integration boundary.

## Findings and pairing rules

With the current formulations, 24 of 34 mains lack a staple component and nine
lack the project vegetable threshold; these sets overlap. Seven mains satisfy
all three component-presence rules, but none are certified balanced lunches.
The six vegetable sides still require a protein main and staple.

The project counts a staple at >=40 g dry pasta/barley or >=100 g peeled raw
potato; the vegetable presence threshold is >=100 g of the specified
non-starchy vegetables. Potato is a staple here. Breadcrumb/flour coatings,
herbs, garlic and traces of starch do not count as staple portions. These
thresholds are engineering choices, not personal dietary recommendations.

Three additional **data components**, not three new main dishes, are ready:

- ST01: 70 g dry pasta, no added oil or salt; declares wheat.
- ST02: 60 g dry pearl barley, no added oil or salt; declares barley gluten.
- ST03: 200 g peeled raw russet potato, no added butter/oil/salt.

They include authored methods, input forms, calculated macros and direct FDC
references. Their portions are functional test choices, not recommended intake.
M3 now adds these components when needed in composition-enabled new plans and
recalculates main/staple/side combinations. Old plans keep their original mode.
See [M3 behavior and validation](milestone-3-complete-lunches.md).

Two method wording gaps were clarified without changing ingredient grams:
B02 now names its potato, carrot, onion and tomato; B05 explicitly names the
weighed spices and salt. Method keyword coverage now has no flags. Keyword
coverage cannot establish kitchen correctness or detect every unlisted input;
all 40 kitchen-review tasks remain in the review queue.

## Generated reports

`data/processed/western-quality-v1/` is local and ignored by Git:

| File | Use |
|---|---|
| `quality_report.md` | Human-readable counts, findings, recipe links and food dictionary |
| `quality_report.json` | Gate result, structured issues and input fingerprints |
| `planning_readiness.json` | Per-dish roles, component gaps and possible staple component IDs |
| `ingredient_dictionary.csv` | Names, aliases, weight forms and FDC references |
| `ingredient_lexicon.json` | Validated exact/category dictionary for M2 |
| `staple_components.json` | Compiled staple nutrition, allergens and sources |
| `review_queue.csv` | Pairing gaps, automatic flags and 40 pending kitchen reviews |

Original source references support inspiration; project specifications support
adapted quantities; exact FDC records support per-100g profiles. Source snapshot
hashes and citation metadata are checked offline. Live URL availability is not
asserted by this command.

## Preservation and tests

The previous Western dataset is retained locally at
`data/processed/western-recipes-en-v1-before-m1/`. When activation changes a
catalog, the valid previous catalog is retained under
`data/verified/catalog-archive/<catalog_sha256>.json`. Saved plans restore their
original hash, preventing old/new nutrition or methods being mixed. Keep that
archive along with the original `quantified_catalog.json` when moving old plans.
The earlier Chinese dataset is unchanged.

```sh
python -m unittest discover -s tests -p 'test_western_data_quality.py'
python -m unittest discover -s tests
```

Tests inject ambiguous aliases, missing/negative/wrong-unit nutrients, stale
formulations, source mismatches, incompatible weight forms and invalid staple
amounts. They also verify that activation blocks bad input without writing the
live file, and that archived plans restore after a catalog update. These are
functional/quality checks, not an independent model-accuracy experiment.
