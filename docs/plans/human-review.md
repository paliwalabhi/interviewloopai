# Plan: act on the human review

Status: proposed on 2026-12-26. Not started. Rules: [AGENTS.md](../../AGENTS.md). Source: [human-review-2026-12-26.md](../human-review/human-review-2026-12-26.md). "Row N" below means a row in that file.

## What changes

This plan fixes the six High rows in seven PRs. After them, a score no longer counts the candidate's own tests, the scorecard says what happened to the hidden tests, an old scorecard shows the rubric it was scored with, and the spending cap holds for text and speech.

The 23 Mid rows are grouped into waves below. Each wave gets full PR sections when it starts, because several of its rows were read but never run. The 25 Low rows are not planned.

## Owner decisions

The plan starts on your go. It runs beside the open phases, which changes the phase order, so AGENTS.md needs your approval.

| # | Question | Recommendation | Affects |
|---|---|---|---|
| D1 | When the final code does not load, or the hidden run times out, do the hidden tests count as all failed? | Yes. The cap applies and the scorecard says why | HR3 |
| D2 | Price Gemini text calls in case the key has billing? (end of row 10) | No. `docs/scope.md` asks for a free-tier key | none, unless you say yes |
| D3 | Run HR6 and HR7 before the paid runs in `close-out.md` (not yet committed)? | Yes. Those runs depend on the cap | order |

## Order

| PR | Change | Rows | Depends on | Owner reviews behavior |
|---|---|---|---|---|
| HR1 | Wait 10 s for an unfinished thought | 33 | none | yes |
| HR2 | Count only the problem's tests | 5 | none | no |
| HR3 | Record a run that did not load or timed out | 5 | HR2, D1 | yes |
| HR4 | Show the hidden test status on the scorecard | 48 | HR3 | yes |
| HR5 | Keep the rubric with each evaluation | 6 | HR4 | yes |
| HR6 | Make the text spending cap hold | 10 | none | no |
| HR7 | Refuse paid speech that could pass the cap | 35 | HR6 | yes |

```mermaid
graph LR
  HR2 --> HR3 --> HR4 --> HR5
  HR6 --> HR7
  HR1
```

HR1, HR2 and HR6 are independent and branch from `main`. Every other PR branches from `main` after its parent merges.

## Rules for every PR

- The failing test is its own commit, confirmed to fail on the old code.
- `scripts/task.sh check` passes.
- Live checks use scripted models and no real key, so they cost nothing.
- A live check drives the running app with Playwright or the `run` skill, from the PR's own worktree.
- A perf baseline is measured on `main` before the change and written next to the box.
- A box is ticked only with its evidence.

## HR1: Wait 10 s for an unfinished thought

