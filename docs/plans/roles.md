# Plan: more roles

Status: proposed on 2026-12-23. Not approved, not started. Rules: [AGENTS.md](../../AGENTS.md). Scope: [scope.md](../scope.md). This plan changes parts of scope.md and the roadmap, listed under "Sign off before the build starts". R0 writes those changes into the docs once they are ticked.

Today the product has one role, Senior Software Engineer (AI engineering), and two round types, coding and system design. The goal is a product that can take any job later, tech or not. This plan makes the role a data file and adds the tech roles that cover the most job seekers for the fewest roles built.

## Which roles, and why

The shares below are of 18,752 live tech job postings on LinkedIn and Naukri in India, collected from 2026-09-26 to 2026-10-26, from a PrepNPlaced report as given by [Careers360](https://news.careers360.com/tech-hiring-india-2026-entry-senior-level-jobs-data-engineering-share-doubles-freshers-experienced-linkedin-naukri-job-posting) on 2026-10-27. They are one month in one country, read from a news report, not from the raw data. In the United States, software developers were the largest computer and mathematical occupation in May 2022, at 1,534,790 jobs, ahead of quality assurance at 196,420 and data scientists at 159,630 ([BLS](https://www.bls.gov/opub/ted/2023/software-developers-was-the-largest-computer-and-mathematical-occupation-in-may-2022.htm)), which is the same order for the roles both sources name.

| Role | Share of postings | Why it is in, and in this order |
|---|---|---|
| Product manager | Not in the report's list. "Program manager" is 5.6%, a different job | The owner can find testers for it. It needs no code, so it tests the new talk-only round on its own |
| Data scientist | 4.4% | The owner can find testers for it. It reuses Python coding and adds the SQL and case rounds |
| Data analyst | 13.5% | The second largest group. SQL and case rounds, both built for the two roles above |
| Software engineer, backend and full stack | 20.3% and 5.0% | The largest group. Content only: it reuses the coding and design rounds with new problems |
| Data engineer | 7.7%, up from 4.3% in July 2026 | SQL, Python coding and design, all built by then |
| DevOps or SRE | 9.0% | Design reused for infrastructure. Adds an incident round |
| Later: QA or SDET | 6.7% | Python coding on writing tests. Cheap once the above exist |
| Later: roles outside tech | | Need the behavioural round of Phase 5 |

Software engineer, data analyst, DevOps and data engineer together are 55.5% of the postings in the report. With data scientist and QA they are 66.6%. Product manager and data scientist come first by the owner's choice (2026-12-23), because testers are easier to find for them, not because they are the largest.

## What each role gets

Each role gets new questions written for it. A round type is reused, never another role's question. For now each role has **one question per round**. A set of questions per role and round is future scope (see the end of this plan and the [roadmap](../roadmap.md#future-scope)).

| Role | Rounds | Round type | New or reused machinery |
|---|---|---|---|
| Product manager | Product sense: shape a product for a user need | case | New: the case round |
| | Metrics: pick a goal metric, diagnose a drop | case | Reuses facts and reference ranges from design |
| Data scientist | SQL: answer a question from tables | sql | New: the SQL round |
| | Experiment: design and read an A/B test | case | Reuses the case round |
| | Coding: a statistic in plain Python | coding | Reused. No pandas (D5) |
| Data analyst | SQL | sql | Reused |
| | Metrics case | case | Reused |
| Software engineer | Coding | coding | Reused |
| | Backend system design | design | Reused. scope.md now keeps general backend design out (D1) |
| Data engineer | SQL | sql | Reused |
| | Coding: a data transform in Python | coding | Reused |
| | Pipeline design | design | Reused |
| DevOps or SRE | Infrastructure design | design | Reused |
| | Incident: find the cause from logs and metrics | incident | New: the incident round, the debugging type of roadmap Phase 5 |

Every new question needs what a question needs today: an original problem, its rubric, planted weak, mid and strong sessions with hand labels, and the owner's review of the problem and the rubric. A new round type also needs the six checks of scope.md's "Checking the evaluator" on its own planted sessions. The bars do not move.

## Sign off before the build starts

The builder does not start until the owner has ticked or changed every row.

| # | Question | Answer or default | What it costs |
|---|---|---|---|
| D1 | Roles beyond AI engineering in version 1 | **Default:** yes, the six above, at senior level only. scope.md's "Out until later" loses "other roles and topics (including ... general backend design)" | Version 1 grows. Every new rubric is unvalidated, labelled as such |
| D2 | When it starts. Phase 2 and Phase 3 are not closed | **Default:** after Phase 3's exit check passes. R1 and R2 change no behaviour, so they may start earlier if the owner says so | Waiting delays the roles. Starting early stacks on unclosed phases, as A1 of phase-3.md did |
| D3 | Three new round types: case, sql, incident | **Default:** yes | Three more interview types to check |
| D4 | How SQL runs | **Default:** in the browser on the `sqlite3` module built into the Pyodide that `web/package.json` pins (314.0.8). No new dependency, and the server runs no candidate SQL | SQLite's dialect, not PostgreSQL's. Say so in each SQL question |
| D5 | pandas for the data scientist's coding round | **Default:** no. Plain Python. pandas is a Pyodide package that would load in the browser, so it is asked again when wanted | Less like a real data science screen |
| D6 | A behavioural round for product manager | **Default:** later, with Phase 5 | Product manager practice is partial until then |
| D7 | Paid checks for new questions | **Default:** as A3 of phase-3.md: built with fakes, the paid runs on Haiku handed back with a budget the owner sets | Faults in the evaluator on new rubrics show up late |
| D8 | Exit check | **Default:** for each new role, one tester finishes one interview of each of its rounds on their own install | Needs a tester per role |

- [ ] D1
- [ ] D2
- [ ] D3
- [ ] D4
- [ ] D5
- [ ] D6
- [ ] D7
- [ ] D8

## Design

**A role is data.** A role is a folder in `content/roles/<id>/` with a `role.toml`: its id, title, level, the areas it covers, and its rounds, each naming a round type and one problem id. The interviewer prompt takes the role's title and areas from that file, in place of the AI engineering role written into `SYSTEM_PROMPT` in `interviewer/prompt.py` today. A problem stays in `content/problems/` and names its round type in `interview_type` as now. A non-tech role later is a new folder, plus new round types where it needs them.

**A round type is one entry in a list.** `InterviewType` is `Literal["coding", "design"]` in `content_format/models.py`, and code branches on it in `settings.py` (hint timing), `content_format/load.py` (which files a problem needs), `interviewer/numbers.py` (estimate checks), the CLI, the simulator, the API and `web/src/app/SessionPage.tsx` and `ProblemPicker.tsx`. R2 replaces those branches with one table of round types. Each entry says which workspace the page shows (code editor and its language, board, none), which files a problem folder must have, whether numbers are checked against reference ranges, and its hint timing. The setting names `INTERVIEWLOOP_STUCK_MINUTES_CODING`, `..._DESIGN` and the `HINT_OFFER` pair keep working.

**The case round** is a conversation with the board open and no editor, like design without the architecture stages. A problem holds facts the candidate has to ask for and may hold reference ranges, as design does.

**The SQL round** shows the tables and a few rows, an SQL editor, and a Run button that runs the query in the Pyodide worker on an in-memory SQLite database built from the problem's data. Hidden checks compare the final query's result with the reference result. Results from the browser keep their `provenance`, as test results do.

**The incident round** gives a symptom, holds logs, metrics and recent changes as facts, and has the candidate find the cause, the fix and what stops it coming back.

## Order

| PR | Change | Depends on | Owner review |
|---|---|---|---|
| R0 | Docs: decisions D1 to D8 into scope.md, the roadmap and AGENTS.md | D1 to D8 | Yes |
| R1 | Role files, with AI engineering moved into one and no change in behaviour | R0 | Yes |
| R2 | Round types as one list in place of the coding and design branches | R1 | Yes |
| R3 | The case round | R2 | Yes |
| R4 | Product manager: product sense and metrics questions | R3 | Yes |
| R5 | The SQL round | R2 | Yes |
| R6 | Data scientist: SQL, experiment and coding questions | R3, R5 | Yes |
| R7 | Data analyst: SQL and metrics questions | R3, R5 | Yes |
| R8 | Software engineer: coding and backend design questions | R2 | Yes |
| R9 | Data engineer: SQL, coding and pipeline design questions | R5 | Yes |
| R10 | The incident round, and DevOps or SRE | R2 | Yes |
| G | Exit check | all | Yes |

**One series**, as in phase-3.md: one stack of PRs, bottom to top R0 to R10, each branched from the one below. A fix to a lower PR is committed on its branch and merged forward. A pushed branch is never rebased or force-pushed.

```mermaid
graph LR
  R0 --> R1 --> R2
  R2 --> R3 & R5 & R8 & R10
  R3 --> R4
  R3 & R5 --> R6 & R7
  R5 --> R9
  R4 & R6 & R7 & R8 & R9 & R10 --> G
```

Every PR writes its failing test first as its own commit, adds a changelog line, updates the docs it changes and passes `scripts/task.sh check`. Tests never call a real service.

## R0: Write the decisions into the docs

- [ ] Depends on: D1 to D8
- [ ] Edits: `docs/scope.md`, `docs/roadmap.md`, `AGENTS.md`, `docs/plans/roles.md`, `CHANGELOG.md`
- [ ] Builds: scope.md's goal, role and "Out until later" follow D1. AGENTS.md's project line and layout gain `content/roles/`
- [ ] Result: `grep -rn "AI engineering" docs/scope.md AGENTS.md` finds it only as one of the roles
- [ ] Unit: none, docs only
- [ ] Live: none
- [ ] Perf: none

## R1: Role files

- [ ] Depends on: R0
- [ ] Edits: `content/roles/`, `src/interviewloop/content_format/`, `src/interviewloop/interviewer/prompt.py`, `src/interviewloop/api/`, `web/src/app/ProblemPicker.tsx`, `web/src/api/schemas.ts`, `docs/content-format.md`, `docs/api.md`, `docs/web.md`, the tests of those, `CHANGELOG.md`
- [ ] Builds: `role.toml` and its loader, which fails on an unknown round type or problem id. `content/roles/ai-engineering/role.toml` holds today's role and its two problems. The prompt reads the role. The picker groups problems under their role
- [ ] Result: the system prompt for the two current problems is the same text as on `main`, and the picker shows one role with its two interviews
- [ ] Unit: the loader's errors; the prompt text equal to the old one
- [ ] Live: none
- [ ] Perf: none

## R2: Round types as one list

- [ ] Depends on: R1
- [ ] Edits: `src/interviewloop/content_format/`, `settings.py`, `cli.py`, `server.py`, `interviewer/`, `simulate/`, `api/models.py`, `web/src/app/SessionPage.tsx`, `web/src/app/ProblemPicker.tsx`, `web/src/api/schemas.ts`, `docs/content-format.md`, the tests of those, `CHANGELOG.md`
- [ ] Builds: the table of round types under "Design", with coding and design as its only entries
- [ ] Result: `grep -rnE '== "(coding|design)"' src web/src` outside the table finds nothing, and every existing test passes unchanged
- [ ] Unit: each entry's rules; the hint settings read as before
- [ ] Live: none
- [ ] Perf: none

## R3: The case round

- [ ] Depends on: R2
- [ ] Edits: the round type table, `web/src/app/SessionPage.tsx`, `docs/content-format.md`, `docs/scoring.md`, `docs/rubric-guide.md`, the tests of those, `CHANGELOG.md`
- [ ] Builds: the case entry: board, no editor, facts and optional reference ranges
- [ ] Result: a case problem in `tests/content_format/sample/` loads and runs end to end with the scripted model
- [ ] Unit: loading, views and leak checks for a case problem
- [ ] Live: none
- [ ] Perf: none

## R4 to R10

Each role PR adds its questions under `content/problems/`, its `content/roles/<id>/role.toml`, planted sessions and labels under `fixtures/`, the row in `docs/content-format.md`'s problem table and a changelog line. R5 and R10 add their round type as R3 does. Their boxes are written in full when R3 has merged and the shape of a round type is known.

## G: Exit check

- [ ] The six checks of scope.md pass on Haiku for each new round type, on its planted sessions (hand-back, paid)
- [ ] D8 as ticked

## Future scope: a set of questions per role and round

For now each role has one question per round. Later each role and round gets a set of questions, so that a candidate meets a new question on each try and practice shows whether skill carries over to an unseen question. This needs, beyond the questions themselves: a role file that lists several problems for a round, a rule for which one a candidate gets (one they have not seen before), history and the scorecard showing which question each attempt was, and a way to compare attempts across different questions. It belongs with "more questions and levels" in Phase 4 of the [roadmap](../roadmap.md).
