# Planted sessions and hand labels

Six practice interviews with a known weak, middle or strong candidate, and a label for every signal. They are the answer key for the evaluator checks in Phase 1. They are fake: an AI agent wrote them, and the owner reviews every label before any model is run against them.

```text
fixtures/sessions/<problem-kind>-<weak|mid|strong>.json   a session file (meta and events)
fixtures/labels/<same name>.json                           one label for every signal
```

Both files are test data. The server never reads them.

## The sessions

| Session | Problem | Planted behaviour |
|---|---|---|
| `coding-weak` | token-budget | Skips the clarify stage, describes no approach, names no edge case, runs no tests, needs hints at levels 1 to 3, final code passes 4 of 16 hidden tests. The session ends before the wrap-up |
| `coding-mid` | token-budget | Clarifies, states an approach, names one edge case, runs the visible tests, takes one level 1 hint and says how it changed their approach, final code passes 14 of 16 hidden tests |
| `coding-strong` | token-budget | Clarifies three rules, compares two approaches, names four edge cases, writes a helper, runs tests and checks boundaries, no hints, passes all 16 |
| `design-weak` | shared-case | Asks nothing, guesses a load of 5 cases a second, no steps, needs hints at levels 1 to 3. The session ends in the deep dive |
| `design-mid` | shared-case | Asks about scale, states assumptions, a load in range and a peak figure below the range, uses a lock, takes a level 2 hint |
| `design-strong` | shared-case | Every stated number is in range, optimistic versions with idempotency keys, a deep dive, an evaluation plan and trade-offs. No hints |

Each session has 40 to 80 events: turns, stage changes, code snapshots, test runs, hints, stated numbers, diagrams and paste or focus signals.

## How they were built

- Each label comes from the behaviour planted in the session, not from reading it afterwards.
- For a `present` label, one candidate turn holds the evidence, and a quote in it matches the label. A turn is evidence for one signal. A code snapshot or a diagram can hold several, but each signal quotes a different passage. This lets the deletion check remove one passage and flip only that signal.
- Code evidence quotes the final code snapshot, because the questions ask about the final code.
- `absent` labels have a reason. `not_assessed` is used only when the session never reached the stage (the weak sessions stop early) or the signal needs something that did not happen (`cm_uses_hint_well` with no hint).
- Test runs are real. Each `test_run` was produced by running the candidate's code snapshot against the problem's own tests, and a test checks that it still matches.

## Deletable signals

`fixtures/deletable.json` lists the signals the deletion check may test. For each one, a single candidate turn is the only place the signal is shown, so removing that turn should flip that signal and nothing else. Most signals are not on the list, because other turns, code or diagrams also support them. The list was chosen by reading each session, and a test checks that the listed turn's opening words appear nowhere else in the candidate's text.

## What the tests check

`tests/fixtures/test_planted.py` calls no model. It checks that each session loads with numbered events and a size of 40 to 80, that each label file names exactly the rubric's signals, that every labelled quote passes the quote rules, that each present signal has its own passage, that the recorded test results match running the code, that the facts match each story, that `not_assessed` is used only where allowed, that code evidence is in the final snapshot, that each deletable signal is shown in one turn only, and that the labels rank weak below mid below strong on both problems.

## Spoken versions

`fixtures/spoken/` holds the same six sessions as they would read in a spoken interview: the candidate's turns are what speech to text might hear, with fillers ("um", "so"), restarts ("I would, I would") and misheard words ("cash" for "cache", "peek" for "peak"). Nothing else changes: the same events, seqs and times, the session marked `mode` `voice` and each candidate turn `source` `speech`. No change touches a labelled quote, so `fixtures/spoken/labels/` and `fixtures/spoken/deletable.json` are copies of the written ones, and the checks run on them with the same bars (`docs/checking.md`).

