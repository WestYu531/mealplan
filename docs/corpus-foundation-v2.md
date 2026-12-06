# Revised M2 — full recipe corpus foundation

## Outcome and scope

The complete local Food.com input was rebuilt with the existing conservative
normalizer, followed by a full source-completeness scan and retained-corpus
exploration. The dataset is a **retrieval corpus**, not a set of verified recipes
for gram calculations. Its scope is broader than Western mains; source categories
and lunch flags are metadata for later filtering, not cuisine certification.

| Population | Records |
|---|---:|
| Observed raw input | 522,517 |
| Retained retrieval records | 518,817 |
| Heuristic lunch candidates (subset of retained) | 304,693 |
| Other retained retrieval records | 214,124 |
| Rejected or exact-deduplicated | 3,700 |
| Newly eligible for precise calculation | 0 |

Mutually exclusive rejection reasons: 2,121 missing ingredient lists, two missing
instruction lists, 547 exact-content duplicates and 1,030 non-food-category records.
The order of rejection rules matters: raw missing-field counts can exceed a
particular rejection count because another rule rejected that record first.

No near-duplicate or cuisine classifier was added. A retained title/ingredient/
method record is not evidence that the original source list is complete. The
existing separate 50-recipe calculation catalog and old user plans are preserved.

## Important measured quality findings

Among **518,817 retained records**:

- 404,215 have different ingredient-name and quantity-list lengths.
- 179,902 have absent/blank quantity values.
- 181,368 lack a usable positive-integer serving count.
- 2,377 report zero source calories; zero is observed, not a missing-value fill.
- Units and nutrient serving basis remain unverified for all retained records.

The median recipe has eight listed ingredient entries and six method steps.
The median finite source total time is 40 minutes; its 90th percentile is 135
minutes, but the maximum is 43,552,800 minutes. Such extremes are retained and
flagged for interpretation rather than silently rewritten. There are 5,007 finite
reported totals above one day, 695 above one week and 2,115 zero totals.

Ten records have total time below at least one of prep/cook time; 24 differ from
prep plus cook by over one minute. These comparisons do not establish fraud or
incorrectness: waiting, marination, overlap and source errors must be distinguished.
Do not promise a user a verified cooking duration from these fields alone.

Ingredient-count/step-count Pearson r is approximately 0.316 on 518,817 records.
Total/cook time r is approximately 0.999 on 438,226 paired finite records and is
sensitive to the extreme durations. These are descriptive associations, not
predictive performance, causal findings or proof of statistical significance.
Source nutrient fields are deliberately excluded from correlation conclusions.

## Reproduction

From the project root with the data environment installed:

```sh
.venv-langgraph/bin/python scripts/prepare_corpus.py
```

The default input is `data/raw/diet-data-check/recipes.parquet`. Obtain that file
from the existing dataset instructions in `data/README.md`; the source dataset is
[Food.com Recipes and Reviews, published by irkaal on Kaggle](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews).
The script makes no network or model calls. It uses the existing normalizer and
records source/policy/implementation SHA-256 fingerprints. It requires a fresh
output folder and stages all outputs before publication. A failed/changed-input
run does not replace earlier reports or touch live planning data.

Outputs under a fresh `data/processed/corpus-v2/<UTC timestamp>/`:

| Artifact | Purpose |
|---|---|
| `clean/recipes_clean.parquet` | Full retained normalized retrieval corpus |
| `clean/recipes_lunch.parquet` | Exact-label heuristic lunch subset |
| `clean/quality_report.json` | Counts, mutually exclusive removals, overlapping flags |
| `source-provenance.parquet` | Raw row index, source ID/title, original author ID/name and publication date |
| `analysis.json` / `analysis.md` | Full raw missingness, distributions, flags, frequencies and correlations |
| `manual-review-sample.json` | Seeded stratified development samples; every manual field starts unreviewed |
| `manifest.json` | Source/code/policy hashes, output hashes and package versions |
| `cleaning.log` | Normalization run evidence |

The authorship sidecar retains all source rows, including rejected records. Join
retained IDs only when unique; duplicate source IDs require row/title review,
rather than silently attaching an arbitrary author. Source publication dates are
metadata, not verification dates. Source links in normalized records remain
constructed and unvisited. Original methods stay in ignored local data files.

