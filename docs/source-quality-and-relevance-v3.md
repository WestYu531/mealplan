# Source quality and relevance: implementation and acceptance

## Current outcome

The pre-change West checkpoint is `42df299a832faf4414cf13b2f1aa63045c7283cb`. Subsequent changes add source-quality screening, explicit recipe-condition checks, expanded conjunctive recall with complete-query ranking, final selected-source validation, and a deterministic guard against model-invented target units. Source data, archived plans and the original independent evaluation remain preserved.

**The latest focused fresh evaluation has P@5 80% on eight questions. This is not evidence that the whole application, all food categories, or the population of user questions achieves 80%.** The query-bootstrap 95% interval is 55–97.5%; the paired improvement interval includes zero. Larger external or human-checked evaluation is still needed before declaring a general 75–80% delivery target achieved.

## Problems, changes and remaining boundaries

- Requested cuts/types, material fats, seasonings and cheese names need explicit evidence. Pantry inventory remains a preference unless the user makes inclusion mandatory. Broth is not meat; olive oil is not olives; generic rice is not brown rice; condensed mushroom soup is not whole mushrooms.
- Ingredient exclusions now check original methods as well as ingredient text, with word boundaries. These are conservative text checks, not allergy certification.
- Search obtains a bounded expanded candidate pool and screens supported foods, specifications, methods and dish forms. Its conjunctive recall branch is re-ranked using the **complete original query**, so unrecognized flavor words are not erased from ranking. Supported checks are shown in the UI. This compiler does not understand every arbitrary phrase; curry/casserole and ingredient-to-method relationships remain examples needing broader coverage.
- A source-quality rule pass requires substantive methods and rejects flagged missing material foods, obvious uncooked-meat assembly and omelet filling without egg preparation. This is a heuristic, not a proof that every instruction is complete.
- Automatically selected source menus are independently checked at generation and validation. Exact food-ID exclusions, Decimal nutrient bounds, chronological stock reservation, shopping arithmetic and required-food coverage retain their existing checks. Required/stocked proteins get oversampled opportunities **before** quality filtering and final capping. Failed changes preserve the old catalog/menu.
- An explicitly absent nutrient unit remains missing even if the LLM guesses grams or kcal. The server then asks for clarification. The guard covers explicit unit absence; it is not a complete semantic audit of every number/unit association.

## Full-100k rule audit

| Item | Count |
| --- | ---: |
| Immutable released source rows | 100,000 |
| Rows passing current source-quality rules | 85,667 |
| Original main-role candidates | 56,170 |
| Main-role candidates passing source-quality rules | 46,388 |
| Rows requiring review under these rules | 14,333 |

Overlapping flags: unlisted material food in methods 11,443; meat method without a cooking action 2,416; missing substantive method 976; omelet missing egg preparation 40. Counts are **rule flags, not confirmed error prevalence**. No rows were silently deleted or author quantities invented. The original dataset SHA256 remains `bdf3e988c5a965e4627c10a692121cda53b7d04cc492a68a048af5c2a0904a10`.

The four previously observed source issues (URL-only method, filling-only omelet, assembly-only chicken casserole, method-only bacon) are now flagged. Ordinary unknown salt/herb amounts do not by themselves reject a source; material oil/fat and protein gaps do.

## Every experiment is retained

Each row uses the same questions and blinded labels for its own before/after comparison. Rows have different questions and must not be compared as a continuous accuracy curve. The baseline is the original checkpoint implementation. Later failed cohorts become development material, not reusable held-out evidence.

| Experiment | Questions | Baseline P@5 | Evaluated version P@5 | Interpretation |
| --- | ---: | ---: | ---: | --- |
| v2 | 24 | 46.7% | 69.2% | First source/condition gate; below target |
| v3 | 24 | 66.7% | 60.0% | Recall-branch ranking defect exposed; failure retained |
| v4 | 16 | 38.75% | 70.0% | Complete-query ranking restored; pantry-concept gaps exposed |
| v5 | 8 | 57.5% | 80.0% | Latest focused fresh test after pantry-concept repair; small sample |

