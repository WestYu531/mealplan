# Lunch-goal guidance and compact ingredient names

The default goal flow now uses four profile inputs and automatic suggestions. See [Four-input profile-based planning](profile-based-goals.md). The manual/previous-menu comparison controls described below remain available under Advanced nutrient settings.

The active LangGraph chat stores an explicitly stated fat-loss purpose separately from numerical lunch constraints. A purpose-only statement does not replan the menu or invent an energy target. It opens Lunch goals and labels the displayed menu as not yet updated for that goal. The original pre-LangGraph implementation remains byte-identical for rollback; this new chat guidance is implemented in the active graph workflow.

The user can enter their own per-lunch energy/protein bounds, or review a comparison with their previous menu. The comparison starts at the floor of the previous mean lunch energy; optionally the user can keep at least the ceiling of its previous mean protein. Both numbers are visible and editable, and nothing is applied until Confirm targets and replan. These are transparent arithmetic comparisons against an existing menu, not personalized recommended intakes or evidence of fat-loss outcomes. A baseline is never guessed when there is no previous menu.

Confirmation goes through the existing typed intent, quantified planner, target validation, stock allocation and atomic graph session publication. Failed searches keep the old menu and the goal awaiting confirmation. Only a successful plan with explicitly confirmed numerical updates marks targets_applied. Clearing numerical targets reopens guidance; clearing goal guidance retains already confirmed numerical constraints. Original stock, required foods and other nutrient bounds remain intact.

The optional health_goal session field retains purpose, confirmation status, a menu comparison baseline and confirmed applied targets. Reloading preserves it. A recent pre-feature purpose-only user message can be recovered without assigning targets. New conversations and new goal statements reset the form controls so an old comparison is not silently reused. Pending goal guidance does not itself disable swaps.

Normal ingredient tags, shopping chips and inventory labels remove bracketed FDC IDs and the USDA Food Distribution Program boilerplate. Compact labels retain identity qualifiers such as raw/cooked form and beef fat percentage. Full original food descriptions, FDC IDs, source URLs, exact food selectors and downloadable reference data are retained. Dataset aliases and nutrient calculations are unchanged. Repeated simplicity disclosure is shown in an expandable explanation rather than appended to every response; old stored messages are only compacted for display.

## Checks

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_health_guidance.py --session /path/to/saved-session.json --output data/processed/health-goal-new.json
```

The acceptance command copies the session and source catalogs into a temporary project, uses actual 100k runtime data and Streamlit controls, blocks all model calls, confirms targets, verifies arithmetic and restores the menu. It also verifies compact names while retaining exact nutrition references, and checks that the original session has not changed. Generated evidence is excluded from GitHub.
