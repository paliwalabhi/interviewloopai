# Content format

Each problem is a folder with two TOML files, and each role a folder with one, read by `interviewloop.content_format` with the standard library. A wrong or incomplete file fails to load, and the error names the file and the field.

The interviewer loads `problem.toml` only, so it never sees rubric levels.

## problem.toml

| Field | Rule |
|---|---|
| `id`, `title`, `version`, `statement` | Required, not empty. `id` is lower case letters, digits, `-` or `_` |
| `facts` | Optional. Facts the candidate has to ask for. The interviewer holds them and gives one only when asked. Never shown to the candidate |
| `interview_type` | `coding`, `design`, `case`, `behavioural` or `sql`, a round type below |
| `source`, `licence` | Required. Every problem records where it came from and under what licence |
| `[[stages]]` | At least one. Each has `id` (unique), `name`, `minutes` (above 0) and `goal` |
| `[[hints]]` | Optional. `level` 1 to 3, unique and rising, with `text` |
| `hidden_tests_stage` | Optional. A stage id. Hidden tests may be reported once that stage has ended |
| `packages` | Optional. Pyodide packages the candidate's code and the problem tests import, from a fixed list: `duckdb` and `pandas`. A name not on the list, or named twice, fails to load. The browser loads them before it runs the code, and `GET /api/problems` lists them. The problem tests must still give the same results in CPython, where both are dev dependencies at the versions Pyodide has. pandas brings numpy, python-dateutil, pytz and six with it, 7.9 MB of files to load, so name it only where the problem needs it. A sample that uses pandas is in `tests/content_format/sample_pandas/` |
| `vocabulary` | Optional. Up to 100 terms, each 1 to 60 characters, passed to speech to text as hints, such as names from the statement. Never shown to the candidate or the models |
| `[[reference_ranges]]` | Optional, for design estimates. `label`, `low`, `high` (low not above high) and `unit` |

## rubric.toml

| Field | Rule |
|---|---|
| `id`, `version` | Required. Version every rubric |
| `problem_id`, `interview_type` | Must match the problem in the same folder |
| `job_level` | Optional, `senior` (default) or `mid`. It must match the file's name, below |
| `[[dimensions]]` | At least one. `id` (unique) and `name`. Each needs at least one core signal, and should have a strong one too, because level 4 needs an assessed strong signal (`docs/scoring.md`) |
| `[[signals]]` | `id` (unique), `dimension` (must exist), a yes/no `question`, `weight` (`core` or `strong`), and an optional `stage` (a stage id of the problem). If the interview never reaches that stage, code sets the signal to `not_assessed` and ignores the model's answer. An optional `computed` (`visible_tests_run`) names a fact that code uses to answer the signal. The model is not asked about it |
| `[[caps]]` | `id`, `dimension`, `max_level` (1 to 4) and exactly one condition: `hint_level_at_least` (1 to 3) or `hidden_pass_rate_below` (above 0, up to 1). Applied after the level rule |

**One rubric per job level.** A problem folder holds `rubric-mid.toml` and `rubric-senior.toml`, or a plain `rubric.toml`, which is the senior rubric, as every rubric was before job levels. A folder with both `rubric.toml` and `rubric-senior.toml` fails to load. A job level is the level a session practises for, and picks the rubric. It is not the 1 to 4 level a rubric gives a dimension. The interviewer's leak guard checks the text of every rubric in the folder.

## Round types

`interview_type` names a round type. `content_format/round_types.py` holds one entry for each, and code asks the entry what a round needs, never the type's name. `web/src/app/roundTypes.ts` holds the page's side. A test fails on any comparison with a type's name outside these two files.

| Type | Code files and editor | Board | Stated numbers checked | Listener calls it |
|---|---|---|---|---|
| `coding` | Yes | No | No | a coding interview |
| `design` | No | Yes | Yes | a system design interview |
| `case` | No | Yes | No | a case interview |
| `behavioural` | No | No | No | a behavioural interview |
| `sql` | Yes, in SQL | No | No | an SQL interview |

A case round is a conversation with the board open, for product, metrics and analytics questions. Its problem holds facts the candidate has to ask for, as a design problem does, and has no reference ranges: the stated number check reads system design turns, so a case problem with `[[reference_ranges]]` fails to load. A sample is in `tests/content_format/sample_case/`.

A behavioural round is talk only: the interviewer asks for one past situation at a time and follows up on what the candidate did and what came of it. A sample is in `tests/content_format/sample_behavioural/`.

