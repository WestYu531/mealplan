# M4: frozen native evaluation and isolated reproduction

Follow-up: [M4 remediation](self-hosted-model-m4-remediation.md) describes the later implementation and tests. The first-pass findings below remain unchanged as historical evidence.

M3 was uploaded separately to West as
[`2cf2865294de652ce085304e402fb1c068e9ee94`](https://github.com/WestYu531/mealplan/commit/2cf2865294de652ce085304e402fb1c068e9ee94).
M4 evaluates that production implementation without tuning it on the first-pass
responses. **Evaluation and reproduction ran successfully, but the first-pass
quality gate is not met.** M4 must not be presented as a submission-readiness pass.

## What “independent” means here

`config/evaluation/native-m4-v1.json` supplies new cases not used in the M2/M3
prompt-development runs. Slot expectations, source evidence, field-level gold
passage IDs, production/evaluator hashes and dataset identity were frozen before
the first native inference. Raw first outputs, errors and refusals remain in the
denominator; there are no automatic retries, paid judging calls or production
changes during the experiment.

These are **coding-assistant-authored held-out-from-tuning development checks**,
with automatic source-field/slot labels. They are not independent human semantic
gold. The 15 answerable questions test exact source-field/step selection and
saved-lunch nutrient selection, not general open-ended recipe explanation or
medical accuracy. A separate blinded 19-question review pack has blank labels;
no human scores or reviewer agreement are claimed. Dataset, source recipes and
some application contexts overlap prior work even though the questions are new.

An incomplete registration attempt found a source with only one recorded method
step; it produced no model outputs and was preserved. Final registration chooses
step two where available, otherwise step one. A recorded pre-inference amendment
adds only onion/onions and mushroom/mushrooms label equivalences. All final
expectations and evaluator hashes were fixed before inference. The initial and
final manifests and amendment remain in the receipt folder.

## First-pass native results

| Task | Passed / denominator | Rate | Wilson 95% interval |
|---|---:|---:|---:|
| Ordinary + five-day intent slots | 16 / 22 | 72.7% | 51.8–86.8% |
| Answerable evidence-field questions | 15 / 15 | 100% | 79.6–100% |
| Unsupported-question abstention | 4 / 4 | 100% | 51.0–100% |
| Exact citation/provenance association | 19 / 19 | 100% | Structural check, not semantic accuracy |
| Parser/question input-state unchanged | 41 / 41 | 100% | Read-only evaluation input check |

The native model is pinned Qwen3-8B Q4_K_M, served locally by Ollama 0.40.21.
Median case time was **4.188 seconds**, nearest-rank P95 **8.775 seconds**, maximum
**18.550 seconds**. These include application work and local inference where used;
first load, cache reuse and concurrent retrieval/data-rebuild load are not
controlled away. This is one Mac/session, not a public endpoint SLA, GPU benchmark
or multiuser capacity estimate.

Cached compilation replay reproduced every available first output exactly with
zero new generations. A replay reproduces existing outcomes, including failures;
it is not a new independent measurement or an improvement in accuracy.

Project goals were frozen at 90% intent and answerable-selection pass rates,
95% unsupported abstention, 100% citation integrity/input preservation and P95
under 30 seconds. These are project goals, **not instructor requirements**. The
intent goal failed. Small-sample perfect point estimates do not establish those
population accuracy levels.

## Retrieval comparison

Twenty new queries include 18 ranking questions, one expected-empty control and
one unsupported source-time control. The four methods ran against the same
100,000-record release. Grades measure predeclared concepts in original source
titles/ingredient lines, with a whole-corpus ideal for nDCG; they do not measure
human relevance, cuisine, taste, nutritional adequacy or allergen safety.

| Method | Full-concept P@5 | nDCG@5 | Median application seconds | Controls passed |
|---|---:|---:|---:|---:|
| Ingredient overlap | 82.2% | 0.898 | 1.357 | 1 / 2 |
| BM25 | 82.2% | 0.898 | 0.731 | 1 / 2 |
| Static Potion vectors | 80.0% | 0.857 | 1.674 | 1 / 2 |
| Equal-RRF hybrid | 82.2% | 0.898 | 1.668 | 1 / 2 |

For the three 82.2% methods, the query-bootstrap 95% interval is 66.7–94.4%; for
static vectors it is 63.3–93.3%. Paired comparisons are in the JSON report. This
suite does not show a benefit from replacing the BM25 default with hybrid.
Existing source-condition screening affects all methods; this is an application
comparison, not a pure embedding-model benchmark. Older Gemini evaluation numbers
used different questions and must not be described as a paired native/Gemini test.

The no-match control returned five results for every method. For BM25/ingredient
search, reviewed supplementation admits rows with zero query-token overlap.
For static nearest-neighbor retrieval, top results exist without a calibrated
relevance/abstention threshold. These are related product symptoms with different
mechanisms; adding an arbitrary dense-similarity cutoff on this one control would
not establish a general rejection policy. The unsupported-time control passed.
Ranking means exclude the controls, which are reported separately rather than
hidden in a high P@5 score.

## Failure analysis and next acceptance work

| Case | Actual first response | Interpretation / next action |
|---|---|---|
| N08 daily energy scope | Correctly emits numeric energy with `target_scope=per_day`; no unsupported-text entry | Strict expected-field mismatch. The current contract explicitly represents daily scope; do not change the first score or claim unsafe per-lunch conversion. Test business-level daily-scope rejection/clarification separately. |
| N09 “leave out onions and garlic” | Stores unsupported conditions instead of structured exclusions | Expand supported paraphrases in schema exposure and test exclusion retention. This blocks usability rather than establishing an allergy-safety failure. |
| N10 “at least one lunch needs to use…” | Required-food edit absent | Priority defect: expose and preserve inclusion requirements across paraphrases. |
| N15 “only fish for the mains” | Emits a swap-group field instead of the whole-menu protein filter | Distinguish a global restriction from a single-day replacement, then test resulting menus. |
| T05 chilled commute + office fridge | Microwave/thermometer retained; cold-chain field missing | Add paraphrase coverage while requiring explicit evidence for the full cold chain; do not infer safety agreement from a freezer. |
| T06 “five distinct main dishes” | Repetition field absent | Support distinct/unique-main wording without filling unrelated dates or equipment. |
| V19 no match | Five unrelated candidates returned | Stop zero-overlap reviewed filler for lexical search; design and evaluate a separate confidence/abstention policy for semantic search. |

Production was not edited to make this first suite pass. Repairs should keep these
cases as development regressions, then use a newly frozen wording suite for an
honest post-fix measurement. The original 16/22 and failed controls remain part
of the report; do not replace them with same-set retest results.

## Isolated reproduction results

A fresh Python 3.12 venv was actually created and installed from
`requirements-langgraph-lock.txt`; `pip check` passed and every pinned distribution
matched. Installation logs distinguish downloaded packages from pip wheel cache.
The runner received this newly prepared venv rather than reinstalling it.

In a separate source/config workspace with no `.env`, credentials or user sessions:

1. Extract and checksum-verify the shared recipe and runtime-support packages.
2. Verify the cached pinned original RecipeNLG CSV SHA-256.
3. Rebuild all **100,000 recipes** from raw text and frozen annotation/USDA tables.
   The resulting gzip is byte-identical: `bdf3e988c5a965e4627c10a692121cda53b7d04cc492a68a048af5c2a0904a10`.
4. Rebuild SQLite from the release: **100,000 recipes**, **626,322 runtime ingredient
   rows**. Sorted recipe payloads match the installed DB exactly. Logical equality
   is checked independently of SQLite physical page layout/version.
5. Run **591 original production regression tests**, all passed, in the fresh env.
   Four later M4 scorer tests passed separately; they are not included in 591.
6. Verify the pinned native endpoint and complete two real Streamlit RAG journeys
   using the fresh app environment; saved plan/session bytes remain unchanged.
7. In another fresh locked retrieval venv, verify cached Potion model/tokenizer
   hashes, rebuild the vectors and ID order **byte-identically**, and exercise all
   four retrieval worker methods from the fresh app environment.

This is **same-machine isolated reproduction using verified local data/model
caches and the existing pinned local inference service**. It is not a new-machine
installation, fresh 5 GB model download or GCP deployment. No VM operation or paid
model API call occurred. Original data, indexes and real saved sessions were not
used as output destinations.

## Commands and receipts

Keep the pinned Ollama service running for live native evaluation/UI stages:

```bash
.venv-langgraph/bin/python scripts/serve_local_model.py
```

Use a new evidence directory for registration; subsequent stages verify the frozen
case, source, prompt, data and evaluator hashes. Native stage resumes cached first
responses without retrying them.

```bash
.venv-langgraph/bin/python scripts/evaluate_native_m4.py --stage register --output-dir data/processed/my-native-m4
.venv-langgraph/bin/python scripts/evaluate_native_m4.py --stage retrieval --output-dir data/processed/my-native-m4
.venv-langgraph/bin/python scripts/evaluate_native_m4.py --stage native --output-dir data/processed/my-native-m4
.venv-langgraph/bin/python scripts/evaluate_native_m4.py --stage replay --output-dir data/processed/my-native-m4
.venv-langgraph/bin/python scripts/evaluate_native_m4.py --stage report --output-dir data/processed/my-native-m4
```

Teacher/core reproduction, with both shared packages and the pinned raw CSV already
available as documented by the release. Default creates and installs a fresh venv:

```bash
python3.12 scripts/reproduce_native_runtime.py --output-dir data/processed/my-native-reproduction
python3.12 scripts/reproduce_semantic_runtime.py \
  --workspace data/processed/my-native-reproduction/workspace \
  --output-dir data/processed/my-semantic-reproduction
```

The optional `--prepared-venv` accepts an externally prepared environment; receipts
say it was reused and verify lock versions. The optional semantic runner accepts
`--app-python` when that prepared app venv is outside the default reproduction
folder. Optional `--skip-raw-rebuild` is a faster smoke test and **must not** be
reported as a raw-to-release reproduction.

Local evidence under `data/processed/self-hosted-m4/`:

- `first-pass-v1/`: frozen suite/gold/manifests, 41 first responses, exact replay,
  retrieval comparison, metrics and readable report.
- `clean-reproduction/install.log`: actual fresh app dependency installation.
- `reproduction-v1/`: isolated workspace, raw reconstruction, database comparison,
  clean-env test logs and real native UI evidence.
- `semantic-reproduction-v1/`: fresh semantic dependency installation, index hashes
  and four-method worker check.
- `blinded-grounding-review/`: readable HTML and blank reviewer CSV; private case
  key is separate. No human labels have been filled by the coding assistant.

Generated datasets, environments, cached model answers and reviewer bundles are
not application source and are excluded from GitHub. M5 external access, GCP
hosting/new-host checks and final PDF/contributions/demo materials remain separate.
