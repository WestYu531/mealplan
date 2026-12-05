# MealPlan — Meal Planning and Meal Prep Agent

A four-person course project for CS 6120 Natural Language Processing.

The agent chats with the user about their ingredients, preferences, nutrition targets and schedule, retrieves real recipes, and builds an editable multi-day meal and prep plan.

> **Status:** data cleaning, ingredient retrieval, multi-day lunch plans, single-day swaps, shopping-list recalculation, natural-language chat and a local web app are done. Gemini parses requests; local tools build and edit the menu. Not deployed publicly.

The default catalog has **48 English Western recipes** (34 mains, 14 vegetable sides) plus 7 staple components, linked to 60 USDA foods. It supports 1–3 day lunches for one person, protein filters, portion and nutrition targets, inventory reservation, purchase grams, single-day swaps, save/restore and export. New plans pair a main, a staple and vegetables, and compute whole-meal nutrition. Older Chinese (40 recipes) and prototype (10 recipes) catalogs are kept, and old plans keep their original data version.

Recipes are sourced, labeled project adaptations, **not kitchen-tested or reviewed by a dietitian**. The UI is English; Chinese input is accepted.

## Quick start (English demo)

Rebuild local data after cloning. Put the Foundation Foods 2026-10 ZIP (see [data/README.md](data/README.md)) at `data/raw/diet-data-check/usda_sample.zip`, then:

```bash
source .venv/bin/activate
python -m pip install -r requirements-data.txt -r requirements-ui.txt
python scripts/download_sr_legacy.py          # skip if you already have the SR Legacy ZIP
python scripts/fetch_western_recipe_sources.py
python scripts/build_western_recipe_dataset.py
python scripts/check_western_data.py
python scripts/expand_recipe_catalog.py --fetch-sources --activate
python -m streamlit run app.py
```

Open `http://127.0.0.1:8501`. Try **Try a three-lunch example** in chat, or open **Portions and nutrition** → **Fill example inventory** → **Generate Western plan**. The form, swaps and shopping math run locally with no model calls or Google credentials; chat needs [Google Cloud setup](docs/google-cloud-setup.md) and may incur charges. Use `build_western_recipe_dataset.py --overwrite` to rebuild after changing recipes. Details: [Western recipe dataset](docs/western-recipe-dataset.md).

Raw downloads, generated catalogs, sessions and credentials are not committed. `config/western_recipes_en_v1/` holds the recipe sources and mappings needed to rebuild.

## LangGraph workflow

LangGraph orchestration reuses the existing Gemini interface and planning code. The default `auto` mode uses LangGraph when installed, otherwise the original flow.

```bash
python scripts/start_web.py --workflow langgraph
python scripts/start_web.py --workflow legacy   # fall back
```

Set up `.venv-langgraph` with `pip install -r requirements-langgraph-lock.txt`. `scripts/check_workflow.py` shows which flow is active. Rollback baseline: commit `850c806`. See [LangGraph integration](docs/langgraph-integration.md).

## Milestones

| Milestone | Summary | Docs |
| --- | --- | --- |
| M1 Data foundation | Quality checks, ingredient dictionary, staple components; activation refuses incomplete data | [M1](docs/milestone-1-data-foundation.md) |
| M2 Multi-turn English chat | Keeps constraints across turns, confirms vague ingredients, prioritizes owned stock, per-day swaps. 30 targeted checks pass | [M2 chat](docs/milestone-2-western-chat.md), [acceptance](docs/milestone-2-acceptance.md) |
| M3 Complete lunches | Auto-adds staples and vegetables; swap a single added component. 187 valid combinations; bounded search, not globally optimal | [M3](docs/milestone-3-complete-lunches.md) |
| M4 Five-day meal prep | Mon–Fri lunches, one or two prep sessions, chilled/frozen schedule with a 72-hour chilled limit. 15 mains, 10 cooked sides, 7 staples | [M4](docs/milestone-4-meal-prep.md) |
| Catalog expansion | 8 cooked sides and 4 grain staples from Food.com, checked against 12 sources | [Expansion](docs/catalog-expansion-v2.md) |

Acceptance scripts:

```bash
.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py
.venv-langgraph/bin/python scripts/evaluate_m3_acceptance.py
.venv-langgraph/bin/python scripts/build_prep_library.py
.venv-langgraph/bin/python scripts/evaluate_m4_acceptance.py
python scripts/evaluate_acceptance.py   # 20 rule-based cases, no model calls
```

