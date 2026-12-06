# Self-hosted runtime migration — M2

M2 selects the pinned local Qwen3-8B/Ollama service in all application model
entry points. It preserves the existing LangGraph orchestration, planning,
Decimal nutrient/stock arithmetic, data/index versions and saved-session formats.
This is runtime provider migration, not the final grounded-answer RAG milestone.

M1 was uploaded separately to West at
`b01f89f8d8170a394fff160019a2f2f3e2a6cb99` before any M2 edits. The M1 checkpoint
remains available independently of this migration.

## Run locally

The validated host is the existing Apple Silicon Mac / Python 3.12 environment.
No GCP VM, GPU quota change, Google login or inference API key is needed here.
First-time runtime/model installation is described in
[M1](self-hosted-model-m1.md). Recipe data still comes from the existing frozen
data/support packages; model assets and generated sessions are not GitHub files.

Keep the existing `.env` private. Update only the runtime keys:

```dotenv
LLM_PROVIDER=ollama
LLM_MODEL=mealplan-qwen3-8b-m1
```

Terminal 1, from the project directory:

```bash
.venv-langgraph/bin/python scripts/serve_local_model.py
```

Terminal 2:

```bash
# Version/model/digest check; does not generate tokens.
.venv-langgraph/bin/python scripts/check_local_model.py
# Optional real local generation check.
.venv-langgraph/bin/python scripts/check_local_model.py --generate
# Start the existing frontend.
.venv-langgraph/bin/python scripts/start_web.py --workflow langgraph
```

Open `http://127.0.0.1:8501`. Stop the frontend and model terminals with Ctrl-C
when finished. Starting the frontend alone does not start/download a model;
buttons/forms that do not need language parsing remain local code operations.

## Provider and contracts

- `model_provider.py` is the application factory. It accepts only `ollama`, checks
  the pinned alias, and provides ordinary and preparation parsers. Unknown or
  cloud providers fail explicitly; they never fall back to Gemini.
- The original `app.py` chat, Western chat and five-day preparation UI all use
  this factory. Discovery itself uses existing local retrieval; routing into it
  does not require a managed model. UI copy now describes the local service.
- `config/local-runtime.json` chooses 8,192 context tokens, at most 2,048 generated
  tokens, 90-second request timeout, no thinking and no retry/fallback. It inherits
  the frozen M1 runtime/model/quantization identity. The endpoint remains loopback
  `127.0.0.1:11435`; no external inference URL is accepted.
- Historical Gemini adapter definitions and explicitly named historical evaluation
  tools remain for old experiment records. They are not selected by the app and
  are not a recovery path. Old Gemini accuracy/billing reports remain historical.

The ordinary parser retains the bounded core edit protocol qualified in M1 and
adds optional controls. Only fields plausibly relevant to the current request are
exposed. Inactive/unknown returned keys are rejected independently of the model's
JSON-schema decoder. Full existing top-level and quantity contracts remain
representable, including exclusions, inclusion, source-form clarification,
target units/scope, whole-menu controls and separate main/staple/side swaps.

Python supplies neutral values for omitted edits and runs the original validators.
The model does not generate menu ingredients/quantities, nutrient sums, stock
subtraction, database queries or output paths. Stock additions preserve other
stock; a one-day swap does not become a whole-menu protein filter. Old numeric
stock/target values and personal profile data are not supplied as structured
model context; pending question text can still include an earlier value needed
to understand a clarification.

Preparation parsing scopes schedule/equipment/storage and quantity fields
separately. Pure quantity edits use the same local extraction route as ordinary
planning, selected before inference. Each user turn performs at most one local
model generation; this is not a retry after a failed call. The existing atomic
session/plan publication remains unchanged.

## Literal grounding and failure behavior

Model format validity did not prevent semantic errors in early development:
invented staple changes, food qualifiers dropped, old values replayed, and
unasked preparation confirmations. Failed receipts were preserved.

The runtime therefore also uses narrow, explicit code operations:

- Complete standalone commands to clear numeric targets, select dish-only mode,
  correct a pending unit, or resolve a literally named pending food can be applied
  without an LLM. These shortcuts reject mixed extra clauses rather than consume
  just their first part.
