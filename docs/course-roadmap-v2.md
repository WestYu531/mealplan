# Revised course roadmap — large-corpus retrieval plus verified planning

**Current status, 2026-12-03:** the 100,000-source-recipe project-estimate release is complete, with full original-row and nutrient-arithmetic checks and byte-identical reconstruction. See [delivery evidence](data-delivery-current.md). The earlier acquisition counts below are historical; the next integration task is to connect this release to retrieval, inventory and nutrition planning. The active application calculation catalog still contains 50 recipes; independent evaluation and final application delivery remain open.

This roadmap supersedes the working M1–M8 numbering discussed before the original
course scale requirements were rechecked. Earlier milestone files are historical
engineering records and remain valid within their stated scope.

**Scope update, 2026-12-02:** the agreed data target is now at least **100,000
independent high-quality recipes that can participate in inventory consumption
and nutrition-goal planning**. A large retrieval corpus does not satisfy this
target by itself. Existing corpus, candidate and active-catalog counts below are
separate evidence layers, not a claim that this target has been achieved. The
acquisition, audit and qualification contract is in
[100k-planning-data.md](100k-planning-data.md). RecipeNLG full acquisition and
source/quantity/yield auditing are the current first step; nutritional
standardization, quality validation and a 100,000-recipe release remain open.

## Scope and contribution

Build an English meal-planning agent that retrieves real recipes from a substantial
corpus using inventory and preferences, retains confirmed constraints through edits,
and uses checked formulations for quantities, nutrient estimates and meal preparation.
Chinese input may be supported; the final product and demonstration are English.

Two data layers are explicit:

1. **Retrieval corpus:** observed Food.com dataset of roughly 522,517 source rows;
   cleaned text, ingredients, methods and provenance. Useful for discovery/retrieval.
   Unknown quantities, unverified source nutrients and identity gaps stay unknown.
2. **Verified calculation catalog:** currently 50 authored source-inspired recipes,
   seven staples and 60 USDA food profiles; preparation document screening enables
   22 mains. This is a separate, versioned subset, not 100,000 verified recipes.

The application must make its available capabilities clear at result level. An
unverified retrieved recipe cannot inherit exact shopping grams, nutrients or
freezer suitability merely by being relevant. No recipe is kitchen-tested yet.

## Course requirement to evidence

| Requirement | Planned artifact | Completion criterion |
|---|---|---|
| Meaningful data scale | Full raw/retained counts, deduplication rules and corpus manifest | Actual full scan; sufficient retained population explained, not padded with chunks/combinations |
| Dataset origins and access | Source attribution, download instructions and version hashes | Another member can obtain the same inputs; unavailable/changed versions are explicit |
| Pre-model exploration | Missingness, category/ingredient distributions, time anomalies, feature correlations | Reproducible analysis with denominators and quality limits |
| RAG/PAL implementation | Retrieval, agent state, grounded recipe references and deterministic tools | Requests operate over the actual indexed corpus; calculations use eligible data only |
| Clickable verifiability | Recipe/source references and checked formulation displays | References bind to returned records; unvisited constructed links are not labelled verified |
| Results and confidence | Independent queries, relevance labels, comparisons, failure cases | Report sample sizes and uncertainty; no automatic-test count presented as NLP accuracy |
| Access, latency and reproduction | Deployed endpoint, timings, setup/data/index commands | Teammate can reproduce; instructor can access the demonstration |
| Final delivery | Report, endpoint, GitHub and four demonstration queries | Cohesive English report and stable release |

The source template says more than 100,000 rows is generally sufficient, not that
crossing that count guarantees statistical significance. Indexing and evaluation
must actually use the corpus; downloading a large file is not implementation.

## Revised milestones

| Milestone | Work | Status |
|---|---|---|
| New M1 | Scope, data-layer contracts, requirement/evidence map | Defined in this document |
| New M2 | Full-corpus reproducible cleaning and exploration | Full pipeline/analysis completed; four 10-record review packets prepared; 40 human development reviews pending |
| New M3 | Lexical baseline, semantic retrieval and hybrid comparison | All four full-corpus retrieval methods implemented; manual relevance judgment/formal evaluation pending |
| New M4 | Retrieval/agent/calculation integration and usable clarification | Unified planner and multi-turn integration delivered; 18 registered checks and a 7-step real-model development journey passed; broader wording/manual usability acceptance pending |
| New M5 | Maintain/expand audited formulations and record actual cooking observations | 50-dish baseline retained; full 518,817-row calculability audit reproduced (0 direct candidates; 25,451 structurally complete lunch records need source recovery); Allrecipes pinned-source 1,000-record feasibility sample also audited; source standardization/enrichment and kitchen observations pending |
| New M6 | Independent query evaluation, comparisons, constraint retention, latency/cost | Design before tuning; no held-out result claimed yet |
| New M7 | Reproducible setup, deployment, report and four English demo queries | Pending final integration/evaluation |

## Experiment questions and separation

- Does hybrid retrieval outperform a lexical baseline for inventory/preference
  relevance? Use the same eligible corpus, query set and annotation procedure.
- Does inventory-aware reranking improve coverage and reduce purchase burden
  compared with a simple match ranking? Compare within the same data capability;
  raw-record ingredient types are not comparable to audited gram quantities.
- Does the agent preserve constraints and complete edits across multi-turn tasks?
  Evaluate this separately from whether the underlying retrieved recipe is relevant.

Corpus audit samples are development review samples, not final test queries.
The four demonstration queries are illustrative, not the evaluation population.
Independent query wording, relevance annotations, metrics and confidence intervals
belong to new M6. Record failures and version every experiment; do not tune on the
final test set and continue calling it held-out.

## Current boundaries

No automatic cooked/raw conversion, unsupported food substitution, medical planning,
certified allergen safety, verified bulk capacities or exact cooking timeline is
introduced by the corpus expansion. User plans and original catalog versions must
remain recoverable. LangGraph orchestrates bounded turns; it is not evidence by
itself of retrieval quality or agent correctness.

New M2 measured results and reproduction: [corpus foundation](corpus-foundation-v2.md).

Revised M3.1 implementation and observed results: [lexical retrieval](corpus-retrieval-v1.md).

Revised M3.2–M3.3: [local dense and hybrid retrieval](corpus-semantic-retrieval-v1.md).

Revised M4 first integrated release: [product integration](product-integration-v1.md).
