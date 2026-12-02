# Revised M4 — product integration

## Implemented user flows

The English Streamlit application now uses **Meal planner** as the main entry.
Inside it, **Plan my lunches** and **Explore recipe ideas** share the existing
conversation context. Portions & nutrition and Five-day meal prep remain available.
Discovery uses the 518,817-record corpus; measured planning keeps its independent
audited catalog. Installations without the Western catalog retain standalone
Find recipes.

- Recipe questions and explicit pantry names can be searched without food weights.
  The page exposes all four installed retrieval methods, conditions, source author,
  original ingredient list/steps, source-link status, quality notes and JSON export.
- Explicit requests such as `Find recipes with chicken and broccoli under 30 minutes`
  in the measured chat route to discovery before calling Gemini. The saved plan and
  pending changes are retained. Other planning edits still use the existing bounded
  LangGraph/legacy workflow.
- Search conditions remain selected across follow-up searches. Common explicit
  numeric minute limits and simple `without`/`excluding`/`avoid`/`no` ingredient
  phrases populate source-text/time filters. Unsupported dietary/nutrient claims or
  unparsed conditional wording stop the search with an explanation rather than
  being silently treated as fulfilled. This conservative grammar is not a general
  natural-language constraint parser.
- Failed searches retain the previous results, clearly label them as previous and
  disable pantry transfer until a successful request. Rerendering/downloads do not
  trigger another search. A new-search button explicitly resets discovery only.
- Returning to the planner restores its state. Search history/results are transient
  Streamlit-session data, not a new disk-persistent conversation format.

## Measured-plan handoff

Only a user-entered **pantry name list**, after explicit ownership confirmation, can
start a new measured conversation. Required/excluded food names carry over and still
undergo the planner's exact-food checks. No amount, weight basis, cooked yield,
nutrient estimate or raw recipe qualification is guessed. The current measured
conversation remains on disk and the new one requires days/food forms/weights.

Source-time and source-category filters cannot be asserted in the measured catalog.
If present, an explicit checkbox must authorize transferring ingredient conditions
only; otherwise the handoff fails without discarding them. A source recipe is never
copied into the measured catalog merely by appearing in search. There is no button
claiming to precisely plan or safely store an unreviewed source recipe.

## Saved-menu nutrition and preparation questions

Read-only questions such as `How much protein is in my plan?` show the saved
ingredient-input estimates without a model call or inventory reconfirmation. Existing
per-lunch protein bounds can be compared; a single explicit `35 g protein` question
is a temporary comparison, not a change to saved targets. Missing targets are stated,
with an example of an explicit target-setting command, rather than invented.

`How do I prep all three lunches on Sunday? Do I hit my protein target?` is answered
with the available cooking steps, saved nutrition and a truthful preparation boundary.
An **Open five-day meal prep** button opens the independent existing prep workflow.
It does not silently convert the current three-day menu into a validated Sunday
schedule or claim exact cooking times. Current menu files are retained.

The ingredient confirmation table is now shown only if food identity, amount/unit,
weight basis, ownership/inclusion or lunch days actually need confirmation. A pending
nutrition scope question or unsupported non-food condition no longer reopens a
fully completed inventory form. Existing pending blockers are not silently erased;
users can still explicitly cancel pending changes.

## Local runtime bridge and capability gate

Keyword/ingredient retrieval runs directly in the existing UI environment. Dense
and hybrid calls use the independent `.venv-retrieval` interpreter through a bounded
JSON subprocess worker. Requests are validated, have a 45-second timeout, use an
environment allowlist and set Hugging Face offline mode. No credentials or raw
worker exceptions are echoed into the UI. Failure is visible and is never retried
through an unrequested retrieval method.

Responses must match corpus/filter versions, source IDs and source-link status, and
retain all calculation/preparation qualification flags as false. They also need
finite scores, safe HTTPS source links and required-filter consistency. Original
source text is displayed as data and is not sent to the planning LLM as instructions.
All capability boundaries apply identically to all four methods.

The installed data is detected without requiring semantic dependencies in the
planning environment. Keyword search remains available when the optional semantic
setup is absent; the method picker offers only installed methods. This is explicit
availability, not an automatic fallback from a failed semantic request.

## Run and verify