An SQL round has the editor in SQL, the problem's tables beside it, and Run tests, which runs the query on DuckDB in the browser. Its problem must name `packages = ["duckdb"]`, or it fails to load. Its folder has `starter.sql` in place of `starter.py`, and `data.sql`, which creates the tables and their rows and which the candidate sees. The tests stay Python files: they get `query`, the candidate's SQL, and `run_sql(sql)`, which runs SQL on a new in-memory DuckDB built from `data.sql` and returns the rows as tuples, so a test reads `assert run_sql(query) == [("ana", 3)]`. A visible run also shows the query's first 20 rows, or the error it raised. A sample is in `tests/content_format/sample_sql/`, and `ds-second-week` is the first problem in `content/` to use the round. A hidden test may also add rows before the query, as in `run_sql("insert into users values (100, date '2026-04-06', 'IN');\n" + query)`, to check one case on its own.

No rubric of any round type may ask how a candidate sounds: a signal whose question names tone, confidence, enthusiasm, emotion, accent or charisma fails to load, because version 1 scores what a candidate said and did, never how they sound.

Each type also has two settings, `INTERVIEWLOOP_STUCK_MINUTES_<TYPE>` and `INTERVIEWLOOP_HINT_OFFER_MINUTES_<TYPE>`, for when a hint may be offered. A new type is a new entry in both tables and two new settings.

## role.toml

A role is a folder `content/roles/<id>/` holding `role.toml`, read by the same loader. The roles folder sits beside the problems folder.

| Field | Rule |
|---|---|
| `id`, `title`, `version` | Required, not empty. `id` is lower case letters, digits, `-` or `_`, and matches the folder's name |
| `levels` | Optional, `["senior"]` by default. The job levels a session of this role may choose, each once. The server does not start if a problem of the role has no rubric for one of them |
| `interviewer`, `position` | Required. The interviewer's system prompt opens "You are {interviewer} interviewing a candidate for {position}." (`docs/interviewer.md`) |
| `[[rounds]]` | At least one. Each has a `name` and one `problem`, the id of a problem folder. A role names a problem once |

When the server starts, every round must name a loaded problem, and every problem must be in exactly one role, or the server does not start. A command that loads one problem, such as `mock`, reads only the role that names it.

| Role | Rounds |
|---|---|
| `ai-engineering` | Coding: `token-budget`. System design: `shared-case` |
| `product-manager` | Product sense: `pm-lapsed-members`. Metrics: `pm-sharing-drop`. Behavioural: `pm-saying-no`. Mid-level and senior |
| `data-scientist` | SQL: `ds-second-week`. Experiment: `ds-checkout-test`. Coding: `ds-test-conversion`. Mid-level and senior |
| `data-analyst` | SQL: `da-store-revenue`. Metrics case: `da-order-value`. Mid-level and senior |
| `software-engineer` | Coding: `se-rate-limit`. Backend system design: `se-seat-holds`. Mid-level and senior |

## Leak checks

`leaked_strings(text, problem, rubric)` in `content_format/views.py` lists any signal id, question, cap id, range label or range number found in a text. The leak guard and `interviewloop review` use it (`docs/interviewer.md`, `docs/content-review.md`).

The content tests check what the app sends, for every problem in `content/` (`tests/content/test_sent_text.py`, run by `scripts/task.sh test-content`). The server is built as `interviewloop serve` builds it, with a model that records each request.

| What is sent | Must not hold |
|---|---|
| Every request of the interviewer, the listener and the number extractor | What `leaked_strings` finds, for any job level, or hint text. The number extractor may hold the range labels, which it is offered without their numbers |
| The problem the API returns, in the problem list, in a new session and in the test files | What `leaked_strings` finds, hint text, a stage goal or a fact |

The evaluator's prompt is not checked: it is given the rubric.

## Design problems

A design problem can carry `[[reference_ranges]]`, which code compares with the numbers a candidate states. Each range comes from numbers in the statement or the facts, and the working is in a `notes.md` beside `problem.toml`. A test recomputes every range from the statement or facts. The design problems are `content/problems/shared-case/` and `content/problems/se-seat-holds/`. No range bound may equal a number in the facts, because the interviewer's prompt holds the facts and the leak check fails.

## Check a folder

```text
python -m interviewloop.content_format content/problems/<id>
```

It prints the problem, the rubric version, and the core and strong signal count for each dimension. A sample pair for tests is in `tests/content_format/sample/`.

## Coding problem folders

