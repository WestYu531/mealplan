# M5 team cooking observations

Status: **not started**. No project recipe is kitchen-tested yet. This file plans
observations; it does not record a successful cooking, cooling or reheating trial.

## First four observations

| Volunteer | Formulation | Purpose |
|---|---|---|
| Team member 1 | C01 Lemon and Rosemary Roast Chicken | Chicken-breast doneness, potato/carrot method and portion practicality |
| Team member 2 | B02 Beef and Root Vegetable Stew | Sirloin tenderness, water needs, potato texture and practical duration |
| Team member 3 | M501 Garlic and Parsley Lamb Patties | Patty binding without egg/breadcrumbs, pan method, edible fat/juice retention |
| Team member 4 | M502 Olive Oil and Black Pepper Baked Cod | Cod doneness, oven method and texture after the intended reheating route |

Shrimp S02/S04 can form a later observation batch. Actual participant names and
dates are intentionally blank until the team agrees who performs each trial.

## Record what actually happened

Use `kitchen-review-template.csv` from a fresh `audit_m5_coverage.py` run, which
covers the current 50 dishes. Open the exact formulation in
`config/western_recipes_en_v1/recipes.json` for C01/B02 and
`config/m5_data_release_v1/release.json` for M501/M502; plan exports also show the
measured component inputs and methods. Record the actual catalog digest, ingredients,
equipment, number of portions and deviations. Do not treat an old Chinese dataset,
raw-source serving or recipe with substitutions as the identical formulation.

Measure active work and elapsed cooking time separately. Record method omissions,
extra water or oil, portion feedback and whether listed ingredients were used.
Existing thermometer endpoints and the app's confirmed handling conditions remain
applicable; a source's stated duration does not establish that this formulation is
finished. One person's measured time is an observation, not a universal duration.

Freshly cooked texture, refrigerated-and-reheated texture, and frozen-and-reheated
texture are separate observations. If only fresh food was tried, leave the other
fields `not_tested`. For storage/reheat observations record actual preparation,
storage and eating timestamps, equipment and temperature checks. Follow the app's
linked handling instructions rather than inventing longer storage limits.

Record one of `not_tested`, `observed_issue`, `observed_acceptable` or
`unable_to_assess`, with notes and optional local photos. An acceptable observation
is not a nutritional or microbiological certification. A freezer trial requires
actual freezing/reheating; document review alone must not set `kitchen_tested=true`.

## How observations affect the dataset

Keep original observations unchanged. Proposed ingredient/method corrections get a
new formulation version, a new review binding and rerun data/calculation checks.
Do not apply one trial's result to every recipe or automatically fill missing
batch capacities and parallel schedules. Before adding exact preparation times to
the UI, collect the equipment and portion context and distinguish measurements from
estimates. These observations complete the empirical part of M5.4, independently
of the automated checks already passed.
