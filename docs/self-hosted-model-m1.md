# Self-hosted model migration — M1

Historical checkpoint: the app/provider status below describes the M1 commit.
The later [M2 migration](self-hosted-model-m2.md) selects the local model in the app.

This is M1 of the new **self-hosted model migration** roadmap, not the earlier
recipe-data M1. It validates a project-local inference service before production
provider migration. The ordinary Streamlit application still uses its existing
provider until M2; starting this service alone does not switch the application.

## Pinned runtime

| Setting | Value |
| --- | --- |
| Model | Qwen3-8B, GGUF Q4_K_M, approximately 5.23 GB of model assets |
| Local alias | `mealplan-qwen3-8b-m1` |
| Model manifest digest | `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41` |
| Runtime | Ollama 0.40.21, official macOS universal release |
| Endpoint | `http://127.0.0.1:11435` |
| Full-contract stress budget | 16,384 context tokens; maximum 4,096 output tokens |
| Qualified compact-probe budget | 4,096 context tokens; maximum 1,024 output tokens |
| Concurrency | One request and one loaded model |
| Inference | Local Metal; thinking disabled; no cloud fallback or retries |
| Memory settings | Flash attention, q8_0 KV cache, two-minute idle unload |

The model's weights/license/template/parameters/config are frozen in
`config/models/qwen3-8b-m1.manifest.json`. The installer verifies its digest and
every referenced blob's size and SHA-256. It fetches content-addressed blobs from
the official registry rather than relying on a mutable tag. If a registry asset
is unavailable, it fails explicitly; there is no silent version substitution.

The runtime archive is fetched from a versioned official release and checked
against `config/local-model-m1.json`. Installation stages a new directory instead
of truncating a running signed macOS executable. No Homebrew, Xcode license
acceptance, administrator access, or system PATH edit is needed.

## Reproduce on this Mac

Use Python 3.12+; the existing project `.venv-langgraph` is sufficient. Installation
needs internet for official runtime/model downloads. Inference is loopback-only
and does not require Google credentials or an Ollama cloud account.

From the project directory:

```bash
# Install the pinned runtime (safe to repeat).
.venv-langgraph/bin/python scripts/setup_local_model.py --runtime-only

# Terminal 1: keep this server running; Ctrl-C stops it.
.venv-langgraph/bin/python scripts/serve_local_model.py
```

In a second terminal, from the same directory:

```bash
# First setup downloads about 5.23 GB. Repeats verify cached blobs.
.venv-langgraph/bin/python scripts/setup_local_model.py

# A new output directory is required; no first outputs are overwritten.
.venv-langgraph/bin/python scripts/evaluate_local_intent_probe.py \
  --output-dir data/processed/local-model-m1/my-local-check
```

For the separate full-contract and original-passage stress suite:

```bash
.venv-langgraph/bin/python scripts/evaluate_local_model_m1.py \
  --local-output-discipline --isolated-latest-turn \
  --output-dir data/processed/local-model-m1/my-contract-stress
```

The full-contract stress suite needs the existing recipe runtime/support data packages:
it reads the 100k SQLite index, food registry and original recipe steps. It does
not rebuild, annotate or mutate that data. Model installation itself does not
need the recipe data packages.

Runtime and model files are under `data/models/ollama-runtime/` and
`data/models/ollama/`. Evidence is under `data/processed/local-model-m1/`; these
large/generated files are excluded from GitHub. The small frozen configuration,
manifest, scripts, prompts and tests are source-controlled deliverables.

## Scope and acceptance evidence

The frozen smoke contract is `config/evaluation/local-model-m1.json`: eight full
intent-schema cases, one preparation-schema case, and two answers from original
recipe passages, including abstention when storage evidence is absent. Requests,
first outputs, errors, durations and model residency are preserved separately.
These are assistant-authored smoke checks, not independent human accuracy labels.

The first pass uses the existing prompts unchanged. A separately recorded
development calibration adds explicit neutral-field templates. Calibration also
checks unintended quantity edits, copied dates, invented input forms and unasked
preparation confirmations. First-pass failures are never overwritten or excluded.
The recipe-answer checks verify real passage IDs and exact supporting quotes;
they do not establish all-answer factual accuracy or production citation support.

The compact capability probe itself does not need recipe data: it verifies
extraction and compilation into the existing intent validator, with no tool
dispatch, user-session mutation, or food identity guessing.

## Measured result — 2026-12-05

The pinned model/service and the **bounded compact protocol** passed M1 capability
qualification. **Direct replacement of the existing Gemini parser is not qualified.**
The latter distinction matters: a valid JSON shape is not accurate partial-edit
semantics, and the ordinary app still uses its original provider.