A coding problem adds files next to the two TOML files. An SQL problem has the same files with `starter.sql` and `solution.sql` in place of the Python ones, and `data.sql` beside them (at most 200,000 characters). A folder that holds another round's files, such as `starter.py` in an SQL problem or `data.sql` in a coding one, fails to load. The server never imports any of them. It reads `starter.py` and `tests_visible.py` as UTF-8 text, with `\n` line ends, and sends that text to the browser (`docs/api.md`). It never sends `solution.py`, `tests_hidden.py` or `wrong/`. A coding problem must have `starter.py` (at most 100,000 characters) and `tests_visible.py` (at most 200,000), and a design problem must have neither. The server refuses to start otherwise.

```text
content/problems/<id>/
  problem.toml  rubric.toml
  starter.py        what the candidate sees: the signature and a docstring, no body
  solution.py       the reference
  tests_visible.py  a few tests the candidate can run
  tests_hidden.py   the tests only the evaluator runs
  wrong/            one wrong solution per file, named for its mistake
```

Tests are plain Python: functions named `test_*` that use `assert`, with no imports. They run in a copy of the solution's namespace, so they use its names directly, and a helper in the test file does not replace the candidate's own function of the same name. The copy is made once, after the solution loads: if the solution's code later binds a global name to a new value, or a test does, the other does not see it. Test what a function returns, not a global it sets. They use no threads, network, clock or randomness, so they give the same result in CPython and in Pyodide.

Only the `test_*` functions that the test file defines are run and counted. A `test_*` function in the candidate's code adds nothing to the totals. If it has the same name as one of the problem's tests, the problem's test is the one that runs.

`tools/problem_runner/run_suite.py` runs one solution against one test file and prints `{"passed", "failed", "failures", "error"}`. With `--sql DATA.sql` it runs a query instead, and adds `preview`: the query's columns, its first 20 rows as text, whether there were more, and its error, if any. `tools/pyodide/run.mjs` runs the same cases in Pyodide. Both are trusted code that executes the files it is given, so they run only on our own content.

```text
scripts/task.sh install        also installs Pyodide (tools/pyodide, version pinned by its lockfile)
scripts/task.sh test-content   runs tests/content, and fails if Pyodide is missing
```

`tests/content/` checks that the reference passes every test, that each wrong solution (`wrong/*.py`, or `wrong/*.sql` for an SQL problem) fails the hidden tests listed for it in a table, and that Pyodide and CPython give identical results. The plain `scripts/task.sh test` skips the Pyodide comparison when Node or Pyodide is not installed.

## Problems

| Id | Type | Statement |
|---|---|---|
| `token-budget` | coding | Fit chat messages into a token budget, keeping pinned messages, the last user message and tool call pairs |
| `shared-case` | design | Support agents sharing one customer case: load, tokens and how agents avoid overwriting each other. The numbers behind its reference ranges are in its `notes.md` |
| `pm-lapsed-members` | case | A library network wants lapsed members back: pick the users, shape a first version for a small team, and say how to measure it. Mid-level and senior rubrics |
| `pm-sharing-drop` | case | Fewer people post on a neighbourhood giveaway app: split the drop, find the cause and set next quarter's goal. Mid-level and senior rubrics |
| `pm-saying-no` | behavioural | A time the candidate said no, or not now, to someone important. Mid-level and senior rubrics |
| `ds-second-week` | sql | A language-learning app's second-week return rate for each signup week, on DuckDB. Mid-level and senior rubrics |
| `ds-checkout-test` | case | Design an A/B test of a one-page checkout, then read results with a broken split, a fading lift and more complaints, and decide. Mid-level and senior rubrics |
| `ds-test-conversion` | coding | Conversion by variant from raw assignments and orders, with pandas. Mid-level and senior rubrics |
| `da-store-revenue` | sql | A bakery chain's net revenue per store and month after refunds, and the change from the month before, on DuckDB. Mid-level and senior rubrics |
| `da-order-value` | case | The average order value rose 12%: check it, split it, find that a higher free-delivery minimum caused it, and say what to watch instead. Mid-level and senior rubrics |
| `se-rate-limit` | coding | Let each client through at most so many requests in any window of seconds, with a sliding window. Mid-level and senior rubrics |
| `se-seat-holds` | design | Seat holds for a concert ticket sale: show the seat map, take holds and confirm sales so no seat is sold twice. The numbers behind its reference ranges are in its `notes.md`. Mid-level and senior rubrics |
