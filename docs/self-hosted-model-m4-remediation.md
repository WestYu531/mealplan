# M4 remediation: scope, presence rules and empty searches

The original native first-pass result remains **16/22**. This work changes the
application adapter and deterministic control handling; it does not retrain Qwen3,
replace the model, call Gemini, alter the 100k release or rewrite failed scores.
The first-pass report is historical evidence, not the current implementation.

## Root causes

1. Request-scoped schemas hid supported fields for ordinary paraphrases. “Leave
   out” did not expose exclusions; “at least one lunch needs…” did not reliably
   expose inclusion; “distinct/unique” and chilled commuting/office-fridge language
   did not expose the appropriate prep fields. A model cannot emit a field absent
   from its response schema.
2. Core examples overemphasized stock changes and day swaps. Some outputs put a
   whole-menu restriction or minimum-presence rule in a day-replacement field, or
   treated withdrawing a presence rule as removing owned stock. One compound
   request confused excluding garlic with withdrawing a garlic-presence rule.
3. Reviewed supplements filled empty lexical searches even without positive query
   overlap. Dense nearest-neighbor search also returned candidates for queries
   whose vocabulary was unsupported. Corpus size was not the cause of these
   adapter/control-flow defects.
4. One strict first-pass failure, N08, already represented daily energy correctly
   as `per_day`. Its expected unsupported-text field did not match the documented
   parser contract. The original score is kept; a business-level regression proves
   the daily bound is retained for clarification and never applied as a per-lunch
   limit or silently divided.

## Changes

- Broader paraphrase coverage in ordinary and prep schema exposure, plus examples
  that distinguish food exclusions, inclusion rules, global protein filters and
  one-day swaps. Exposure does not itself confirm a safety flag or invent a value.
- Complete, explicit exclusion/protein-filter/presence-rule utterances can use the
  existing model-free edit route. Their exact food/group names are copied into
  the same validated business contract. Complex/unknown instructions still use
  the one-generation native parser; there is no cloud fallback or model retry.
- Whole recognized constraint clauses can be combined only if every clause parses.
  Food-name conjunctions remain intact. Stock/weight, unsupported, conditional or
  conflicting clauses prevent a partial shortcut. Pronouns/reference phrases such
  as “use it” or “the cod I mentioned” remain model/context questions rather than
  becoming fabricated literal food identities.
- Adding/removing a presence rule leaves `inventory_mode=keep`, stock items empty
  and swap groups empty. A whole-menu protein filter is distinct from a swap.
  Runtime compilation rejects day-swap groups on a non-replacement action rather
  than silently applying the wrong scope.
- An entirely unrepresented query now returns an explicit empty result across the
  four search methods. Eligibility requires a recognized positive recipe concept
  or at least one source-index token. This is a disclosed vocabulary policy, **not
  a calibrated semantic-confidence threshold**. It can reject semantic-only
  synonyms outside that vocabulary and does not guarantee relevance whenever a
  token matches. Zero-overlap reviewed filler and zero-hit pantry rows are no
  longer used to make an unsuccessful search look successful.

## Preserved evaluation sequence

| Experiment | Intent result | Interpretation |
|---|---:|---|
| Original M4 v1 | 16/22 (72.7%) | Untuned first-pass result, unchanged |
| Post-fix v2 | 22/24 (91.7%; Wilson 95% 74.2–97.7%) | New frozen wordings before these outputs; A10/A17 failed and were retained |
| Presence-focused v3 | 11/12 (91.7%; Wilson 95% 64.6–98.5%) | Another new focused set; C06 compound exclusion failed and was retained |

V2's two remaining failures led to explicit presence-rule grammar and scope
validation. V3's C06 led to the complete-constraint conjunction handler. Tests of
these exact failed cases after fixes are **development regressions**, not new
held-out accuracy. Never upgrade 22/24 to 24/24 or 11/12 to 12/12 as an independent
measurement, and do not average results from different production versions into a
single current accuracy number.

Both follow-up runs also passed 15/15 source-field questions and 4/4 unsupported
controls. V3 reuses V2's source-question suite and is regression evidence, not
another independent grounding sample. The evaluation questions/oracles are authored
by the coding assistant; independent human relevance labels remain unfilled.
Exact extractive citation integrity is separate from semantic completeness.