`fixtures/spoken/make_spoken.py` writes them from the written sessions with fixed rules, so a change to a written session is carried over by running it again (`uv run python fixtures/spoken/make_spoken.py`). `tests/fixtures/test_spoken.py` checks that each spoken session matches its written one but for the candidate's words, that the labels and the deletable list are unchanged, that every label holds up through the same loader the checks use, and that each session has fillers, restarts and misheard words.

## Score one

The label file has the same shape as a model's findings, so the scoring command takes it directly:

```text
python -m interviewloop.evaluator.score fixtures/sessions/coding-mid.json fixtures/labels/coding-mid.json content/problems/token-budget
```

## Product manager sessions

`fixtures/product-manager/` is a fixture set of its own, for the product manager role (`docs/plans/roles.md`, R6). It has the same layout as `fixtures/` (`sessions/`, `labels/`, `deletable.json`) and 18 sessions: a weak, a mid and a strong one for each of the six rubrics, the mid-level and the senior rubric of each of the three problems. A session is named `<problem>-<job level>-<tier>`, such as `pm-sharing-drop-senior-mid`, and its `meta` holds `job_level`, so it is checked against that level's rubric. The Phase 1 sessions have no `job_level`, so they are senior.

`fixtures/product-manager/make_sessions.py` holds the 18 stories and writes the sessions, the labels and the deletable list from them (`uv run python fixtures/product-manager/make_sessions.py`). A story tags the one signal each candidate turn shows and the words that show it, so each label comes from the planted behaviour. Every other signal is listed as absent with a reason, or is not assessed because the session never reached its stage. The script stops if a story leaves a signal out, names one its rubric does not have, or tags two signals on one turn.

| Tier | Planted behaviour, at both levels |
|---|---|
| weak | Jumps to a solution or speaks in general terms, asks for few or no facts, needs two or three hints, and the interview ends before the last stage, so the signals of the stages never reached are not assessed |
| mid | Reaches every stage with no hint, shows most core signals and misses some, such as the team's limits, a guardrail metric, a number for the target or what they would do differently. The senior mid sessions miss more, because the senior rubric makes more signals core |
| strong | Shows every signal of its rubric, including the senior-only ones (a counter-metric, a guardrail, the evidence used to decide), with no hint |

A case or behavioural round has no code, test or diagram events, so these sessions have 20 to 80 events. Each label still names one verbatim quote in one candidate turn, and a turn proves one signal. 18 signals are deletable, one in each mid session and two in each strong one.

`tests/fixtures/test_pm_planted.py` calls no model. It checks that the committed files are what the script writes, that each session loads for its problem and job level, that each label file names exactly the signals of that level's rubric, that every quote passes the quote rules, that each present signal is shown in a turn of its own, that not assessed is exactly the signals of the stages never reached, the hints and stages of each tier, that the labels rank weak below mid below strong for all six rubrics, and the deletable list.

```text
python -m interviewloop.evaluator.score fixtures/product-manager/sessions/pm-saying-no-mid-mid.json fixtures/product-manager/labels/pm-saying-no-mid-mid.json content/problems/pm-saying-no
```

The owner signed off the questions and rubrics on 2026-12-23, before these sessions were written. The labels still need the owner's review before any model is run against them.

## Data scientist sessions

`fixtures/data-scientist/` holds the 18 sessions of the data scientist role (`docs/plans/roles.md`, R9), with the same layout and names as the product manager set, such as `ds-second-week-senior-mid`. `fixtures/data-scientist/make_sessions.py` writes them from stories in the same way (`uv run python fixtures/data-scientist/make_sessions.py`).

The SQL and coding rounds also hold code and test runs. A story's code snapshot names the signals its code shows and the passage for each, and every such passage comes from the final snapshot, because the questions ask about the final code. A test run is not typed in: the script runs the problem's own tests on the latest snapshot with `tools/problem_runner/run_suite.py` and records what they give. The signal that code answers from the test runs is labelled as code labels it. The hint signal is not assessed when no hint was given, as in the Phase 1 coding sessions.