Menu-quality rules (`quality-1`) and evaluation notes: [docs/acceptance.md](docs/acceptance.md).

## Goals and scenarios

For busy students and workers with basic cooking skills. Research question: after repeated edits, does the system keep confirmed constraints and keep the menu, ingredients, nutrition and shopping list consistent?

| Scenario | Example |
| --- | --- |
| Use what I have | "I have chicken, eggs and tomatoes — plan three lunches." |
| Nutrition targets | "Plan next week's lunches with my energy and protein targets." |
| Both | "Use up these ingredients while meeting my targets." |
| Weekend prep | "Prep five workday lunches on Sunday, with storage instructions." |

## Architecture

```text
User input → LLM parsing / clarification → structured request + state
          → recipe retrieval → planning, math and constraint checks
          → menu, steps, shopping and prep instructions ↺ user edits
```

- **LLM:** `gemini-3.8-flash` via Google Cloud extracts structured intent.
- **Retrieval:** SQLite inverted index with explicit aliases.
- **Python tools:** portions, nutrition, inventory and constraints, so the model never invents numbers.
- **Streamlit:** local web UI and exports.

## Data sources

| Source | Use |
| --- | --- |
| [Food.com Recipes and Reviews](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews) | Recipes, ingredients, steps (522,517 recipes) |
| [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets/) | Nutrition (Foundation Foods 2026-10, 424 foods) |
| [USDA leftovers guidance](https://ask.fsis.usda.gov/article/How-do-I-handle-leftovers-safely/) | Storage for meal prep |

Raw recipes often lack units or servings. Scaling and nutrition only use verified records; missing values are never guessed by the LLM.

## Setup

Python 3.12; no Docker, Node.js or GPU needed.

```bash
git clone https://github.com/WestYu531/mealplan.git
cd mealplan
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Optional vector retrieval: `pip install -r requirements-retrieval.txt`. On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\Activate.ps1`.

Copy `.env.example` to `.env` (don't overwrite an existing one). Google Cloud uses ADC, so `LLM_API_KEY` isn't needed. Never commit `.env` or credentials.

### Data

Data isn't in the repo (`recipes.parquet` is ~170 MiB, over GitHub's 100 MiB limit).

1. Download **`recipes.parquet`** from [Kaggle](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews) (unzip if needed).
2. Download [Foundation Foods 2026-10 JSON](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_json_2026-10-29.zip) and rename it `usda_sample.zip` (keep it zipped).
3. Put both in `data/raw/diet-data-check/` and set in `.env`:

```dotenv
RECIPE_DATA_PATH=data/raw/diet-data-check/recipes.parquet
USDA_DATA_PATH=data/raw/diet-data-check/usda_sample.zip
```

Check with `python scripts/check_environment.py`; both `exists` fields should be `true`.

## Repository layout

```text
app.py              Streamlit app
src/meal_agent/     cleaning, retrieval, planning, swaps, chat, storage
scripts/            data build, checks, CLI tools, evaluations
config/             recipe sources and mappings
data/               raw/, processed/, verified/ (local only)
indexes/            local retrieval index
docs/               design and milestone docs
tests/              unit and UI tests
```

## Legacy CLI tools

All run locally without model calls unless noted.

```bash
python scripts/check_google_model.py                 # live Gemini test (may cost)
python scripts/prepare_recipes.py                    # clean Food.com data (--overwrite to redo)
python scripts/build_recipe_index.py
python scripts/search_recipes.py --ingredients "chicken breast, broccoli, egg" --top-k 3 --max-minutes 30
python scripts/plan_meals.py --ingredients "chicken breast, broccoli, egg" --days 3 --max-minutes 30
python scripts/replace_meal.py --plan data/processed/plans/<plan>/meal-plan.json --day 2
python scripts/chat.py --session my-test             # needs requirements-chat.txt; calls Gemini
```

Docs: [data schema](docs/data-schema.md), [recipe search](docs/recipe-search.md), [meal planning](docs/meal-planning.md), [conversation](docs/conversation.md).

## Tests

```bash
python -m unittest discover -s tests -v
```

## Evaluation plan

Compare a plain LLM, a RAG planner and the full agent (structured state, math, constraint checks) on constraint violations, nutrition deviation, shopping-list consistency and constraint retention across edits. No comparative results yet.