Of V2's 43 evaluated requests, 38 used native generation and five used explicit
rules. V3 and final development checks similarly include model-free controls.
These are application-level results, not raw Qwen3-only accuracy. The model's
complex sentence understanding is still a limitation; the deterministic tools
make explicit control changes safer and less dependent on wording.

The repeated 20-query, four-method retrieval comparison retained its original
ranking point estimates: ingredient/BM25/hybrid P@5 82.2%, static vectors 80.0%.
Both controls now pass for each method (previously 1/2). These are repeated
regressions under the new disclosed eligibility rule, not fresh retrieval claims.
Neither these numbers nor the native intent results establish parity with Gemini:
Gemini's earlier cohort, contexts and scoring differ. A direct model comparison
would require the same frozen inputs/oracles and separate controls for deterministic
rules. No new Gemini call was made for this repair.

## Acceptance evidence

Receipts are local under `data/processed/self-hosted-m4/`:

- `postfix-v2/` and `presence-v3/`: pre-output source/evaluator/gold hashes, complete
  first outputs, original failures, metrics and exact cached replay. V3's source
  snapshot is retained under `presence-v3/frozen-runtime/`. V2's isolated source
  snapshot is in `reproduction-postfix-v2/workspace/`.
- `constraint-unit-release.log`: complete-control parsing, compound/negation and
  pronoun safeguards, daily-scope handling, vocabulary/pantry rejection, and
  rejection of inappropriate swap scope.
- `closed-issues-release/`: final regression of the original five functional
  failures plus C06; these known cases are not a new accuracy benchmark.
- `final-presence-operations-v3/`: actual parser-to-planner checks for cod inclusion,
  all-fish mains, onion exclusion, rule withdrawal without stock removal and a
  conflicting chicken swap that retains the saved all-fish menu. Nutrients,
  shopping and stock sums are independently re-summed using Decimal.
- `remediation-release-workflows/`: seven full native UI stages plus five-day edits
  and real ordinary/prep connection-refusal checks, all passed. These use isolated
  sessions, never user conversations.
- `remediation-final-source-regression.log`: **606 tests passed** on the final source in the separately
  installed, lock-verified app environment. The 11 focused remediation tests also passed; all six
  known-failure regressions and all five direct business-operation checks passed.
- `reproduction-postfix-v2/`: isolated rebuilt DB, app regression/UI checks and
  package verification passed for V2. Raw-to-release was explicitly skipped in this
  repeat; the unchanged raw-data pipeline's byte-identical reconstruction remains
  established by the preceding M4 `reproduction-v1/` receipt. Final presence/parser
  changes add no packages or data-build changes.

The first operation-check fixture incorrectly supplied an unqualified cod profile;
the app correctly asked for its exact type. A second fixture attempt had an invalid
`olive oil` dictionary key. Both logs remain; the successful workflow uses confirmed
profile labels and the correct `olive_oil` key. These setup failures were not
removed from frozen NLP evaluation denominators (they were separate integration
setup attempts, not part of either frozen suite).

No new corpus, weights or dependencies were introduced. GCP was not started and
no paid API call was made. Endpoint deployment and final teacher-facing artifacts
remain separate milestones.

## Re-run

Use a new output directory and keep the pinned model service running for native
stages. The original runner is unchanged; a revision entry point selects the
separately frozen contract and includes itself in the evaluator hash manifest.

```bash
.venv-langgraph/bin/python scripts/evaluate_native_m4_revision.py \
  --suite config/evaluation/native-m4-postfix-v2.json \
  --stage register --output-dir data/processed/my-postfix-run
# Repeat with --stage native, retrieval, replay, report and the same suite/directory.
.venv-langgraph/bin/python scripts/evaluate_presence_operations.py \
  --output-dir data/processed/my-presence-operations
.venv-langgraph/bin/python -m unittest discover -s tests
```

A newly generated run is a new experiment/regression, not another first pass on
unseen questions. Historical manifests intentionally reject replay with changed
production code; use the matching frozen source snapshot for historical replay.
