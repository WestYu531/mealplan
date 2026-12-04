# Part 2 — Product acceptance with the installed 100k runtime

The English product's representative live workflows and recovery boundaries passed on 2026-12-03. This is development acceptance, not independently measured NLP accuracy or a guarantee for arbitrary requests. The app, original 100k release, reviewed 50-recipe preparation catalog and production user conversations were not replaced by fixtures.

## Acceptance coverage

| Evidence | What passed |
|---|---|
| Seven-step actual-model chat journey | Simple chicken/broccoli/pasta input → one food/weight confirmation form → three lunches → append salmon and require its use → swap only an added staple → read-only protein question → recipe discovery and return → exact session restore. Initial parsing, salmon addition and staple replacement used three real Gemini requests. |
| Compound live edit | One real request sets 20 g minimum protein and 1,000 kcal maximum per lunch, permits bounded main portions, and replaces only day two's main. Other days' formulations and all inventory are retained; nutrition, purchases and chronological stock allocation are independently recomputed. |
| Five-day live edit | One real request changes the per-lunch protein minimum across five lunches. The reviewed preparation catalog, other nutrition bounds, inventory, dates, equipment, cold chain/freezer settings and restore behavior are checked. |
| Nine backend recovery checks | Actual-runtime seed, infeasible target, missing swap day, unsupported cooking-time condition, pending cancellation, malformed model JSON, injected API timeout, failed session publication rollback and restore. |
| Three visible UI failures plus restore | Malformed-response error, API-timeout error and disk-publication failure show feedback while preserving byte-identical saved sessions and previous plans. Reload after the failures restores the successful live edit. |

The compound and five-day scenarios explicitly start from plans constructed through the existing graph/form without an LLM. Their subsequent user edits use the real model. Fault-injected API/disk errors are offline tests, not claims that the provider actually failed. No fake model result is counted as a real-model success.

## Recorded evidence

Generated files are local acceptance artifacts, excluded from GitHub:

- `data/processed/product-part2-live-original/report.json`: nine recovery checks and the seven-step live journey.
- `data/processed/product-part2-live-extended.json`: compound live edit and four UI/recovery checks.
- `data/processed/product-part2-live-prep-2.json`: successful five-day live edit and restore.
- `data/processed/product-part2-budget-original-remaining.json`: five dispatched requests, all usage recorded.
- `data/processed/product-part2-summary.json`: combined acceptance and source-artifact checksums.
- `data/processed/product-part2-regression.log`: **440 regression tests passed**. A subsequent focused run passed all five budget-guard tests, including the additional endpoint-price guard.

The earlier `product-part2-live-prep.json` records a harness-only seed failure: it supplied an unnormalized example JSON to the graph's form path. No paid request was made in that failed attempt. The corrected runner uses the same request normalization as the UI; the later result passes. Earlier failed evidence is retained rather than overwritten.

## Cost and preservation

Five actual Gemini 3.8 Flash requests cost an estimated **$0.045189** at the documented introductory list rates, including thinking/output tokens. The earlier data-processing spend/reservation estimate plus this run totals **$14.968662749999991**, within the existing $15 authorization. No additional $1 budget was used. These are conservative list-price estimates, not a Cloud Billing invoice. [Google pricing reference](https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing).

Each call reserves an upper-bound charge before dispatch. Unknown usage or failed calls retain their reservation. Exhausted budgets block the next dispatch; existing ledger limits cannot be silently reset. This guard is confined to acceptance scripts and does not alter ordinary app calls.

All conversations, new plans and injected failures use temporary project directories. Shared indexes are read-only. Formal source data and production sessions remain intact. No VM was started, no public deployment was made, and no test browser window was left open.

## Reproduce

Offline checks require the installed runtime and produce no paid calls:

```bash
.venv-langgraph/bin/python scripts/evaluate_product_readiness.py \
  --output-dir data/processed/product-part2-offline-new
.venv-langgraph/bin/python -m unittest discover -s tests
```

An offline run reports `offline_checks_passed`, while the overall live acceptance stays unaccepted. For a deliberate live rerun, configure ADC and the Google project as documented, then use an explicitly authorized acceptance budget:

```bash
.venv-langgraph/bin/python scripts/evaluate_product_readiness.py \
  --live-model --budget-usd 0.30 \
  --budget-ledger data/processed/my-authorized-acceptance-budget.json \
  --output-dir data/processed/product-part2-live-new
```

The live runner performs the chat, compound edit and five-day edit, with a fresh upper-bound reservation before each request. Use new evidence directories; preserve existing ledgers. A new ledger is not permission to exceed an existing user spending cap. Verify current prices after 2026-12-31 before allowing further paid calls.

## Next submission work

The next stage is independent evaluation: held-out queries, manually reviewed relevance/intent labels, method comparisons and measured failure rates. Public endpoint deployment, new-machine installation and the final English report/four demo queries are still separate deliverables. Passing this acceptance does not finish those stages, establish clinical nutrition accuracy or verify every original source URL is currently live.
