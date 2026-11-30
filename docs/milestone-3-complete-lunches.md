# Milestone 3 — complete lunch composition

Implemented and checked on 2026-11-29. Scope: one person, 1–3 Western lunches,
explicit edible input weights, existing catalog foods and confirmed per-lunch
macro bounds. Five-day preparation, storage and reheating are now available in the separate
[M4 workflow](milestone-4-meal-prep.md).

## Current data addendum

The [mother-corpus expansion](catalog-expansion-v2.md) now provides 48 dishes,
seven staples and 60 exact food profiles, preserving the original 40-dish
release. The 187-combination figure and initial live reports below refer to the
base release. M3 acceptance passed again on the activated expanded catalog.

## Behavior

New chats and the Western form use composition when the activated catalog
contains the M3 extension. Existing saved dish-only plans keep their original
catalog and mode; start a new conversation to use the new release. The form also
offers an explicit dish-only option. Command-line requests opt in with
`"complete_lunch": true`.

For each main and permitted main portion, the planner checks the actual scaled
ingredient grams against the retained project policy. A staple already present
at the threshold is not duplicated. A missing staple gets one of the three
authored base components; missing vegetables get a compatible vegetable side.
An explicit whole-menu side is always added. Fixed whole-menu side/staple
preferences remain constraints until explicitly changed or cleared. A staple
preference applies only when a main lacks an embedded staple.

The three staple components are separate from the 40-dish recipe count. They
retain independent standard portions (70 g dry pasta, 60 g dry pearl barley,
200 g edible raw russet potato). Added sides also retain their base portion.
Only the main uses the optional 0.75/1/1.25/1.5 multiplier. Presence rules are
rechecked after scaling, so a smaller main can need an additional side.

All ingredients, including shared oils, seasonings and sauces, are summed with
Decimal arithmetic. Targets apply to the resulting whole lunch. Ingredient
exclusions apply to every component, required foods can be supplied by added
components, and distinct-main rules remain enforced. Original stock is reserved
once across the menu; purchases and remaining stock use the same combined
ingredient requirements.

## Single-day changes

Chat and model-free form/chat controls can replace an added staple or vegetable
side. They retain the main, its multiplier, the other component and other days'
dishes. Nutrition, shared stock allocation and shopping quantities are rebuilt.
An earlier day's edit can change later days' stock allocations, even though
their dishes and ingredient requirements are unchanged.

Missing-day questions retain the requested component, including when the model
uses a queued `plan` action rather than a direct `replace` action. Combined stock
edits and component swaps apply only after all clarification and validation
succeeds. A failed change retains the confirmed menu and stock.

An embedded potato/pasta/vegetable ingredient cannot be removed from a main
while retaining the original recipe claim. The user must choose a different
main. A component swap that conflicts with an explicit whole-menu component
selection is rejected with an explanation; change/clear that selection first.
Unknown components such as rice are clarified rather than substituted.

## Search and limits

The planner generates valid component combinations before ranking menus. It
uses a deterministic beam of 96 partial menus, prioritizing required-food
coverage, distance from a base main portion, purchase types and edible purchase
mass. Purchase mass is not price. Global shopping optimality is not claimed.

If too few distinct eligible mains or no possible individual candidate contains
a required food, it reports an infeasible request. If a pruned search cannot
find a joint required-food cover, it reports `search_limited`, explicitly stating
that this does not prove that the catalog has no solution. No conditions are
silently relaxed. A regression contains a genuine feasible cover discarded by
a width-one search to check this distinction.

## Sources, versioning and presentation

Each meal retains its exact component selections, per-component ingredient
grams, estimates, methods, allergens and provenance. The UI and Markdown export
show the total lunch, component inputs, direct recipe/formulation references and
the FDC food links. Authored staples cite their authored specification and food
profiles; they are not attributed to Wikibooks contributors.

The pairing policy and staple specifications are embedded in the catalog and
covered by its digest. Activation reruns the M1 source/data gate and archives
the previous catalog. Saved plans reconstruct against their original digest;
changed selections, quantities, estimates, stock allocation or methods fail
validation. The pre-M3 source snapshot is retained locally under
`data/processed/rollback/pre-m3/`.

Component presence is an engineering rule, not certification of a balanced
lunch. Nutrition remains an ingredient-input estimate, not cooked-food lab
analysis. Recipes and staple portions remain pending kitchen/dietitian review.
No personal calorie goal, cooked yield, serving-to-gram conversion or allergy
safety certification is inferred.

## Checks and reproduction

```sh
.venv-langgraph/bin/python scripts/check_western_data.py --overwrite
.venv-langgraph/bin/python scripts/activate_western_catalog.py
.venv-langgraph/bin/python scripts/evaluate_m3_acceptance.py
MEALPLAN_WORKFLOW=langgraph .venv-langgraph/bin/python -m unittest discover -s tests
# Optional: up to five real model calls, charged under the existing configuration.
.venv-langgraph/bin/python scripts/evaluate_m3_live.py
```

The offline registry is `config/acceptance/milestone3.json`: six requirement
groups and 29 named checks; all passed, and the full graph-runtime regression
suite passed 257 tests. Skipped/missing cases cannot pass. The active
source-backed probe found **187 base-portion combinations across all 34 mains**
without exclusions or targets. These are combinations, not 187 unique recipes.
Every combination's whole-lunch macro arithmetic was independently summed from
the input food profiles. A three-day test using 400–750 kcal and at least 30 g
protein per lunch passed; these are functional test inputs, not dietary advice.

The live smoke made **five model calls total** in this implementation pass:
fresh three-day generation, staple replacement and vegetable-side replacement
passed; a missing-day request correctly produced clarification, but an overly
narrow harness assertion failed because the component was held in a queue.
That harness assertion was corrected and a regression added. The remaining
single live call verified the short day reply using an explicitly locally
authored queued-component fixture in a new temporary session. This was not a
single uninterrupted five-turn run and no live-result prefix was replayed.
The original failed harness report is retained.

Generated reports are local and excluded from Git:

- `data/processed/evaluation/m3-acceptance-20261129-222701/report.json`
  (final offline pass: all 29 named checks plus the source-backed probe).
- `data/processed/evaluation/m3-acceptance-20261129-222258/report.json`
  (initial 28-check offline pass, retained).
- `data/processed/evaluation/m3-live-20261129-222342/report.json`
  (three passed turns and one clarification with a harness assertion failure).
- `data/processed/evaluation/m3-live-20261129-222450/report.json`
  (one passed short day reply against the locally authored pending fixture).

These are authored functional checks, not held-out NLP accuracy or evidence of
unrestricted food coverage. Formal independent evaluation remains M5.
