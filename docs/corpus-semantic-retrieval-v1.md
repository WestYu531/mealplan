# Revised M3.2–M3.3 — local dense and hybrid retrieval

## Delivered engineering scope

The existing **518,817-record** lexical corpus now has a corresponding **256-D
float32 dense index**, with all source IDs preserved and **zero zero-vector
records**. The original lexical index and 50-recipe calculation catalog remain
unchanged. CLI retrieval supports `ingredients`, `bm25`, `semantic` and `hybrid`.
No webpage integration is included in this milestone.

The encoder is [MinishLab potion-base-8M](https://huggingface.co/minishlab/potion-base-8M),
revision `bf8b056651a2c21b8d2565580b8569da283cab23`, under its MIT model license.
It is a pretrained static embedding model distilled/trained from a sentence-model
family, used through [Model2Vec](https://github.com/MinishLab/model2vec). This is
learned dense retrieval, not lexical TF-IDF renamed as semantic search. It is also
**not a contextual transformer or a model trained on our recipe corpus**. Static
averaging does not reliably represent word order, negation, exact food identity or
nutritional suitability. Relevance improvement remains an empirical question.

The independent `.venv-retrieval` environment has a complete pinned dependency
snapshot in `requirements-semantic-lock.txt`. No package was added to the working
planning environment. Model weights/tokenizer/config/license-card evidence live
under ignored `indexes/corpus-v1/models/potion-base-8M/<revision>/`, with all six
artifact SHA-256 values pinned in `config/corpus_semantic_policy.json`. Loading
requires the recorded inference package versions and exact model artifacts.

## Document representation and exact search

One vector represents one original recipe, not a fabricated new dataset row:

1. Title and all declared canonical ingredient strings.
2. Original source category.
3. First 400 description characters.
4. First 800 method characters.
5. Final encoder cap of 384 tokens; L2 normalization.

Input order is stable source ID order. Arrays store vectors, source IDs, lunch
flags and valid-vector flags. The manifest binds them to the exact lexical-index
SHA-256, corpus fingerprints, aliases, lexical policy, model files and runtime.
Changed or mismatched releases fail; missing models do not silently fall back.

Similarity is an **exact cosine scan**, not an approximate-nearest-neighbour
index or a lexical shortlist reranked by vectors. Ranking considers all eligible
vectors. The common lunch-only population uses stored flags; more detailed filters
use the same SQL/alias validation helper as lexical retrieval. Filters apply before
selecting top-k. Equal-score ties are resolved by source ID. A zero/nonfinite query
embedding produces an explicit failure; no invented confidence is returned.

All methods share lunch, positive reported-time, exact canonical required-food,
source-category and conservative lexical exclusion conditions. Semantic similarity
cannot override them. Exclusions and input quantities remain subject to the source
quality boundaries documented in `corpus-retrieval-v1.md`; no allergen or freezer
certification is introduced.

## Hybrid ranking

Hybrid search applies **Reciprocal Rank Fusion** to up to 20 filtered BM25 and 20
filtered dense candidates:

`score(document) = sum(1 / (60 + source_rank))`

A document absent from a list receives no contribution from it. Raw negative
SQLite BM25 scores are not added to cosine similarities. Results retain each
contributing rank in `fusion_source_ranks`. This follows the rank-based formulation
in the primary [Microsoft RRF documentation](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking).
The choice of 20/60 is the first recorded project setting, not a tuned optimum or
proof of globally best ranking. There is no calibrated minimum relevance threshold;
dense retrieval can return nearest neighbours for weak or unrelated queries. Such
results must not automatically be treated as sufficient evidence for an answer.

## Reproduce

Build the M2 corpus and M3.1 lexical index first. Then, from the repository root:

```sh
python3 -m venv .venv-retrieval
.venv-retrieval/bin/python -m pip install -r requirements-semantic-lock.txt
.venv-retrieval/bin/python scripts/build_semantic_index.py --fetch-model
```

The only outbound work is fetching the explicitly pinned public model artifacts
when `--fetch-model` is used. The builder validates downloaded hashes, refuses an
existing semantic directory and publishes a staged completed release. Existing
model files must match; changed/missing source evidence is not substituted.
For a new release, use a fresh `--output-dir indexes/corpus-v1/<new-name>`.

Default vector directory: `indexes/corpus-v1/semantic-potion8m-v1/`.
The vector matrix occupies about 507 MiB; ID and eligibility arrays add about
5 MiB. No FAISS, Torch, GPU, Google key or paid embedding endpoint is needed.
The recorded post-model-load build phase took 4.042 s on this machine; it includes
encoding, array writing/validation and output hashing, but excludes initial model
loading and the initial lexical-file checksum. This is not a portable benchmark.

Queries:

```sh
.venv-retrieval/bin/python scripts/search_corpus.py --method semantic \
  --query 'chicken broccoli' --ingredient 'chicken breast' --ingredient broccoli

.venv-retrieval/bin/python scripts/search_corpus.py --method hybrid \
  --query 'chicken broccoli' \
  --ingredient 'chicken breast' --ingredient broccoli \
  --require 'chicken breast' --require broccoli --max-minutes 30
```

`--json` retains full methods, attribution, filter conditions and ranking metadata.
General Chinese translation is not part of the encoder. Declared Chinese ingredient
aliases work through explicit `--ingredient` inputs. The planning environment can
still run lexical commands; semantic/hybrid commands use `.venv-retrieval`.

## Actual-corpus development evidence

```sh
.venv-retrieval/bin/python scripts/compare_corpus_retrieval.py
```

The same 14 authored development inputs ran through all four methods (**56 runs**).
All common-food probes returned candidates; the impossible required-food probe
returned none in all four. Source/capability/constraint checks and RRF arithmetic
passed. The final report is
`data/processed/retrieval-v1/four-method-20261202T045802037434Z/report.md`.
`report.json` retains exact fingerprints and results. `manual-judgments.json` pools
candidate/query pairs with empty relevance grades; no manual grades are fabricated.

Six new dense/fusion unit checks passed; the eight new lexical and nine older
ingredient-index regressions also passed after shared-filter extraction. Dense
unit tests use synthetic vectors and small real SQL indexes without downloading
weights. The actual-corpus comparison uses the pinned real model and full vectors.

Observed one-pass query timings (14 per method, mixed cache effects):

| Method | Median | Maximum |
|---|---:|---:|
| Exact ingredient | 0.048355 s | 0.264035 s |
| BM25 | 0.119968 s | 0.202063 s |
| Dense cosine | 0.010177 s | 0.330084 s |
| Hybrid RRF | 0.186752 s | 0.459456 s |

Startup checksum/model-loading time is reported separately and excluded here.
Method order and cache state are uncontrolled in this smoke run. Do not report
these observations as a production latency guarantee or a fair speed benchmark.
Rank overlap is not accuracy. No Recall@k, NDCG, MRR, confidence interval or claim
that hybrid is better is justified without independent query relevance labels.

## Capability boundaries and remaining work

Raw results continue to carry `retrieval_only`, unverified quantities/nutrient
basis and unvisited constructed source links. All returned calculation/preparation
qualification flags remain false. The model does not repair missing ingredients,
make source websites accessible, infer cooking yields or validate adapted recipes.
The corpus includes non-Western recipes; a reliable Western-style preference filter
has not been established by adding vectors.

The engineering components of revised M3 are now available. Development judgment
and failure analysis remain needed before selecting a product default. Revised M6
must reserve separate queries/annotations for formal comparisons and uncertainty.
Revised M4 must route search versus precise planning, display these capability
boundaries, handle clarification and connect the selected retrieval flow to chat.
No preview server, VM or user-plan writes were used for this work.