v5: 40 expected positions, 39 returned, 32 grade-2, 7 partial, one missing. P@5 is **32/40**, not 32/39. Conditional relevance among returned results is 82.1%, a different metric. Median local search time was 0.516 s versus 0.034 s before; no search-time model calls are used. The paired mean difference is +22.5 percentage points, bootstrap 95% interval 0–52.5 points.

Across cohorts: v2 176 pooled query/recipe pairs; v3 187; v4 117; v5 58. Judgments are Gemini/Codex **AI-assisted**, not human gold. Two Gemini review batches timed out, were not retried, and their 16 records were directly reviewed by Codex with separate provenance; uncertain billing reservations remain. Evidence fragments were checked against source text. Original model receipts and all failed results remain available. One v4 evidence paraphrase was replaced with literal text without changing its grade.

Broader development checks still expose limited matches for some lamb/duck/flavor combinations, specific pasta formats and cooking relationships. These require coverage diagnosis or better source interpretation, not fake replacements to fill five slots. Earlier failed cohorts and short results are not dropped from the record.

## Intent and product checks

The new 20-case live intent suite's original strict score is **16/20**. Two failures were malformed test expectations: `replacement_groups` belongs under `quantity`. The original contract/score are retained. A separate explicitly labeled **development replay**, applying those schema-location errata and the new unit guard to frozen parser outputs, passes 19/20 with zero paid calls. The remaining strict mismatch is adding versus setting newly discovered salmon; resulting new-stock amount is identical. This replay is **not a new held-out 95% live accuracy claim**.

Four additional freshly frozen live smoke cases pass 4/4: missing macro unit, explicit gram unit, missing swap day with shrimp intent retained, and daily rather than per-lunch target scope. Four cases are insufficient to establish a general 95% intent target.

Offline product acceptance checks all four retrieval methods, representative ingredient/nutrient menus, main swaps, saved-source catalogs, conflict handling, separately reviewed five-day prep, the real Streamlit form journey, nine recovery checks, and final retrieval-order replay. Exact final regression and product results are in the local evidence package. No VM was started.

## Reproduce

Dataset/index setup remains in [runtime integration](runtime-100k-integration.md). Generate a new audit directory; existing audits are not overwritten:

```bash
.venv-langgraph/bin/python scripts/audit_source_quality.py --output-dir data/processed/source-audit-rebuild
.venv-langgraph/bin/python -m unittest discover -s tests -v
```

Capture the final eight questions without model calls, then pool before/after for review:

```bash
# Supply an independent checkout of checkpoint 42df299 as the baseline code.
# Indexes/data are still read from this project. Do not overwrite frozen evidence.
.venv-langgraph/bin/python scripts/evaluate_relevance_improvement.py --stage capture --phase before --contract config/evaluation/relevance-v5.json --output-dir data/processed/relevance-rebuild --code-root /path/to/baseline-checkout
.venv-langgraph/bin/python scripts/evaluate_relevance_improvement.py --stage capture --contract config/evaluation/relevance-v5.json --output-dir data/processed/relevance-rebuild
.venv-langgraph/bin/python scripts/evaluate_relevance_improvement.py --stage pool --output-dir data/processed/relevance-rebuild
```

Frozen source labels permit deterministic metric recomputation using `scripts/score_relevance_improvement.py`. New live judgments/extraction can vary and incur costs; the provided budgeted runner checks expectation fields before dispatch. Never reset the existing budget ledger or relabel AI judgments as human reviews. The original invalid 20-case expectation paths remain historical evidence; use the schema-validated focused contract for new live smoke runs.

Local evidence: `data/delivery/mealplan-relevance-20261204.tar.gz` with a file checksum manifest. Generated results, large data/indexes, personal sessions and credentials are excluded from GitHub. Public deployment, source-link availability checks and final course-report acceptance remain separate project work.
