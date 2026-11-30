# Mother-corpus expansion — useful staple and cooked vegetable components

Activated 2026-11-29. This addendum preserves all original recipes and adds
components to the current M3/M4 catalog; it does not turn the raw mother corpus
into a fully verified recipe database.

## What changed

| Item | Before | Now |
|---|---:|---:|
| Protein mains | 34 | 34 |
| Vegetable side recipes | 6 | 14 |
| Total dish recipes | 40 | 48 |
| Separate staple components | 3 | 7 |
| Explicit USDA food identities | 56 | 60 |
| M4 document-screened main candidates | 15 | 15 |
| M4 document-screened cooked sides | 2 | 10 |
| M4 staple components | 3 | 7 |

The 48 dishes plus seven separate staples form 55 screened component records.
M4 enables 32 of those records; the other 23 remain pending specific preparation
review and are retained for ordinary M3 use. None are newly labelled as
kitchen-tested or freezer-quality tested.

Added vegetable sides:

| ID | Project adaptation | Mother-corpus Food.com record |
|---|---|---:|
| western:E01 | Plain Steamed Broccoli | 276989 |
| western:E02 | Roasted Broccoli with Garlic | 526917 |
| western:E03 | Olive Oil Roasted Carrots | 154813 |
| western:E04 | Garlic Sauteed Spinach | 449831 |
| western:E05 | Plain Covered-Pan Green Beans | 490654 |
| western:E06 | Roasted Green Beans and Red Pepper | 215212 |
| western:E07 | Roasted Zucchini | 163808 |
| western:E08 | Garlic Butter Sauteed Cabbage | 446405 |

Added basic staples use project-authored 60 g dry test portions:

| ID | Exact food version | USDA FDC ID | Source inspiration record |
|---|---|---:|---:|
| ST04 | Unenriched regular long-grain white rice | 169756 | 180569 |
| ST05 | Long-grain brown rice | 169703 | 538684 |
| ST06 | Uncooked quinoa | 168874 | 235534 |
| ST07 | Dry wheat couscous | 169699 | 421073 |

These are functional test portions, not personal intake recommendations. No
source cup, head, clove, millilitre, seasoning range or yield was guessed into
grams. Grain water ratios and methods follow the food package; no universal
cooking duration or cooked yield is claimed. Recipe adaptation notes explicitly
identify changed oil amounts, seasonings, methods and oven settings.

## Discovery and evidence

The existing raw [Food.com mother corpus](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews)
contains 522,517 rows. The earlier lunch candidate file is a filtered subset,
not the complete mother corpus. This pass searches cooked-vegetable and basic
grain titles, excludes obvious unsuitable titles, and ranks a review shortlist.
These heuristics are review aids, not truth or accuracy labels.

The raw corpus can omit major title ingredients or omit usable units. Local
ingredient arrays are therefore used only to discover candidates. For the 12
selected identities, the public original pages were recovered with robots
checks and two workers, without retries or access workarounds. Each recovered
Recipe JSON-LD node matched the recipe ID and title; the ingredient and method
evidence is pinned separately from volatile whole-page HTML hashes.

All 12 selected ingredient/method sources were recovered. Ambiguous yields such
as “4–8 servings” or “4 cups” remain source facts, not inferred serving counts.
The adapted serving and grams are explicitly project-authored. Source-page
nutrition is not used to fill missing food profiles.

The four new grains use exact descriptions and explicit macro fields from the
already retained, checksum-pinned SR Legacy USDA archive. Missing macros,
incompatible nutrient units or mismatched food descriptions block the build.
Both the original M1 gate and the addendum gate must pass.

Original Food.com instructions stay in ignored local source evidence. Authored
configuration contains newly written project methods and attribution, not a
copy of the original directions. Only the project-authored adaptation is
labelled CC BY-SA 4.0; source-page licensing is not asserted or changed.
Displays distinguish Food.com inspiration from Wikibooks contributor history.
The measured project formulation is available directly in each plan and its
JSON download, without presenting an unuploaded GitHub link as accessible.

