# Revised M3.1 — full-corpus lexical retrieval baselines

Current addendum: real full-corpus dense and hybrid retrieval are now available; see
[revised M3.2–M3.3](corpus-semantic-retrieval-v1.md). This document retains the original
M3.1 lexical-baseline scope and observations.

## Implemented scope

The new index contains **518,817 retained Food.com records**, with **304,693**
heuristic lunch candidates and **4,002,526** canonical ingredient-to-recipe links.
It is independent of the older ingredient-only index and the live 50-recipe
calculation catalog. Its source is the final revised-M2 run
`data/processed/corpus-v2/20261202T042149926430Z/`.

Two lexical baselines share the same corpus and filters:

- `bm25`: SQLite FTS5 weighted lexical retrieval over title, declared ingredient
  strings, tags, description and original methods. The configured weights are
  6, 4, 1, 1 and 0.5. English Porter stemming is applied. Query tokens are combined
  by OR, so partial matches remain candidates.
- `ingredients`: exact explicit-alias ingredient matching, ordered by matched
  ingredient-type count, then fewer missing types, then stable source ID. It does
  not interpret free text or substitute broth for breast or cooked for raw rice.

The implementation follows the primary [SQLite FTS5 documentation](https://www.sqlite.org/fts5.html)
for weighted BM25, external-content indexing and the external-content consistency
check. FTS5 BM25 scores are ordered from lower to higher; they are not probabilities
or comparable quality scores across methods. This is **not semantic retrieval**;
no embedding model, vector index or semantic-hybrid result is claimed.

## Rebuild

Use the project's existing graph environment; no new package or model key is needed:

```sh
.venv-langgraph/bin/python scripts/build_corpus_index.py \
  --corpus data/processed/corpus-v2/<completed-M2-run>
```

The default index is `indexes/corpus-v1/lexical.sqlite`; the build report is
`lexical.build.json`. Existing paths are rejected. To retain a previous release,
pass a new `--index indexes/corpus-v1/<new-name>.sqlite`. The index is generated
local data and must stay out of Git.

The build checks clean/provenance/analysis files against the M2 manifest, binds
unambiguous author metadata to each source ID/title, stores the policy and exact
aliases, and verifies both SQLite and the FTS external-content index. Input
changes or bad attribution fail the build. Publication uses a same-filesystem
hard link that refuses a concurrently created destination; old indexes are never
replaced. Queries open the published index read-only.

The recorded build took 71.391 seconds and produced a 1,794,961,408-byte index on
this machine. These are observations, not hardware-independent performance claims.

## Search

Natural keyword query, inventory annotation and reported-time filtering:

```sh
.venv-langgraph/bin/python scripts/search_corpus.py \
  --query 'chicken broccoli' \
  --ingredient 'chicken breast' --ingredient broccoli \
  --max-minutes 30 --top-k 5
```

For mandatory inclusion of both exact canonical ingredient names:

```sh
.venv-langgraph/bin/python scripts/search_corpus.py \
  --query 'chicken broccoli' \
  --ingredient 'chicken breast' --ingredient broccoli \
  --require 'chicken breast' --require broccoli --exclude peanut
```

Compare with the exact-ingredient baseline:

```sh
.venv-langgraph/bin/python scripts/search_corpus.py --method ingredients \
  --ingredient 'chicken breast' --ingredient broccoli --max-minutes 30
```

Repeated `--ingredient` options support declared Chinese aliases such as 鸡胸肉
and 西兰花. This is not general Chinese translation or an LLM intent parser.
Use `--json` for methods, provenance, quality flags, scores and filter metadata.
Default scope is lunch candidates; `--all-recipes` includes the other retained
records. `--category` is an exact original category, not an inferred cuisine.

Required ingredients are exact canonical source strings. Excluded terms are
conservative phrase/stem matches over the entire indexed source text, including
methods; they may over-exclude text such as "peanut-free" and do not establish
allergy/cross-contact safety. Reported-time filtering accepts only positive known
source times; it does not verify actual cooking time. No filter is silently relaxed.

## Data and capability boundaries

Results retain title, ingredients, original steps, author ID/name, source publication
date, source URL status and quality flags. Links are constructed, not individually
checked. Every result remains `retrieval_only`, with `precise_calculation_ready`,
`nutrition_verified`, `ingredient_quantities_verified` and `meal_prep_reviewed`
all false. Source nutrient values and unpaired quantity arrays are not returned as
calculated estimates. No record inherits qualification from the audited catalog.

A real development example demonstrates the baseline's limits: the third BM25
result for `chicken broccoli` was `foodcom:107891`, a soup whose listed ingredients
include chicken bouillon and frozen broccoli, not an exact canonical chicken-breast
match. Title similarity is not inventory satisfaction. An explicit breast/broccoli
requirement excludes that record; ingredient-aware reranking and independent
relevance annotation are still needed. A top result (`foodcom:508586`) has sparse
source ingredient data and mismatch flags: retrieval does not repair its recipe.
These observations are development diagnostics, not source-validity verdicts.

## Development validation

```sh
.venv-langgraph/bin/python -m unittest discover -s tests -p test_corpus_retrieval.py -v
.venv-langgraph/bin/python -m unittest discover -s tests -p test_retrieval.py -v
.venv-langgraph/bin/python scripts/check_corpus_retrieval.py
```

Eight new regressions and nine old ingredient-retrieval regressions passed. They
cover attribution/capability retention, canonical identity, identical lunch filters,
required ingredients, exclusions in methods, unknown/zero times, literal query
syntax, bad parameters and manifest rejection without replacing old indexes.

Fourteen authored development queries ran against both methods (**28 method
runs**) and passed the mechanical/source/filter checks. Each ordinary query returned
five candidates; the impossible required-food query returned none in both methods.
No independent relevance labels exist. Rank-set overlap is diagnostic, not relevance
accuracy, Recall@k, NDCG or evidence that one method is superior.

Observed one-pass query timings (14 per method, mixed cache state):

| Method | Median | Maximum |
|---|---:|---:|
| BM25 | 0.123068 s | 0.206699 s |
| Ingredient matching | 0.0519375 s | 0.308506 s |

These local observations exclude network/LLM work and are not a load or production
latency benchmark. Reports and a pooled, **unreviewed** judgment template are in
`data/processed/retrieval-v1/20261202T043719370724Z/`.

## Remaining M3 work

1. Select an embedding model/runtime, define structured recipe text and truncation,
   bind model revision and corpus hashes, and build the actual semantic index.
2. Implement semantic retrieval with the same eligibility filters; compare candidate
   sets under the same corpus and query conditions.
3. Fuse lexical/semantic ranks, inspect relevance and source-data failure cases,
   and retain a reproducible comparison interface. Do not call two lexical methods
   a semantic-hybrid system.
4. Collect separate development judgments; reserve new independent query wording and
   relevance annotation for revised M6. Do not tune and score on one unchanged set.

The command-line baseline is ready; the product UI still uses the existing planner.
Integration into the chat belongs to revised M4. No Google quota, VM, browser preview
or existing user-plan writes were used by this milestone.