| Tier | Planted behaviour, at both levels |
|---|---|
| weak | Starts with no plan and asks little. In the SQL and coding rounds, needs all three hints and passes under half of the hidden tests; in the case, needs two hints. The interview ends before the last stage |
| mid | Reaches every stage, with one hint, and misses some signals: a user counted once per lesson (SQL), users in both variants kept (coding), or the uneven split and the fading lift (case). Its hidden tests pass at 9 of 11 (SQL) and 11 of 12 (coding) |
| strong | Shows every signal of its rubric, including the senior-only ones (incomplete recent weeks, the bias of leaving users out, a test of the gap, risks to the test itself, web against app), with no hint, and passes every test |

18 signals are deletable: one in each mid session, one or two in each strong one, and the weak case's decision. `tests/fixtures/test_ds_planted.py` checks the same as the product manager tests, and also that code evidence quotes the final snapshot, that each recorded test run is what the problem's tests give for that code, that the computed signal is what code computes, and the hidden pass rate of each tier.

```text
python -m interviewloop.evaluator.score fixtures/data-scientist/sessions/ds-second-week-mid-mid.json fixtures/data-scientist/labels/ds-second-week-mid-mid.json content/problems/ds-second-week
```

The owner signed off the questions and rubrics on 2026-12-24, before these sessions were written. The labels still need the owner's review before any model is run against them.

## Data analyst sessions

`fixtures/data-analyst/` holds the 12 sessions of the data analyst role (`docs/plans/roles.md`, R10): a weak, a mid and a strong one for each of the four rubrics, named as the other role sets are, such as `da-store-revenue-senior-mid`. `fixtures/data-analyst/make_sessions.py` writes them in the same way as the data scientist script, with test runs taken from the SQL problem's own tests (`uv run python fixtures/data-analyst/make_sessions.py`).