- [ ] Depends on: none
- [ ] Edits: `src/interviewloop/voice/policy.py`, `tests/voice/test_floor.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: `UNFINISHED_SILENCE_MS` goes from 5,000 to 10,000. No other wait changes
- [ ] Result: after a sentence that stops partway, the interviewer stays quiet for 10 s
- [ ] Unit: the unfinished-thought test asserts no reply before 10 s and a reply after it
- [ ] Live: a spoken interview on `tools/e2e_server.py`. Say half a sentence. Pass when no reply plays before 10 s and one plays by 13 s
- [ ] Perf: delay after a finished sentence, median of 10 with `voice-delay.spec.ts`. Fail if it rises more than 0.3 s

## HR2: Count only the problem's tests

- [ ] Depends on: none
- [ ] Edits: `tools/problem_runner/run_suite.py`, `tests/tools/test_run_suite.py` (new), `docs/content-format.md`, `CHANGELOG.md`
- [ ] Builds: the runner counts only the `test_*` functions that the test file itself defines
- [ ] Result: code that adds `def test_free_point(): pass` reports the same totals as code without it
- [ ] Unit: that case for Python and for SQL, in CPython
- [ ] Live: run that code in the browser on a coding problem. Pass when the totals match the run without the extra function, and `scripts/task.sh test-content` passes
- [ ] Perf: run time of one problem's hidden suite in Pyodide, median of 5. Fail if it rises more than 10%

## HR3: Record a run that did not load or timed out

Today a load error is sent as 0 passed and 0 failed, and a timeout is not sent. Neither gets a cap.

- [ ] Depends on: HR2, D1
- [ ] Edits: `src/interviewloop/events/types.py`, `session/service.py`, `evaluator/facts.py`, `evaluator/prompt.py` (only if it prints a test run), `web/src/runner/{testRun,suites}.ts`, `web/src/api/schemas.ts`, their tests, `docs/{api,event-log,scoring}.md`, `CHANGELOG.md`
- [ ] Builds: `TestRun` gains an optional `outcome` of `ran`, `load_error` or `timeout`, defaulting to `ran`. An old log still loads. A hidden run that is not `ran` has a pass rate of 0, under D1
- [ ] Result: a session whose final code has a syntax error gets the hidden-test cap
- [ ] Unit: each outcome gives its pass rate, and a log saved before this change loads unchanged
- [ ] Live: submit a syntax error, then an endless loop, and end each interview. Pass when each event log shows its outcome and each scorecard lists the cap
- [ ] Perf: none beyond HR2. The change adds one field

## HR4: Show the hidden test status on the scorecard

- [ ] Depends on: HR3
- [ ] Edits: `src/interviewloop/api/{models,scorecard}.py`, `evaluator/report.py`, `web/src/api/schemas.ts`, `web/src/scorecard/ScorecardView.tsx`, their tests, `docs/{api,scoring}.md`, `CHANGELOG.md`
- [ ] Builds: a scorecard field that is one of: passed and failed counts, did not load, timed out, not run, or not used by this round
- [ ] Result: when scoring gives up after 60 s without a hidden run, the scorecard says the hidden tests did not run and no test cap was applied
- [ ] Unit: one case for each state
- [ ] Live: end a coding interview with hidden runs blocked in the browser. Pass when the sentence shows
- [ ] Perf: scorecard render time from `data-render-ms`, median of 5. Fail if it rises more than 20 ms

## HR5: Keep the rubric with each evaluation

- [ ] Depends on: HR4
- [ ] Edits: `src/interviewloop/evaluator/evaluate.py`, `api/scorecard.py`, `api/routes.py`, `api/models.py`, their tests, `docs/{scoring,api}.md`, `CHANGELOG.md`
- [ ] Builds: a stored evaluation keeps the dimension names and signal questions it used. The scorecard reads them. An evaluation stored before this uses the installed rubric, and says so when the version differs
- [ ] Result: rename a signal after scoring, and the old scorecard still opens with its old wording
- [ ] Unit: a renamed signal, a removed dimension, and an evaluation stored without the copy
- [ ] Live: score, edit the rubric in a temporary content folder, restart, reopen. Pass when the scorecard is unchanged
- [ ] Perf: size of one stored evaluation row. Fail if it more than doubles

Stage names in the problem file are a separate fault (row 46, wave M2).

## HR6: Make the text spending cap hold

- [ ] Depends on: none
- [ ] Edits: `src/interviewloop/models/{spend,chain,http}.py`, `tests/models/`, `docs/models.md`, `CHANGELOG.md`
- [ ] Builds: each paid call writes its worst case into the ledger in one SQLite transaction with the cap check, then replaces it with the real usage. A cancelled or failed call keeps a charge. Stream usage belongs to the call, not to the shared provider
- [ ] Result: two calls that fit one at a time but not together end with one `SpendCapReached`
- [ ] Unit: concurrent calls, a cancelled JSON call, a reply with no text, and two streams on one provider
- [ ] Live: two processes on one temporary ledger near the cap, with a fake transport. Pass when the month total never passes the cap
- [ ] Perf: time of check plus record over 1,000 calls. Fail above 10 ms a call

## HR7: Refuse paid speech that could pass the cap

This applies when `INTERVIEWLOOP_SPEECH_PAID=true`, which is off by default.

- [ ] Depends on: HR6
- [ ] Edits: `src/interviewloop/speech/{base,meter,gemini_listen,gemini_voice,fake}.py`, `api/voice.py`, `web/src/voice/connection.ts`, their tests, `docs/{speech,voice}.md`, `CHANGELOG.md`
- [ ] Builds: before the voice socket is accepted, the server checks listening and voice together for the time left in the interview. A refusal tells the browser why
- [ ] Result: with too little cap left, the page says the spending cap is reached and offers typing
- [ ] Unit: each speech part fits alone but not together, free speech always passes, and the browser shows the reason
- [ ] Live: start with paid speech, a fake key and a cap of 0. Pass when the message shows and the log has no speech connection
- [ ] Perf: time to open the voice socket, median of 10. Fail if it rises more than 50 ms

It does not stop a session that is already open, and two sessions opened together could both pass. Both stay unproven.

## Mid rows, by wave

| Wave | Theme | Rows | Note |
|---|---|---|---|
| M1 | Changes to the scoring prompt and checks | 7, 11, 25, 27, 49, 51 | Land them together before the role checks in close-out.md, so the paid evaluator checks run once. Row 51 first |
| M2 | Interview and server faults | 21, 30, 38, 45, 46 | Row 21 changes the interviewer prompt |
| M3 | Voice | 9, 32, 34, 36, 53, 54, 31 | Start with row 34, which is reproduced. Row 31 needs real people, which close-out.md does not provide |
| M4 | Tools and docs | 1, 19, 42 | Row 1, the docs consolidation, goes last so it covers the changes above |
| M5 | Before hosting | 8, 12 | Belongs to Phase 7.5 |

## Risks

- HR3 and HR5 add fields to stored data. Old data still loads, but an older version of the app cannot read a log or evaluation written after them.
- HR3 can lower the level of a session scored again, which is its purpose.
- close-out.md edits some of the same docs and `CHANGELOG.md`. The second PR to merge resolves the conflict.
