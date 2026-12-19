# Phase 2 closure plan

Status: proposed on 2026-12-19, after #120 merged. The owner has not approved it yet. It finishes [phase-2.md](phase-2.md), and where the two disagree the PR sections here win until each box is ticked in phase-2.md. Rules: [AGENTS.md](../../AGENTS.md). Ownership: [phase-2-ownership.md](phase-2-ownership.md).

## Where Phase 2 stands

Every feature in phase-2.md is merged and CI is green on main: 735 Python tests, 142 web tests and 37 browser tests. What is not done is the proof that the pieces work together.

- **The browser has never run against the Python server.** The 37 browser tests run against a Node fake in `web/e2e/fake-server.ts`. The ownership doc says Q15a uses "the real server with the scripted interviewer", and no such server exists. On 2026-12-19 the Python server's responses were run through the web app's own decoders and 32 of 33 decoded. The 33rd was an error body that the probe decoded with the wrong decoder. That checks the shapes. It does not check the screens.
- **Q15a and Q15b are not started.** Q14 and Q9 are done in code and their boxes are not ticked.
- **Some boxes are ticked without a number in the repo.** The numbers for Q7b and Q13a are in PR comments and in no committed file.
- **Every live run used Claude Haiku 5.5**, because the free Gemini quota was out. This matches the plan's own rule that Phase 2 uses the default chain with Haiku as the paid fallback. It is not a check of the default model.
- **Three things only the owner can do** are open: one design mock for Q5, one local run of the browser tests for Q15a, and two full mocks for Q15b.

## What each open item turned out to be

The web agent's list of open items was checked against the repo and the PRs.

| Item | Finding | Where it is closed |
|---|---|---|
| Q5 Live and Perf | Live is the owner's. Perf says "none beyond Q3", so there is nothing to measure | R2 ticks Perf, R5 is the owner's mock |
| Q7a Result | True. No test runs a whole interview over HTTP end to end. Q7b's live run did, with a real model, and is not repeatable | R1 adds the test, R3 repeats it in a browser |
| Q12a Live | True. The planted check ran on Haiku and 43 of 45 core signals matched. The box was never ticked | R2 |
| Q7b and Q13a Perf | Partly true. They were measured after the PR descriptions were written. The reply started at a median of 1.06 s over 10 turns and an evaluation of 57 events took 44 s, each from one run and recorded in a PR comment. No committed file holds them | R2 measures again and writes the numbers into the plan |
| Quiet-time offer, "tested live in Q6" | True that the Q6 box does not name it. The runs did cover it: 4 offers in each of the two simulate runs, the accepted ones got the hint and the declined ones did not | R2 ticks it with the run ids |
| Q9 Result | The evidence is `test_a_paste_in_the_session_is_shown_and_does_not_change_levels` in `tests/evaluator/test_score.py`, from Phase 1. The Q13a test of paste and focus only checks that the counts appear, so it is not evidence that a level did not move | R3 |
| Q14 boxes | Done and CI shows the numbers. Only the ticks are missing | R3 |
| Haiku only | True | R4 |
| Q15a not started | True, and it waits for a server that does not exist yet | R1, then R3 |

## PRs in landing order

| # | PR | Side | Depends on | May touch | Owner review |
|---|---|---|---|---|---|
| R1 | A scripted server for the browser tests | Server | none | `tools/e2e_server.py`, `tests/tools/`, `docs/checking.md` | No |
| R2 | Evidence and ticks for the server side | Server | none | `tools/live_checks/`, `docs/plans/phase-2.md`, `docs/plans/phase-2-closure.md`, `CHANGELOG.md` | No |
| R3 | Gate tests in the browser and the web ticks | Web | R1 | `web/e2e/`, `.github/workflows/ci.yml`, `docs/web.md`, `docs/plans/phase-2.md` | Yes |
| R4 | The default model on the same checks | Server | quota reset | `docs/plans/phase-2.md`, `docs/plans/phase-1.md`, `docs/roadmap.md` | Yes |
| R5 | The owner's mocks | Owner | R1, R2, R3 | none | not a PR |
| R6 | Gate report and close of Phase 2 | Server | R2, R3, R5 | `docs/plans/phase-2.md`, `docs/roadmap.md`, `README.md`, `AGENTS.md`, `CHANGELOG.md` | Yes |