| Tier | Planted behaviour, at both levels |
|---|---|
| weak | Starts with no plan, credits the campaign or skips the refunds, needs two hints (case) or all three (SQL), passes none of the SQL problem's 9 hidden tests, and the interview ends before the last stage |
| mid | Reaches every stage with one hint. The SQL candidate takes the change from the last month with orders, even when a month is missing between, and passes 7 of 9. The case candidate finds the free-delivery minimum but not that it removed small orders |
| strong | Shows every signal of its rubric, including the senior-only ones (refunds still to come, a check of the totals, the cities as a control, the campaign's share of the credit), with no hint |

12 signals are deletable: one in each mid session and two in each strong one. `tests/fixtures/test_da_planted.py` checks what the data scientist tests check.

The owner signed off the questions and rubrics on 2026-12-24, before these sessions were written. The labels still need the owner's review before any model is run against them.

## Software engineer sessions

`fixtures/software-engineer/` holds the 12 sessions of the backend software engineer role (`docs/plans/roles.md`, R11): a weak, a mid and a strong one for each of the four rubrics, such as `se-seat-holds-senior-mid`. `fixtures/software-engineer/make_sessions.py` writes them in the same way, with test runs taken from the coding problem's own tests (`uv run python fixtures/software-engineer/make_sessions.py`). The design sessions state their estimates in turns but hold no board drawing.

| Tier | Planted behaviour, at both levels |
|---|---|
| weak | Starts with no plan and asks nothing, needs all three hints (coding) or two (design), passes 6 of the coding problem's 13 hidden tests, and the interview ends before the last stage |
| mid | Reaches every stage with one hint. The coding candidate counts rejected requests too and passes 10 of 13. The design candidate works out the average load but not the peak, reads the seat map from the database that takes holds, and suggests more web servers for the rush |
| strong | Shows every signal of its rubric, including the senior-only ones (several servers, idle clients, a limit of zero, a very popular show, a payment after its hold expired), with no hint |

12 signals are deletable: one in each mid session and two in each strong one. `tests/fixtures/test_se_planted.py` checks what the data analyst tests check.

The owner signed off the questions and rubrics on 2026-12-24, before these sessions were written. The labels still need the owner's review before any model is run against them.

## Generated sessions

`interviewloop review --generate` writes a weak, a mid and a strong session for one rubric and labels them with no hand work. It covers case and behavioural rounds, which need no code or test runs, and refuses the others. No real model has run it yet.

```text
interviewloop review <problem-folder> --generate [--level mid|senior] \
  --writer <provider:model> --verifier <provider:model> --third <provider:model> [--yes-spend]
```

**The plan.** Code decides what each session shows, the same way every time (`review/plans.py`):

| Tier | Plan |
|---|---|
| weak | Stops before the last two stages, takes two hints, shows one reachable core signal in five and no strong one |
| mid | Reaches every stage with no hint, misses one core signal in four and every strong one |
| strong | Reaches every stage with no hint and shows every signal |

A signal whose stage the session does not reach is not assessed. Code sets that, as it does in a real interview.

**The writer** turns a plan into turns, stage by stage. Code writes the opening question, the stage changes and the hint texts. A session with other stages, another number of hints or fewer than 40 or more than 80 events is sent back once, then the run fails.

**The labels.** The verifier gets the evaluator's own prompt for one scoring run and never sees the plan. Its quotes pass the same quote check, with one more try. Where its answer differs from the plan, the third model labels the session the same way, also without the plan, and only its answers for the disputed signals are used. Two of the three answers (plan, verifier, third) decide the label. With three different answers the signal is flagged for rewriting.

The writer, the verifier and the third model must be of different families. The family is read from the model name, not the provider, and a name it does not know is refused (`review/families.py`).

**Output.** A set with no flagged signal and no failed call goes to `fixtures/generated/`, in the layout of the other sets: `sessions/`, `labels/` and `deletable.json`, with sessions named `<problem>-<job level>-<tier>`. Other rubrics already there are kept. Nothing writes to the hand-labelled sets. A blocked set writes nothing there and exits 1. The report and the drafted sessions are under `check-runs/review/<time>/`. The report lists each disputed and flagged signal, the share that needed the third model and whether the mean levels rise from weak to strong.

`deletable.json` lists no signal for a generated session, because nothing shows that a signal rests on one turn alone. So the deletion check does not pass on a generated set. Run the other five:

```text
interviewloop check --fixtures fixtures/generated --model <provider:model> --only planted padding injection quotes stability
```

**Labelling a set that has labels.** This measures the verifier against existing labels, for coding and design sessions too:

```text
interviewloop review --label <fixtures-dir> --verifier <provider:model> [--yes-spend]
```

It labels each session blind, compares the answers on core signals with the labels, lists every difference and writes no fixture. It exits 0 when at least 90% of core labels match, and 1 below that or when any call failed.

## What this does not show

Passing here means the sessions can be told apart and the labels agree with the rubric. It does not show that the evaluator is right. That is the next step. It also does not show that a human interviewer would agree, which is Phase 8.

## Label revisions

On 2026-12-19 four models (two evaluator models and two outside models) rated the four weak and mid sessions blind, and the owner chose to treat the majority of those answers and the hand label together as correct. Three labels changed to `present`: `coding-weak` `ps_states_approach`, `coding-mid` `cq_splits_work` and `design-mid` `id_agent_step`. The two `cx_states_*` labels in `coding-weak` stay `not_assessed`, because the session never reached the wrap-up stage and the evaluator rule says that case is `not_assessed`. The four models gave `absent` there because the rubric does not say which stage a signal belongs to.

Two signals were taken off the deletable list after the first Haiku run: `coding-mid` `cm_uses_hint_well` and `design-mid` `rq_states_assumptions`. When their turn was removed, the model cited a different passage that also counted (a later turn about the hint, and a stated peak ratio). The turn's opening words were not repeated, so the test did not catch it, but the evidence was not as separable as it looked.
