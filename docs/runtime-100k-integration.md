# 100k runtime integration

The frozen `mealplan-100k-v1` release now feeds the existing English lunch planner and recipe discovery. This reuses the LangGraph/Gemini intent interface, component composer, Decimal arithmetic, inventory allocation, shopping recalculation, saved-plan snapshots and teammate UI.

## Installed data and behavior

- **100,000** source recipes are in `indexes/planning-v1/recipes.sqlite`; original methods, ingredient text and citations remain available.
- **56,170** meet the runtime's project main-candidate screen (protein contribution and input-mass bounds). Other records remain searchable components. This is not a claim that every record is a complete Western lunch or appropriate for every target.
- **1,395** distinct runtime food profiles include the original pantry references and additional SR Legacy profiles. Prepared foods retain explicitly described cooked/canned/frozen reference forms. Their weights are not converted to raw weights.
- New lunch requests retrieve candidates from the full repository, then use bounded composition/search. Each required food gets its own retrieval opportunity before the candidate limit. Failure is reported as `search_limited`, not a proof that the entire repository is infeasible.
- BM25, ingredient overlap, pinned local Potion static vectors and hybrid RRF search the same 100k release. The older Food.com index remains intact for historical experiments.
- New menus archive the exact candidate catalog and record the source release checksum. Historical menus retain their original catalog. An incompatible data update blocks editing rather than mixing versions.
- Five-day prep **continues to use the separately reviewed 50-recipe catalog**, including its 22 eligible mains. The 100k corpus has not gained freezer/prep approval.

## Disclosed estimates

A source main's runtime base portion is an explicit project choice of approximately **400 kcal**, before any added staple or vegetable component. It is not an author's serving count, personalized intake recommendation or measured cooked-food nutrition. Displayed ingredients are scaled; original source methods remain original-batch text, with an explicit warning about times/yields.

A small explicit set of same-form USDA bridges connects source profiles to the established pantry profiles. Runtime nutrition is recalculated against the displayed references. Both USDA IDs and the frozen source-batch estimate are retained; results may differ from the frozen release's estimates. Source seasoning omissions, household-weight assumptions and model annotations retain their original provenance. Sodium and allergen safety are not established.

USDA's combined lamb/veal/game category is separated by species; veal belongs to the broad cattle/beef group, while game and unhandled shellfish are not silently promoted to lamb or finfish mains. There is no all-source, verified cooking-time field. Source discovery rejects a requested time cap explicitly.

## Reproduce locally

Obtain the separate research/education data packages from the project team, accept the source terms, verify their checksums and unpack `mealplan-100k-v1.tar.gz` under `data/delivery/`. Large data, indexes, personal sessions and credentials are excluded from GitHub. The runtime support package contains only the two reviewed component/prep catalogs, avoiding a dependency on re-fetching changing recipe pages.

```bash
python3.12 -m venv .venv-langgraph
.venv-langgraph/bin/python -m pip install -r requirements-langgraph-lock.txt
.venv-langgraph/bin/python scripts/runtime_support.py install \
  --file data/delivery/mealplan-runtime-support-v1.tar.gz
.venv-langgraph/bin/python scripts/build_planning_runtime.py
python scripts/start_web.py --workflow langgraph
```

Existing indexes are preserved: the builder refuses to overwrite them. With the runtime database installed, new lunch requests use it automatically; older saved plans still load their archived catalogs. Without it, the reviewed small-catalog demo remains available.

Optional semantic search uses the existing pinned Potion model and separate environment:

```bash
python3.12 -m venv .venv-retrieval
.venv-retrieval/bin/python -m pip install -r requirements-semantic-lock.txt
# Fetch only the pinned model, without rebuilding the older Food.com index.
.venv-retrieval/bin/python -c "import sys,json; from pathlib import Path; sys.path[:0]=['scripts','src']; from build_semantic_index import fetch_model; p=json.loads(Path('config/corpus_semantic_policy.json').read_text()); fetch_model(Path('indexes/corpus-v1/models/potion-base-8M')/p['model_revision'],p)"
.venv-retrieval/bin/python scripts/build_planning_vectors.py
```

The local static model uses no paid API. Its source representation is title, ingredient text and the first 1,200 method characters, subject to a 384-token cap; it is not a contextual model trained on this corpus. Semantic and hybrid methods require their matching index; failures do not silently fall back to another method.

The table/example/swap workflows operate locally. Natural-language parsing additionally requires the documented Google ADC/project configuration and may cost money. The initial integration acceptance used parser fixtures and **zero paid model calls**. The subsequent [Part 2 product acceptance](product-acceptance-part2.md) now verifies representative live Gemini workflows on this release; it records its separate, bounded cost.

## Acceptance

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_runtime_integration.py \
  --output data/processed/runtime-integration-acceptance-new.json
.venv-langgraph/bin/python scripts/verify_runtime_rebuild.py \
  --output data/processed/runtime-rebuild-new.json
.venv-langgraph/bin/python scripts/evaluate_product_acceptance.py --runtime-data \
  --output-dir data/processed/runtime-ui-acceptance-new
```

The integration runner compares all 100k adapted records with the frozen release, checks portion equations, sources and unchanged source text, verifies representative protein-target menus, main replacement, stock allocation, shopping totals, save/restore, explicit conflicts, four search methods, actual portions-form generation and restore, and the seven-step chat journey. It also generates and validates a five-lunch plan from the separately reviewed catalog. Generated acceptance artifacts remain outside version control.

These checks establish mechanical correctness and product wiring. Representative live workflows are covered by Part 2. Independent retrieval/intent evaluation, deployment/clean-machine verification and the final English course report remain separate submission work. They cannot be replaced by passing unit tests.

The frozen support archive SHA-256 is `e9ce647c2bad946df7d39820795e0727214823e9e69ebb95dadcccd2f3f36945`.
The installed runtime SQLite SHA-256 is `f27a5ceef3bb51267263f7f222facacd2737db668fa2e52b7bc66678af89e59e`.
An empty-directory rebuild using the frozen support and 100k packages produced this exact SQLite file byte for byte, without web requests or model calls. This verifies local data reconstruction, not installation on every operating system.

## Recorded local acceptance — 2026-12-03

- Full regression: **436 tests passed** (`data/processed/runtime-final-verified-regression.log`).
- Full integration: passed, **100,000 records audited**, 14 backend/search checks and seven continuous chat steps (`data/processed/runtime-integration-verified.json`).
- Portions-form generation, original-plan restore, clickable-source browser and five-day workspace: passed (`data/processed/runtime-final-form-browser.log`).
- Five-day planning: five lunches generated and validated from the separately reviewed catalog.
- Empty-directory rebuild: identical SQLite checksum (`data/processed/runtime-rebuild-check.json`).
- Original reviewed catalogs and formal release manifest unchanged; **zero new paid model calls**.

These are local development acceptance results. They do not establish independently labeled retrieval accuracy, current accessibility of every source URL or public-endpoint readiness. No server or GCP VM was started for this acceptance. Current integration changes have not been pushed to GitHub.
