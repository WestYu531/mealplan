# Recipe batches as the nutrition and inventory basis

## Correction to the original yield gate

Requiring an author's serving count for every recipe is unnecessarily restrictive
for this application's core calculation. A source recipe already describes a
batch of ingredients. After their input forms, edible masses and nutrient
profiles have been resolved, the system can calculate nutrients for that batch
and select a portion fraction to meet a user's meal goals.

For example, **if** a checked batch contains 1,200 kcal and 80 g protein, a half
batch contains 600 kcal and 40 g protein. The same fraction applies to ingredient
consumption. These are illustrative numbers, not measured recipe values.

This does not infer how many people the author intended to serve. An unknown
original yield remains null. A planner-defined portion is a separate decision,
with its source batch, scale factor and any rounding/discrete-food assumptions
recorded. Cooking times and cooking geometry must not be scaled mechanically.
Inventory handling also needs to account for the amount actually cooked and any
leftover batch rather than pretending an uneaten portion was never cooked.

## Quality requirements are retained

- Major ingredients still need traceable quantities, food identities, input forms
  and edible-mass/nutrient mappings. Batch basis does not repair missing weights.
- Ordinary unknown seasonings may remain “to taste”. Unknown high-impact extras
  prevent complete-meal energy claims; a subtotal is labeled accordingly.
- Known source quantity/unit conflicts and unverified legacy amounts remain
  blocked. Original source text and hashes remain intact.
- One independent source recipe is one record. Changing portion fractions does
  not increase the recipe count.
- The agreed goal remains 100,000 high-quality inventory/nutrition planning
  recipes. A larger batch-candidate pool is not completion of that goal.

## Current implementation boundary

`scripts/build_recipe_batch_candidates.py` reads validated recovery decisions,
applies `config/recipe_batch_policy.json`, and materializes complete source recipes
and normalized ingredient evidence under `data/processed/m5-data/recipe-batches-*`.
The original author yield is retained only when explicitly present in the source
methods. No portion is assigned and no nutrient value is fabricated.

Every materialized candidate has `mass_and_profile_mapping: pending`, null batch
nutrients and null planner portions, and `final_planning_qualified: false`.
The unchanged broad meal heuristic still needs Western-cuisine/meal-role review.

Reproduce with the existing pinned acquisition/audit/recovery inputs:

```bash
python scripts/check_batch_candidates.py
python scripts/build_recipe_batch_candidates.py
python scripts/validate_recipe_batches.py data/processed/m5-data/recipe-batches-<run-id>
```

This produces a concrete, versioned input for the next mass/USDA mapping stage.
It is not an automatic release into the current planner.

## Materialized result, 2026-12-02

Run: `data/processed/m5-data/recipe-batches-20261202T224207324302Z/`.

| Check | Recipes |
|---|---:|
| Materialized source-ID/exact-content-deduplicated batch candidates | 342,806 |
| Without an explicit original author yield (left null) | 325,055 |
| All major ingredient units currently recognized | 86,045 |
| Major ingredients all carry direct source input mass | 3,005 |
| Unknown high-impact component quantities remain | 57,902 |
| Newly qualified planning recipes | 0 |

There are 341,749 Gathered and 1,057 numerically crosschecked Recipes1M records.
The compressed complete-recipe dataset is about 217 MB. Every materialized record
was compared back to its original CSV record for identity, title, ingredient text,
methods and explicit yield; no fake author yields, nutrients, edible masses or
portions were inserted. Source input-mass equations were reconciled for 248,843
ingredient occurrences. These checks establish preservation and arithmetic, not
Western-cuisine relevance, edible yields or nutritional accuracy.

The immediate next stage is food identity/form mapping to USDA, food-specific
volume/count-to-mass conversion with traceable estimates where allowed, and
independent quality review. The table does not establish 100,000 qualified recipes.
