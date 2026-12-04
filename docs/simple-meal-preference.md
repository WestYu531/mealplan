# Simple-meal preference

The English planner supports `quantity.prefer_simple` as a partial chat edit: `true` enables the preference, `false` explicitly clears it, and `null` retains the current value. The normalized request and saved menu retain `prefer_simple`. Previous cached intent objects without this newly added key remain valid locally; new model responses use the updated required schema.

Standalone phrases such as “can you help choose some easy meal” are converted locally to the typed edit. Compound requests continue through the model parser; numeric targets, exclusions and required ingredients are never extracted by the simple-phrase shortcut. A button in chat and a checkbox in Portions & nutrition provide explicit controls without a model call.

## Ranking and limits

Only feasible menus are ranked. Required-food coverage, nutrient bounds, exclusions and exact component choices stay enforced. Normal portions and the established existing-stock priority remain ahead of simplicity. The preference then uses fewer quantified ingredient types across lunches, fewer written method entries and shorter method text, before shopping convenience. This is a disclosed recipe-text proxy: it does not establish tested difficulty, equipment suitability, health benefits, price or verified cooking time. It is not an additional hard feasibility threshold.

The source repository adds a bounded full-library retrieval path ordered by quantified ingredient count before quality screening. Required foods and stocked proteins keep their separate retrieval opportunities. The final pool and complete-lunch beam remain bounded; the app does not claim a globally simplest menu. The frozen 100k dataset and SQLite schema are unchanged; no new model-generated recipes or weight estimates are introduced.

Main and component swaps retain the saved preference, but only the selected day/component changes. Explicitly changing nutrient goals or clearing simplicity does not erase stock or required foods. Saving and restoring a menu retains the preference. A queued combined condition edit and swap uses the existing transaction rules.

## Clarification behavior

Standalone vague “healthier” and “cheaper” requests receive read-only explanations and concrete next steps. The app asks for the user's own supported nutrient bounds; prices are unavailable, so it offers simpler recipes without claiming a price reduction. These questions do not themselves add a hard pending condition or disable existing swap controls. Mixed requests, explicit price caps, time caps, allergy claims and unknown conditions retain the existing conservative handling.

Exact historical labels such as `easy meal preference` can be migrated to the supported preference when the user retries a planning edit or presses the button. Other unsupported constraints and numeric time caps are retained. Merely showing a saved menu does not migrate a pending preference into a committed edit. The original user session is never edited by acceptance tests.

## Verify

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_simple_preferences.py --output data/processed/simple-preference-check-new.json
```

The second command requires the installed runtime data and uses a temporary project, real Streamlit controls and zero paid calls. Optional `--session /path/to/session.json` tests an isolated copy of an existing blocked session; it checks that the original file and runtime database remain unchanged. Generated evidence stays outside GitHub.

This change does not add automatic cloud retries or change API deadlines. A live compound smoke check is reported separately; a single successful request would not establish cloud reliability or independently evaluated NLP accuracy.
