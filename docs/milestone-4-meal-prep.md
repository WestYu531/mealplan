# Milestone 4 — five-workday lunch preparation

Implemented and checked on 2026-11-29 for one person, five Monday–Friday hot
lunches, explicit ingredient-input weights and confirmed preparation conditions.
This is a bounded document-screened prototype, not kitchen or storage-process
certification. Exact duration scheduling remains unsupported.

## Current data addendum

The original M4 scope below records the initial release. The activated
[mother-corpus addendum](catalog-expansion-v2.md) now has **48 dishes plus seven
staples**, 60 food identities, and an M4 subset of **15 mains, ten cooked sides
and seven staples**. It adds rice-specific chilling guidance and retains old
plan/library versions. Post-expansion regression: **314 tests passed**; M4's
44 named checks also passed on the new library. The earlier live five-turn
result below belongs to its recorded pre-expansion catalog.

## Data screening (M4.1 — initial release)

All **40 existing dishes and three staple components** have explicit screening
records in `config/meal_prep_v1/recipe_reviews.json`. The first active subset is
**15 main dishes, two cooked vegetable sides and three staples**. There are no
new invented recipes or food nutrient profiles. Ordinary M3 planning retains
all 40 dishes; pending M4 reviews do not remove them from that catalog.

The active mains cover chicken, pork, beef, lamb, duck, salmon and shrimp. Cod
recipes are not in this first prep subset. The two sides are Ratatouille and
Garlic and Parsley Sauteed Mushrooms. Dairy sauces, raw salads, crumb coatings
and remaining formulations are pending specific prep review, with reasons
recorded rather than silently treated as freezer-ready.

These assessments are project-authored **document reviews** of ingredient
lists and methods. They are not original recipe authors' endorsements, cooking
trials, sensory tests or microbial tests. Every record retains an explicit
`not_kitchen_tested` freezer-quality status. In particular:

- NCHFP notes freezing-quality limitations for plain cooked pasta, boiled
  potatoes, milk sauces, raw salad vegetables, crumb toppings and fried foods.
- Plain barley-specific freezer texture is unknown here.
- General leftover safety guidance does not establish that a specific adapted
  recipe tastes good after freezing. Frozen plans display that distinction.

Guidance is separately versioned in `config/meal_prep_v1/guidance.json`:

| Source | Use |
|---|---|
| [FoodSafety.gov: Four Steps](https://www.foodsafety.gov/keep-food-safe/4-steps-to-food-safety) | Separation, prompt chilling and microwave handling |
| [FoodSafety.gov: Cold Storage](https://www.foodsafety.gov/food-safety-charts/cold-food-storage-charts) | Cold storage conditions; distinguish raw foods from cooked leftovers |
| [FoodSafety.gov: Leftovers](https://www.foodsafety.gov/blog/thanksgiving-leftovers-safe-keeping-weekend-grazing) | General leftover window, shallow containers and reheating from frozen |
| [NCHFP: Freezing Quality](https://nchfp.uga.edu/how/freeze/freezing-basics/foods-that-do-not-freeze-well/) | Quality cautions, separately from safety |

Article text was inspected through web access on 2026-11-29. Direct HTML
downloads of the first two FoodSafety.gov pages returned HTTP errors; their
verification records say so. A local NCHFP HTML snapshot is retained when
available. The offline build validates authored facts and bindings; it does not
claim that all URLs were downloaded or recheck live URL availability.

Build and inspect the library:

```sh
.venv-langgraph/bin/python scripts/build_prep_library.py
```

Generated screening files are local and ignored by Git:
`data/processed/meal-prep-review-v1/review.md` and `review.json`.
Each review binds the precise compiled formulation, including ingredient grams
and methods. Changed formulations cannot inherit old screening silently.
Library activation archives the previous release; plans retain both the original
recipe-catalog and preparation-library digests.

## Five-day menus and repetitions (M4.2)

The new **Five-day meal prep** workspace shares a single saved prep state across
its form, English chat and model-free buttons. The M3 API and 1–3-day plan schema
are unchanged. Prep sessions and artifacts use separate directories.

The user confirms:

- A Monday first-lunch date, lunch time, IANA timezone and preparation windows.
- One preparation session or an initial session plus a later session.
- Equipment, freezer access and cold-chain/reheating conditions.
- For a later session, usable ingredients on that actual cooking date. This is
  distinct from claiming that raw stock can stay refrigerated for the week.
- Inventory forms, nutrient bounds and repetition preference.

Repetition modes are five different mains, at most two lunches per main, or at
most three lunches per main. M3 main/staple/vegetable composition and whole-lunch
targets are retained. Exclusions cover all components; required ingredients must
appear at least once. Every component must be active for prep and supported by
the confirmed equipment. The grill-pan formulations also need a hob.

The bounded deterministic beam has width 64, ranks ingredient coverage and
preparation-group/shopping preferences, and claims no global optimum. An empty
pruned search is reported as search-limited rather than proving no solution.
Proven individual coverage or candidate-count failures are reported separately.

## Preparation groups and storage (M4.3)

Identical component formulations are grouped only within the same preparation
session and portion multiplier. Ingredient totals are merged; different recipes
using the same protein are never combined into one cooking method. Grouped
ingredients are divided into **individual portion cooking runs** using the
declared per-run inputs and methods. Larger-batch capacity is unknown, not
assumed. Sequential task lists do not assert parallel device availability.

Preparation windows are supplied conditions, not a promise that every task
fits them. Duration fields remain null. Food must be portioned/chilled after
each run, rather than waiting for all cooking to finish. Source-derived chilling
instructions require prompt shallow-container chilling within two hours, or one
hour above 32 C. The app does not monitor whether a household follows them.

The project conservatively plans at most **72 refrigerated hours**, within the
general three-to-four-day leftover guidance. This is explicitly a project
choice, not an official universal 72-hour rule. The age clock uses the **start**
of the confirmed preparation window, so it cannot assume that every dish was
cooked at the end. Actual elapsed time is computed through UTC; nonexistent or
ambiguous local times around daylight-saving changes are rejected.

For the functional example, Sunday 2026-11-29 14:00–18:00 and lunches at 12:00:

| Lunch | Conservative age | Planned storage |
|---|---:|---|
| Monday | 22 h | Refrigerated |
| Tuesday | 46 h | Refrigerated |
| Wednesday | 70 h | Refrigerated |
| Thursday | 94 h | Frozen |
| Friday | 118 h | Frozen |

Starting Sunday at 08:00 makes Wednesday 76 hours, so it is also frozen. No
freezer means that such a request needs changed preparation conditions. An
additional Wednesday 18:00–20:00 session can supply Thursday and Friday within
the chilled planning bound, provided usable later-session ingredients are
confirmed. Preparation windows must finish before the meals they supply.

Cold storage is conditional on the linked guidance: refrigerator at 4 C or
below, freezer at -18 C or below, and a maintained cold chain during transport
and at work. This first release requires a lunch microwave and thermometer.
Frozen meals use a documented reheat-from-frozen route, with microwave-safe
covered/vented containers, even heating, standing time and a 74 C check in
several places. No thaw duration is guessed. Sauces, soups and gravies have the
source's rolling-boil instruction. These conditions are not clinical or
commercial food-service guarantees.

Stock is reserved once across the five meals. Per-session ingredient totals
and purchases reconstruct against the same whole-menu requirements. Initial
inventory is a planning reservation, not an expiry or physical-storage check;
later-session supply is a separate explicit confirmation.

## Edits, publication and interface (M4.4)

Chat supports partial quantity/target/condition edits, day-specific mains and
added components, clarification, cancellation and viewing. Ownership, food
identity, weight basis and inclusion remain separate decisions. Bare new numbers
do not inherit old units. Unknown ingredients or components are not substituted.
Unsupported duration, medical, allergy-certification or other out-of-scope
conditions remain pending until explicitly adjusted or withdrawn.

A pure day swap retains other dishes and recalculates batches, quantities and
handling. An edited earlier stock allocation can change later allocations even
when their dishes stay unchanged. Mixed global edits and a swap first retain
the old dishes if valid; necessary whole-menu replanning is explicitly described.
An impossible change retains the confirmed menu. Embedded components require
a different main; fixed global component selections remain constraints until
changed or cleared. Pending edits can be cancelled without deleting saved work.

The optional LangGraph workflow validates input, makes at most one model call,
applies the edit, validates results and publishes only confirmed plans. There
are no autonomous retries, graph checkpoints or provider fallbacks. The legacy
runtime uses the same M4 functions; M1–M3 workflows remain intact. Plan/session
publication failure cleans up only the new artifact and retains the old session.

The English interface shows dated meals, ingredient inputs, references,
preparation groups, per-session purchases and combined stock/shopping quantities.
Markdown and JSON exports retain calculations and sources. Recipe attribution
and authored adaptations are separate from guidance and FDC nutrient references.

## Reproduce and verify

```sh
.venv-langgraph/bin/python scripts/build_prep_library.py
.venv-langgraph/bin/python scripts/evaluate_m4_acceptance.py
MEALPLAN_WORKFLOW=langgraph .venv-langgraph/bin/python -m unittest discover -s tests
python scripts/start_web.py --workflow langgraph
# Then choose Five-day meal prep.
```

Optional command-line planning (no model calls):

```sh
.venv-langgraph/bin/python scripts/plan_meal_prep.py --request config/examples/meal_prep_request.json
```

The example dates and nutrient bounds are authored functional test inputs, not
current personal scheduling instructions or dietary recommendations.

The M4 registry has six requirement groups and **44 named checks**. The complete
graph-runtime regression suite passed **301 tests**. Source-backed probes cover
all three repetition modes and a split-week/no-freezer scenario, independently
summing nutrient and batch/ingredient totals.

Five consecutive live Gemini calls passed: fresh generation, a Thursday fish
swap retaining other days, an earlier Sunday start changing Wednesday storage,
a no-freezer conflict retaining the menu, and cancellation. No retries or local
prefix replays were used. Live output is functional smoke evidence, not held-out
NLP accuracy or actual preparation validation. The script may use charged quota:

```sh
.venv-langgraph/bin/python scripts/evaluate_m4_live.py
```

Local reports include:

- `data/processed/evaluation/m4-acceptance-20261129-230840/report.json`
  (final pass: all 44 checks and four source-backed five-day scenarios).
- `data/processed/evaluation/m4-acceptance-20261129-230111/report.json`
  (initial 41-check pass, retained).
- `data/processed/evaluation/m4-live-20261129-230219/report.json`
  (five consecutive live turns, all passed).

Prep artifacts are under `data/processed/meal-prep-plans/` and conversations
under `data/processed/meal-prep-sessions/`, both excluded from Git. The previous
source snapshot is retained at `data/processed/rollback/pre-m4/source.zip`.

Remaining limits: exact task times and capacity, recipe kitchen/texture testing,
automatic raw-stock thaw/expiry scheduling, broader prep recipe coverage,
multiple people, cold-only lunches, arbitrary workweeks and independent held-out
evaluation. M5 remains the formal independent evaluation milestone.
