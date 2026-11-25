# Milestone 2 — English Western multi-turn chat

## Current behavior

With `data/verified/western_catalog.json` present, a new web conversation defaults
to the English Western chat. It uses the same 40 dishes and Decimal calculation
engine as the form. It needs no Food.com Parquet file or SQLite index. Google ADC
and project configuration are needed for text interpretation; example/swap/export
buttons do not call a model. The form remains available under Portions and nutrition.

Supported scope remains one person, 1–3 lunches. Automatic staple pairing and
five-day preparation/storage are later milestones. An ingredient-input nutrition
estimate is not a kitchen measurement or a balanced-meal certification.

## Inventory and requirements are separate

1. A food addition patches the existing inventory; it never replaces unmentioned
   stock, targets, protein filters or side choice.
2. Generic chicken/beef/fish/vegetables need exact identities. Quantity and g/kg
   units are collected separately. Pieces, cups, cooked weights and yields are
   not guessed. Exact matches still need confirmation of edible weighing form.
3. Existing stock can be optional. Newly added stock prompts for an inclusion
   decision after its identity and amounts are resolved. If the same message
   explicitly says stock-only or include-it, the already-given decision is used.
4. Explicit inclusion means a positive quantity appears in at least one selected
   lunch. It does not promise to consume the full stock or an exact intake total.
5. If required foods conflict with exclusions, targets, protein filters or the
   number of lunches, the prior menu is retained and the pending conditions are
   shown. Unrelated short replies or swap buttons cannot bypass pending edits.
6. Stock removal is not a dietary ban. Removing the beef category removes known
   beef stock entries; it does not add an exclusion or revoke a requirement.

Every Western main is examined; candidate retrieval does not use a shared top-50
cutoff. Each stocked food receives validated usage metadata: days selected, total
catalog recipe count, eligible main/selected-side count, and a reason when unused.
Reasons distinguish zero stock, no matching catalog recipe, filtered-out choices,
and eligible choices that lost the planning objective. View this under **Which
stock ingredients were used?**; JSON and Markdown exports retain the feedback.

The planning objective remains minimum distance from a base portion, then fewer
purchase ingredient types and lower edible purchase mass. Mass is not price.
Optional stock is not guaranteed to be selected. Hard inclusion is checked across
the complete menu, including after a swap. Exact portion pruning accounts for
required ingredients, so a necessary higher-portion recipe cannot be pruned by
unconstrained dishes with smaller portions.

## English conversation examples

- “I have 500 g of beef and 400 g of lamb. Plan three lunches.”
- “The beef is top sirloin and the lamb is boneless lamb cubes. Both amounts are raw edible weights.”
- “I also found a piece of salmon.”
- “It is farmed Atlantic salmon, 200 g of raw edible flesh.”
- “Include it in at least one lunch.”
- “Change to two days; keep the other conditions.”
- “Replace day 2 with a fish main.”
- “I also have 200 g raw edible spinach, stock only; using it is optional.”

Chinese inputs are also interpreted, with new assistant messages in English.
The model interprets partial edits; local state owns quantities, constraints,
identity clarification, numerical calculations and persistence. The model never
writes recipes or shopping quantities. Each text submission makes at most one
model request. An invalid/truncated reply or service error retains prior state;
rerendering the page does not resubmit text.

Whole-plan protein categories can be changed or explicitly cleared; side choice
can be set/cleared. Per-lunch bounds on energy, protein, fat and carbohydrate can
be edited independently. A replacement group/ingredient applies only to the
swapped day and still respects existing whole-plan conditions. Simultaneous
inventory edits and a swap process the edits first and explicitly ask the user
to repeat the full swap after confirmation. No swap is silently claimed.

## Existing sessions and form compatibility

An existing ingredient-type conversation retains its original workflow. Click
**Continue in Western planner** to create a separate conversation with the old
ingredient names and conditions. Exact forms and amounts are not invented;
the original session remains intact. Archived Western quantity plans continue
using their original catalog hash.

The legacy planner now adds per-ingredient candidate retrieval to its broad
query, rather than sharing only the first 50 candidates. It reports unused
inventory, but remains a type-only compatibility workflow. New Western chat
provides gram-based inventory and explicit inclusion enforcement.

Form-to-chat transfer retains stock, side, protein filters, required ingredients
and target bounds. The form exposes required foods. When returning to the form,
fat/carbohydrate bounds and a previously confirmed protein maximum are retained;
edit these additional bounds in chat. A new form plan without a saved request
starts with no such hidden bounds.

Terminal use (new session name recommended):

```sh
python scripts/chat.py --session western-demo
```

## Validation

```sh
python -m unittest discover -s tests
# Real Google calls, explicitly opt in; may incur usage charges:
python scripts/evaluate_western_chat.py --live
python scripts/evaluate_western_chat.py --live --language zh
```

The bounded live script uses temporary sessions, makes up to nine English or
three Chinese model calls and writes results under ignored
`data/processed/evaluation/`. It never changes production conversations. SDK
credential contents/request internals are not printed. Nonzero exit status
means the scenario failed; inspect the per-step result rather than assuming a
successful process launch means a passing test. One request can fail with a
transient model service error; there is no automatic retry or duplicate edit.

Validation performed during implementation:

- A nine-turn English live scenario passed identity clarification, additive
  stock, inclusion, shorter duration, targeted swap and optional additional stock.
- A three-turn Chinese live scenario passed exact initial stock, an explicit
  stock-only addition, and a later inclusion requirement.
- Regression cases cover multiple meats, fish/shrimp, vegetables and fruit,
  unknown units, source-form confirmation, conflicts, mandatory-food preservation,
  side-only ingredients, failed edits, archived plans and web session restoration.

These are authored development scenarios, not a held-out natural-language
accuracy estimate. The broader formal evaluation belongs to M5.
