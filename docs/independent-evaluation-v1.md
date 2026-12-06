# Frozen evaluation v1 — 2026-12-03

The first broader evaluation is complete: 32 new retrieval requests × four methods, and 40 new live Gemini intent cases. The suite was committed to a local preregistration before outputs; production source hashes and the dataset version were checked unchanged. No failed case was removed, no request automatically retried, and production code was not tuned on these results.

This is a **new held-out-from-tuning development evaluation**. The coding assistant authored its expectations; independent human gold labels are not available yet. Source-text concept scores must not be presented as human semantic relevance or overall app accuracy.

## First-pass results

- Live strict case checks: **37/40 (92.5%)**, Wilson 95% interval **80.1–97.4%**.
- Individual frozen checks: **86/89 (96.6%)**. Checks within a case are correlated.
- API/parser failures: **0**; all 40 requests completed within budget.
- Three strict failures: I13 stored a daily goal as an unsupported condition instead of a structured scope field; I14 stored the unsupported time cap in text instead of its numeric field; I28 used the `clarify` action while retaining the pending fish/day question. Observed behavior was safe. The original strict score is retained rather than upgrading these cases after seeing the outputs.
- Replaying all 40 cached model outputs through the graph reproduced the same results with **zero paid calls**.

| Method | Source-concept full-match P@5 | Source-concept nDCG@5 | Median application time |
|---|---:|---:|---:|
| Ingredient overlap | 84.7% | 0.962 | 0.141 s |
| BM25 | 70.7% | 0.857 | 0.031 s |
| Local static vectors | 44.0% | 0.640 | 0.565 s |
| Equal-RRF hybrid | 63.3% | 0.792 | 0.591 s |

P@5 asks how many of the first five recipes include every predeclared source-text concept. This ingredient-focused criterion naturally rewards ingredient matching. Semantic usefulness, cooking style, cuisine preference, nutrition and allergen safety are not established by this score. All four methods passed both the empty-result and unsupported-time controls. Full report includes query-level bootstrap intervals and paired comparisons; the hybrid–BM25 interval crosses zero on this suite.

The current evidence does **not** support assuming that vector or hybrid search improves ingredient matching. Keep the simple baseline and collect human relevance judgments before selecting a general semantic-search winner.

## Human labels pending

Four blinded review packs cover **410 unique query–recipe pairs**, with 40 double-reviewed pairs planned for agreement analysis. They contain source ingredients/methods/links, hide method/rank, and leave labels blank. Human relevance metrics and reviewer agreement are not reported until actual reviewers complete them.

The packs are under `data/processed/independent-v1-first/human-review/`. Each reviewer has a matching CSV and HTML file. These are generated source-data artifacts and are excluded from GitHub.

## Cost

User authorization: total project cap **$20**, independent evaluation allocation at most **$1**. The 40 calls used an estimated **$0.33567750**. Combined known model spend/reservations are approximately **$15.30434**, leaving approximately **$4.69566** under the project cap. Estimates use full list rates and are not a complete Cloud Billing invoice. No additional data-cleaning, provider judging, VM startup or deployment was charged by this evaluation.

The prior Part 2 acceptance was a successful representative product check, not a budget-constrained failed accuracy benchmark. This new suite is broader; repeating successful demonstration queries is not a substitute for this evaluation.

## Files and reproduction

- Frozen suite: `config/evaluation/independent-v1.json`.
- Runner: `scripts/evaluate_independent.py`.
- First-pass preregistration and raw results: `data/processed/independent-v1-first/`.
- Readable output: `report.html` and `report.md` in that folder.
- Budget ledger: `data/processed/independent-eval-v1-budget.json`.
- Offline replay: `scripts/replay_independent_intents.py`.
- Blinded review export: `scripts/package_blind_evaluation_review.py`.

To repeat the free retrieval comparison, use a new evidence folder:

```bash
.venv-langgraph/bin/python scripts/evaluate_independent.py --stage register \
  --output-dir data/processed/independent-v1-new
.venv-langgraph/bin/python scripts/evaluate_independent.py --stage retrieval \
  --output-dir data/processed/independent-v1-new
```

To regenerate live responses, use an explicitly authorized budget and preserved ledger. At most $1 is allowed per evaluation ledger; changing a ledger path is not permission to exceed the project cap.

```bash
.venv-langgraph/bin/python scripts/evaluate_independent.py --stage intent \
  --output-dir data/processed/independent-v1-new \
  --budget-ledger data/processed/independent-eval-v1-budget.json
```

Existing per-case files are reused without retrying them. A genuinely new live experiment must be declared as such and use a separate evidence directory; charges still share the authorized allocation. Raw files contain only test conversations, not user sessions. Data packages/indexes and cached outputs must accompany a teacher's offline reproduction, respecting source terms. Scoring/tool replay is reproducible without the API; regenerating a hosted model's outputs may vary.

After fixes, use a new frozen suite before claiming held-out improvement. Completing human review, endpoint deployment, new-machine verification and the final English report/demo materials remain submission work.
