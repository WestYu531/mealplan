# Candidate counts and remaining gaps

Audit date: 2026-12-02 (America/Los_Angeles).

## The historical 83,942 did not disappear

The original source-ID union was 74,719 RecipeNLG candidates plus 18,797 earlier
Allrecipes/Culinary candidates, minus 9,574 overlapping IDs. These were broad
meal/quantity/yield evidence candidates, never fully nutrient-mapped recipes.
The historical filters differed across sources. The count also preserved one
source-less Culinary row under its deterministic row hash; preserving historical
membership does not qualify that record.

The later 342,806 batch candidates waive the need to infer original servings,
but apply stronger checks on ingredient quantities and conflicting source variants.
The two populations therefore cannot be treated as nested sets.

| Historical candidate disposition | Count |
|---|---:|
| In current batches; all major nutrient references available | 266 |
| In current batches; still missing major nutrient references | 73,862 |
| Blocked by source numeric/unit conflict | 843 |
| Blocked by current meal-hint rule | 3,159 |
| Blocked by missing or ambiguous major quantity | 854 |
| Not in deduplicated RecipeNLG recovery | 4,958 |
| **Total historical source-ID union** | **83,942** |

The last row before the total is not an assertion that those 4,958 recipes are
invalid: they may be absent from the mirror or represented by a different
source after exact-content deduplication. Re-importing those recipes would require
source/version and content checks. Matching source IDs does not itself establish
an identical recipe version.

## Where to spend the next mapping work

The current complete-major-reference count (865) is stricter than the former
8,218 complete input-weight-evidence count: weight evidence alone does not supply
a compatible nutrient profile.

| Remaining distinct food mappings per batch | Current batches | Historical cohort already in batches |
|---|---:|---:|
| 0 | 865 | 266 |
| 1 | 7,731 | 2,205 |
| 2 | 27,279 | 6,851 |
| 3 | 56,074 | 12,271 |

The completion ranking counts recipes whose entire missing set would be covered,
not just ingredient occurrences. For example, ground beef appears many thousands
of times, but resolving that one mapping alone has a much smaller immediate gain.
The report also lists missing pairs/triples so compatible mapping work can be
planned together.

| Single missing normalized food | Potential newly complete batches |
|---|---:|
| vinegar | 140 |
| beef ground | 113 |
| oil | 72 |
| oil salad | 69 |
| oil vegetable | 62 |
| rice | 51 |
| beans green | 49 |
| margarine | 47 |
| cream mushroom of soup | 46 |
| dijon mustard | 46 |
| chicken cream of soup | 44 |
| chops pork | 39 |
| chicken wings | 36 |
| butter margarine or | 36 |
| red vinegar wine | 34 |

Potential means all relevant raw/cooked forms, units and edible-mass needs for the
listed food can legitimately be resolved. This is not a promise that one alias
or one density will unlock all rows. Multi-food bundle counts must not be added
to ingredient occurrence counts. Completion still precedes Western meal review,
near-duplicate checks and independent mapping accuracy evaluation.

## Files and reproduction

- Full report: `data/processed/m5-data/cohort-reconciliation-20261203T033348738253Z/report.json`.
- Per-source-ID historical status and exact missing lines:
  `data/processed/m5-data/cohort-reconciliation-20261203T033348738253Z/historical-cohort-status.jsonl.gz`.
- `scripts/reconcile_candidate_cohorts.py` rebuilds the reconciliation from the
  fixed original inputs and their hashes.
- `scripts/rebuild_historical_prior_candidates.py` rebuilds all 18,797 earlier IDs
  from raw Culinary and Allrecipes audit records; exact historical membership was
  checked against the frozen earlier evidence.
- [Unified raw-data replay](data-reproduction.md) rebuilds all upstream stages in
  a fresh processed-data workspace. Current application activation remains separate.

## Follow-up source-index trace

All 4,958 IDs not found in recovery were also absent from the complete-source-ID index. They were not merely removed as exact-content duplicates in that index. This still does not distinguish a source absent from the raw mirror from a source whose raw recipe text is incomplete. The check and every ID are preserved in `data/processed/m5-data/historical-prior-rebuild-20261202/missing-source-index-trace.json`. Rebuild this check with `scripts/trace_missing_historical_ids.py --cohort <historical-cohort-status.jsonl.gz> --index <identity-index.sqlite> --output <new-json-file>`.

## Incremental reference expansion (2026-12-02)

The v1 865-record coverage count above remains a frozen baseline. An additional source-preserving stage added 87 food/form rules and increased full major-input reference coverage to 3,118 candidates (+2,253). It also produced a new remaining-gap ranking and an unlabeled 100-record review packet. This does not certify 3,118 high-quality Western planning recipes. See [incremental standards, validation and reproduction](nutrition-expansion.md).

## Food-specific packaging and ingredient stage (2026-12-02)

A further 31-rule stage preserved all previous records and raised complete major-input reference coverage from 3,118 to 5,225 candidates (+2,107). Of the newly complete candidates, 886 use new explicitly labeled default package/item-count weights. This remains reference coverage, not final quality approval or production activation. See [package standards, full validation and repeatable commands](package-food-standards.md).
