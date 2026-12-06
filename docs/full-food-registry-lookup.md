# Full food-registry lookup

Food recognition queries the installed food-profile registry before deciding whether a name is unmatched. The current 100k runtime includes 1,395 nutritional food profiles. The 100,000 source recipes remain in the planning/discovery database; they are not all placed into a model request or used to fine-tune Gemini. No frozen dataset, profile alias, quantity, nutrient value or database schema was changed by this fix.

## Lookup and confirmation

`food_lookup.py` builds a cached, immutable lexical index from every installed profile's label and aliases. Whole tokens and conservative plural normalization support generic names; food-head matching keeps corn separate from corn oil/flour, cornstarch, acorn and peppercorn. Explicit qualifiers such as raw/cooked/canned forms and lean percentages remain constraints on candidate lookup. Candidates are choices for the user, never automatic identities, assumed ownership or guessed quantities.

Known broad categories retain their canonical choices and gain related whole-registry candidates. Lists stay bounded for display; a specific query searches the full registry again. Exact IDs/full reference labels remain resolvable. An unmatched name is preserved for clarification, not silently removed or assigned a substitute.

Each recognized food term/qualified phrase gets a separate model-context retrieval opportunity, including one-word ingredients and species named after a comma in a reference description. The former global 12-result overlap>=2 filter is removed. The model receives candidate-list scope and the full profile count, plus an instruction that a missing context entry is not evidence that the registry lacks the food.

Literal comma/semicolon/newline food lists can open the same unconfirmed inventory form without calling the model. This shortcut is conservative: numeric quantities, exclusions, time limits, swaps, dietary conditions and standalone clarification replies remain with the normal parser. Explicit “I have” records ownership; a bare list requires confirmation. The food/version and grams are never inferred.

## Server verification and existing sessions

Recognized model claims such as “X is not in the Western recipe catalog” are checked against the server's registry. Food names remain in unresolved inventory or preference slots. A desired food is not converted into owned stock, and required inclusion is not inferred from ownership. Other unsupported constraints, unit questions, exclusions, targets and time caps remain intact.

A saved false-absence blocker is removed only when the new edit explicitly retains that ingredient. A blocked literal-list session offers Check foods against the full catalog, replaying the literal list through the validated pipeline. Unrelated actions cannot quietly discard those foods. Inventory confirmation in the runtime uses the same scoped candidate lookup instead of a broad any-word fallback.

## Verification

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_full_food_lookup.py --session /path/to/blocked-session.json --output data/processed/full-food-check-new.json
```

The acceptance command copies the original session/catalogs into a temporary project, blocks paid calls, checks 15 common food names, checks model candidates, recovers the four-row chicken/rice/lettuce/corn form, confirms explicit synthetic test weights, generates three lunches using all four chosen profiles, independently checks nutrient/shopping sums, restores the plan and preserves an unknown name. It verifies that the original session was unchanged. These mechanical checks do not establish perfect NLP accuracy, every possible synonym, food availability in all raw text, or feasibility of every requested menu.

A separate single live full-sentence extraction smoke preserved chicken, rice, lettuce and corn without inventing weights and reached clarification. Its result and bounded cost are recorded separately; this is not a new independent benchmark or proof of cloud reliability. Generated evidence, sessions and profiles stay outside GitHub.
