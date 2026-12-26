# Plan: act on the human review

Status: started on 2026-12-26. HR1 (#232), HR2 (#231) and HR6 (#233) are merged. Rules: [AGENTS.md](../../AGENTS.md). Source: [human-review-2026-12-26.md](../human-review/human-review-2026-12-26.md). "Row N" below means a row in that file.

## What changes

This plan fixes the seven High rows in eight PRs. After them, a score no longer counts the candidate's own tests, the scorecard says what happened to the hidden tests, an old scorecard shows the rubric it was scored with. HR6 and HR7 are tracked privately.

The 23 Mid rows are grouped into waves below. Each wave gets full PR sections when it starts, because several of its rows were read but never run. The 25 Low rows are not planned.

## Owner decisions

The plan starts on your go. It runs beside the open phases, which changes the phase order, so AGENTS.md needs your approval.

| # | Question | Recommendation | Affects |
|---|---|---|---|
| D1 | When the final code does not load, or the hidden run times out, do the hidden tests count as all failed? | Decided by the owner on 2026-12-26: yes. The cap applies and the scorecard says why | HR3 |
| D2 | Tracked privately | | HR6 |
| D3 | Run HR6 and HR7 before the paid runs in `close-out.md` (not yet committed)? | Yes. Those runs depend on them | order |

## Order

| PR | Change | Rows | Depends on | Owner reviews behavior |
|---|---|---|---|---|
| HR1 | Wait 10 s for an unfinished thought | 33 | none | yes |
| HR2 | Count only the problem's tests | 5 | none | no |
| HR8 | Keep the tests' helpers from replacing the candidate's | 55 | HR2 | no |
| HR3 | Record a run that did not load or timed out | 5 | HR8, D1 | yes |
| HR4 | Show the hidden test status on the scorecard | 48 | HR3 | yes |
| HR5 | Keep the rubric with each evaluation | 6 | HR4 | yes |
| HR6 | Tracked privately | 10 | none | no |
| HR7 | Tracked privately | 35 | HR6 | yes |

```mermaid
graph LR
  HR2 --> HR8 --> HR3 --> HR4 --> HR5
  HR6 --> HR7
  HR1
```

HR1, HR2 and HR6 are independent and branch from `main`. Every other PR branches from `main` after its parent merges.

## Parallel execution

Three lanes run side by side. A PR waits only for the PR to its left.

```text
Lane A, scores:   HR2 -> HR8 -> HR3 -> HR4 -> HR5 -> M1 -> (paid role checks in close-out.md)
Lane B:           HR6 -> HR7 -------------------------------^
Lane C, voice:    HR1 -> M3 row 34 -> rest of M3 (after HR7)
Any time:         rows 19, 38, 42
Last:             row 1, the docs consolidation
```

| Wait | Kind | Reason |
|---|---|---|
| HR8 on HR2 | needs its code | both change the test runner |
| HR3 on HR8 | same files | `tools/problem_runner/run_suite.py` |
| HR4 on HR3 | needs its data | the scorecard shows the outcome HR3 records |
| HR5 on HR4 | same files | `api/scorecard.py`, `api/models.py` |
| HR7 on HR6 | needs its code | private |
| M1 on HR5 | same files | `evaluator/evaluate.py`, `evaluator/prompt.py` |
| M2 on HR3 and HR5 | same files | `session/`, `api/routes.py`. Row 38 does not wait |
| M3 on HR1 and HR7 | same files | `voice/`, `speech/`. Row 34 waits for HR1 only |

Every PR adds to `CHANGELOG.md`, so the second to merge resolves that conflict.

## Rules for every PR

- The failing test is its own commit, confirmed to fail on the old code.
- `scripts/task.sh check` passes.
- Live checks use scripted models and no real key, so they cost nothing.
- A live check drives the running app with Playwright or the `run` skill, from the PR's own worktree.
- A perf baseline is measured on `main` before the change and written next to the box.
- A box is ticked only with its evidence.

## HR1: Wait 10 s for an unfinished thought

- [ ] Depends on: none
- [ ] Edits: `src/interviewloop/voice/policy.py`, `tests/voice/test_floor.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`, this file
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

## HR8: Keep the tests' helpers from replacing the candidate's

- [ ] Depends on: HR2
- [ ] Edits: `tools/problem_runner/run_suite.py`, `tests/tools/test_run_suite.py`, `docs/content-format.md`, `CHANGELOG.md`
- [ ] Builds: the test file runs in a copy of the solution's namespace, so its helpers do not change what the solution's functions see. Not tried yet
- [ ] Result: a correct solution with its own helper named `count` passes every `token-budget` test
- [ ] Unit: that case, and a helper named `msg`, in CPython
- [ ] Live: run it in the browser. Pass when all tests pass and `scripts/task.sh test-content` passes
- [ ] Perf: run time of one hidden suite in Pyodide, median of 5. Fail if it rises more than 10%

## HR3: Record a run that did not load or timed out

Today a load error is sent as 0 passed and 0 failed, and a timeout is not sent. Neither gets a cap.

- [ ] Depends on: HR8. D1 is decided
- [ ] Edits: `tools/problem_runner/run_suite.py`, `src/interviewloop/events/types.py`, `session/service.py`, `evaluator/facts.py`, `evaluator/prompt.py` (only if it prints a test run), `web/src/runner/{testRun,suites}.ts`, `web/src/api/schemas.ts`, their tests, `docs/{api,event-log,scoring}.md`, `CHANGELOG.md`
- [ ] Builds: `TestRun` gains an optional `outcome` of `ran`, `load_error` or `timeout`, defaulting to `ran`. An old log still loads. A hidden run that is not `ran` has a pass rate of 0, under D1. Code that raises `SystemExit` is a `load_error`, not a lost result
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

## HR6 and HR7

Tracked privately.

## HR9: Keep voice working after "Next question"

The first PR of wave M3 (row 34).

- [ ] Depends on: HR1
- [ ] Edits: `src/interviewloop/voice/{floor,conductor}.py`, `api/routes.py`, `tests/voice/`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: moving to the next question writes the words heard and stops the line playing, without ending turn-taking. Ending the interview behaves as before
- [ ] Result: after "Next question" in a spoken interview, speech is written and gets a reply
- [ ] Unit: speak, move on, speak again, on the scripted voice rig
- [ ] Live: a two-question spoken interview on `tools/e2e_server.py`, started through the API. Pass when the second question gets a spoken reply
- [ ] Perf: time of the next-question request, median of 5. Fail if it rises more than 100 ms

## HR10: Test what the app sends for rubric leaks

Row 19. The owner chose this on 2026-12-26.

- [ ] Depends on: none
- [ ] Edits: `src/interviewloop/content_format/views.py`, `tests/content/`, `tests/content_format/test_views.py`, `tests/interviewer/test_hidden_facts.py`, `docs/content-format.md`, `CHANGELOG.md`
- [ ] Builds: the content tests check the problem the browser receives and the prompts the interviewer is given. `candidate_view` and `interviewer_view` are removed. `leaked_strings` stays
- [ ] Result: rubric text placed in a prompt or in the browser's problem fails a test
- [ ] Unit: that case for each, and every problem in `content/` passes
- [ ] Live: `scripts/task.sh test-content` passes
- [ ] Perf: none, tests only

## HR11: Time out the web app's requests

Row 38.

- [ ] Depends on: none
- [ ] Edits: `web/src/api/{client,sse,client.test,sse.test}.ts`, `web/src/app/useSession.ts` and its test, `docs/web.md`, `CHANGELOG.md`
- [ ] Builds: an ordinary request is abandoned after a time limit. A reply stream is abandoned after a limit on silence, not on total length
- [ ] Result: with a hung server the page shows an error, the state poll runs again and Send is usable
- [ ] Unit: a request that never answers, a stream that stops, and a long stream that keeps sending
- [ ] Live: on `tools/e2e_server.py`, hold one request and one stream in the browser. Pass when both recover
- [ ] Perf: none. No work is added to a request that answers

## HR12: Refuse to resume a run that would mix results

Row 42.

- [ ] Depends on: none
- [ ] Edits: `src/interviewloop/checks/{store,types,runner}.py`, `cli/check.py`, `simulate/{runner,command}.py`, `tests/checks/`, `tests/simulate/`, `docs/{checking,cli}.md`, `CHANGELOG.md`
- [ ] Builds: a saved run records its model, prompt and rubric versions. A resume with a different one stops before any model call and names the difference
- [ ] Result: `check --run-id` of an old run with another `--model` exits 1 and spends nothing
- [ ] Unit: each difference, and a run saved before this change
- [ ] Live: run, then resume with another model, on a scripted provider. Pass when it refuses with 0 calls
- [ ] Perf: none

## Mid rows, by wave

| Wave | Theme | Rows | Note |
|---|---|---|---|
| M1 | Changes to the scoring prompt and checks | 7, 11, 25, 27, 49, 51 | Land them together before the role checks in close-out.md, so the paid evaluator checks run once. Row 51 first |
| M2 | Interview and server faults | 21, 30, 38, 45, 46 | |
| M3 | Voice | 9, 32, 34, 36, 53, 54, 31 | Start with row 34, which is reproduced. Row 31 needs real people, which close-out.md does not provide |
| M4 | Tools and docs | 1, 19, 42 | Row 1, the docs consolidation, goes last so it covers the changes above |
| M5 | Before hosting | 8, 12 | Belongs to Phase 7.5 |

## Risks

- HR3 and HR5 add fields to stored data. Old data still loads, but an older version of the app cannot read a log or evaluation written after them.
- HR3 can lower the level of a session scored again, which is its purpose.
- close-out.md edits some of the same docs and `CHANGELOG.md`. The second PR to merge resolves the conflict.
