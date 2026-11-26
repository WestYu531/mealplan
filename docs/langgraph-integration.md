# LangGraph integration and rollback

## Scope

LangGraph 1.2.24 now orchestrates each conversation turn. Gemini is still called
through the existing Google Gen AI SDK 3.4.0; recipe selection, constraint checks,
Decimal math, ingredient clarification and quantity accounting reuse the tested
business functions. No free-running agent/tool-selection loop was introduced.

```mermaid
flowchart TD
    A[Validate request] --> B[Parse intent: at most one model call]
    B --> C{Planning mode}
    C -->|Western or quantity| D[Apply quantified edit]
    C -->|Legacy ingredient types| E[Apply type edit]
    D --> F[Validate result and plan constraints]
    E --> F
    F --> G{Confirmed menu changed?}
    G -->|Yes| H[Publish a fresh plan and save session]
    G -->|No| I[Save questions, feedback or view result]
```

The graph has explicit branches, validation and commit nodes. Each invocation
returns its `workflow_engine` and executed `workflow_trace` for local diagnostics
and evaluation; these implementation details are not added to the meal-plan UI.

## Start the graph app

The local integration was verified in **`.venv-langgraph`**, independently of the
original **`.venv`**. The original environment was not upgraded or replaced.
From the project directory:

```sh
python scripts/start_web.py --workflow langgraph
```

Open `http://127.0.0.1:8501`. Stop an existing server first, or use `--port 8502`
without stopping other work. The launcher selects the appropriate interpreter
and sets the workflow explicitly. It does not install packages or change `.env`.

On a fresh checkout, create the separate environment and install dependencies:

```sh
python3 -m venv .venv-langgraph
.venv-langgraph/bin/python -m pip install -r requirements-langgraph-lock.txt
```

The exact lock was tested with Python 3.12 on macOS arm64. Verify another OS or
architecture separately. `requirements-langgraph.txt` provides the existing UI
requirements plus a pinned LangGraph version; the lock records all tested runtime
versions. Data and Google ADC setup are still required as documented in README.
No additional model account or API key is needed for this orchestration change.

Windows uses `.venv-langgraph\Scripts\python.exe` for installation. The launcher
selects the Windows interpreter path automatically.

## Workflow selection

`MEALPLAN_WORKFLOW` supports:

| Setting | Behavior |
|---|---|
| `auto` (default) | Graph if LangGraph is installed in the current interpreter; otherwise the retained original service |
| `langgraph` | Require the graph runtime; fail before processing if it is unavailable |
| `legacy` | Use the retained original service, even in an environment with LangGraph |

Environment variables override `.env`. After changing a server's environment
selection, restart it. A running graph turn is **never** retried through the
original backend after a failure. That would risk duplicated model calls, stock
edits or persistence. Unknown backend names are rejected before any model call.

Inspect selection without calling Google or changing saved sessions:

```sh
.venv-langgraph/bin/python scripts/check_workflow.py
.venv-langgraph/bin/python scripts/check_workflow.py --mermaid
.venv/bin/python scripts/check_workflow.py
```

## Immediate rollback

Stop the graph server, then start the original environment and implementation:

```sh
python scripts/start_web.py --workflow legacy
```

Or use the old workflow inside the graph environment without uninstalling it:

```sh
MEALPLAN_WORKFLOW=legacy .venv-langgraph/bin/python -m streamlit run app.py
```

The original service is retained byte-for-byte in
`src/meal_agent/legacy_service.py`. The model, food catalogs, plan hashes and saved
session format are compatible across the two implementations. A conversation
paused on a question can continue after switching either direction. Old
ingredient-type sessions and archived catalog selection remain supported.

## Source and dependency baseline

The GitHub baseline is commit
[`850c806cbd6768ec49a71ff5d28bb83cb62a49be`](https://github.com/WestYu531/mealplan/tree/850c806cbd6768ec49a71ff5d28bb83cb62a49be).
The integration does not move or overwrite that commit.

A local source ZIP, source hashes and original package-version inventory were
recorded before editing under:

`data/processed/rollback/pre-langgraph-850c806/`

The source ZIP excludes actual `.env`, credentials, datasets and user sessions.
For complete source recovery, extract it into a **separate folder**, or check out
that GitHub commit in a separate clone. The current desktop directory is not a
Git checkout; do not assume `git reset` is applicable there. Keep data and ADC
credentials separately. The original `.venv` remains available for immediate
runtime rollback without restoring source files.

## Persistence and failure boundaries

This integration uses **existing atomic JSON sessions**, not a second memory
system. A request that needs clarification saves its pending slots, finishes the
graph, and the user's next message starts a new graph invocation with that saved
state. No runtime parser object or SQLite connection is serialized into a session;
they are passed through LangGraph invocation context.

Native LangGraph checkpointers, `interrupt()`/`Command(resume=...)`, mid-node crash
recovery and distributed exactly-once processing are **not** implemented in this
phase. There is no claim of mid-turn durable execution or concurrency control
across server processes. This avoids replaying previously applied inventory edits
while preserving the current session and rollback behavior.

The graph does not configure retries or enable external tracing. The provider
adapter retains its existing one-request configuration. Parser or calculation
failures leave the previous caller/session state intact. Plan validation runs
before publication. A session-write failure before atomic replacement removes
only the invocation's new generated menu files; existing menus/catalogs are not
removed. Normal filesystem atomic-write limits still apply.

## Verification

```sh
# Graph-specific parity, failure and rollback tests:
.venv-langgraph/bin/python -m unittest discover -s tests -p 'test_graph_workflow.py'
# Full suite on graph runtime:
MEALPLAN_WORKFLOW=langgraph .venv-langgraph/bin/python -m unittest discover -s tests
# Original environment and backend (graph-only tests skip if not installed):
MEALPLAN_WORKFLOW=legacy .venv/bin/python -m unittest discover -s tests
# Bounded paid-model smoke scenarios using temporary sessions:
.venv-langgraph/bin/python scripts/evaluate_western_chat.py --live --workflow langgraph
.venv-langgraph/bin/python scripts/evaluate_western_chat.py --live --language zh --workflow langgraph
```

Tests compare original and graph business results over 17 authored turns, including
identity resolution, stock additions, explicit inclusion, conflicting filters,
swaps, exclusions, time-cap withdrawal and viewing. Additional tests cover one
parse per turn, no fallback after failure, invalid tool results, failed persistence,
SQLite runtime context, and switching backends during a pending question.
These are functional development checks, not an independent NLP accuracy estimate.

Official references:
[Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api),
[persistence](https://docs.langchain.com/oss/python/langgraph/persistence).
