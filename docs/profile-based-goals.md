# Four-input profile-based lunch planning

The default chat starts with four goals: Lose fat, Maintain weight, Build muscle, or Eat well — no specific goal. The first three ask only for the sex parameter used by the equation, age, height in cm and current weight in kg. No activity question, target-weight question, calorie field or protein field is required. Eat well bypasses the profile. Existing explicit numeric controls remain collapsed under Advanced nutrient settings.

## Deterministic estimates and disclosure

`config/nutrition_profile_policy.json` freezes assumptions and source links under `lunch-profile-estimate-1`. The simplified Mifflin-St Jeor equation computes resting energy locally; an assumed low-activity multiplier of 1.4 estimates daily energy. Project defaults apply 0.90 / 1.00 / 1.05 goal factors and allocate one-third to lunch with a 15% energy window. Protein reference coefficients are 1.2 / 0.8 / 1.6 g/kg/day, allocated to lunch. The form calculates these values; the language model does not invent them.

These combined coefficients, goal factors, meal split and tolerance are explicit project defaults, not a jointly clinically validated recommendation or an endorsement by any cited institution. Activity, training, body composition and other meals are unknown. The Build muscle label denotes a protein-emphasis menu, not a prediction of muscle gain. The app displays initial estimates and keeps assumptions and clickable citations in an expander. It does not claim fat loss from eating a single planned lunch.

Automatic estimates support generally healthy, non-pregnant, non-breastfeeding adults ages 18–78. Age 18 is a disclosed small extrapolation from the original study's 19–78 sample. Invalid inputs are rejected instead of guessed. Automatic fat-loss suggestions are disabled below the adult BMI screening threshold or project daily-energy floor. The floor is an automatic-generation guard, not proof of safe personal intake. Unsupported profiles can still use Eat well or externally supplied targets.

## Profile and target lifecycle

The four details are saved locally in the conversation as `nutrition_profile` only after submission. They are not sent to the model by the profile form. An estimate snapshot stores normalized inputs, daily intermediates, lunch bounds, assumptions, source links and policy SHA-256. Future natural-language food edits retain the regular bounded parser; no new profile fields were added to its schema.

Recommend lunches applies calculated bounds through the existing typed target edits, then local composition, portions, nutrient validation, stock and shopping tools. User-entered constraints are intersected with suggestions, not silently relaxed. Numerical conflicts and unresolved older daily scopes/units are reported; no conversion is guessed. If food quantities/days are still missing, the profile and suggested bounds remain pending until that information is confirmed. Failed searches retain the existing menu and label the goal as not yet applied.

The planner records which bounds were generated and their prior values. Switching goals replaces only those generated bounds; switching to Eat well withdraws them and restores prior manual values where appropriate. Manual edits to a previously generated bound take ownership, so a later goal switch does not discard them. Explicit non-nutrition conditions, stock, required foods and exclusions remain in effect. Profile application enables discrete main-portion adjustment, as stated by the form action and assumptions. Sources and raw recipe data are unchanged.

## Reproduce acceptance

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_profile_flow.py --session /path/to/saved-session.json --output data/processed/profile-flow-new.json
```

The acceptance command copies the session and catalogs into a temporary project, uses the real 100k runtime with paid calls blocked, fills exactly the four profile fields, generates each of the three goal menus, switches to Eat well, checks numerical constraints/stock/shopping and reloads the session. Generated evidence and personal profile records remain outside GitHub.
