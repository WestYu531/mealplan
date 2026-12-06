# Repeated main swaps: preserve soft stock-protein coverage

Generic swaps previously scored normal portions, optional simplicity and shopping
convenience. English stock scoring was only active with the simplicity preference,
and there was no whole-menu stocked-main coverage preference. Repeated swaps could
remove the last beef main in favour of another chicken dish.

A second issue was candidate recall: historical/current recipe IDs were excluded
only after the candidate cap. Used per-protein candidates occupied the recall slots.
A stocked cut with no exact-profile source match could also be omitted behind many
high-overlap chicken recipes. Reviewed supplementation counted the current/banned
main as already covering that stock and did not supply a fresh alternative.

The fix applies to generic main swaps across supported protein categories:

1. Exclude used IDs before source retrieval limits, then reattach current meals to
   retain their exact validated snapshots.
2. Recall both exact stocked profiles and stocked main categories before the final
   candidate cap. Other cuts are candidates for purchase, never implicit substitutes
   for the owned cut or a guessed raw/cooked conversion.
3. Compute reviewed coverage from unused mains and exclude used reviewed recipes
   before selecting supplements.
4. Rank feasible normal-portion replacements by actual owned-profile main coverage,
   then stocked main-category coverage, then capped whole-menu stock use and the
   existing simplicity/shopping objectives. The rest of the menu participates in
   the score, even when the user has not selected simpler meals.

These are soft preferences. Explicit day-swap targets, exclusions, required-food
coverage and nutrient bounds remain hard constraints. If no unused feasible beef
alternative exists, generic replacement can change protein category; a hard required
beef rule is never silently relaxed. No other date is regenerated. Quantities,
shopping and nutrients are recomputed by the existing validated arithmetic.

Verification:

- Nine focused tests cover repeated swaps, recovery from an all-chicken menu,
  explicit chicken requests, exhausted alternatives, hard inclusion, exact-profile
  versus category coverage, history before retrieval limits, category recall with
  an unavailable exact cut, and unused reviewed supplementation.
- A real 100k-corpus regression uses confirmed fixture amounts for chicken breast,
  beef sirloin, potato, tomato and zucchini. Six successive generic swaps of the
  beef day retain two chicken mains and one beef main; the other days and original
  stock amounts stay unchanged. Input nutrition and shopping sums are independently
  checked with Decimal. Amounts are test inputs, not inferred user inventory.
- The actual current saved-session snapshot was also replayed read-only: replacing
  day three selected a beef main while retaining the other two chicken lunches.
  The user session file was not written. All **615 full regression tests** passed.
- Receipts: `data/processed/repeated-swap-fix/real-corpus-v2/summary.json` and
  `regression-final.log`. The initial real-corpus failure is retained separately;
  it exposed the additional exact-cut/category recall issue rather than being
  counted as a successful test.

No source dataset, model, prompt or user's saved session was edited. The browser
and model services remain running for the user's current local trial. Refresh the
page to load the code, then swap again; existing plan/catalog snapshots remain
compatible. This is bounded candidate search, not a guarantee that every stocked
protein will have an unused feasible alternative forever.
