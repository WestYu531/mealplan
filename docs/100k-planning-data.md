# 100,000 high-quality planning recipes

The agreed target is at least 100,000 independent recipes that can participate in
inventory consumption and nutrition-goal meal planning. Retrieval records, chunks,
duplicate recipes, portions and generated combinations do not count toward this
target. The existing planning catalog is still a separate 50-recipe release.

## Qualification contract

A recipe must retain source identity, methods and batch composition,
standardize major ingredients and input forms, and supply explainable edible-mass
and nutrition mappings. Small permitted estimates must retain their assumptions,
method/version and outputs. Ordinary unknown seasonings may display “to taste”.
Unknown oils, cream, cheese and similar high-impact ingredients must remain
explicit omissions; a main-ingredient subtotal must not be labeled complete meal
nutrition. A source ID or numeric quantity alone never certifies the record.

The qualification process also needs cuisine/meal relevance, source and content
deduplication, automated checks, independent sample review and evaluation of
inventory/portion/nutrition behavior. No full-corpus human review is claimed.

**Batch-basis correction:** an author's original serving count is optional when
the complete batch composition can be mass/nutrient mapped. A planner can select
a separate portion fraction of that batch without inventing the author's yield.
This preserves the quantity/nutrient quality contract and does not multiply
recipe rows. See [recipe-batch-model.md](recipe-batch-model.md). The older
yield-gated counts below are an audit stage, not a universal upper bound on
planning feasibility. Batch candidates still require full qualification.

## Current acquisition and audit stage

1. `python scripts/download_recipenlg.py` obtains one full pinned mirror by exact
   byte ranges, supports restart, and validates its full-file size and SHA256.
   No API key or model is needed. Only standard-library Python is required.
2. With the existing data environment, run
   `python scripts/audit_recipenlg.py`. It audits all rows and source identities,
   deduplicates source IDs and exact normalized recipe content, then screens the
   Gathered subset for raw quantity and yield evidence.
3. Yield evidence can come from explicit serving statements in original methods,
   or from existing Food.com/Allrecipes/Culinary records with matching source IDs
   and normalized titles. Conflicting yields are quarantined. Matching IDs/titles
   do not establish ingredient/version agreement and are never final certification.
4. `python scripts/check_recipenlg_audit.py` runs offline boundary checks for source
   identity, query IDs, count-versus-yield errors and conflicting reference records.
5. `python scripts/validate_recipenlg_audit.py <report-directory>` independently
   recounts the full CSV, checks packet/source-ID counts, verifies reference/code
   hashes and reconciles the source/content identity indexes. It does not repeat
   the full quantity screen or certify nutritional accuracy.

The mirror revision, size, SHA256, original author/project/terms links and priority
subset are pinned in `config/recipenlg_source_policy.json`. Raw files and download
receipts live under `data/raw/m5-data/recipenlg/<revision>/`. The full audit,
reference evidence, source/content identity indexes, deterministic review sample
and candidate packets live under a new `data/processed/m5-data/recipenlg-full-*`
directory. Large raw files, indexes and generated packets are not source code.

The original project site timed out during acquisition. This is explicitly a
third-party mirror, not a verified byte-for-byte copy of the official archive;
the mirror's license metadata is not substituted for original research terms.

The fixed existing Food.com clean snapshot and Allrecipes source are reference
inputs. The optional Culinary input is the fixed Zenodo 15169428 file copied into
`data/raw/m5-data/culinary-zenodo-15169428/`. The report records reference hashes.
This audit entry point assumes those previous inputs exist; it is not yet a
complete fresh-clone acquisition/standardization workflow.

## What this stage does not accomplish

Quantity/yield candidates are not qualified planning data. This stage neither
converts volume/count to edible grams nor maps nutrient profiles, checks recipe
version equivalence, imputes data, certifies source-link availability or activates
recipes. It produces no nutrition calculations and makes no LLM calls. Its counts
must not be reported as progress toward the 100,000 qualified-recipe goal.

## Next gate

Use the full audit and fixed review packet to determine how much evidence is
recoverable before building mass normalization and expanded USDA mapping. If the
evidence pool is too small, add or repair sources without reducing the quality
contract. Keep verified facts, source-derived conversions and model estimates
separate throughout the eventual processing and reproducibility pipeline.

## Completed full-file evidence, 2026-12-02

Run: `data/processed/m5-data/recipenlg-full-20261202T220343730387Z/`.

| Layer/check | Records |
|---|---:|
| Entire pinned CSV | 2,231,142 |
| Gathered source value, before text/dedup checks | 1,643,098 |
| Recipes1M source value, before text/dedup checks | 588,044 |
| Complete-text, source/exact-content-deduplicated Gathered | 1,605,966 |
| Gathered records with explicit or joined nonconflicting serving evidence | 273,468 |
| No-turkey records with core quantity clues and serving evidence, all categories | 149,627 |
| Broad meal-hint quantity/serving candidates | 74,719 |
| Above, every core ingredient has a currently recognized unit | 12,768 |
| Above, no unknown high-impact extra and core units recognized | 10,840 |
| Newly qualified planning recipes produced | 0 |

Quantity clues include counts and units that still require normalization or
sourced/labeled mass conversion. Missing recognized units are not proof of a
missing unit in the original line: the current parser intentionally does not
resolve every abbreviation. Recognized units likewise do not prove correct food
identity, edible mass, nutrient mapping or source version equivalence.