## Food identities, rice handling and versions

The expanded catalog carries its own immutable food lexicon. Generic rice,
white rice and brown rice remain clarification categories; exact food version
and dry edible weight must be confirmed. Cooked rice is not converted to dry
rice. Quinoa/couscous also retain explicit dry-input forms; wheat is declared
for couscous. Ingredient exclusions do not certify cross-contact safety.

The new M4 library adds rice-specific sources:

- [Utah State University Extension: cooked rice](https://extension.usu.edu/answers/articles/how-long-can-cooked-rice-sit-out)
  distinguishes prompt chilling from reheating; improperly stored rice can
  remain unsafe after reheating.
- [UC Cooperative Extension: preparation and cooling](https://class.ucanr.edu/sites/default/files/2020-09/Food_Safety_Update86444.pdf)
  supports the stricter one-hour rice chilling instruction adopted by the
  project.

Rice plans attach the instruction and source IDs to affected days, rice
cooking groups and preparation sessions. The project keeps its conservative
72-hour refrigerated planning bound and the previously stated cold-chain
conditions. A reheat temperature check does not reset storage history. Frozen
texture remains untested; cooked rice and pasta also have quality cautions.

Old catalogs and preparation libraries are archived. Existing plans keep their
original digests and reconstruct with their original data. **Start a new chat or
new prep conversation to use the new components.** Existing saved menus are not
silently migrated. Activation validates both previews before publication and
restores both active files if paired publication fails.

## Build and inspect

Authored data: `config/catalog_expansion_v2/release.json` and the expanded M4
review/guidance configuration. No new model quota or new USDA archive is needed.

```sh
# With the existing original Western dataset and USDA archives ready:
.venv-langgraph/bin/python scripts/expand_recipe_catalog.py --fetch-sources --activate
# Optional: reproduce candidate discovery over the retained full mother file.
.venv-langgraph/bin/python scripts/expand_recipe_catalog.py --screen-mother
```

The source fetch reads only missing cache entries. A missing, changed or
unmatched selected source blocks promotion; it is not replaced with an easier
record or repaired by a model. The mother corpus itself is needed only for
`--screen-mother`, not for rebuilding the fixed 12-source addendum. Optional
discovery writes raw-file hashes and per-category candidate counts.

Generated local files, excluded from Git:

- `data/processed/catalog-expansion-v2/release-report.md`: additions, project
  grams, clickable inspiration links and exact food references.
- `release-report.json`, `catalog-preview.json`, `prep-library-preview.json`:
  gates, counts and fingerprints.
- `mother-screening.json`: discovery settings/results and mother-file hash.
- `integration-report.json`: actual-data M3/M4 checks for all four new staples,
  three existing M3 saved-plan restores and four unchanged serialized plans
  from the pre-expansion M4 acceptance release. No production M4 saved files
  existed in this pass; the latter four are retained acceptance fixtures.
- `data/processed/meal-prep-review-v1/review.md`: refreshed 55-record prep table.

## Verification

The complete graph-runtime regression suite passed **314 tests**, including
13 expansion checks covering source mismatch, unknown/wrong-unit nutrients,
duplicate formulations, category clarification, both conversation handlers,
new staple arithmetic, correct source attribution, rice instructions,
restoration and paired-publication rollback.

Eight source-backed integration cases (four staples in M3 and M4) passed.
Post-activation M3 acceptance passed all 29 checks; M4 passed all 44 checks and
the four source-backed planning scenarios. Reports:

- `data/processed/evaluation/m3-acceptance-20261129-234728/report.json`
- `data/processed/evaluation/m4-acceptance-20261129-234728/report.json`

No paid model calls were made for this data expansion. Earlier live-dialog
results belong to their recorded catalog versions; this pass does not present
them as new-catalog live accuracy evidence. Arithmetic/document checks do not
replace actual cooking, cooling, reheating or taste tests. Those remain needed
before stronger product claims or a broader recipe release.
