# Matching quality and frozen evaluation — two work packages

Scope: finish the local matching/coverage and evaluation work packages. At the user's request, clean-environment installation, data reconstruction, deployment, final PDF and four demonstration queries are deferred. The operations below use the already installed runtime; no new environment, VM or data index was created.

## Work package 1: bounded quality acceptance

Implemented and tested:

- Recognize curry, casserole and additional common dish forms; a seasoning or casserole container alone does not establish the requested dish. A curry soup is not silently returned as a plain curry.
- Preserve a requested dish type in sentences such as “I have chicken and want a curry,” while ownership remains an inventory preference.
- Bind requested cuts to the correct food: pepper strips cannot establish beef strips; ground cumin does not imply ground meat.
- Distinguish maple syrup from honey/sugar, duck meat from duck eggs, mushrooms from mushroom soup, and fixed ingredients from “if desired” options.
- Flag obvious source incompleteness: listed meat omitted from methods, egg-based oven dishes with no final cooking, and unfinished topping headings. These are heuristic review flags, not independently confirmed error prevalence.
- Add the existing reviewed project formulations as explicitly labeled complements when the source corpus lacks compatible results. Their displayed grams/methods are project-authored; original inspiration is attributed. They do not become extra RecipeNLG records or inherit original-author claims.
- The planner can use reviewed mains for actual missing food/group coverage. Exact installed food references are checked; confirmed exclusions, nutrient targets and stock arithmetic remain active. Three distinct duck mains now support three-day duck planning.
- Fewer matching results remain fewer matching results. Suggested alternatives list the unmet conditions, are outside `results`, require an explicit user change, and never include excluded-food violations. No automatic relaxation is performed.
- Saved plans retain their known historical source-quality policy; new plans use the new gate. Changing the policy does not invalidate otherwise intact archived menus. Unknown policies are rejected.

Data remains the immutable 100,000-record source release. Final source-quality-v3 audit: **83,395** source rows pass current rules, including **44,800** source main candidates. **16,605** source rows are flagged for review; flag counts overlap. The separate reviewed catalog still has **50 formulations / 36 mains**. These are not added to the 100,000 count. This work does not claim that every source row is a high-quality complete lunch, or that every flavor combination exists.

Coverage diagnosis distinguishes missing data from retrieval defects. The source library has no qualified duck/orange main under the supported checks, but the existing reviewed Orange-Glazed Duck formulation supplies an attributed alternative. Lamb/garlic/mint and tofu/spinach/curry can still lack qualified matches. The app reports gaps rather than substituting unrelated food.

## Work package 2: evaluation evidence

A new 24-question stratified suite was frozen before changes/results: eight meat, five fish/seafood, five plant/egg and six staple/vegetable questions. Baseline: West commit `105caaadb981e4fdf2045a2cfa6b88ec7d4885f9`. Query text, baseline source files, every output and implementation hashes are retained locally. Prior cohorts remain development history.

All 122 pooled first-pass query/recipe pairs were read against full ingredients and methods. Scores are **AI-assisted Codex judgments by the same coding assistant**, not human or independently produced gold labels. Method/rank/phase were omitted from the review view. Short/empty lists always retain the five-position denominator. Every label includes a source-grounded reason and a checked literal evidence fragment. No new Google model calls were made.

| Measure | Baseline on these 24 questions | Frozen first pass | Final development regression |
| --- | ---: | ---: | ---: |
| Full-query P@5 | 69.2% (83/120) | 73.3% (88/120) | 75.0% (90/120) |
| Returned recipes | 109 | 98 | 94 |
| Full matches among returned | 76.1% | 89.8% | 95.7% |
| Queries with at least one full match | 21/24 | 22/24 | 22/24 |
| First result fully matching (empty = failure) | 19/24 | 19/24 | 21/24 |
| Search exceptions | 0 | 0 | 0 |
| Median local search time | 0.423 s | 0.531 s | 0.547 s |

The first pass exposed mushroom-soup substitution, unfinished oven-dish instructions and conditional ingredients. Those were fixed, and the same 24 cases were run as a **development regression**. It is not a second fresh/held-out experiment. Three new regression pairs were source-reviewed; identical query/recipe labels were reused. The final regression pool has 121 pairs. Both the original 73.3% and the corrected 75.0% are preserved.

Query-level bootstrap 95% intervals: baseline P@5 **55.0–81.7%**, first pass **59.2–85.8%**, final regression **61.7–87.5%**. The final paired change is +5.8 percentage points with interval approximately **0–13.3 points**. Small samples, assistant-authored queries, same-assistant judging and post-observation fixes limit generalization. **95.7% is conditional relevance among returned results, not overall application accuracy.** A general independent 75–80% accuracy claim remains unestablished.

The optional team spotcheck packet contains one deterministically chosen record per nonempty pooled query (23 cards); its human labels remain blank. The all-empty query stays in the denominator. Team spotchecking is an additional verification opportunity, not a fabricated completed review or a newly imposed course requirement.

## Functional acceptance

Eight explicit quality controls cover unsupported time, ambiguous alternatives, unknown required foods, required/excluded conflicts, honest coverage gaps, reviewed-source provenance, three-day duck stock calculations, and saved-menu/failed-swap preservation. Additional acceptance runs 14 installed-runtime operations, the real local Streamlit form flow, nine recovery checks and 24 ordered retrieval replays against the final implementation. The model SDK is blocked during these checks.

Current-tool regression additionally processes 40 previously frozen model outputs with paid calls blocked. This verifies the current tool/state/calculation boundary; it does not measure new hosted-model extraction accuracy. Original first-pass intent failures remain in the evaluation record. The cached strict score remains 37/40: the same I13/I14/I28 extraction-slot failures are retained. All 40 current-tool runs complete without exceptions and pass applicable plan arithmetic checks. Final full regression: **494 tests passed**. These are engineering/regression results, not a new 95% model-accuracy claim.

## Evidence and next scope

- Contract: `config/evaluation/two-packages-v1.json`.
- Full-source audit: `data/processed/two-work-packages-v1/final-source-audit/`.
- Frozen first pass: `data/processed/two-work-packages-v1/semantic-results.json`.
- Final development regression: `data/processed/two-work-packages-v1/final-regression/semantic-results.json`.
- Current-tool cached intent regression: `cached-intent-regression.json` in that run folder.
- Functional acceptance: `product-acceptance.json`; unit tests: `regression-release.log`.
- Optional team review: `final-regression/team-spotcheck/review.html`.

This closes the explicitly scoped local quality fixes and evaluation deliverables, with documented coverage/accuracy limits. Clean-environment reproduction remains paused for the next session. No dependency installation, raw-data rebuild, deployment, final PDF or four-demo preparation was performed here. No main-branch merge or CI configuration change is part of these two work packages.