Source ID matches found 288,879 Food.com and 42,642 Allrecipes reference records
in the deduplicated Gathered population. Across the references, 224,464 records
also have a matching normalized title and a unique positive serving value.
Conflicting yield evidence is blocked, and all joined versions still need
ingredient/formulation agreement checks before certification.

The 74,719 candidates overlap the prior 18,797 relaxed candidates at 9,574 source
IDs, yielding **83,942 distinct candidate source IDs**, not qualified recipes.
Meal hints differ between the audits, source versions remain unreviewed, and the
union has not received cross-source near-duplicate or Western-cuisine validation.
The 100,000 qualified-recipe target has therefore **not** been reached.

Seven new offline evidence-boundary tests and five existing Allrecipes audit
regression tests passed. The full raw source was re-counted independently, the
candidate packet counts were reconciled, and active catalog/prep hashes were
unchanged. No model calls, mass estimates or nutrition calculations were made.
No clean-clone reproduction or full second quantity-screen pass is claimed.

## Unit recovery and materialized batch inputs

The subsequent completed recovery scan and source-batch materialization are
documented in [recipe-recovery.md](recipe-recovery.md) and
[recipe-batch-model.md](recipe-batch-model.md). There are now **342,806 actual
source-ID/exact-content-deduplicated candidate recipe batches** with original
ingredient/method/source text and normalized line evidence preserved. They are
not invented portions, chunks or combinations. Unknown author yields remain
unknown; the eventual planner portion is a separate decision.

Of these, 86,045 currently have every major ingredient unit recognized; counts,
volume, food identity/form and edible-mass issues still require USDA mapping and
review. Only 3,005 have direct source input mass for all major ingredients, and
even those are not automatically edible-mass or nutrition-qualified. The larger
candidate pool therefore does not complete the 100,000 high-quality recipe goal.

Every materialized batch was reconciled against its original CSV record. Input
mass equations and preserved unknown yields/nutrients/edible masses were checked.
No new recipes have been activated and no new planning-qualified release has
been produced. The next stage is food/profile matching, traceable major-ingredient
mass conversion and independent quality validation.

## Uniform count estimates applied

The user's approved uniform-count convention is now implemented and applied to
all 342,806 materialized candidate batches. The pinned USDA/project table has 52
food/count-form rules. 328,451 ingredient occurrences across 197,315 recipes now
have traceable count-weight estimates; original counts and measured-mass fields
remain intact. Fixed defaults are used automatically rather than asking about
each unspecified item size. Explicit source weights and supported sizes take
precedence.

See [count-weight-standards.md](count-weight-standards.md) for the complete table,
reproduction commands, assumptions and validation. There are 8,218 recipes with
major input mass/count-equivalent evidence after this step, up from 3,005; those
are not automatically edible-form or whole-recipe nutrition-qualified. Volume
conversion and broader USDA mapping are still open. No new planning release is
claimed by these counts.

## Food-specific volume / reference nutrition stage (2026-12-02)

Implemented and applied 51 USDA food/form rules to all 342,806 materialized source batches. New estimates cover 548,193 volume ingredient lines and 14,646 direct-mass nutrient matches. 865 records now have reference estimates for all current core/high-impact inputs; this is still before meal relevance, duplicate and accuracy review, and no new record has been activated. The 100,000 qualified recipe target remains incomplete. See [volume standards and reproduction](volume-nutrition-standards.md).

## Historical cohort reconciliation and raw-data reproduction (2026-12-02)

The original 83,942 candidate IDs were reconciled one by one: 74,128 appear in current batches (266 with all major nutrient references, 73,862 still missing mappings); 4,856 are blocked by current quantity/meal/version checks; 4,958 are not in the complete-source recovery index. The earlier 18,797 Allrecipes/Culinary IDs were regenerated exactly from source evidence. See [the cohort status](candidate-cohort-status.md) and [the unified reproduction guide](data-reproduction.md). The runner snapshots code and starts from pinned raw inputs in a fresh processed-data workspace; current execution evidence is recorded separately from a new-machine dependency-install claim.

## Incremental reference expansion (2026-12-02)

The v1 865-record coverage count above remains a frozen baseline. An additional source-preserving stage added 87 food/form rules and increased full major-input reference coverage to 3,118 candidates (+2,253). It also produced a new remaining-gap ranking and an unlabeled 100-record review packet. This does not certify 3,118 high-quality Western planning recipes. See [incremental standards, validation and reproduction](nutrition-expansion.md).

## Food-specific packaging and ingredient stage (2026-12-02)

A further 31-rule stage preserved all previous records and raised complete major-input reference coverage from 3,118 to 5,225 candidates (+2,107). Of the newly complete candidates, 886 use new explicitly labeled default package/item-count weights. This remains reference coverage, not final quality approval or production activation. See [package standards, full validation and repeatable commands](package-food-standards.md).

## Delivery target and bulk transition

The target remains 100,000 qualifying independent recipes, not the successive 5,225 reference-complete candidate count. The work has moved to shared-vocabulary scale analysis and a bounded, cached source-constrained annotation pilot. See [the delivery contract, actual evidence and limitations](100k-delivery.md). No unreviewed model proposals have been promoted.
