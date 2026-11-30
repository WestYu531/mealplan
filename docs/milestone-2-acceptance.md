# Milestone 2 acceptance — complete

Verified 2026-11-25 for the agreed scope: English Western chat, one person,
1–3 lunches, the current source-backed catalog, explicit edible input weights
and user-confirmed per-lunch targets. Chinese input is supported too.

## Acceptance matrix

| Requirement | Checks | Result |
|---|---:|---|
| M2-1 English interface and chat without a legacy recipe index | 2 | PASS |
| M2-2 Preferences vs stock; food identity, quantity, units and form clarification | 5 | PASS |
| M2-3 Partial edits preserve confirmed inventory and conditions | 4 | PASS |
| M2-4 Select/clear protein groups, sides and four macro bounds | 3 | PASS |
| M2-5 Day-specific intent survives questions; combined requests finish automatically | 6 | PASS |
| M2-6 Explain conflicts, preserve the saved menu, cancel and recover progress | 10 | PASS |

All 30 named checks passed without skips. The reproducible registry is
`config/acceptance/milestone2.json`. The complete graph-runtime regression suite
passed **228 tests**. The original workflow/environment also passed its applicable
suite; nine graph-only tests were skipped there because LangGraph is intentionally
not installed in the original `.venv`.

## Items completed in this pass

- A protein/ingredient swap target is saved before asking which day. A short
  “day two” reply retains the requested fish/food condition.
- Inventory/target edits plus a swap are queued together, clarified and applied
  without requiring the full request again. Existing mains are retained if valid;
  necessary replanning is explicitly described. An impossible combined request
  does not partially overwrite confirmed stock or the menu.
- Chat and a model-free button cancel only uncommitted changes. A redundant
  model flag withdrawing unsupported needs no longer causes an unwanted replan.
- Casual food preferences are stored as pending preferences, not invented stock.
  New constraints accompanying a clarification response are retained as well.
- Conflict messages name invalid macro ranges, required/excluded foods, blocked
  protein groups or missing eligible side combinations.
- Starting a new chat clears the prior form plan pointer and form widget state,
  while retaining all saved session and plan files.
- The remaining command-line labels were made English.

## Real-model acceptance

Additional authored live scenarios passed with the existing Gemini configuration:

- **English: 12 steps**, including missing-day clarification, targeted swaps,
  combined inventory/swap requests, impossible targets, cancellation, macro bounds,
  sides, protein filters, unsupported automatic calorie goals and viewing.
- **Chinese: 5 steps**, including missing-day clarification, an impossible target,
  cancellation and a combined stock/swap request.

These sequences were completed across multiple test attempts after provider
`ServerError` responses. The English run also exposed and led to a regression fix
for redundant cancellation flags. Failure reports were retained.

When manually resumed, the harness reconstructed the previously passed prefix
from validated recorded intents **locally in a new temporary session**, without
repeating those model calls. Only the remaining steps made new requests. Final
reports record `resumed_from`, `new_model_calls` and
`replayed_locally_from_prior_pass`; no single uninterrupted service run or NLP
accuracy percentage is implied. Production conversations were not replayed.

Local report paths (generated and intentionally excluded from Git):

```text
data/processed/evaluation/m2-acceptance-functional-20261125-163234/report.json
data/processed/evaluation/m2-acceptance-live-en-20261125-163107/report.json
data/processed/evaluation/m2-acceptance-live-zh-20261125-163214/report.json
```

## Reproduce

```sh
.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py
MEALPLAN_WORKFLOW=langgraph .venv-langgraph/bin/python -m unittest discover -s tests
# Optional real Google calls; usage may be charged:
.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py --live
.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py --live --language zh
```

A failed live attempt can be manually resumed using its own report:

```sh
.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py --live --resume-report PATH_TO_ENGLISH_REPORT
```

Use `--language zh` for a Chinese report. A changed catalog, model, language or
scenario prefix is rejected; replay is tested not to count as fresh model calls.
An empty or incomplete requirement registry cannot pass. No provider retry,
backend fallback, or hidden live-call loop was added to production processing.

Automatic main/staple/vegetable composition belongs to M3, five-day preparation
and storage to M4, independent held-out evaluation and baselines to M5, and public
deployment/final delivery to M6. M3 is now implemented; see [M3 composition and checks](milestone-3-complete-lunches.md).
M4 is now available in its separate preparation workspace. M5–M6 remain
separate project work, rather than unfinished parts of M2.