- Explicit component destinations bind to the actual option title/ID instead of
  a model example/default. Main, staple and side roles and explicit day scope stay
  separate. A simple unmatched name remains unresolved for server clarification.
- Source-stated food qualifiers and explicit optional/mandatory new-stock decisions
  are retained from the user's current mass-qualified food phrase. No missing
  grams, species, cut or farming specification is estimated. Source form moves
  into its own field; identity qualifiers remain in the food name.
- Asserted ISO preparation dates/time ranges and explicit strategy/repetition
  phrases can supplement model edits. Invalid/conflicting windows fail; an end
  time or overnight rollover is never guessed. Supplemented fields are recorded
  in usage metadata separately from model predictions.
- Invalid JSON, conflicts, inactive fields, nonnumeric amounts, truncation,
  unavailable service or a model/version mismatch preserve the previous plan.
  Unrecognized natural-language wording can still require rephrasing/confirmation;
  schema validation does not prove every requested meaning was extracted.

None of these rules changes a recipe, nutrient profile or stored raw dataset.

## Acceptance and its limits

Evidence lives under `data/processed/self-hosted-m2/` and is excluded from GitHub.
The test scripts/contracts and this report are the reproducible code deliverables.

| Check | Evidence/result |
| --- | --- |
| Initial extended live development | `development-first/`; failed cases retained |
| Request-scoped development | `scoped-second/`; failed cases retained |
| Later full live development | `final-development/`: 36/37 hybrid interpretation checks; one incorrect preparation component destination remained |
| Component correction | `component-fix.json`: actual current factory binds Thursday's requested potato to ST03 without a model guess |
| Final same-set adapter replay | `release-cached-replay/`: 37/37 using cached model responses plus current literal controls; **not 37 new live calls or independent accuracy** |
| Actual Streamlit/AppTest journey | `workflow-second/ui-journey.json`: seven stages passed with two real local generations; component binding was model-free |
| Five-day operations and outage recovery | `workflow-second/prep-and-recovery.json`: actual local-model view/repetition edits and real connection-refusal checks for both workflows passed |
| Local connection/identity/generation | `connection-final.json`: pinned runtime, model digest and real generation passed |
| Complete code regression | `regression-release.log`: **581 tests passed** |
| Existing data/session preservation | `preservation.json`: **53 protected files unchanged**, including the runtime DB and immutable legacy implementation |

The UI journey starts with ordinary food language, confirms exact weights once,
generates a three-day plan, adds an explicitly described food and requires its
use, changes only one added staple, asks a read-only nutrition question, searches
the full local corpus, and reloads the exact saved menu. Menu nutrition and stock/
shopping quantities are independently re-summed using Decimal. Five-day plans
also pass the existing preparation-plan validator.

The outage checks use an unavailable loopback port and confirm exactly one
network attempt, no fallback, unchanged in-memory state and byte-identical saved
sessions. Real user sessions are never used for these generated workflows;
indexes are opened read-only from isolated project roots.

All cases/labels were authored by the coding assistant. Some wording is reused
from M1 and later rounds are development regression. Literal-rule supplements
are part of end-to-end behavior, not evidence of raw-model correctness. These
results must not be presented as 100% held-out model accuracy. Full independent
native-model extraction/grounding/latency evaluation belongs to M4.

To reproduce development checks, use new output directories:

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_local_runtime.py \
  --output-dir data/processed/my-m2-development
.venv-langgraph/bin/python scripts/evaluate_local_workflows.py \
  --output-dir data/processed/my-m2-workflows
```

Keep the pinned model service running for the two live scripts. They generate
only local plans, not cloud API charges. First-load latency differs from warmed
requests; no multiuser latency/SLA claim is made.

## Next milestones

M3 must pass retrieved recipe passages and tool-computed facts to the local model
for grounded answers, validating server-owned clickable article **and passage**
citations. Existing original-source displays alone are not that complete chain.
M4 then evaluates the native model with fresh labels and reproduces the final
environment. M5 covers budgeted GCP self-hosting, external access and final report/
system diagram/contribution artifacts. No GCP operation occurred during M2.
