# Unit and same-source recipe evidence recovery

This stage processes the full pinned RecipeNLG input and the same source/content
identities retained by the earlier audit. It includes both Gathered and Recipes1M
records. It does not publish recipes to the planner or certify the 100,000-recipe
goal.

## Reproduce in the existing data environment

```bash
python scripts/check_recipe_recovery.py
python scripts/recover_recipe_evidence.py
python scripts/validate_recipe_recovery.py data/processed/m5-data/recipe-recovery-<run-id>
```

Use the project's data environment with PyArrow. No API key, cloud instance or LLM
is required. The script expects the pinned RecipeNLG download, the completed
RecipeNLG audit and its reference inputs. Their hashes are checked; it is not yet
an independent fresh-clone downloader for every historical reference input.

Rules are versioned in `config/recipe_recovery_policy.json`. Each run writes to a
new directory. Raw inputs, previous reports and active planning data are preserved.

## What is recovered

- Known aliases such as `c.`, `tbl.`, `gm`, `pkg` and their spelled-out forms are
  normalized while original ingredient lines remain in the output.
- Fractions are represented exactly. Explicit mass can be expressed in grams
  using the recorded [NIST mass conversion table](https://www.nist.gov/system/files/documents/2024/01/14/NIST%20HB%2044%202024%20Appendix%20C%20General%20Tables%20of%20Units%20of%20Measurement.pdf).
- Input mass, gross package mass and edible mass are distinct. No density, drained
  yield, bone/skin yield, count-to-gram value or food-profile ID is invented.
- `t/T`, ranges, alternatives and optional quantities remain unresolved. In
  particular, an optional ingredient's apparent weight is not fed into mass
  comparison as if it were a definite amount.

## Same-source evidence checks

The source ID and normalized title must match before comparing ordered ingredient
identities and quantities. Identity rules only remove the recorded preparation
words and normalize recorded inflections; they do not erase raw/cooked status,
bone/skin distinctions, sizes or fat qualifiers. The strict pass therefore has
false negatives that require review rather than silently broad matching.

Food.com ingredient-name and quantity arrays of unequal length are not zipped.
An initial strict pass found that original Food.com records sometimes omit names
while retaining a full numeric quantity list. This was checked in the raw Parquet,
not assumed to be a cleaning-pipeline error. For example, source IDs 450362 and
209003 have complete same-source RecipeNLG lines and matching methods, but the
mother dataset omits some ingredient names.

Policy version 2 permits a narrowly evidenced restoration: matching source ID and
title, exactly matching normalized methods, reference quantity count equal to the
complete RecipeNLG line count, a unique ordered-subsequence match for all known
reference names, and agreement of every numerical quantity. Original incomplete
names are never zipped to the full quantity list. The restored names come from
preserved RecipeNLG source lines; the trace records where each known reference
name matched. Nonunique mappings, changed methods, quantity mismatches and legacy
fraction-repair proposals do not pass this rule.

Otherwise missing alignment remains blocked. Full ingredient lines from
Allrecipes/Culinary can also be compared by canonical units and exact numeric mass
equivalence. Numerical or unit disagreements remain conflicts.

A legacy Recipes1M `12` versus a reference `1/2` is recorded as a possible slash-loss
repair, only when ordered identities and other compared amounts agree. It does
not become an automatic numeric correction or a strict agreement.

Strict serving evidence comes from explicit person-based yields in the source
methods or from numerically consistent same-source ingredient references with a
unique positive serving value. Conflicting strict yields are blocked. Provisional
ID/title-derived yields are retained separately so they cannot be confused with
the stricter result. Even a strict pass still needs cooking-form, package-size,
portion, mass and nutrition checks before final recipe qualification.

## Output layers

- `per-recipe-recovery.jsonl.gz`: outcome for every deduplicated complete input.
- `normalized-candidates.jsonl.gz`: original recipes, normalized line evidence and
  comparison traces for provisional candidates and/or mass-mapping candidates.
- `recipe-reference-variants.sqlite`: source recipe evidence used for comparison.
- `review-sample-1000.json`: deterministic hash-selected review packet, with no
  claim of human-reviewed accuracy.
- `report.json`, `report.md`, `validation.json`, `manifest.json`: counts, limits,
  independent reconciliations and hashes.

The compressed output fixes its timestamp and filename header for deterministic
replays with the same inputs and runtime. The validator independently reconciles
packet counts, IDs, mass equations and preserved missing values. It does not
provide an independent full parser implementation or human quality review.
Each completed version retains implementation/policy snapshots. Validation uses
the recorded hash-matching snapshot if development has moved on; it does not
require silently overwriting the current project with an older implementation.

## Qualification boundary

`eligible_for_mass_mapping` means there is enough syntactic and serving evidence
to attempt the next stage. It does not mean edible grams, nutrients, cuisine,
source-link availability or inventory behavior have been verified. Every output
retains `precise_calculation_ready: false`. Unknown high-impact extras can only
support an explicitly labeled major-ingredient subtotal, not a full-meal target
claim. No new record counts toward 100,000 qualified planning recipes in this run.

An initial interrupted run is marked `failed-run.json` and is excluded from final
counts. Optional/alternative source masses exposed a missing semantic guard in
reference comparison; the guard and a regression test were added before the full
rerun. Do not use that interrupted directory as a release or completed report.

## Completed version 2, 2026-12-02

Run: `data/processed/m5-data/recipe-recovery-20261202T223205990844Z/`.

- Scanned all 2,231,142 raw records and processed 2,193,969 complete, previously
  source/exact-content-deduplicated records, including both source subsets.
- Normalized 2,695,495 ingredient-line alias occurrences across 895,731 recipes.
- Recognized complete major-ingredient units in 4,719 additional previous
  candidates; ambiguity checks also retract some earlier optimistic decisions.
- Recovered partial reference-name evidence in 18,032 source recipes using the
  unique-name-position, exact-method and full-quantity-sequence rule. This count
  includes all categories, not just meal candidates.
- Preserved 11,058 legacy fraction-restoration proposal cases for review without
  silently correcting or qualifying them.
- There are 113,482 provisional yield/quantity meal candidates and 28,881
  stricter yield-evidenced candidates for attempting mass/profile mapping.
  Neither count is a final qualified-recipe count.

The validator reconciled all decision/candidate identities and counts, checked
94,102 explicit input-mass equations in the normalized candidate packet, and
confirmed raw source and active catalog/prep hashes remained unchanged.

Thirteen recovery boundary tests, four batch-basis tests, seven original source
evidence tests and five Allrecipes audit regression tests passed. The source-batch
model then removes the unnecessary author-yield gate without removing quantity,
mass or nutrient requirements; see [recipe-batch-model.md](recipe-batch-model.md).
