# Ingredient confirmation and two-decimal display integration

Integrated changes from [PR #7](https://github.com/WestYu531/mealplan/pull/7) and [PR #9](https://github.com/WestYu531/mealplan/pull/9), adapted to the UI 1–3 layout rather than restoring older frontend files.

## Behavior

- Selecting a specific food and submitting Confirm and plan confirms its weighing form. The per-row weighing checkbox is removed; food-family restrictions, amounts, units, duplicate checks and lunch-day validation remain.
- A cooked/bone-in input is not automatically converted to raw edible weight. The form still explains the reference form and requests a fresh appropriate weight when needed.
- Displayed nutritional measurements, portion factors, ingredient/shopping amounts and Markdown exports use fixed two-decimal ROUND_HALF_UP formatting, including current meal cards, weekly averages and shopping tags. Day numbers, counts and source facts are not reformatted.
- Original Decimal calculations, saved plans and JSON downloads retain full precision. Formatting creates display copies and does not round stored values.

## Acceptance

- 15 confirmation/conversation tests passed without the removed checkbox, including one-click submission and saved-state restoration.
- 10 focused numeric-display/view-model tests passed, including 2.675 → 2.68, negative zero, nonnumeric input and source-data immutability.
- All **656 offline regression tests passed** in 147.651 seconds in the locked local Python environment.
- AppTest rendered the current cards/portion labels with two decimals, preserved the exact plan on rerender, and made no model call. Western and five-day Markdown checks retained original plan values.
- Offline/UI fixture checks do not establish live-model quality or cloud deployment acceptance. No running server was redeployed for this integration.

## History and rollback

Pre-integration West: `9730ef9c38f4422568e948f12f6105393894ddfc`; pre-integration main: `614a144a26ed8833aa8d80316f09d411ccf24210`.
PR #7's integration merge on West: `095997bef6219039de30a34cb4e85151fe110455`.
Merge history retains both contributors' original commits. Revert the relevant merge commits on shared branches rather than force-resetting history; preserve sessions, data and model weights. Local source-only backup and generated acceptance logs are under `data/processed/pr7-pr9-integration/` and are not committed.