| Evidence | Result | Interpretation |
| --- | --- | --- |
| Existing full prompt, first pass | 3/8 selected intent checks; 9/11 domain-valid outputs across intent/prep/grounding | Failed; even some selected-check passes contained extra unasked edits |
| Full prompt + neutral templates / isolated latest turn | Further failures retained in `calibration-v2/` and `calibration-v3/` | Failed; do not use this as a production replacement |
| Compact protocol, first pass | 3/8 development and 1/4 initially fresh checks | Failed; all first responses retained |
| Compact protocol with balanced examples | 8/8 development + 4/4 same-set regression checks | Development calibration, not fresh accuracy |
| Six newly worded checks, first inference after freezing | 6/6; all six compiled application intents validated | Small assistant-authored holdout; not independent human evaluation |
| Original-passage answers | 2/2 smoke checks, including absence of storage-lifetime evidence | Passage IDs and exact quotes validated; not full production citation coverage |

The compact protocol asks for a small edit description. Python then supplies
neutral application fields using `empty_intent`/`empty_quantity`, preserves numeric
units/scope, and runs the existing validator. Six balanced examples cover initial
stock, additional stock, food preference, removal, daily targets and main swaps.
No training/fine-tuning or dataset rewrite was performed.

The compact protocol is deliberately **an isolated M1 probe**, not a complete
provider: it does not yet cover every existing form/control, confirmation, compound
edit, side/staple replacement, saved-plan context, discovery request or preparation
operation. M2 must expand and qualify those before selecting it in the application.
In particular, an unsupported or ambiguous edit must not be silently dropped.

Measured on this Apple M3 Pro / 18 GiB Mac, one request at a time:

- Compact development/regression run: first request 12.519 s; median 3.704 s.
- Six new wording checks: first request 11.675 s; median 3.582 s.
- Ollama reported maximum model GPU allocation of 4,795,903,507 bytes (4.47 GiB)
  at the 4k compact context. This is not total system memory or a peak-RSS claim.
- The full original-contract cold request took 66.933 s. These are different
  prompt/output protocols; the speed difference is not a controlled model benchmark.
- First-request measurements include model reload. File caches may already be
  warm; these are not fresh-reboot cold-start measurements or multiuser latency.
- No paid API calls or GCP instance operations occurred.
- Full regression: **556 tests passed**. A separate real inference succeeded with
  Google credential/project variables removed and without importing the Google
  SDK. All 204 protected pre-existing source/config/data/session files matched
  their before-run hashes, including the original credential file and runtime DB.

The final combined local record is
`data/processed/local-model-m1/qualification-summary.json`. Runtime installation,
cached full-model blob verification, publication of the frozen manifest and a
fresh small-blob download were exercised here. A complete clean-machine rebuild
on another host remains part of M4; this is not a claim that every host setup has
already been reproduced.

Machine-readable evidence is under `data/processed/local-model-m1/`:
`compact-calibration-v3/summary.json`, `fresh-holdout/summary.json`,
the preserved failed experiments, request/output receipts and residency records.
The old `V01–V04` cases were first used in `compact-first-pass`; subsequent runs
using them are development regression regardless of the original `fresh_passed`
field name. Only `H01–H06` were unseen for the final protocol before their first
inference. No claim of 100% general application accuracy follows from 6/6.

An overly strict intermediate audit initially counted explicit “lunches” as an
invented meal type. The audit was corrected and covered by a unit test; intermediate
receipts were not rewritten, and their scores must not be compared as identical
metrics. The final compact run does not emit that optional field.

## Remaining milestones

1. **M1:** Qualify the pinned local runtime and model configuration; preserve
   failure, memory and latency evidence. No production switch in this milestone.
2. **M2:** Migrate all runtime LLM callers, including ordinary planning, five-day
   preparation and discovery as applicable. Keep local math/state validation;
   submission mode must not silently use Gemini. Test complete user operations.
   Current runtime call sites are `GeminiIntentParser` in `intent.py` and
   `PrepIntentParser` in `meal_prep_conversation.py`, selected by the ordinary-chat
   and preparation UIs respectively. Neither was switched in M1.
3. **M3:** Connect retrieved source passages and tool-computed facts to grounded
   local-model answers, with server-owned clickable article/passage citations.
4. **M4:** Run fresh extraction/grounding/citation/latency evaluation and isolated
   reproduction. Previous Gemini results do not qualify the local model.
5. **M5:** Self-host on GCP after GPU capacity and budget are agreed; test public
   access and finish the report, system diagram and contribution statements.

No GCP instance was started for M1. Existing offline preprocessing results are
retained; they are distinct from inference-time model-serving compliance.

## Primary references

- [Official model card](https://huggingface.co/Qwen/Qwen3-8B)
- [Ollama model/quantization listing](https://ollama.com/library/qwen3:8b)
- [Pinned runtime release](https://github.com/ollama/ollama/releases/tag/v0.40.21)
- [Structured output API](https://docs.ollama.com/capabilities/structured-outputs)
- [Chat API](https://docs.ollama.com/api/chat)
- [macOS support](https://docs.ollama.com/macos)