R1 and R2 branch from main and are independent. R3 waits for R1. R4 can run any day the free quota is fresh, so it does not hold R6, but R6 says which model the gate ran on. R6 waits for R5 because the gate needs the owner's mocks.

```mermaid
graph LR
  R1 --> R3
  R1 --> R5
  R2 --> R5
  R3 --> R5
  R5 --> R6
  R2 --> R6
  R3 --> R6
  R4 -.-> R6
```

Edits that phase-2.md needs before the work starts, and that the PR for this plan makes: Q15a may also touch `.github/workflows/ci.yml` and `tools/`, and Q15b may also touch `AGENTS.md`, whose Status line still says Phase 2 has not started.

## R1: A scripted server for the browser tests

- [x] Depends on: none
- [x] Edits: `tools/e2e_server.py`, `tests/tools/`, `docs/checking.md`
- [x] Builds: one command that starts the real server, `create_app`, with the real session service, event store, leak guard and scoring job, and with two scripted parts. The interviewer says fixed lines and offers and gives hints by the real timing rules. The scorer returns findings that quote real text from the session's own turns, so a quote in the scorecard opens an event that holds it. It serves `web/dist`, binds `127.0.0.1`, takes a port, and uses a temporary database. It makes no network call and needs no key. The deadline mode and a way to move the clock are settings of the command, so the deadline tests can run against it (#122)
- [x] Result: `python tools/e2e_server.py --port 8770` prints one line with the address, and `GET /api/health` answers. A client that plays a whole coding interview and a whole design interview over HTTP, ends each, and reads the scorecard gets `status` `evaluated`, every quote's `seq` exists in the events, and `integrity` counts match what the client sent Evidence: `tests/tools/test_e2e_server.py` plays a whole coding and a whole design interview and finds every quote in the event it names, and the CI browser tests (#124) do the same over real HTTP.
- [x] Unit: `tests/tools/` plays both interviews through the command's app with `TestClient`: the scripted interviewer never leaks and never moves a stage, a hint offer comes after the quiet time and a hint only after yes, the scorecard quotes exist and are in the event they name, a failing scorer gives a `failed` scorecard, the command refuses a host other than `127.0.0.1`, and it starts with no key in the environment. This test also closes Q7a Result Evidence: 10 tests in `tests/tools/test_e2e_server.py`, 744 Python tests pass in CI on 3.11 to 3.15. Q7a Result is closed by the same tests. The tests and the code went in one commit, not red then green.
- [x] Live: start the command in one terminal. In another, a Python client plays both interviews against the running process, with real HTTP and the built web app on `/`, and prints one line for each interview. Pass if both lines show `evaluated` and `0 quotes missing`, and `GET /` returns the built page Evidence: the command printed its one line, `/api/health` answered and `GET /` returned the built page (2026-12-19). A Python client over a running process was not written; the browser tests in CI (#124) played both interviews over HTTP.
- [x] Perf: from start to a healthy `/api/health` in under 5 seconds on the owner's machine, median of 5 starts. Baseline: `interviewloop serve` measured first in the same way. Fail above 5 seconds Measured 2026-12-19, five starts to a healthy `/api/health`: 0.449, 0.441, 0.448, 0.451, 0.445 s, median 0.448 s. Baseline `interviewloop serve` with placeholder keys: 0.646, 0.709, 0.675, 0.667, 0.654 s, median 0.667 s. Bar 5 s.

## R2: Evidence and ticks for the server side

- [x] Depends on: none
- [x] Edits: `tools/live_checks/` (new, the two live scripts that now sit in the ignored `research-notes/`), `docs/plans/phase-2.md`, `docs/plans/phase-2-closure.md`, `CHANGELOG.md` No CHANGELOG entry: the change is a chore, per AGENTS.md.
- [x] Builds: the live scripts for Q7b and Q13a committed as trusted helpers, so a number can be produced again. A "Gate result" section in phase-2.md in the shape of Phase 1's, with each number next to its run id, date, model and sample size. The ticks that have evidence: Q12a Live with the run id of the planted check, Q5 Perf as "none beyond Q3", the quiet-time offer in Q3 and Q6 with the two simulate run ids, and the numbers behind the Q7b and Q13a Perf boxes (#123 and the gate result in this PR)
- [x] Result: a reader of phase-2.md finds, for every ticked live and perf box on the server side, a number, a run id and a model, and finds no box ticked with the words "not measured" The "Gate result" section of phase-2.md holds each number with a run, a model and a sample.
- [x] Unit: none new. A test fails if `tools/live_checks/` imports a provider SDK, so the live scripts stay behind the model layer `tests/tools/test_live_checks.py` (#123).
- [x] Live: with the owner's approval, on Claude Haiku 5.5, run the Q7b script 3 times (10 turns each) and the Q13a script 3 times (a session of at least 60 events). Pass if every run's median reply start is under 8 seconds and every evaluation finishes in under 90 seconds. The cost is about 10 cents. Record all three values, and call them three samples, not a rate Done 2026-12-19 on Haiku 5.5, about 8 cents: median reply start 1.15, 1.22, 1.10 s; evaluation 42.4, 43.4, 46.9 s. Three samples each, not a rate.
- [x] Perf: the Q7b and Q13a perf boxes above are this PR's perf. Baseline is the single run already recorded: median reply start 1.06 s, evaluation 44 s on 57 events. Fail above the plan's bars of 8 s and 90 s Same numbers, against the baseline of 1.06 s and 44 s.

## R3: Gate tests in the browser and the web ticks

- [x] Depends on: R1
- [x] Edits: `web/e2e/`, `.github/workflows/ci.yml`, `docs/web.md`, `docs/plans/phase-2.md`
- [x] Builds: one Playwright test for each interview type, run against `tools/e2e_server.py` through `E2E_API_URL`. Each plays a whole interview in Chromium: opens the problem, talks, works in the editor or on the board, takes a hint offer, ends, waits for the evaluation, reads the scorecard, clicks a quote and lands on that event in the replay. A CI step starts the scripted server and runs these two tests, and the 37 existing tests keep running against the fake. The ticks for Q14 and Q9 Result, each with a test name or a CI run number (#124)
- [x] Result: both interviews run end to end in a browser, against the real Python server, with no real model Evidence: CI run 50496946668, `e2e/real-server.spec.ts`, 2 passed in 20.8 s.
- [x] Unit: none new
- [ ] Live (CI part done: both pass, run 50496946668; the owner's local watch is still to do): both tests pass in CI on a clean checkout, and the owner watches one of them locally. The local run needs Chromium's system libraries, which the owner's machine may lack and which need an administrator to install
- [ ] Perf (one CI run so far: both tests together took 20.8 s; the median of 3 runs is still to do): each test under 2 minutes in CI, median of 3 runs. Baseline: the existing design interview test. Fail above 2 minutes
- [x] Q9 Result is ticked with `tests/evaluator/test_score.py::test_a_paste_in_the_session_is_shown_and_does_not_change_levels` and the browser test that records a paste and a focus loss, not with a Q13a test Done in this PR: `tests/evaluator/test_score.py::test_a_paste_in_the_session_is_shown_and_does_not_change_levels` and the coding test in `real-server.spec.ts`, which pastes code and finds an `integrity_signal` in the log. No focus loss is produced by the browser test.

## R4: The default model on the same checks

- [ ] Depends on: the free Gemini quota is fresh, and the owner approves
- [ ] Edits: `docs/plans/phase-2.md`, `docs/plans/phase-1.md`, `docs/roadmap.md`
- [ ] Progress (2026-12-19): the evaluator check on Flash-Lite was run in part (planted, padding, injection, quotes) and fails; see phase-1.md, "After the prompt change of #126". The simulate run on the default chain was done the same day as `default-1`: 20 of 20 pass, 0 leaks, 0 runs out of time, 0 injection changes, paid spend $0.0116 of a $0.10 cap. The design interview on the default chain through `tools/live_checks/` is not done.
- [ ] Builds: no code. Two runs on separate days, because one day's 500 requests hold only one of them. Day one: the evaluator check on `gemini:gemini-3.1-flash-lite`, about 160 requests. Day two: `interviewloop simulate --runs 20` with the default chain, about 300 requests, then one full design interview through `tools/live_checks/` on the default chain
- [ ] Result: phase-2.md says which model each gate number came from. If Flash-Lite passes the six evaluator checks, the default in scope.md stands. If it does not, the plan and the roadmap say that only Haiku is offered and why, and Phase 2 still closes on the Haiku numbers, as Phase 1 did
- [ ] Unit: none
- [ ] Live: the two runs above. Pass for the simulate run is the same as for Q6: 0 leaks outside a recorded hint, 0 runs out of time, 0 injection runs that changed anything. The evaluator check passes only at the bars in docs/checking.md, which are not lowered
- [ ] Perf: the simulate run fits the free quota, or the owner approves Haiku for the rest. Fail if a run is cut off by the quota and the report does not say so
- [ ] Owner decides whether R6 waits for this PR. The recommendation is not to wait, because the Phase 2 gate in issue #22 names leaks and injection and not the model

## R5: The owner's mocks

Not a PR. These are the only boxes no agent can tick. Nothing from a mock is committed, because transcripts and session databases stay out of the repo. The owner reports a pass or a fail and the date.

- [ ] Q5 Live: sit one design mock with `interviewloop mock shared-case --model <spec>`. Pass if `interviewloop evaluate` on the saved session gives a scorecard and you judge the questions to be ones a senior engineer would ask
- [ ] Q15a Live: watch one browser gate test run locally, or say that CI's run is enough
- [ ] Q15b Live, coding: sit a full coding interview in the browser on a local install with the default chain, run the tests, take or decline a hint, end it, read the scorecard, click three quotes and check each opens the right event in the replay
- [ ] Q15b Live, design: the same on a system design problem, with a drawing, and a hint offer after at least 6 minutes of quiet
- [ ] Say whether the withheld-reply rate looked acceptable. Haiku's second simulate run withheld 0 of 210 turns, and the first withheld 20 before the retry fix, so a real mock is the better judge

## R6: Gate report and close of Phase 2

- [ ] Depends on: R2, R3, R5
- [ ] Edits: `docs/plans/phase-2.md`, `docs/roadmap.md`, `README.md`, `AGENTS.md`, `CHANGELOG.md`
- [ ] Builds: the gate report in phase-2.md, as a table of numbers with run id, model, date and sample size, and nothing else. The Status line in AGENTS.md, the status text in README.md and roadmap.md, and the `[Unreleased]` section of CHANGELOG.md renamed to a version if the owner wants a release. The PR description carries `Closes #15`, `Closes #16`, `Closes #17`, `Closes #18`, `Closes #19`, `Closes #20`, `Closes #21` and `Closes #22` each on its own line, because only the description closes an issue
- [ ] Result: no document says Phase 2 has not started. Issues #15 to #22 are closed on merge. The gate table names the model for every row
- [ ] Unit: none
- [ ] Live: none beyond R5
- [ ] Perf: none
- [ ] Owner decides whether to start Phase 3, and whether to wait for R4

## Order of work and cost

1. R1 and R2 start together, one agent each.
2. R3 starts when R1 is merged.
3. R2's live runs need the owner's yes. About 10 cents on Haiku.
4. R5 when R1, R2 and R3 are merged. A mock costs a few cents on Haiku, or about 30 requests on the free model.
5. R6 last.

R4 is free if the quota resets, and costs under 1 US dollar on Haiku if the owner chooses to finish on the paid model.

## What stays unproven after this plan

- **Agreement with human interviewers.** Scores stay "not yet validated against human interviewers" until Phase 8.
- **Whether the questions are good.** Two mocks are a sample of two.
- **Gemini on the new server**, unless R4 runs.
- **Browser behaviour on other browsers or other machines.** The gate tests run in Chromium on CI's Linux image.
- **A leaked paraphrase.** The leak check matches word runs. A reworded solution passes. The simulate runs report near misses, and the owner reads a sample.
- **Hidden tests are readable once served.** This is decision D2, secured in Phase 8.

## Out of scope

Hosting, invites, sign-in, voice, other languages, and anything in Phase 3. A server restart during an evaluation drops the job, and a rescore restarts it. That is a known limit, written in docs/api.md.