Optional charts use Matplotlib, which is available in this machine's `python3`;
the core data environment does not need Matplotlib:

```sh
python3 scripts/plot_corpus_analysis.py data/processed/corpus-v2/<timestamp>
```

On another machine, install Matplotlib in the chosen plotting interpreter if
needed. The renderer checks the input report against its manifest and produces
five PNG/SVG figure pairs plus a separate plotting manifest. A prior figures folder
is retained; use a new report rather than overwriting evidence.

Tests:

```sh
.venv-langgraph/bin/python -m unittest discover -s tests -p test_corpus_analysis.py -v
.venv-langgraph/bin/python -m unittest discover -s tests -p test_data_prep.py -v
```

## Development review still needed

The sampling seed is 6120, with 20 records per tier (lunch candidate and other
retained retrieval). These 40 samples are not a corpus-wide accuracy estimate and
are not the final held-out retrieval queries. Review source identity, food/main
suitability, ingredient/method consistency and cuisine relevance, marking unknown
where evidence is insufficient. Fetching a source URL is not itself a successful
review. Source inspection may be needed because normalized ingredient arrays can
omit original ingredients.

Suggested team allocation: ten distinct samples per member, mixing the two tiers;
retain each original record and add review results separately. Do not tune rules
on these samples and then report them as independent test performance. New M6
requires separately designed queries and relevance annotations with sample sizes
and uncertainty.

## Next milestone

New M3 must index and evaluate this actual large corpus. Reuse the existing
ingredient index as one baseline, then add lexical text and semantic/hybrid
comparisons. Preserve source IDs, provenance, quality flags and capability tiers
in returned results. Nothing in this M2 run switches the current UI away from the
50-recipe calculation library; integration is new M4. Dataset size alone does not
complete the RAG implementation or establish statistically meaningful outcomes.

## Recorded run and validation

The final run is `data/processed/corpus-v2/20261202T042149926430Z/`.
All generated artifact hashes and input fingerprints were rechecked. Retained IDs
are unique; the lunch file is a strict subset of the retained corpus; every
retained ID has raw authorship metadata; the source has no duplicate recipe IDs.
The active calculation catalog and preparation library retained their M5 hashes.
Five new analysis/provenance tests and 11 existing normalization tests passed.
Five figures were rendered in PNG and SVG; representative figures were visually
inspected. Validation evidence is in `validation.json`.

`review-allocation-template.json` proposes four unnamed slots, each with five lunch
and five other-retained samples. It does not claim actual team assignments or
completed reviews. Final human review results and held-out retrieval experiments
remain pending. No VM, browser preview or model API was started by this work.


## Four-person review packets — 2026-12-01

The 40 existing seeded samples are now expanded into four ten-record packets,
with five lunch candidates and five other retained records per unnamed member slot.
Each slot has a readable TXT and editable JSON. Both contain the complete indexed
source steps, cleaned ingredients, quality flags, original URL and the raw source
parts, quantities, instructions and servings. Unequal ingredient/quantity lists are
shown separately, never paired or converted into invented gram amounts.

```sh
.venv-langgraph/bin/python scripts/prepare_corpus_review.py \
  --corpus-run data/processed/corpus-v2/20261202T042149926430Z
```

Generated packet: `data/processed/corpus-v2/review-packets-20261202T060024Z/`.
Start with `READ-ME.txt`, then `member_slot_1.txt` through `member_slot_4.txt`.
Slots are not assigned to actual people yet. Reviewers should enter their name,
source-page inspection status, food/lunch suitability, ingredient-method consistency,
Western-style judgment, evidence and notes in the matching JSON manual_review.
Unknown is valid with an explanation; do not turn missing evidence into a positive.

The producer verified raw-input and sample hashes, corpus/index binding, forty unique
IDs, complete raw/index matches and exactly one allocation per sample. Its manifest
hashes every packet output. **Prepared: 40; actually reviewed: 0.** No source pages
were fetched, model labels generated or recipes promoted to calculation/prep data.
Human data review and independent relevance evaluation remain pending.
