# M5 — Data coverage, expansion and empirical review

This is the revised M5 data milestone. Earlier M1–M4 records retain their original
meaning; the independent evaluation previously called M5 is now planned as M7.

## Status

- M5.1 complete: active-data coverage audit, explicit gaps and source/version fingerprints.
- M5.2 first batch complete: screened the full mother corpus, retained 72 unverified
  candidates, recovered and pinned two selected original recipe sources.
- M5.3 first batch implemented and activated: two new mains, five newly completed
  existing-formulation preparation document reviews; original formulations retained.
- M5.4 offline before/after checks complete. Team cooking and reheated/freezer
  texture observations remain pending; **zero kitchen-tested formulations**.

## First M5 release

The catalog now has **50 dishes: 36 mains and 14 vegetable sides**, plus seven
separate staples and the same 60 USDA food profiles. Preparation enables **22
mains, ten sides and seven staples**. This is a bounded document-screened release.

Added mains (all grams, one-person portions and methods are authored adaptations):

- `western:M501` Garlic and Parsley Lamb Patties, inspired by
  [Tasty Ground Lamb Burgers](https://www.food.com/recipe/tasty-ground-lamb-burgers-424214).
  Existing raw ground-lamb USDA profile; unspecified lean ratio is not inferred.
  Fresh garlic replaces powder; pan cooking replaces broiling; no implicit bun/egg.
- `western:M502` Olive Oil and Black Pepper Baked Cod, inspired by
  [Roasted Cod](https://www.food.com/recipe/roasted-cod-177118).
  Existing Atlantic-cod profile; no species inference from the original generic cod.
  No implicit tapenade, salt, coating or side.

Original Food.com ingredient/method evidence is retained locally and hash-pinned.
Only newly authored formulation text and metadata are in configuration. The source
page license is not asserted or changed; original directions are not redistributed.

Existing C01, B02, L02, S02 and S04 now have document reviews bound to their exact
unchanged formulations and retained source snapshots. Reviews record equipment,
method assessment and recipe-specific quality limitations. Potatoes can deteriorate
in texture, shrimp can toughen, butter/lemon can separate and seasonings can change.
These are limitations, not measured trial results. F06 coated cod remains pending.
General guidance was rechecked through web access; its handling policy is unchanged.

| Gap | Before prep mains | After prep mains |
|---|---:|---:|
| Exact chicken breast | 0 | 1 |
| Exact top sirloin | 0 | 1 |
| Exact cod | 0 | 1 |
| Exact ground lamb | 0 | 1 |
| All lamb | 1 | 3 |
| All shrimp | 1 | 3 |

Ground-lamb ordinary mains increased from one to two. The declared first-round
minimum-coverage gaps are closed; this does **not** mean all common foods/forms or
arbitrary dietary requests are covered. Single-option exact prep foods remain thin.

Base-portion complete-lunch combinations increased from 763 to 959; prep-component
eligible combinations increased from 294 to 514. Under no-milk-ingredient exclusions,
ordinary eligible mains increased from 20 to 22. Combinations are not recipe counts
and do not prove five-day feasibility for arbitrary equipment/dates.

Rebuild the original M1/v2 inputs first, then use the dedicated M5 builder:

```sh
.venv-langgraph/bin/python scripts/build_m5_release.py --fetch-sources
# After preview, activate the checked catalog/preparation-library pair:
.venv-langgraph/bin/python scripts/build_m5_release.py --activate
```

The builder reruns the original data gate and v2 evidence checks, validates pinned
new sources and review bindings, compares coverage, checks new-main arithmetic and
runs five-day required-food probes for chicken breast, sirloin, cod, ground lamb
and shrimp. It archives the old pair and rolls back active pointers on publication
failure. A mismatched active version is not overwritten. Older single builders
explicitly reject downgrading an active M5 pair. Old saved plans keep original data;
start a new conversation to use the release.

Validation: **365 full regression tests**, M3 **29** and M4 **44** acceptance checks
passed on the preview, plus **seven** source-backed M5 integration cases. All **35
existing local quantity plans** passed baseline validation; archive-based recovery
and publication rollback also have regressions. Live model accuracy and kitchen
performance were not tested in this release. The earlier 48-dish baseline below is
retained for comparison, not the current catalog count.

## Reproduce

Run from the project root using the existing graph environment:

```sh
.venv-langgraph/bin/python scripts/audit_m5_coverage.py
# Optional discovery over the retained 522,517-row mother corpus:
.venv-langgraph/bin/python scripts/audit_m5_coverage.py --screen-mother
.venv-langgraph/bin/python -m unittest discover -s tests -p test_data_coverage.py -v
```

Each run creates a fresh UTC-named folder under `data/processed/m5-data/`.
The output folder is printed. Prior reports cannot be overwritten. No model calls,
network requests, catalog activation, user-state changes or preview-server startup
are involved. A missing/mismatched catalog or prep library fails rather than
producing a partial coverage claim. Source file fingerprints accompany each report;
changing an input during the run rejects publication.

Outputs:

- `coverage.md` / `coverage.json`: catalog counts, exact-food and protein-group
  coverage, component candidates under authored restrictions, dictionary probes,
  pending preparation reviews and interpretation limits.
- `foods.csv` / `recipes.csv` / `gaps.csv`: detailed coverage and explicit gaps.
- `kitchen-review-template.csv`: one untested record per current dish for team observations.
  These blank records are not evidence that a trial was performed.
- Optional `discovery.json` / `candidate-shortlist.csv`: counts after documented
  heuristic screening and at most eight candidates per bucket. Source URLs are
  constructed, unvisited and explicitly marked as unverified.

The UTF-8 CSVs contain ingredient/source data; the audit introduces no new build
time CSV dependency. Reports are generated artifacts and should stay out of Git.

## Baseline findings

The active expanded catalog contains 48 dishes (34 mains, 14 vegetable sides),
seven staple components and 60 exact food identities. Preparation screening enables
15 mains, ten sides and seven staples. No formulation has kitchen-test evidence.

| Protein group | Ordinary mains | Preparation-enabled mains |
|---|---:|---:|
| Chicken | 6 | 2 |
| Pork | 6 | 4 |
| Beef | 6 | 3 |
| Lamb | 3 | 1 |
| Duck | 3 | 2 |
| Fish | 6 | 2 |
| Shrimp | 4 | 1 |

Broad meat-group counts hide exact-food gaps. The two chicken prep mains both use
thighs: there are **zero chicken-breast prep mains**. Top sirloin and cod also have
zero prep mains. Ground lamb has just one ordinary main and zero prep mains.
These are audit observations, not reasons to silently enable pending recipes.

Without extra exclusions/targets, the active planner generates **763 base-portion
complete-lunch combinations across 34 mains**. Restricting all components to prep
eligibility leaves **294 combinations across 15 mains**. Alternative staples/sides
inflate combinations; neither figure is a unique-recipe count. These are individual
candidate counts, not proof of a valid five-day menu for arbitrary dates/equipment.

The no-milk-ingredient probe retains 20 ordinary mains. With 400–750 kcal and at
least 35 g protein as *functional test inputs*, 32 ordinary mains have a base-portion
candidate; permitting the planner's existing portion factors gives 33. This is not
personal nutrition advice or independent NLP accuracy. Numerical details are in
the generated report and are tied to its catalog digest.

Dictionary probes expose missing supported identities or phrases such as chicken
legs/wings, pork chops, canned tuna and bell pepper. An `unknown` result is not
proof that a live model cannot parse it; a supported candidate must still match
the exact food. Bone-in chicken cannot be fixed by treating it as boneless thigh.
Tofu, lentils and egg-main discovery are possible future coverage directions,
not newly supported vegetarian planning claims.

## Expansion order

1. Recover/review sources for a small balanced batch addressing chicken breast,
   top sirloin, cod, ground lamb and the thin lamb/shrimp preparation coverage.
   First consider whether existing pending formulations can be reviewed properly;
   do not add duplicates just to increase counts.
2. Add at least one independently sourced ground-lamb main if it meets the data
   standard. Use existing exact food profiles where genuinely compatible.
3. Treat unsupported cuts/forms separately from recipe expansion. Add a new exact
   profile and input-form policy only after nutrient evidence exists. Keep unknown
   raw/cooked yields unresolved rather than inventing conversion factors.
4. Retain English/Western focus, no turkey, and practical common ingredients.
   The mother-corpus filter is a review aid; human/source checks still decide style,
   whole-main suitability, form, licensing, quantity and method completeness.
5. For approved changes, run the original data gates, M3/M4 checks, saved-plan
   restoration and the same M5 probes before and after activation. Publish exact
   additions and changed coverage, not just an increased recipe total.

Original sources support inspiration, authored formulations support project grams,
and FDC profiles support input-food nutrient estimates. Preparation document review
is separate from measured cooking, chilling, reheating or freezer-quality trials.
The latter require team observations and must retain their actual scope.

## Recorded first-release evidence

Activated catalog: `c21c64c2056bb08ecf415997a6cfe1bacd424e8a8d668200d15262c843e1b89f`.
Preparation library: `1e7040d5467ba3ac5c88fbacc87c61fb02d969ac7c971e9ac6a7d9a693d37c9d`.
Local generated release evidence is in
`data/processed/m5-data/release-20261202T024743935534Z/`, including before/after
coverage, source-backed integration cases, M3/M4 acceptance, full-regression log,
post-activation restoration of all 35 unchanged local plans, downgrade-guard checks
and rendered sample exports for both new dishes. The final active-catalog audit
and 50-row kitchen template are in
`data/processed/m5-data/20261202T024920779929Z/`.

No preview server or VM was started. No real model quota was consumed. The next
empirical step is the four representative trials in `m5-kitchen-trials.md`; broader
food-profile coverage and additional one-option preparation foods remain separate
review batches. The project has not completed kitchen validation by passing code.


## Revised M5: full-corpus calculability audit — 2026-12-01

Expansion now starts with a fixed-rule audit of **every retained source record**,
rather than manually selecting additional project formulations. Existing 50-dish
formulations remain a separately authored and reviewed baseline. They are not
claimed as successful automatic conversion of Food.com rows.

Implementation: `scripts/audit_calculability.py`,
`src/meal_agent/calculability_audit.py`, and
`config/calculability_audit_policy.json`. No model or network is used by the audit.
It verifies raw/clean input hashes, joins each retained ID to exactly one original
record and audits original ingredient/quantity arrays before normalization can
remove blank entries. It never zips unequal lists, guesses units from instructions
or source nutrition, converts arbitrary cups/counts to grams, or matches generic
food aliases as proof of raw/dry/fat/bone/skin identity.

A standardization candidate needs all quantities to have explicit supported mass
units, finite positive amounts, valid servings, complete ingredient/step fields
and exact full food-profile matches. Mass factors are documented in the policy
against NIST Handbook 44 Appendix C. Volume and count fields need documented
food-specific edible-mass evidence. A candidate is still **not** calculation-ready:
source pairing, formulation review and existing catalog gates remain necessary.
All output records retain precise_calculation_ready=false.

### Observed full-population result

Raw source rows scanned: **522,517**. Retained rows matched/audited: **518,817**.
The 3,700 rows previously excluded by cleaning are not counted again as new rejects.

| Audit classification | All retained | Existing lunch candidates |
|---|---:|---:|
| Standardization candidate | 0 | 0 |
| Needs source review | 48,210 | 25,451 |
| Not supported by current rules | 470,607 | 279,242 |

The needs-review pool passes structural gates but lacks quantity units and/or
exact food identity evidence. It includes multiple cuisines and non-lunch records;
25,451 is a lunch-candidate subset, **not** a verified Western or calculable menu
count. Not-supported records have structural blockers such as mismatched lists,
missing/unresolved quantities, invalid servings or incomplete instruction entries.
That status does not imply their original web recipes can never be repaired.

| Overlapping blocker | Retained records |
|---|---:|
| Ingredient/quantity list length mismatch | 404,215 |
| Missing quantity values | 179,902 |
| Unresolved quantity syntax | 72,685 |
| Missing/invalid servings | 181,368 |
| At least one numeric quantity without a unit | 517,875 |
| At least one ingredient lacks an exact full match to the current 60 profiles | 518,745 |

These blocker counts overlap and must not be summed. Across all original quantity
entries in retained rows, 4,473,544 are positive numeric tokens without a unit,
297,514 are missing and 96,073 have unsupported syntax. No explicit supported
mass/volume/count unit was found in those quantity strings. Equal list length
alone therefore cannot recover grams.

Sequential survivors: 518,817 with ingredients → 114,602 with matching original
list lengths → 76,128 with positive parseable quantities → 48,213 with servings →
48,210 with nonblank instructions → **0 with explicit mass for every ingredient**.
Exact-profile gating also yields zero, but unit loss is independently sufficient
to block automatic calculation. The zero result is specific to these source fields,
profile snapshot and transparent rules; it is not evidence that no useful source
recipes exist.

### Reproduction and validation

Prerequisites: reproduce/download the pinned raw snapshot, rebuild the full clean
corpus using `scripts/prepare_corpus.py`, and rebuild the active checked catalog
following the README. The audit requires only the data dependencies and existing
catalog. It neither fetches missing units nor modifies active recipes.

```sh
.venv-langgraph/bin/python scripts/audit_calculability.py \
  --corpus-run data/processed/corpus-v2/20261202T042149926430Z
# Repeat the same command: a new output folder is created; earlier evidence stays.
.venv-langgraph/bin/python -m unittest discover -s tests -p test_calculability_audit.py
```

Use your own full-corpus run directory when reproducing on another machine.
Compare `deterministic-summary.json` and `audit-records.parquet`; timestamps,
elapsed time and absolute input paths in the descriptive report can differ.
The canonical record hash supports semantic comparison if Parquet batching or
package versions differ. Exact byte reproduction assumes the pinned environment.

Two final runs are `data/processed/m5-data/calculability-20261202T063244890388Z/`
and `calculability-20261202T063340687149Z/`. Both classify every retained row.
They contain a per-recipe Parquet classification, counts/denominators, ordered gate
survivors, original-field review samples and input/output fingerprints. Samples
are chosen by stable seeded hashes within available status/primary-reason strata;
empty strata have no invented samples. No human review is claimed.

Validation: two identical deterministic summaries and Parquet files; every output
record independently rehashed; **411 full regression tests passed**. The 35 saved
baseline plans and all audit inputs/active catalog/prep files remained unchanged.
Audit output is local generated data and remains excluded from GitHub.

### Next expansion step

Start source-field recovery from the structurally complete lunch pool. Fix the
selection policy, food buckets and seed before inspecting individual candidates;
record the whole selected batch, including unavailable/rejected sources. Recover
full ingredient lines and servings from a versioned source snapshot, preserve raw
source evidence, then extract quantities/units and map exact food forms. Where a
source offers only volume/count, require documented food-specific portion mass.
Unknown stays unknown. Re-run the same gates and publish the conversion funnel,
source checks and rejection reasons before any catalog activation. Project-authored
adaptations must remain labelled and separate from source-faithful standardization.


## Alternative source feasibility: Allrecipes — 2026-12-02

The CSV publisher is `Shengtao/recipe` on Hugging Face, a third-party Allrecipes
collection, not an official Allrecipes dataset release. Pinned revision:
`82b989fefb71215c2f1658dd94807413ddd31b16`; file `recipe.csv`, 64,087,916 bytes,
SHA256 `46fa522b43cc29a7adfd04886464501c23fe27b234a20fee3628d02fbe6cce2f`.
The source file remains unchanged in the ignored `data/raw/m5-data/allrecipes/` tree.
The publisher's card/license metadata does not establish the accuracy of each
original recipe, nutrient value or serving basis.

`config/allrecipes_audit_policy.json` fixes source fingerprints, semicolon handling,
recognized unit vocabulary and sampling. `scripts/audit_allrecipes.py` downloads
that exact revision if missing and rejects a different hash/size. It deduplicates
numeric Allrecipes recipe IDs (canonical URL fallback), retains duplicate-conflict
flags, chooses the lowest raw-row hash representative, then selects 1,000 source
keys with the smallest SHA256(seed|source_key) scores using seed 6120. This is a
development feasibility sample, not independent evaluation or human approval.

Full file: **32,722 rows, 32,719 unique source recipes**, three extra duplicate
rows and no critical-field conflicts among duplicate keys. All rows have title,
ingredient text, directions and positive integer servings; 32,261 have parseable
nonnegative calories/protein/fat/carbohydrate fields. There are 8,882 raw rows in
broad main/meat/seafood/pasta/soup category hints. Those labels do not certify
Western style, complete lunch suitability or turkey exclusion.

| Check on fixed unique-source sample | Recipes / 1,000 |
|---|---:|
| Food text, method text and positive servings present | 1,000 |
| Parseable structured instruction list | 779 |
| Four reported macro fields present and numeric | 990 |
| At least one recognized mass/volume/count unit | 996 |
| Every ingredient has a recognized unit | 173 |
| Contains a volume unit | 981 |
| Contains a vague/optional phrase | 407 |
| Contains an alternative | 244 |
| Every ingredient uses explicit mass only | 1 |
| Passes explicit-mass plus current exact-full-profile gates | 0 |

The 221 recipes without a structured instruction list retain their existing
`directions` paragraph; missing step boundaries are not invented. Package masses
are distinct from direct mass units: net/drained/edible yields are not assumed.
Volume, counts, vague phrases and ingredient alternatives overlap; percentages
must not be summed. Reported nutrients remain unverified, with unknown portion
basis. Existing generic catalog aliases are review candidates, not proof of exact
food state or a qualified nutrient mapping. No sample result is extrapolated to
an exact usable count for all 32,719 recipes.

This source preserves much richer quantity text than the current stripped Food.com
snapshot, making it a promising extraction/standardization input. It still needs
food-specific portion/density evidence, explicit food-form mappings and source
review for reliable inventory grams and nutrition estimates. The audit does not
activate any recipes or change the current 50-dish catalog.

```sh
# Existing checked catalog/data environment is required for the mapping audit.
.venv-langgraph/bin/python scripts/audit_allrecipes.py
PYTHONPATH=src:tests .venv-langgraph/bin/python -m unittest test_calculability_audit test_allrecipes_audit
```

Final evidence: `data/processed/m5-data/allrecipes-20261202T205407480520Z/` and
`allrecipes-20261202T205418968368Z/`. Both report/sample/manifest sets are byte-identical.
The sample counts were independently recomputed; source/output hashes were checked;
11 quantity-audit tests passed; 35 saved baseline plans remain unchanged. No model
API, live test server or source-page scraping was used. The full application suite
was not rerun for this isolated source-audit addition.


## Major-ingredient subtotal candidate standard — 2026-12-02

The user accepts ordinary unquantified seasonings displayed as “to taste” and
prioritizes nutrition of major ingredients. `main_ingredient_candidate_policy.json`
and `audit_main_ingredient_candidates.py` implement a reproducible **candidate
screen**, not an imputation/calculation/activation pipeline. The fixed ordinary
seasoning whitelist is a heuristic. Other unclassified foods are conservatively
quantity-required. High-impact extras (oil, sugar, butter, sauces, cheese, nuts,
etc.) with unknown quantities remain visible omissions from a potential subtotal;
they are never assigned zero calories or silently counted as complete-meal nutrition.
Positive quantities in mass, volume, package or count form are allowed as inputs
for later sourced conversion or explicitly labelled estimation. Alternatives and
vague/optional amounts on core foods are left for review. Exact food profiles,
edible yields, density and LLM completions are not generated by this screen.

Across 32,719 distinct Allrecipes source recipes, the five previously fixed
main/meat/seafood/pasta/soup category hints contain 8,881 unique records; excluding
turkey from titles and ingredient lines leaves **8,558**. Of those:

- **6,190** pass the new core-quantity candidate screen.
- **5,540** of those have no detected additional high-impact quantity gap.
- **650** have an unknown high-impact component and support, at most, a labelled
  major-ingredient subtotal after subsequent mapping/estimation.
- **2,366** are blocked by missing/ambiguous core-or-unclassified quantities.
- **2** have no recognized core-or-unclassified ingredient.

Category hints are not Western-style or lunch suitability certification. The role
whitelist is not manually validated semantic annotation. Counts do not establish
that 6,190 recipes can already be used by the planner; every output retains
precise_calculation_ready=false and the active 50-dish catalog is unchanged.
A total of 24,182 pass across all categories (including these 6,190), encompassing
desserts/drinks/etc.; they must not be reported as 24,182 lunch recipes.

```sh
.venv-langgraph/bin/python scripts/audit_main_ingredient_candidates.py
```

First final report: `data/processed/m5-data/main-ingredient-candidates-20261202T211822058308Z/report.json`.
The rule configuration, source SHA, script SHA and per-source decisions are retained.
Two full scans give byte-identical reports/decision files. The 6,190 candidate and
650 omission counts were independently recomputed. All 35 saved baseline plans
remain unchanged. No model requests, imputation, nutrition calculation or activation
were performed. The next gate is reviewed core identity and sourced/labelled weight
estimation, with unknown nutritional contributions carried into the product display.


## Food.com under the same subtotal quantity-role screen — 2026-12-02

`audit_foodcom_main_ingredient_candidates.py` applies the same ordinary-seasoning
whitelist, important-extra rules and core-or-unclassified quantity requirement to
the original Food.com arrays. It never aligns unequal original arrays. It uses
Food.com's existing exclusion-based lunch flag, not Allrecipes' five category
labels; these populations are not directly comparable or validated lunch/cuisine
annotations. Positive numeric quantities with unknown units remain unknown units,
not grams, and equal array lengths remain unverified positional pairings.

From 518,817 retained records: 304,693 existing lunch candidates → 296,464 without
turkey in title/ingredients → 60,747 with equal original array lengths → **32,905**
core-quantity-clue candidates after valid serving/method/core checks. Within these,
30,495 have no additional detected high-impact quantity gap; 2,410 have one.
**All 32,905 still lack a unit for at least one core ingredient.** They are source
recovery/estimation candidates, not calculable recipes. No unit recovery, model
completion, nutrient mapping/calculation or activation has been performed.

The rejected 263,559 no-turkey lunch candidates partition into 235,717 original
list mismatches, 19,920 missing/invalid servings or required text, 7,527 unresolved
core quantities and 395 without a recognized core-or-unclassified ingredient.
Core quantity and unknown high-impact counts were independently recomputed from
the 32,905 unique-ID decision records; all output hashes verified.

```sh
.venv-langgraph/bin/python scripts/audit_foodcom_main_ingredient_candidates.py \
  --corpus-run data/processed/corpus-v2/20261202T042149926430Z
```

Local evidence: `data/processed/m5-data/foodcom-main-candidates-20261202T212204197538Z/`.
Current 50-dish planning data remains unchanged. The audit reports candidate counts,
not held-out NLP accuracy or verified nutritional adequacy.