```sh
python scripts/start_web.py --workflow langgraph
# Open the displayed local address, then Meal planner → Explore recipe ideas.
# Direct entry: ?view=ideas. Old ?mode=recipes links also enter Meal planner.
```

Data prerequisites and independent semantic installation remain in
`corpus-foundation-v2.md` and `corpus-semantic-retrieval-v1.md`. No extra paid model
configuration is needed for discovery or read-only menu answers. Free-form planning
edits still use the existing Google configuration.

Validation:

- Five routing/constraint/handoff unit checks, three service-boundary checks and
  five actual Streamlit AppTest interaction flows passed.
- Full LangGraph-environment regression: **397 tests passed** in 87.507 s.
- After the final small negative-expression guard improvement, routing and all five
  discovery AppTest flows passed again; the complete suite was not needlessly rerun.
- An AppTest using the **actual full index and real hybrid model worker** returned
  five results, five source buttons and one download control, with no Gemini call.
  Observed application elapsed time: **2.190453 s**, including local model/integrity
  setup. This is one local observation, not a production benchmark.
- Saved-plan/catalog preservation is separately checked in the generated integration
  evidence. Tests do not imply independent relevance accuracy, live source-link
  accessibility or manual browser-layout/usability approval.

Unit/UI commands:

```sh
.venv-langgraph/bin/python -m unittest discover -s tests -p test_workspace_routing.py -v
.venv-langgraph/bin/python -m unittest discover -s tests -p test_discovery_service.py -v
.venv-langgraph/bin/python -m unittest discover -s tests -p test_recipe_finder_ui.py -v
```

## Remaining M4 work and limits

This is the first integrated release, not unrestricted conversational RAG. Discovery
free-text matching is primarily English with explicit declared Chinese pantry aliases.
Broader paraphrases, ambiguous multi-goal requests and rich dietary constraints need
additional intent design and representative multi-turn validation. The discovery
chat does not synthesize arbitrary source-grounded answers with an LLM; it retrieves
and displays exact source records. It is not yet a universal follow-up Q&A agent.

Source links are clickable but not individually verified; source quantities and
nutrient basis remain unknown. The corpus includes multiple cuisines and does not
certify a Western-style constraint. Formal relevance/citation evaluation remains
revised M6. Three-day-to-prep conversion, exact minute schedules and cooking/freezer
trials are not introduced by this release. The current verified five-day planner
continues with its previously documented preparation conditions.

Next: exercise the combined product with new user wording, improve routing and
clarification where that evidence shows gaps, then choose a retrieval default using
actual development relevance judgments. Preserve separate held-out queries for M6.


## M4 multi-turn refinement — 2026-12-01

Discovery chat now proposes edits to the last successful request before executing
search. “Make it under 20 minutes” preserves the dish; “Also avoid mushrooms” adds
to exclusions; “Remove the time limit” clears only time; “Allow mushrooms again”
removes that exact excluded name. Dish changes preserve existing filters. Ambiguous
“forget restrictions” asks which conditions to clear, rather than clearing them.
A failed search retains the committed request, cached results and selected source.

“How do I cook the second one?” returns exact cached source steps with the original
source URL and performs no retrieval/model call. A later pronoun can refer to that
selected result until a successful new search clears the selection. Unclear or
out-of-range selection asks for a displayed result. Nutrition/storage questions
explain the source-data limits and point to the appropriate measured/prep workspace.
These are bounded source displays, not arbitrary LLM-generated recipe Q&A.

Explicit pantry statements can add/replace names. Changing the pantry in the form
clears previous ownership consent. Adding newly owned foods does not imply that
previously unconfirmed pantry names are owned. Source time/category changes clear
previous transfer-scope acceptance. Keyword/semantic/hybrid methods rank the dish
question; the pantry baseline ranks pantry names. The interface now states that
boundary instead of claiming all methods prioritize pantry matches.

Validation: **402 full regression tests passed in 87.870 s**, including three new
transition tests and seven total Streamlit interaction tests. A separate AppTest
used the actual 518,817-record index and real hybrid worker: five searches across
seven follow-up turns; cached steps/storage/ambiguous-clear responses caused no new
search. No cloud LLM calls occurred. All 35 baseline saved plans and the active
catalog/prep content hashes were preserved. This is development regression evidence;
manual usability review and independent retrieval relevance evaluation remain open.

