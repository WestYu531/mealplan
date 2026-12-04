# Relevance and source-quality improvement v2

## Baseline and scope

West checkpoint `42df299a832faf4414cf13b2f1aa63045c7283cb` preserves the pre-change implementation. The first independent evaluation and its original human-review forms remain unchanged. The subsequent 410-pair AI-assisted full-query review gives BM25 P@5 59.3%, hybrid 58.7%, ingredients 47.3%, semantic 39.3%. These are not whole-agent accuracy, human gold labels, or allergy certification.

## Error inventory and condition contract

| Condition | Handling | Failure behavior |
| --- | --- | --- |
| Explicit named recipe foods, cuts, grain/bean types | Source-supported match; broth is not meat, oil is not olives | Fewer results; explain missing evidence |
| Named cooking method or dish form | Check preparation evidence as well as title | Do not count a title-only assertion as established |
| Explicit excluded ingredient | Check original ingredients AND instructions | Reject candidate; no allergy certification |
| Pantry names in the separate inventory field | Ranking preference, not mandatory inclusion | Do not invent ownership from recipe text |
| Confirmed measured inventory/targets | Existing Decimal accounting plus source-quality gate | Preserve previous plan when no replacement exists |
| Unknown method, ambiguous alternatives or unsupported claims | Keep limitations visible; no inferred certification | Ask to simplify/clarify rather than silently relax |
| Damaged or incomplete source | Rule-based quality flags, originals preserved | Not eligible for automatic planning until resolved |

## Work and deliverables

1. Freeze baseline, new test questions and metric definitions before inspecting new results.
2. Add versioned, deterministic source-quality checks and a full-100k audit with checksums, reason counts and example IDs. A heuristic pass is not a kitchen or human validation.
3. Retrieve a larger bounded pool, check source-supported conditions, rank compatible candidates, independently check selected plan sources. Preserve source/candidate/estimate provenance and honest no-result messages.
4. Run focused regressions, whole-project regression and fresh frozen retrieval evaluation. Preserve short/empty results in P@5 denominator. Report coverage, failures, latency and provenance separately.

## Acceptance

- Full-query relevance target: 75–80% P@5; 70% is an intermediate target, not an automatic release pass.
- Fresh questions and equal inputs for before/after comparisons; do not reuse the 30 development questions as held-out evidence.
- No excluded-food violations in the frozen functional acceptance cases; no claim of universal safety.
- All existing deterministic accounting/restore tests must pass; new source-quality and final-source checks must pass.
- The original 100k delivery is immutable. Report searchable rows and rule-screened auto-planning rows separately.
- AI-assisted semantic judgments remain AI-assisted. Report partial/unknown labels and the absence of external human gold.

## Execution record

Implementation, all failed and successful experiments, data counts, limitations and reproduction commands are recorded in [the acceptance report](source-quality-and-relevance-v3.md). The latest focused point estimate reaches 80%, but general delivery accuracy is not established by the small final sample.
