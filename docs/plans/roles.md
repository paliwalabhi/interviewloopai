# Plan: more roles

Status: decisions D1 to D8 answered by the owner on 2026-12-23. Not started. Rules: [AGENTS.md](../../AGENTS.md). Scope: [scope.md](../scope.md). This plan changes parts of scope.md, the roadmap and AGENTS.md, listed under "Decisions". R0 writes those changes into the docs.

Today the product has one role, Senior Software Engineer (AI engineering), and two round types, coding and system design. The goal is a product that can take any job later, tech or not. This plan makes the role a data file and adds the tech roles that cover the most job seekers for the fewest roles built.

## Which roles, and why

The shares below are of 18,752 live tech job postings on LinkedIn and Naukri in India, collected from 2026-09-26 to 2026-10-26, from a PrepNPlaced report as given by [Careers360](https://news.careers360.com/tech-hiring-india-2026-entry-senior-level-jobs-data-engineering-share-doubles-freshers-experienced-linkedin-naukri-job-posting) on 2026-10-27. They are one month in one country, read from a news report, not from the raw data. In the United States, software developers were the largest computer and mathematical occupation in May 2022, at 1,534,790 jobs, ahead of quality assurance at 196,420 and data scientists at 159,630 ([BLS](https://www.bls.gov/opub/ted/2023/software-developers-was-the-largest-computer-and-mathematical-occupation-in-may-2022.htm)), which is the same order for the roles both sources name.

| Role | Share of postings | Why it is in, and in this order |
|---|---|---|
| Product manager | Not in the report's list. "Program manager" is 5.6%, a different job | The owner can find testers for it. It needs no code |
| Data scientist | 4.4% | The owner can find testers for it |
| Data analyst | 13.5% | The second largest group. Uses the SQL and case rounds built for the two above |
| Software engineer, backend and full stack | 20.3% and 5.0% | The largest group. Reuses the coding and design rounds with new questions |
| Data engineer | 7.7%, up from 4.3% in July 2026 | SQL, Python coding and design, all built by then |
| DevOps or SRE | 9.0% | Design reused for infrastructure. Adds an incident round |
| Later: QA or SDET | 6.7% | Python coding on writing tests |
| Later: roles outside tech | | A new role folder, and new round types where needed. The behavioural round built here serves them |

Software engineer, data analyst, DevOps and data engineer together are 55.5% of the postings in the report. With data scientist and QA they are 66.6%. Product manager and data scientist come first by the owner's choice (2026-12-23), because testers are easier to find for them, not because they are the largest.

## What each role gets

Each role gets new questions written for it. A round type is reused, never another role's question. For now each role has **one question per round**, and each question has **two rubrics, one for mid-level and one for senior** (D1). A set of questions per role and round is future scope (see the end of this plan and the [roadmap](../roadmap.md#future-scope)).

"Job level" below means mid-level or senior. It is not the 1 to 4 level a rubric gives a dimension.

| Role | Round | Round type | New or reused machinery |
|---|---|---|---|
| Product manager | Product sense: shape a product for a user need | case | New: the case round |
| | Metrics: pick a goal metric, diagnose a drop | case | Reuses facts and reference ranges from design |
| | Behavioural: a past project, a conflict, a hard call | behavioural | New: the behavioural round (D6) |
| Data scientist | SQL: answer a question from tables | sql | New: the SQL round, on DuckDB (D4) |
| | Experiment: design and read an A/B test | case | Reused |
| | Coding: a statistic with pandas | coding | Reused, with pandas (D5) |
| Data analyst | SQL | sql | Reused |
| | Metrics case | case | Reused |
| Software engineer | Coding | coding | Reused |
| | Backend system design | design | Reused |
| Data engineer | SQL | sql | Reused |
| | Coding: a data transform in Python | coding | Reused |
| | Pipeline design | design | Reused |
| DevOps or SRE | Infrastructure design | design | Reused |
| | Incident: find the cause from logs and metrics | incident | New: the incident round, the debugging type of roadmap Phase 5 |

That is 15 questions and 30 rubrics. Every question needs what a question needs today: an original problem, the owner's review of the problem and of each rubric, and for each rubric planted weak, mid and strong sessions with hand labels, so 90 planted sessions in all. Each new round type also needs the six checks of scope.md's "Checking the evaluator". The bars do not move. The AI engineering role stays senior only.

## Decisions

| # | Question | Answer | What it costs |
|---|---|---|---|
| D1 | Roles beyond AI engineering in version 1 | **Decided:** the six above, each at mid-level and senior. scope.md's "Out until later" loses "other roles and topics (including ... general backend design)" and "other ... levels" for these roles | Two rubrics per question, so twice the rubric writing, review, planted sessions and paid checks. Every new rubric is unvalidated, labelled as such |
| D2 | When it starts. Phase 2 and Phase 3 are not closed | **Decided:** now, beside them, as A1 of phase-3.md did for Phase 3. Their open items are still built | R0 edits `docs/roadmap.md` and `AGENTS.md`, which F7 of phase-2-conversation-flow.md also edits, so whichever merges second takes a merge. New roles may merge on unclosed phases |
| D3 | New round types | **Decided:** case, sql and incident, plus behavioural from D6 | Four more interview types to check |
| D4 | How SQL runs | **Decided:** DuckDB, in the browser. The Pyodide 314.0.8 that `web/package.json` pins lists `duckdb` 1.5.1 in its `pyodide-lock.json`, so it runs in the existing Pyodide worker and adds no npm package. The server runs no candidate SQL | The wheel is not in the npm package: `scripts/task.sh install` must fetch it and its hash must match the lock, and the browser loads it the first time a SQL round opens. DuckDB joins the Stack table |
| D5 | pandas for the data scientist's coding round | **Decided:** yes, loaded only for a problem that asks for it. pandas 3.0.2 is in the same lock and needs numpy, python-dateutil, pytz and six | Five more wheels fetched and served the same way, and a longer first load for that round. Problem tests that use pandas must still give the same result in CPython and Pyodide |
| D6 | A behavioural round for product manager | **Decided:** now, built as its own round type, before product manager | Pulls part of Phase 5 forward. Behavioural answers are about the candidate's own past, so transcripts hold more personal detail: the existing rules hold (no audio stored, no tester transcripts committed, no tone analysis) |
| D7 | Paid checks for new rubrics | **Decided:** as A3 of phase-3.md. Built and tested with fakes and no keys. The owner runs the paid checks on Haiku on their own machine, with a budget they set | Faults in the evaluator on new rubrics show up late |
| D8 | When a role is done | **Decided:** each role closes on its own, once one tester has finished one interview of each of its rounds, at one job level, on their own install | A role with no tester stays open |

- [x] D1 (owner, 2026-12-23)
- [x] D2 (owner, 2026-12-23)
- [x] D3 (owner, 2026-12-23)
- [x] D4 (owner, 2026-12-23)
- [x] D5 (owner, 2026-12-23)
- [x] D6 (owner, 2026-12-23)
- [x] D7 (owner, 2026-12-23)
- [x] D8 (owner, 2026-12-23)

## Design

**A role is data.** A role is a folder in `content/roles/<id>/` with a `role.toml`: its id, title, the job levels it offers, the areas it covers, and its rounds, each naming a round type and one problem id. The interviewer prompt takes the role's title and areas from that file, in place of the AI engineering role written into `SYSTEM_PROMPT` in `interviewer/prompt.py` today. A problem stays in `content/problems/` and names its round type in `interview_type` as now. A non-tech role later is a new folder, plus new round types where it needs them.

**A job level picks a rubric.** A problem folder holds one rubric per job level it offers, such as `rubric-mid.toml` and `rubric-senior.toml`, with a `job_level` field. Today's `rubric.toml` is read as the senior rubric, so saved sessions still load. A session records the job level at its start, the evaluator scores with that rubric, and the scorecard and history show the level. The interviewer never sees a rubric, at either level.

**A round type is one entry in a list.** `InterviewType` is `Literal["coding", "design"]` in `content_format/models.py`, and code branches on it in `settings.py` (hint timing), `content_format/load.py` (which files a problem needs), `interviewer/numbers.py` (estimate checks), the CLI, the simulator, the API and `web/src/app/SessionPage.tsx` and `ProblemPicker.tsx`. R2 replaces those branches with one table of round types. Each entry says which workspace the page shows (code editor and its language, board, none), which files a problem folder must have, whether numbers are checked against reference ranges, and its hint timing. The setting names `INTERVIEWLOOP_STUCK_MINUTES_CODING`, `..._DESIGN` and the `HINT_OFFER` pair keep working.

**The case round** is a conversation with the board open and no editor, like design without the architecture stages. A problem holds facts the candidate has to ask for, as design does. It has no reference ranges for now (R4).

**The behavioural round** is a conversation with no board and no editor. The interviewer asks for one past situation at a time and follows up on what the candidate did and what came of it. Signals ask about what the candidate said they did, never about tone, confidence or how they sound.

**Pyodide packages.** The web worker loads Pyodide from the server's own `/pyodide/`. R7 adds a pinned list of extra packages (DuckDB first, then pandas and what it needs) that `scripts/task.sh install` fetches from the Pyodide release for 314.0.8, checks against the hashes in `pyodide-lock.json` and serves beside Pyodide, so nothing loads from a third-party site during an interview. A problem names the packages it needs, and the worker loads only those.

**The SQL round** shows the tables and a few rows, an SQL editor, and a Run button that runs the query on DuckDB in the Pyodide worker, on an in-memory database built from the problem's data. Hidden checks compare the final query's result with the reference result. Results from the browser keep their `provenance`, as test results do.

**The incident round** gives a symptom, holds logs, metrics and recent changes as facts, and has the candidate find the cause, the fix and what stops it coming back.

## Order

| PR | Change | Depends on | Owner review |
|---|---|---|---|
| R0 | Docs: the decisions into scope.md, the roadmap and AGENTS.md | D1 to D8 | Yes |
| R1 | Role files, with AI engineering moved into one and no change in behaviour | R0 | Yes |
| R2 | Round types as one list in place of the coding and design branches | R1 | Yes |
| R3 | Job levels: a rubric per level, chosen at the start and shown on the scorecard | R2 | Yes |
| R4 | The case round | R3 | Yes |
| R5 | The behavioural round | R3 | Yes |
| R6 | Product manager: product sense, metrics and behavioural questions | R4, R5 | Yes |
| R7 | Pyodide packages, DuckDB first | R3 | Yes |
| R7b | The SQL round on DuckDB | R7 | Yes |
| R8 | pandas for coding problems that ask for it | R7 | Yes |
| R9 | Data scientist: SQL, experiment and pandas coding questions | R4, R7b, R8 | Yes |
| R10 | Data analyst: SQL and metrics questions | R4, R7b | Yes |
| R11 | Software engineer: coding and backend design questions | R3 | Yes |
| R12 | Data engineer: SQL, coding and pipeline design questions | R7b | Yes |
| R13 | The incident round, and DevOps or SRE | R3 | Yes |
| G | Exit check, one role at a time (D8) | the role's PRs | Yes |

**One series**, as in phase-3.md: one stack of PRs, bottom to top R0 to R13, each branched from the one below. A fix to a lower PR is committed on its branch and merged forward. A pushed branch is never rebased or force-pushed.

```mermaid
graph LR
  R0 --> R1 --> R2 --> R3
  R3 --> R4 & R5 & R7 & R11 & R13
  R4 & R5 --> R6
  R7 --> R7b & R8
  R7b --> R12
  R4 & R7b & R8 --> R9
  R4 & R7b --> R10
```

Every PR writes its failing test first as its own commit, adds a changelog line, updates the docs it changes and passes `scripts/task.sh check`. Tests never call a real service.

## R0: Write the decisions into the docs

- [x] Depends on: D1 to D8, ticked by the owner on 2026-12-23
- [x] Edits: `docs/scope.md`, `docs/roadmap.md`, `AGENTS.md`, `docs/plans/roles.md`, `CHANGELOG.md`. `git diff --stat docs/plan-roles` lists only these five
- [x] Builds: scope.md's goal, a "More roles" table, the Roles, Interview types and Code execution rows, and "Out until later" follow D1, D3, D4, D5 and D6. The roadmap's Phase 5 row notes the incident and behavioural rounds pulled forward (D2, D6). AGENTS.md's project line, status, layout line for `content/` and Candidate code row follow D1, D2, D4 and D5
- [x] Result: `grep -n "AI engineering" docs/scope.md AGENTS.md` on 2026-12-23 finds five lines, each naming it as one role among the others or as the role of its own section
- [x] Unit: none, docs only
- [x] Live: none
- [x] Perf: none

## R1: Role files

- [x] Depends on: R0 (#169)
- [x] Edits: `content/roles/`, `src/interviewloop/content_format/`, `src/interviewloop/interviewer/prompt.py`, `src/interviewloop/api/`, `web/src/app/ProblemPicker.tsx`, `web/src/api/schemas.ts`, `docs/content-format.md`, `docs/api.md`, `docs/web.md`, the tests of those, `CHANGELOG.md`. Amended: `interviewer/reply.py`, `server.py`, `cli.py` and `simulate/command.py`, which build the interviewer and now pass it the roles; `tools/live_checks/replay.py`, which does too and still runs a checkout from before role files; `web/src/api/client.ts` and `web/src/styles.css` for the list; `docs/cli.md` and `docs/interviewer.md`, which describe the startup check and the prompt; and this plan
- [x] Builds: `role.toml` and its loader, which fails on an unknown problem, a problem in no role or in two, and a folder that does not match its id. `content/roles/ai-engineering/role.toml` holds today's role and its two problems. The prompt reads the role. `GET /api/roles` lists the roles, a new route, so `GET /api/problems` is unchanged. The picker groups problems under their role
- [x] Result: the system prompt for the two current problems is the same text as on `main`: `test_the_system_prompt_for_the_ai_engineering_role_is_the_text_used_before_role_files` compares it with the text saved from `main` at d3e3fa0. The picker shows one role with its two interviews: `ProblemPicker.test.tsx` checks the grouping and the heading. It was not seen in a browser here, where Playwright's browser could not be installed
- [x] Unit: `tests/content_format/test_roles.py` (11 cases), the prompt test above, `test_roles_list_each_role_with_its_rounds`, `test_a_problem_that_no_role_names_stops_startup`, `test_the_served_app_lists_the_roles_from_content`, and the client and picker tests in `web/`. Red at 01e0235: collection fails with no `load_roles`
- [x] Live: none
- [x] Perf: none

## R2: Round types as one list

- [x] Depends on: R1 (#170)
- [x] Edits: `src/interviewloop/content_format/`, `settings.py`, `cli.py`, `server.py`, `interviewer/`, `simulate/`, `api/models.py`, `web/src/app/SessionPage.tsx`, `web/src/app/ProblemPicker.tsx`, `web/src/api/schemas.ts`, `docs/content-format.md`, the tests of those, `CHANGELOG.md`. Amended: `events/types.py`, whose session metadata named the two types itself, and `web/src/app/roundTypes.ts`, the page's half of the table. `api/models.py`, `schemas.ts` and `CHANGELOG.md` were not needed: nothing a user or caller sees changes
- [x] Builds: `content_format/round_types.py` and `web/src/app/roundTypes.ts`, with coding and design as their only entries, and `settings.hint_timings()`. The replay check keeps its own two hint timings, so that it still runs a checkout from before this change
- [x] Result: `test_no_code_outside_the_tables_compares_with_a_round_type_name` scans `src/` and `web/src/` and finds no comparison with "coding" or "design" outside the two tables. Every existing test passes, with one change of a parameter's type in `tests/content_format/test_load.py`
- [x] Unit: `tests/content_format/test_round_types.py` (4 cases) and `web/src/app/roundTypes.test.ts` (3). Red at fb06ba9: collection fails with no `ROUND_TYPES`
- [x] Live: none
- [x] Perf: none

## R3: Job levels

- [x] Depends on: R2 (#171)
- [x] Edits: `src/interviewloop/content_format/`, `events/`, `session/`, `evaluator/`, `api/`, `web/src/app/`, `web/src/api/schemas.ts`, `docs/content-format.md`, `docs/event-log.md`, `docs/scoring.md`, `docs/api.md`, `docs/web.md`, the tests of those, `CHANGELOG.md`. Amended: `interviewer/leak.py`, so the leak guard checks every level's rubric; `server.py` and `cli.py`, which load the rubrics and score with the session's level; `web/src/api/client.ts`, `web/src/history/HistoryList.tsx` and `web/src/styles.css`; `docs/cli.md`; and this plan
- [x] Builds: rubric files per job level, the job level in the session's metadata (the log's first record, ahead of the first event), `job_level` on `POST /api/sessions`, the level choice on the problem list for a role with more than one level, and the level beside the session's title and in history. The scorecard itself is unchanged: the session page that shows it names the level
- [x] Result: a session saved before levels reads as senior (`test_a_session_saved_before_job_levels_reads_as_senior`), and the two current problems load their plain `rubric.toml` as the senior rubric, so their sessions score as on `main`: every existing scoring test passes unchanged
- [x] Unit: `tests/content_format/test_job_levels.py` (9 cases), the service, store, routes and scoring tests named for job levels, `test_the_text_of_a_rubric_for_another_job_level_is_a_leak_too`, and the level choice, client and history tests in `web/`. Red at 5c1430d: collection fails with no `load_rubrics`
- [x] Live: none
- [x] Perf: none

## R4: The case round

- [x] Depends on: R3 (#172)
- [x] Edits: the round type tables (`content_format/round_types.py`, `web/src/app/roundTypes.ts`), `content_format/models.py` and `load.py`, `settings.py`, `.env.example`, `web/src/api/schemas.ts`, `docs/content-format.md`, `docs/api.md`, the tests of those, `CHANGELOG.md`, this plan. `SessionPage.tsx` needed no change: it reads the table
- [x] Builds: the case entry, board and no editor, with facts. Changed from the design above: a case problem has no reference ranges for now, because the stated number check's prompt is written for system design turns. A metrics question that needs estimates checked waits for that prompt to cover cases
- [x] Result: `tests/content_format/sample_case/` loads and runs end to end with a scripted interviewer (`test_a_case_interview_runs_end_to_end_with_a_scripted_interviewer`)
- [x] Unit: `tests/content_format/test_case_round.py` (4 cases), the case test in `test_round_types.py`, and the case test in `web/src/app/roundTypes.test.ts`. Red at ae3fd41
- [x] Live: none
- [x] Perf: none

## R5: The behavioural round

- [x] Depends on: R3 (#172), stacked on R4 (#173)
- [x] Edits: the round type tables, `content_format/models.py` and `load.py`, `settings.py`, `.env.example`, `web/src/api/schemas.ts`, `docs/content-format.md`, `docs/api.md`, the tests of those, `CHANGELOG.md`, this plan
- [x] Builds: the behavioural entry, with no editor, no board and no number checks. A signal that asks about tone, confidence, enthusiasm, emotion, accent or charisma fails to load in any rubric, so the rule in D6 and AGENTS.md is checked by code
- [x] Result: `tests/content_format/sample_behavioural/` loads and runs end to end with a scripted interviewer (`test_a_behavioural_interview_runs_end_to_end_with_a_scripted_interviewer`)
- [x] Unit: `tests/content_format/test_behavioural_round.py` (6 cases), and the behavioural tests in `test_round_types.py` and `web/src/app/roundTypes.test.ts`. Red at cc81f9b
- [x] Live: none
- [x] Perf: none

## R6: Product manager

- [x] Depends on: R4 (#173), R5 (#174)
- [x] Edits: `content/problems/pm-lapsed-members/`, `content/problems/pm-sharing-drop/`, `content/problems/pm-saying-no/`, `content/roles/product-manager/`, `docs/content-format.md`, `tests/content/`, `CHANGELOG.md`, this plan. Amended: test helpers and four tests that assumed content held only the two AI engineering problems. Amended for the planted sessions: `fixtures/product-manager/`, `checks/context.py` and `evaluator/score.py`, which took the senior rubric for every session, `docs/planted-sessions.md`, `docs/checking.md`, `docs/scoring.md` and their tests
- [x] Builds: three original problems, each with facts, stages, a hint ladder and a mid-level and a senior rubric, and the role file offering both levels
- [x] Owner review: each problem and each of the six rubrics, before use. Signed off by the owner in the project chat on 2026-12-23, after #175 merged
- [x] Planted sessions: a weak, a mid and a strong session with hand labels for each rubric, 18 in all, written after the owner's review so they test the reviewed text. `fixtures/product-manager/`, written by its `make_sessions.py`; `tests/fixtures/test_pm_planted.py` (123 cases) passes, and the labels rank weak below mid below strong for all six rubrics. Red at 23dbc29: no session files
- [ ] Owner review of the 18 sets of labels, before any model is run against them
- [ ] Result: the problem list shows Product Manager with a choice of Mid-level or Senior and its three rounds, and each round runs and scores with the chosen level's rubric
- [x] Unit: `tests/content/test_product_manager.py` (3 cases). Red at 6aa1014. For the planted sessions: `tests/fixtures/test_pm_planted.py`, `test_each_product_manager_session_is_checked_against_its_job_levels_rubric`, `test_a_session_at_a_level_its_problem_has_no_rubric_for_stops_the_run` and `test_the_command_scores_a_mid_level_session_with_the_mid_level_rubric`
- [ ] Live (paid, D7): the six checks of scope.md on Haiku, on the planted sessions, handed back: `interviewloop check --model anthropic:claude-haiku-5-5 --fixtures fixtures/product-manager --yes-spend` (`docs/checking.md`)
- [ ] Live (tester, D8): one tester finishes each round at one level

## R7: Pyodide packages

R7 was one PR for the packages and the SQL round. It is split in two (2026-12-23), so that each can be read in one sitting: R7 serves the packages, and R7b builds the SQL round on them.

- [x] Depends on: R3 (#172)
- [x] Edits: `scripts/fetch_pyodide_packages.mjs`, `web/package.json` (its `postinstall` runs the script, so `npm --prefix web ci` in `docs/install.md` fetches the packages too), `.gitignore`, `web/vite.config.ts`, `web/src/app/SessionPage.tsx`, `web/src/runner/`, `web/src/api/schemas.ts`, `web/e2e/`, `src/interviewloop/content_format/`, `src/interviewloop/api/models.py`, `tools/pyodide/run.mjs`, `pyproject.toml`, `uv.lock`, `tests/content_format/`, `tests/content/`, `tests/api/`, `docs/content-format.md`, `docs/web.md`, `docs/install.md`, `docs/api.md`, `AGENTS.md`, `CHANGELOG.md`, this plan
- [x] Builds: `problem.toml` takes `packages`, from a fixed list that holds only `duckdb` for now, and an unknown name fails to load. `scripts/task.sh install` fetches each listed package from Pyodide's release files for 314.0.8 (`https://cdn.jsdelivr.net/pyodide/v314.0.8/full/`, the address Pyodide gives for its release files), checks it against the sha256 in `pyodide-lock.json` and keeps it in `web/pyodide-packages/`, which git ignores. The dev server and the build serve those files under `/pyodide/` beside Pyodide, and the build fails with a message if one is missing. `GET /api/problems` returns each problem's `packages`, and the worker loads them before the 5 second limit starts, as loading Pyodide is. The problem tests' Pyodide runner loads them from the same folder. CPython gets `duckdb` as a dev dependency, so that problem tests that use it run in both: 1.5.1, the version in Pyodide, on Python 3.11 to 3.14, and 2.0.1 on 3.15, the first release with a wheel for it
- [x] Result: `scripts/task.sh install` prints one line per package with its hash checked, and a file whose hash does not match stops it with exit 1 and the file's name. The built app serves the DuckDB wheel under `/pyodide/` with the hash in Pyodide's lock (a browser test), and a sample problem that queries DuckDB gives the same test results in Pyodide and in CPython. No problem in `content/` names a package yet, so no browser test runs one: R7b's SQL problem is the first. CI on #179: the install printed `pyodide package duckdb: duckdb-1.5.1-cp314-cp314-pyemscripten_2026_0_wasm32.whl: sha256 matches pyodide-lock.json`, `e2e/pyodide-packages.spec.ts` passed, and `tests/content/test_pyodide_packages.py` passed in Pyodide. `test_a_file_whose_hash_does_not_match_stops_the_install` checks the exit 1
- [x] Unit: `tests/content_format/test_packages.py` (7), `tests/test_fetch_pyodide_packages.py` (4), `tests/content/test_pyodide_packages.py`, the runner, suite and decoder tests in `web/src/`, and `e2e/pyodide-packages.spec.ts`. Red at 69743fe
- [x] Live: none
- [x] Perf: none. Loading a package counts as loading time, never as the candidate's 5 seconds

## R7b: The SQL round

- [x] Depends on: R7 (#179)
- [x] Edits: `src/interviewloop/content_format/`, `src/interviewloop/api/`, `src/interviewloop/settings.py` and `.env.example` (the round's hint settings), `src/interviewloop/interviewer/leak.py` (so `solution.sql` counts as the answer), `tests/interviewer/`, `tools/problem_runner/run_suite.py`, `tools/pyodide/run.mjs`, `web/src/app/`, `web/src/editor/`, `web/src/runner/`, `web/src/api/`, `web/src/styles.css`, `web/e2e/`, `tests/content_format/`, `tests/content/`, `tests/content_helpers.py`, `tests/api/`, `docs/content-format.md`, `docs/web.md`, `docs/api.md`, `CHANGELOG.md`, this plan
- [x] Builds: the `sql` round type: an editor in SQL mode, no board, and `packages = ["duckdb"]` required. Its problem folder has `starter.sql`, `data.sql` (the tables and their rows), `tests_visible.py` and optionally `tests_hidden.py` and `solution.sql`. `GET /api/problems` returns `data_sql`, and the page shows it as the tables beside the editor. `run_suite.py` takes a language: for SQL the tests get `query`, the candidate's SQL, and `run_sql(sql)`, which runs SQL on a new in-memory DuckDB built from `data.sql` and returns the rows, so the test files stay Python and run the same in CPython and Pyodide. A visible run also returns the first 20 rows of the query, or its error, and the page shows them under the test result. Code snapshots of an SQL round say `sql`
- [x] Result: a sample SQL problem under `tests/` runs in the browser: the starter query fails a visible test and shows its rows, and the reference query passes (a browser test on the fake server). The same sample gives the same results in CPython and Pyodide. No SQL problem ships in `content/` yet; R9, R10 and R12 add them. CI on #180: `e2e/sql-round.spec.ts` passed, and `tests/content/test_pyodide_packages.py::test_pyodide_runs_an_sql_problem_as_cpython_does` passed
- [x] Unit: `tests/content_format/test_sql_round.py` (11), the SQL case in `tests/content/test_pyodide_packages.py`, the SQL leak test in `tests/interviewer/test_leak_guard.py`, and the round type, decoder, runner, suite and result tests in `web/src/`. Red at e2e5b8d, and the leak test at d6d23e6
- [x] Live: none
- [x] Perf: the first SQL run loads DuckDB, which counts as loading time; the browser test logged `Pyodide and DuckDB cold load: 2789 ms` on CI for #180

## R8: pandas

- [x] Depends on: R7 (#179), merged
- [x] Edits: `src/interviewloop/content_format/models.py`, `tools/pyodide/packages.json`, `pyproject.toml`, `uv.lock`, `tests/content_format/`, `tests/content/`, `web/e2e/pyodide-packages.spec.ts`, `docs/content-format.md`, `docs/web.md`, `AGENTS.md`, `CHANGELOG.md`, this plan
- [x] Builds: `pandas` joins the list of packages a problem may name, so the install fetches it and what it depends on (numpy, python-dateutil, pytz and six) from the same release files, checked against Pyodide's lock, and the app serves them. A problem loads pandas only when it names it. CPython gets pandas as a dev dependency for the problem tests: 3.0.2 with numpy 2.4.6, the versions in Pyodide, on Python 3.11 to 3.14, and 3.1.2 with numpy 2.5 on 3.15, the first releases with wheels for it
- [x] Result: the built app serves pandas and its four dependencies under `/pyodide/` with the hashes in Pyodide's lock (the browser test), and a sample problem that uses pandas gives the same test results in Pyodide and CPython. No problem in `content/` uses pandas yet; R9 adds the data scientist's coding question
- [x] Unit: `tests/content_format/test_packages.py`, `tests/content/test_pyodide_packages.py` and `e2e/pyodide-packages.spec.ts`; red on f76d198 (2 failed), green on CI for #181, where the install logged `sha256 matches pyodide-lock.json` for pandas and its four dependencies and the browser test passed
- [x] Live: none
- [x] Perf: none. Loading pandas counts as loading time, never as the candidate's 5 seconds

## R9: Data scientist

- [x] Depends on: R4 (#173), R7b (#180), R8 (#181), all merged
- [x] Edits: `content/problems/ds-second-week/`, `content/problems/ds-checkout-test/`, `content/problems/ds-test-conversion/`, `content/roles/data-scientist/`, `docs/content-format.md`, `tests/content/`, `tests/content_helpers.py`, `CHANGELOG.md`, this plan. Amended: `tests/api/test_serve.py`, whose served role list now names three roles. The planted sessions come in their own PR after the owner's review, as for R6, and add `fixtures/data-scientist/`, `docs/planted-sessions.md`, `docs/checking.md`, `tests/fixtures/test_ds_planted.py` and a language argument for `run_source` in `tests/content_helpers.py`
- [x] Builds: three original problems, each with stages, a hint ladder and a mid-level and a senior rubric, and the role file offering both levels. SQL: second-week return rate for each signup week, on DuckDB. Experiment: design an A/B test of a checkout change and read its results, as a case. Coding: conversion by variant from raw assignments and orders, with pandas. The SQL and coding problems have a reference, visible and hidden tests, and wrong solutions, each failing the hidden tests a table lists for it, in CPython and Pyodide
- [x] Owner review: each problem and each of the six rubrics, before use. Signed off by the owner in the project chat on 2026-12-24
- [x] Planted sessions: a weak, a mid and a strong session with hand labels for each rubric, 18 in all, written after the owner's review (signed off 2026-12-24). `fixtures/data-scientist/`, written by its `make_sessions.py`; `tests/fixtures/test_ds_planted.py` (177 cases) passes on CI for #186, and the labels rank weak below mid below strong for all six rubrics. Red at 2952324: no session files
- [ ] Owner review of the 18 sets of labels, before any model is run against them
- [ ] Result: the problem list shows Data Scientist with a choice of Mid-level or Senior and its three rounds, and each round runs and scores with the chosen level's rubric
- [x] Unit: `tests/content/test_data_scientist.py` (20 cases), and `test_the_data_scientist_problems_give_the_same_results_in_pyodide` for the references, starters and wrong solutions of the SQL and coding problems. Red at fa199ab, green on CI for #185. `interviewloop review` reports no findings on the three problems
- [ ] Live (paid, D7): the six checks of scope.md on Haiku, on the planted sessions, handed back
- [ ] Live (tester, D8): one tester finishes each round at one level

## R10: Data analyst

- [x] Depends on: R4 (#173), R7b (#180), both merged
- [x] Edits: `content/problems/da-store-revenue/`, `content/problems/da-order-value/`, `content/roles/data-analyst/`, `docs/content-format.md`, `tests/content/`, `tests/api/test_serve.py` (the served role list), `CHANGELOG.md`, this plan. The planted sessions come in their own PR after the owner's review, as for R9, and add `fixtures/data-analyst/`, `docs/planted-sessions.md`, `docs/checking.md` and their tests
- [x] Builds: two original problems, each with stages, a hint ladder and a mid-level and a senior rubric, and the role file offering both levels. SQL: each store's net revenue per month after refunds, and the change from the month before, on DuckDB. Metrics: why the average order value rose, as a case. The SQL problem has a reference, visible and hidden tests, and wrong queries, each failing the hidden tests a table lists for it, in CPython and Pyodide. Every dimension of every rubric has a strong signal, and the hint signal is never core, as #187 and #189 made the earlier rubrics
- [x] Owner review: each problem and each of the four rubrics, before use. Signed off by the owner in the project chat on 2026-12-24
- [x] Planted sessions: a weak, a mid and a strong session with hand labels for each rubric, 12 in all, written after the owner's review (signed off 2026-12-24). `fixtures/data-analyst/`, written by its `make_sessions.py`; `tests/fixtures/test_da_planted.py` (113 cases) passes on CI for #193, and the labels rank weak below mid below strong for all four rubrics. Red at ad34299: no session files
- [ ] Owner review of the 12 sets of labels, before any model is run against them
- [ ] Result: the problem list shows Data Analyst with a choice of Mid-level or Senior and its two rounds, and each round runs and scores with the chosen level's rubric
- [x] Unit: `tests/content/test_data_analyst.py` (13 cases), and `test_the_data_analyst_sql_problem_gives_the_same_results_in_pyodide` for the reference, the starter and the wrong queries. Red at b125568, green on CI for #192. `interviewloop review` reports nothing on either problem
- [ ] Live (paid, D7): the six checks of scope.md on Haiku, on the planted sessions, handed back
- [ ] Live (tester, D8): one tester finishes each round at one level

## R11: Software engineer

- [x] Depends on: R3 (#172), merged
- [x] Edits: `content/problems/se-rate-limit/`, `content/problems/se-seat-holds/`, `content/roles/software-engineer/`, `docs/content-format.md`, `tests/content/`, `tests/api/test_serve.py` (the served role list), `CHANGELOG.md`, this plan. The planted sessions come in their own PR after the owner's review, as for R9 and R10, and add `fixtures/software-engineer/`, `docs/planted-sessions.md`, `docs/checking.md` and `tests/fixtures/test_se_planted.py`
- [x] Builds: two original problems, each with stages, a hint ladder and a mid-level and a senior rubric, and the role file offering both levels. Coding: a per-client sliding-window rate limiter in Python. Backend design: seat holds for a concert ticket sale, with reference ranges for its estimates and their working in `notes.md`. The coding problem has a reference, visible and hidden tests, and wrong solutions, each failing the hidden tests a table lists for it, in CPython and Pyodide. Every dimension of every rubric has a strong signal, and the hint signal is never core
- [x] Owner review: each problem and each of the four rubrics, before use. Signed off by the owner in the project chat on 2026-12-24
- [x] Planted sessions: a weak, a mid and a strong session with hand labels for each rubric, 12 in all, written after the owner's review (signed off 2026-12-24). `fixtures/software-engineer/`, written by its `make_sessions.py`; `tests/fixtures/test_se_planted.py` (113 cases) passes on CI for #197, and the labels rank weak below mid below strong for all four rubrics. Red at a01eb06: no session files
- [ ] Owner review of the 12 sets of labels, before any model is run against them
- [ ] Result: the problem list shows Software Engineer with a choice of Mid-level or Senior and its two rounds, and each round runs and scores with the chosen level's rubric
- [x] Unit: `tests/content/test_software_engineer.py` (15 cases), and `test_the_software_engineer_coding_problem_gives_the_same_results_in_pyodide` for the reference, the starter and the wrong solutions. Red at 7ff92cc, green on CI for #194. `interviewloop review` reports nothing on either problem
- [ ] Live (paid, D7): the six checks of scope.md on Haiku, on the planted sessions, handed back
- [ ] Live (tester, D8): one tester finishes each round at one level

## R12 and R13

Each role PR adds its questions under `content/problems/` with a rubric per job level, its `content/roles/<id>/role.toml`, planted sessions and labels under `fixtures/` for each rubric, the rows in `docs/content-format.md`'s problem table and a changelog line. R13 adds its round type as R4 and R5 did. Their boxes are written in full when the work starts.

## G: Exit check, per role

- [ ] The six checks of scope.md pass on Haiku for each new round type, on its planted sessions (hand-back, paid, D7)
- [ ] For each role, D8: one tester finishes one interview of each of its rounds

## Future scope: a set of questions per role and round

For now each role has one question per round. Later each role and round gets a set of questions, so that a candidate meets a new question on each try and practice shows whether skill carries over to an unseen question. This needs, beyond the questions themselves: a role file that lists several problems for a round, a rule for which one a candidate gets (one they have not seen before), history and the scorecard showing which question each attempt was, and a way to compare attempts across different questions. It belongs with "more questions and levels" in Phase 4 of the [roadmap](../roadmap.md).