Examples can be entered in Find recipes chat after a successful search. Exact
supported forms are covered by `tests/test_discovery_conversation.py`; broader
paraphrases and combined requests still require further acceptance work.


## Unified planner entry — 2026-12-01

Recipe ideas are now a task within Meal planner, rather than a competing top-level
workspace on Western installations. Ordinary visits start in Plan my lunches.
Explicit requests such as “What can I cook with chicken and broccoli?” or “Any lunch
ideas with beef?” open the embedded explorer without calling Gemini or altering a
saved/pending plan. Requests containing explicit planning/edit instructions remain
in the planner. Other paraphrases are not claimed to be understood universally.

Switching tasks preserves search history, results, server-received form values and
current planning conditions. Continue my lunch plan restores the measured view;
reopening ideas does not rerun retrieval. Unsubmitted edits inside a Streamlit form
are browser-local and must be submitted to retain them. Search state is still
session-local, not persistent across server restarts. New recipe search resets
only the explorer. New conversation returns to the planning task.

Pantry handoff continues to create a new measured conversation after explicit
ownership/scope acceptance. The original saved conversation is retained. Search
result recipes are still not automatically inserted into the calculation catalog.
This release unifies navigation and context, not the data qualification of all
518,817 recipes or an unrestricted single-chat agent.

Full regression: **405 tests passed in 96.040 s**, including ten Streamlit
interaction flows and five routing tests. The ten UI flows also passed after
strengthening the navigation-label assertion. Full-index local
AppTest returned five real hybrid results in 2.422396 s, then switched to planning
and back with no repeat retrieval or cloud model call. The 35 saved-plan baseline
files and the active catalog/prep files were unchanged. No live test page/server
was opened for these checks. Formal relevance and manual usability review remain
separate work.


## Revised M4 registered end-to-end acceptance — 2026-12-01

`config/acceptance/product-m4.json` maps six acceptance groups to 18 existing
regression cases: confirmation, inventory additions, component swaps, integrated
discovery/handoff, cached-source and unsupported queries, and recovery/consent.
These tests use explicit fixtures. A separate AppTest journey copies the actual
active catalog into a temporary project and uses the full corpus index read-only.
It validates the complete user sequence, not only individually successful buttons:

1. Ordinary chicken/broccoli/pasta language opens confirmation, without inventing weights.
2. Confirming the food profiles and weights once produces three lunches locally.
3. Explicitly adding 200 g of raw edible farmed Atlantic salmon and requesting use
   incorporates salmon without losing earlier stock or repeating the same question.
4. Replacing only a staple preserves the main, side, all other days and inventory.
5. A saved-plan protein question returns existing numbers without a model call.
6. Full-index discovery then return leaves the measured menu/session bytes intact.
7. Reloading the session restores the exact plan without re-asking food identity.

The journey independently recomputes ingredient-input nutrients and required,
reserved and purchase amounts after generation/addition/swap. It also checks that
preexisting production catalog, session and saved-plan files remain byte-identical.
Temporary test sessions are removed after completion; no live server or preview is
started. The original user plans are never used as test output locations.

Recorded results: **18 registered checks passed; all seven journey steps passed**
with explicit parser fixtures, and again with **three real Gemini parser requests**.
The live requests reported 8,814 + 9,299 + 9,333 = 27,446 total tokens. This is one
authored development journey, not a natural-language accuracy percentage, price
estimate, held-out evaluation, manual UX sign-off or kitchen validation. No new
production defect was reproduced in this particular sequence. Other wording and
mixed-goal requests remain separate acceptance/evaluation work.

```sh
# Default: no paid requests; parser fixtures plus real-catalog/index UI journey.
.venv-langgraph/bin/python scripts/evaluate_product_acceptance.py
# Explicit live development run: at most 3 real parser requests, no auto retry.
.venv-langgraph/bin/python scripts/evaluate_product_acceptance.py --live-model
```

Reports are generated under `data/processed/retrieval-v1/product-acceptance-*`.
Live evidence: `product-acceptance-20261202T055727Z/report.json`.
The historical `evaluate_m4_acceptance.py` remains a five-day-prep acceptance runner;
its old M4 numbering does not refer to this revised product-integration milestone.
