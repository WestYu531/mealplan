# English Western-style recipe test dataset

This is a new release under `config/western_recipes_en_v1/` and
`data/processed/western-recipes-en-v1/`. The earlier Chinese fixture set remains
under `config/test_recipes_v1/` and `data/processed/test-recipes-v1/`.

## Coverage

Forty newly selected Western-style adaptations: chicken 6, pork 6, beef 6,
lamb 3, duck 3, fish 6, shrimp 4 and vegetable sides 6. No turkey. Salmon and cod
have three recipes each. Names, ingredient descriptions, methods, change notes,
allergen descriptions and dataset documentation are in English.

These are new European/North-American-inspired formulations such as chicken
cacciatore, chicken Parmesan, pork meatloaf, beef stroganoff, shepherd's pie,
orange-glazed duck, scampi pasta, ratatouille and creamed spinach. They are not
English names pasted onto the previous Chinese gram formulations.

There are 34 protein/main-dish records and 6 vegetable sides. Some mains contain
a staple, while others require pairing. No record is certified as a nutritionally
complete lunch or a kitchen-tested diet recommendation.

## Source provenance and licensing

Each recipe refers to a distinct English Wikibooks Cookbook page from Gosse
Minnema's public `gossminn/wikibooks-cookbook` snapshot, collected 2024-07-31:
https://huggingface.co/datasets/gossminn/wikibooks-cookbook

The immutable upstream commit and complete JSON SHA-256 are recorded in
`sources.json`. Each retained source row also has a local hash, original page
URL and contributor-history link. This is a pinned historical snapshot, not a
claim that the current website has identical text. No images are redistributed.

Recipe adaptations and retained source excerpts are shared under CC BY-SA 4.0,
with attribution to Wikibooks contributors and the snapshot collector. See the
release's `LICENSE-RECIPES.md`. The license notice applies to this recipe content,
not a relicensing of the project's code or USDA reference data. Terms:
https://en.wikibooks.org/wiki/Wikibooks:Copyrights
https://creativecommons.org/licenses/by-sa/4.0/

All gram quantities, selected food versions and simplified methods are explicit
project-authored adaptations authorized by the user. They are not guesses labelled
as recovered source facts. Source changes are disclosed individually, including
whole chicken to breast, veal/pork mixtures to a selected single meat, bone-in cuts
to edible meat, salt cod to fresh cod, and cream/wine/linked-sauce replacements.

## Reproduce

Install existing data dependencies and obtain the Foundation/SR Legacy food
archives described in `data/README.md`, then run:

```sh
python scripts/fetch_western_recipe_sources.py
python scripts/build_western_recipe_dataset.py
python scripts/check_western_data.py
python scripts/activate_western_catalog.py
```

The fetcher downloads one pinned bulk snapshot rather than issuing per-page
requests to the live wiki. Cached source rows are checked and changed local
sources are not overwritten. The builder stages generated output, refuses
existing output without `--overwrite`, and rejects an output path inside the
preserved Chinese dataset or the live verified catalog directory.

Primary outputs:

- `recipe_catalog.md`: all 40 English formulations and methods.
- `dataset.json`, `recipes.json`, `foods.json`: complete machine-readable data.
- `recipes.csv`, `ingredients.csv`: reviewable summary and explicit gram table.
- `coverage.json`, `manifest.json`: actual coverage and reproducibility hashes.
- `source-attribution.json`, `LICENSE-RECIPES.md`: source credits and recipe terms.
- `quantity-case-results.json`: eight independent expected accounting cases.

Nutrition uses 56 selected USDA food profiles and includes all listed oils,
butter, dairy, herbs and sauces. Input forms are explicit raw/dry/as-sold edible
grams. Dry pasta and barley are not silently converted to cooked weight. Missing
or negative macros fail the shared compiler. Allergen presence is ingredient
based; commercial breadcrumbs and actual products still require label checks.
Cooking yield, nutrient retention, leftover sauce, storage duration and reheating
schedules are not estimated. Cooking durations are not asserted as verified.

This is reproducible functional data, not a held-out NLP evaluation. Activation
writes `data/verified/western_catalog.json` separately from the preserved original
catalog. New requests select Western recipes; saved plans are validated against
the catalog hash they originally used. Activation now runs the M1 quality gate
and archives a changed previous Western catalog in `data/verified/catalog-archive/`.
Preserve that archive and the original prototype catalog to reopen older plans.
Never silently mix nutritional data versions.

## App integration

Install `requirements-data.txt` and `requirements-ui.txt`, prepare the pinned USDA
Foundation/SR Legacy archives, run the commands above, and start
`python -m streamlit run app.py`. No Food.com index, Google credential or model
call is needed for the quantity form. New natural-language chat requires separate Google configuration and uses an
English interface; Chinese input is supported. Legacy compatibility pages retain
their original language.

The English form exposes seven main-protein groups, exact ingredient exclusions,
optional user-confirmed energy/protein targets, and one optional vegetable side
repeated across the selected 1–3 lunches. All 34 mains are candidates, while the
six vegetable recipes are side choices only. Main and side portions scale together.
Nutrients, allergens, shared inventory reservation and purchase deficits are
computed from their combined grams. Failed requests retain the previous plan.
Swapping changes only the selected main while preserving other dishes, the side
choice and the original stock/target conditions. Plans are versioned and exported
as Markdown and JSON; those outputs are ignored by Git.

Recipe links, contributor histories, project formulations and adaptation notes
are shown per component. Each used USDA food has a clickable FDC record, and
cooking endpoints link to the safety source. Original references establish recipe
inspiration; the project specifications establish the adapted gram quantities.
Project specification links use this private repository and require collaborator
access. The downloaded JSON also retains source links and change notes.

The planner minimizes distance from a base portion, then number of ingredients
to purchase, then purchase mass. Purchase mass is not price. Exact pruning of
portion variants preserves that ordering while avoiding unnecessary combinations.
Protein-group filters and the chosen side survive form-to-chat transfer and
subsequent quantity/day edits; both options can now also be edited in the English Western chat.
The form is not an automatic balanced-diet certification, cooking-time guarantee,
five-day preparation schedule, or storage/reheating planner.

## Tests

```sh
python -m unittest discover -s tests -p 'test_western_recipe_dataset.py'
python -m unittest discover -s tests -p 'test_recipe_dataset.py'
python -m unittest discover -s tests -p 'test_western_integration.py'
python -m unittest discover -s tests -p 'test_western_ui.py'
```

The English test checks quotas, English-only output, genuinely different pantry
formulations, 40 distinct references, disclosure, safety metadata, allergens,
independent gram arithmetic and preservation of the earlier Chinese specs.

## M1 data foundation

See [Milestone 1](milestone-1-data-foundation.md) for the unified quality report,
clarification lexicon, component-presence rules, three data-only staple components,
blocking activation gate and historical catalog preservation.

## M2 conversation integration

See [Milestone 2](milestone-2-western-chat.md) for additive inventory, conservative
food clarification, explicit food inclusion, usage feedback, targeted swaps,
legacy migration and bounded real-model validation.
