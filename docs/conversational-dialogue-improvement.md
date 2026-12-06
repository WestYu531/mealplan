# Conversational edits and necessary questions

Rollback checkpoint: West commit `bcfbcde6bf3e9c19be3e3a733cfc89ff0086a69f`.
This change is for the local source and the next selected deployment. The teammate's
existing public instance was not changed and its commit/model/data remain unverified.

## Behavior

Users do not need a command template. Complete supported short utterances use
explicit application rules; unfamiliar/compound language still goes through the
self-hosted Qwen3 parser, once, with no cloud fallback. The compact constraint
fields remain representable independently of particular trigger words. Context
includes retained food names, conditions and day count, not personal body profiles
or old numerical inventory/target values.

| Request | Result / question policy |
| --- | --- |
| Recommend chicken dishes | Open recipe discovery; no weights or body profile required |
| I have some chicken / I found beef | Save an unweighed pantry draft; no immediate type/weight questionnaire. Offer recipe ideas or measured planning |
| Plan with these ingredients | Ask for missing food profiles/weights and days in one form. Confirmed rows and known day count are not requested again |
| Simple / less complicated / 别这么麻烦 | Apply the disclosed simplicity proxy, retaining stock and hard constraints |
| Make day two simpler | Rank a replacement for day two only; retain other dishes and whole-menu settings |
| Change it, with multiple lunch days | Ask which day with buttons; never guess a day |
| Add confirmed stock | Immediately replan with stock optional; no mandatory-use-versus-stock question |
| Include the recently added stock | Explicit presence rules can still make that food mandatory |
| Stop requiring zucchini | Withdraw presence only; keep owned stock and independent exclusions |
| A swap conflicts with a retained main filter, or an exact requested food is excluded | Retain the menu and show Keep current conditions / Allow this change and retry. Approval explicitly updates the named restriction |

Weights, food forms and identity are never invented to reduce questions. An
unweighed addition remains separate from a published measured plan; it is not
counted in nutrition, stock allocation or shopping subtraction. Existing-menu style
edits and swaps remain usable, with disclosure that unweighed stock is excluded
from that calculation. A saved canonical food/form confirmation clears its stale
earlier identity question.

The five-day workflow also defaults new stock to optional use and understands the
same standalone simplicity phrases. It still requires its separate schedule,
equipment and handling confirmations. Those are not inferred from a user's request
to simplify meals. Portions & nutrition retains its direct form-based workflow;
shared arithmetic and cross-workspace compatibility are covered by regression tests.

Simplicity uses ingredient count and written-step count/length, after retained
constraints and stock priority. It is neither a verified duration nor a guarantee
of kitchen difficulty, taste or the globally optimal choice over every recipe.
Search/composition still uses bounded candidate sets. Unsupported/mixed language
can require clarification; arbitrary natural language is not guaranteed.

## Implementation and validation

- `dialogue_policy.py`: whole-utterance rules, deferred measurement, retained-rule
  conflict choices and confirmed-menu edits while a pantry draft is unresolved.
- `inventory_confirmation.py`: patch only unresolved rows, preserve prior rows,
  display known days without another selection and offer missing-day buttons.
- `western_conversation.py` / `western_pending.py` / `quantified.py`: default soft
  stock preference, explicit recent-stock inclusion and day-scoped simplicity.
- `local_parsers.py`: semantic constraint fields, retained contextual names,
  native-model fallback and conservative duplicate-global-group normalization.
  A lone or contradictory day-swap group on a planning action is still rejected.
- The legacy service file remains byte-identical to its historical backup. New
  stage/UI wording belongs to the production LangGraph path; parity tests compare
  calculations and retained business conditions independently of UI wording.

Frozen developer contract: `config/evaluation/conversational-dialogue-v1.json`
contains **38** routing/rule/fallback cases. These are developer acceptance, not
38 model-generated answers or independent human gold. Streamlit AppTest exercises
actual reruns in temporary projects, including pantry-to-form-to-plan, draft stock,
day-choice buttons, incremental confirmation, conflict approval/decline and restore.

The separately frozen **8 new native wording checks** first passed **7/8**. The
failed response duplicated the same explicit whole-menu fish condition in both
the global and day-swap fields. It was safely rejected, not applied. The original
first outputs remain unchanged. A narrow fix removes only an identical redundant
group when whole-menu scope is explicit and no swap/day is stated. The known case
then passed one fresh native regression; this is not an upgraded 8/8 held-out score.
Small samples and assistant-authored labels do not establish general user accuracy.

Nine installed-100k workflow stages also passed independently recomputed Decimal
nutrition/stock/shopping checks. Original DB bytes and all existing user sessions
were checked unchanged. Evidence is local under
`data/processed/dialogue-improvement/`, outside GitHub:

- `native-first-v1/`: preregistered code/gold hashes, first wire outputs, original
  7/8 result, initial installed-runtime workflow evidence.
- `known-global-scope-regression.json`: separate known-case retest.
- `final-workflows-v2/` and the final release workflow directory: repeated workflow
  acceptance at their recorded source hashes; not additional native accuracy.
- `release-regression-final.log`: final full test output; earlier failed logs are
  retained rather than replaced.
- `latest-baseline.txt`: points to the local source-only archive and pre-edit SHA
  manifest. Credentials, real sessions, datasets and model weights are excluded.

A one-line Docker build fix also removes a COPY reference to absent
`pyproject.toml`. Compose static validation passes; this does not establish image
build/run or GPU acceptance on the teammate's server.

## Re-run

Final release verification: **646 tests passed** in `release-regression-final.log`.
The 38 wording-contract cases are subcases within the suite, not 38 additional
native generations. Fifteen policy tests and two Streamlit UI workflows are also
included in that total. Final installed-data acceptance is in
`release-workflows-v3/report.json`: nine stages, all arithmetic checks passed,
original DB and existing user-session bytes unchanged. No paid API or cloud
resource mutation occurred. Docker Compose static validation also passed.

```bash
.venv-langgraph/bin/python -m unittest discover -s tests
.venv-langgraph/bin/python scripts/evaluate_conversational_dialogue.py \
  --output-dir data/processed/my-new-dialogue-run
# Use --skip-native to run only installed-runtime workflow/arithmetic acceptance.
```

The runner refuses an existing output directory, uses a temporary application root,
reads the installed DB without rebuilding it and never writes into existing user
sessions. It requires the verified local model for the native stage and the 100k
runtime for the workflow stage. Cloud machines and paid APIs are not used.

## Rollback and deployment

GitHub history preserves the checkpoint and the new change as separate commits.
To inspect the old source without altering ongoing work, use a separate checkout
at `bcfbcde6bf3e9c19be3e3a733cfc89ff0086a69f`. To undo the new release on a shared
branch, use `git revert <dialogue-improvement-commit>` and push the revert through
the normal team process; do not force-reset a teammate's work.

The local `source-before.tar.gz` archive is another source-only fallback. Inspect
or extract it into a new directory first; do not overwrite an active project or
replace its user data/model directories. No dataset rebuild or weight download is
needed for this change.

Before deploying, coordinate the exact commit with the teammate who owns the
running instance. Then run online acceptance against that commit, including
multiuser operation. Local Mac and AppTest results are not cloud/GPU acceptance.
