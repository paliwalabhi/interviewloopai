# Plan: act on the human review

Status: started on 2026-12-26. HR1 (#232), HR2 (#231), HR6 (#233), HR7 (#240), HR8 (#241), HR9 (#236), HR10 (#238), HR11 (#237) and HR12 (#239) are merged. HR3 (#243), HR4 (#249), HR5 (#250), HR13 (#247), HR14 (#248), HR20 (#246) and HR21 (#245) are merged too. HR15 to HR19 and HR22 are planned and not started. Rules: [AGENTS.md](../../AGENTS.md). Source: [human-review-2026-12-26.md](../human-review/human-review-2026-12-26.md). "Row N" below means a row in that file.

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
| D4 | A line is stopped by the end or by "Next question". Write the part estimated as heard? | Yes, from how long it played. The browser does not report it for a line the server stops | HR17 |
| D5 | A simulated run used the fallback model. Name it, or refuse to resume? | Name it in the record and the report. Falling back when the free quota is over is intended | HR22 |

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

HR13 to HR22, once their parents merge:

```text
Voice:        HR14 -> HR15 -> HR16 -> HR17 -> HR18
Beside it:    HR13, HR19, HR20
Resume:       HR21 -> HR22
```

## Rules for every PR

- The failing test is its own commit, confirmed to fail on the old code.
- `scripts/task.sh check` passes.
- Live checks use scripted models and no real key, so they cost nothing.
- A live check drives the running app with Playwright or the `run` skill, from the PR's own worktree.
- A perf baseline is measured on `main` before the change and written next to the box.
- A box is ticked only with its evidence.

## HR1: Wait 10 s for an unfinished thought

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `src/interviewloop/voice/policy.py`, `tests/voice/test_floor.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`, this file. Evidence: `git show --name-only b86e21a` lists only these
- [x] Builds: `UNFINISHED_SILENCE_MS` goes from 5,000 to 10,000. No other wait changes. Evidence: commit b86e21a
- [x] Result: after a sentence that stops partway, the interviewer stays quiet for 10 s. Evidence: the live check below
- [x] Unit: the unfinished-thought test asserts no reply before 10 s and a reply after it. Evidence: `test_an_unfinished_thought_gets_10_s_before_a_reply`, 2 failed on the old wait and passed after (#232)
- [x] Live: a spoken interview on `tools/e2e_server.py`. Say half a sentence. Pass when no reply plays before 10 s and one plays by 13 s. Evidence: reply audio 10.75, 10.76 and 10.76 s after the last sound, against 5.73 s before (#232)
- [x] Perf: delay after a finished sentence, median of 10 with `voice-delay.spec.ts`. Fail if it rises more than 0.3 s. Evidence: median of 10 turns 2.74 s before and 2.73 s after (#232)

## HR2: Count only the problem's tests

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `tools/problem_runner/run_suite.py`, `tests/tools/test_run_suite.py` (new), `docs/content-format.md`, `CHANGELOG.md`. Evidence: `git show --name-only 93fcd28` lists only these
- [x] Builds: the runner counts only the `test_*` functions that the test file itself defines. Evidence: commit 93fcd28
- [x] Result: code that adds `def test_free_point(): pass` reports the same totals as code without it. Evidence: the live check below
- [x] Unit: that case for Python and for SQL, in CPython. Evidence: `tests/tools/test_run_suite.py`, 6 failed and 2 passed on the old runner, 8 passed after (#231)
- [x] Live: run that code in the browser on a coding problem. Pass when the totals match the run without the extra function, and `scripts/task.sh test-content` passes. Evidence: same totals with and without the extra function in Chromium, and `test-content` 81 passed (#231)
- [x] Perf: run time of one problem's hidden suite in Pyodide, median of 5. Fail if it rises more than 10%. Evidence: medians of 1,000 runs differ by -0.6% to 0.9% (#231)

## HR8: Keep the tests' helpers from replacing the candidate's

- [x] Depends on: HR2. Evidence: HR2 merged, 93fcd28
- [x] Edits: `tools/problem_runner/run_suite.py`, `tests/tools/test_run_suite.py`, `docs/content-format.md`, `CHANGELOG.md`. Evidence: `git show --name-only 67a4a21`. It also changed `docs/{api,web,test-case-guide}.md`, which this list missed and which described the shared namespace
- [x] Builds: the test file runs in a copy of the solution's namespace, so its helpers do not change what the solution's functions see. Not tried yet. Evidence: commit 67a4a21. 94 old and new cases gave the same results (#241)
- [x] Result: a correct solution with its own helper named `count` passes every `token-budget` test. Evidence: reference solution with its own `count` passed 4 of 4 visible and 16 of 16 hidden (#241)
- [x] Unit: that case, and a helper named `msg`, in CPython. Evidence: `test_a_correct_solution_may_name_its_helper_like_one_in_the_tests`, `count` and `msg` (#241)
- [x] Live: run it in the browser. Pass when all tests pass and `scripts/task.sh test-content` passes. Evidence: all tests passed in Chromium for both helpers, and `test-content` 81 passed (#241)
- [x] Perf: run time of one hidden suite in Pyodide, median of 5. Fail if it rises more than 10%. Evidence: 7.70 to 7.57 ms and 7.78 to 7.83 ms, within the 1% noise of the old runner (#241)

## HR3: Record a run that did not load or timed out

Today a load error is sent as 0 passed and 0 failed, and a timeout is not sent. Neither gets a cap.

- [x] Depends on: HR8. D1 is decided. Evidence: HR8 merged, 67a4a21
- [x] Edits: `tools/problem_runner/run_suite.py`, `src/interviewloop/events/types.py`, `session/service.py`, `evaluator/facts.py`, `evaluator/prompt.py` (only if it prints a test run), `web/src/runner/{testRun,suites}.ts`, `web/src/api/schemas.ts`, their tests, `docs/{api,event-log,scoring}.md`, `CHANGELOG.md`. Evidence: `git show --name-only c987d6b`. It also changed `docs/web.md`, `events/__init__.py`, `web/e2e/fake-server.ts` and two web test fixtures, which this list missed
- [x] Builds: `TestRun` gains an optional `outcome` of `ran`, `load_error` or `timeout`, defaulting to `ran`. An old log still loads. A hidden run that is not `ran` has a pass rate of 0, under D1. Code that raises `SystemExit` is a `load_error`, not a lost result. Evidence: commit c987d6b
- [x] Result: a session whose final code has a syntax error gets the hidden-test cap. Evidence: a syntax error took Correctness from 4 with no cap to 2 with the cap listed (#243)
- [x] Unit: each outcome gives its pass rate, and a log saved before this change loads unchanged. Evidence: `test_a_hidden_run_that_did_not_finish_counts_as_all_failed` and `test_an_old_test_run_without_an_outcome_still_loads_as_one_that_ran` (#243)
- [x] Live: submit a syntax error, then an endless loop, and end each interview. Pass when each event log shows its outcome and each scorecard lists the cap. Evidence: a syntax error, an endless loop and `raise SystemExit` logged `load_error`, `timeout` and `load_error`, each with the cap, using a scripted scorer that marks every signal present (#243)
- [x] Perf: none beyond HR2. The change adds one field. Evidence: nothing to measure

## HR4: Show the hidden test status on the scorecard

- [x] Depends on: HR3. Evidence: HR3 merged, c987d6b
- [x] Edits: `src/interviewloop/api/{models,scorecard}.py`, `evaluator/report.py`, `web/src/api/schemas.ts`, `web/src/scorecard/ScorecardView.tsx`, their tests, `docs/{api,scoring}.md`, `CHANGELOG.md`. Evidence: `git show --name-only a0348c9`: these, their tests and `web/src/test/contract.json`. `evaluator/report.py` did not need a change
- [x] Builds: a scorecard field that is one of: passed and failed counts, did not load, timed out, not run, or not used by this round. Evidence: commit a0348c9
- [x] Result: when scoring gives up after 60 s without a hidden run, the scorecard says the hidden tests did not run and no test cap was applied. Evidence: the live check below, and `test_a_scorecard_keeps_saying_not_run_when_the_hidden_run_arrives_after_scoring` (#249)
- [x] Unit: one case for each state. Evidence: `test_the_scorecard_says_what_happened_to_the_hidden_tests` and `web/src/scorecard/hiddenTests.test.tsx` (#249)
- [x] Live: end a coding interview with hidden runs blocked in the browser. Pass when the sentence shows. Evidence: with the hidden run blocked, "The hidden tests did not run, so no test cap was applied." showed after 61 s (#249)
- [x] Perf: scorecard render time from `data-render-ms`, median of 5. Fail if it rises more than 20 ms. Evidence: `data-render-ms` 3, 2 and 3 ms on `main`, 3, 4 and 4 ms after (#249)

## HR5: Keep the rubric with each evaluation

- [x] Depends on: HR4. Evidence: HR4 merged, a0348c9
- [x] Edits: `src/interviewloop/evaluator/evaluate.py`, `api/scorecard.py`, `api/routes.py`, `api/models.py`, their tests, `docs/{scoring,api}.md`, `CHANGELOG.md`. Evidence: `git show --name-only ddc8950`. It also changed `web/src/api/schemas.ts`, `ScorecardView.tsx`, `contract.json` and web fixtures, which this list missed and which the version notice needs
- [x] Builds: a stored evaluation keeps the dimension names and signal questions it used. The scorecard reads them. An evaluation stored before this uses the installed rubric, and says so when the version differs. Evidence: commit ddc8950
- [x] Result: rename a signal after scoring, and the old scorecard still opens with its old wording. Evidence: a renamed signal, a renamed area, and a removed area with its caps left the old scorecard unchanged (#250)
- [x] Unit: a renamed signal, a removed dimension, and an evaluation stored without the copy. Evidence: `test_a_scorecard_does_not_change_when_the_rubric_is_edited_later` and the `test_an_evaluation_stored_without_its_rubric_...` tests (#250)
- [x] Live: score, edit the rubric in a temporary content folder, restart, reopen. Pass when the scorecard is unchanged. Evidence: after a rubric edit and a restart, `main` returned a 500 and the branch showed an identical page (#250)
- [x] Perf: size of one stored evaluation row. Fail if it more than doubles. Evidence: a stored result went from 9,144 to 12,246 bytes, 1.34 times. The worst case over every problem and level is 1.53 times (#250)

Stage names in the problem file are a separate fault (row 46, wave M2).

## HR6 and HR7

Tracked privately.

## HR9: Keep voice working after "Next question"

The first PR of wave M3 (row 34).

- [x] Depends on: HR1. Evidence: HR1 merged, b86e21a
- [x] Edits: `src/interviewloop/voice/{floor,conductor}.py`, `api/routes.py`, `tests/voice/`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`. Evidence: `git show --name-only 47b2444` lists only these
- [x] Builds: moving to the next question writes the words heard and stops the line playing, without ending turn-taking. Ending the interview behaves as before. Evidence: commit 47b2444
- [x] Result: after "Next question" in a spoken interview, speech is written and gets a reply. Evidence: the live check below
- [x] Unit: speak, move on, speak again, on the scripted voice rig. Evidence: `test_after_next_question_speech_is_written_and_answered` (#236)
- [x] Live: a two-question spoken interview on `tools/e2e_server.py`, started through the API. Pass when the second question gets a spoken reply. Evidence: the second question's speech was written and got a spoken reply, over the socket and in Chromium (#236)
- [x] Perf: time of the next-question request, median of 5. Fail if it rises more than 100 ms. Evidence: 60.1 ms before, 63.1 and 66.2 ms after (#236)

## HR10: Test what the app sends for rubric leaks

Row 19. The owner chose this on 2026-12-26.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `src/interviewloop/content_format/views.py`, `tests/content/`, `tests/content_format/test_views.py`, `tests/interviewer/test_hidden_facts.py`, `docs/content-format.md`, `CHANGELOG.md`. Evidence: `git show --name-only f0320c8` lists only these
- [x] Builds: the content tests check the problem the browser receives and the prompts the interviewer is given. `candidate_view` and `interviewer_view` are removed. `leaked_strings` stays. Evidence: commit f0320c8
- [x] Result: rubric text placed in a prompt or in the browser's problem fails a test. Evidence: three planted leaks each failed the new tests (#238)
- [x] Unit: that case for each, and every problem in `content/` passes. Evidence: `tests/content/test_sent_text.py`, every problem in `content/` (#238)
- [x] Live: `scripts/task.sh test-content` passes. Evidence: `test-content` 103 passed (#238)
- [x] Perf: none, tests only. Evidence: no work added, the source change only removes unused code

## HR11: Time out the web app's requests

Row 38.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `web/src/api/{client,sse,client.test,sse.test}.ts`, `web/src/app/useSession.ts` and its test, `docs/web.md`, `CHANGELOG.md`. Evidence: `git show --name-only b8b2650` lists only these
- [x] Builds: an ordinary request is abandoned after a time limit. A reply stream is abandoned after a limit on silence, not on total length. Evidence: commit b8b2650
- [x] Result: with a hung server the page shows an error, the state poll runs again and Send is usable. Evidence: the live check below
- [x] Unit: a request that never answers, a stream that stops, and a long stream that keeps sending. Evidence: `web/src/api/client.test.ts`, 6 failed before and all passed after, including `keeps a long reply that keeps sending` (#237)
- [x] Live: on `tools/e2e_server.py`, hold one request and one stream in the browser. Pass when both recover. Evidence: a held request was given up at 31 s and a held reply at 240 s, and both pages recovered (#237)
- [x] Perf: none. No work is added to a request that answers. Evidence: no work added to a request that answers

## HR12: Refuse to resume a run that would mix results

Row 42.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `src/interviewloop/checks/{store,types,runner}.py`, `cli/check.py`, `simulate/{runner,command}.py`, `tests/checks/`, `tests/simulate/`, `docs/{checking,cli}.md`, `CHANGELOG.md`. Evidence: `git show --name-only 5d4d53d` lists only these
- [x] Builds: a saved run records its model, prompt and rubric versions. A resume with a different one stops before any model call and names the difference. Evidence: commit 5d4d53d
- [x] Result: `check --run-id` of an old run with another `--model` exits 1 and spends nothing. Evidence: the live check below
- [x] Unit: each difference, and a run saved before this change. Evidence: `tests/checks/test_resume_mixing.py` and `tests/simulate/test_simulate_mixing.py`, 17 failed before and passed after (#239)
- [x] Live: run, then resume with another model, on a scripted provider. Pass when it refuses with 0 calls. Evidence: resuming with another model exited 1 with 0 calls, for `check` and `simulate` (#239)
- [x] Perf: none. Evidence: nothing to measure

## HR13: Release the microphone when the voice socket closes

Row 65, wave M3. Read, not run.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `web/src/voice/{connection,connection.test}.ts`, `docs/voice.md`, `CHANGELOG.md`. Evidence: `git show --name-only 31461ed` lists only these
- [x] Builds: when the server closes the socket, the page stops the microphone tracks and the audio context, as closing voice itself does. Evidence: commit 31461ed
- [ ] Result: after the server closes voice, the browser no longer shows the microphone in use. Open: the run was headless, so nobody has seen the browser's microphone indicator
- [x] Unit: a closed socket stops every track, for the spending cap code and any other. Evidence: `lets the microphone and the audio go when the socket closes with code %i`, 5 failed before and passed after (#247)
- [x] Live: on `tools/e2e_server.py` in Chromium, close the socket from the server. Pass when no audio track is live. Evidence: after a server close the track was `ended` and the audio context `closed`, against `live` and `running` before (#247)
- [x] Perf: none. It runs once, at close. Evidence: nothing to measure

## HR14: Keep the thinking time after a sound with no words

Row 53, wave M3. Reproduced on `voice/floor.py` alone.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `src/interviewloop/voice/floor.py`, `tests/voice/test_floor.py`, `docs/voice.md`, `CHANGELOG.md`. Evidence: `git show --name-only 7f8cf63` lists only these
- [x] Builds: a sound that starts and stops during the 90 s of thinking time leaves that time running. Words end it, as now. Evidence: commit 7f8cf63
- [x] Result: after "give me a minute", a cough does not bring a hint offer. Evidence: the live check below
- [x] Unit: a start and stop with no words, then words, on the pure floor. Evidence: `test_a_cough_keeps_the_thinking_time_running` and `test_words_after_a_cough_end_the_thinking_time` (#248)
- [x] Live: on the scripted voice rig through the server. Pass when no line is said before the 90 s are over. Evidence: in Chromium on `tools/e2e_server.py`, a cough at 71 s was followed by nothing until "Take your time." at 91.2 s. The old code offered a hint at 71.9 s (#248)
- [x] Perf: none. Evidence: nothing to measure

## HR15: Give the floor back when playback is never reported

Row 54, wave M3. Reproduced on `voice/floor.py` alone.

- [ ] Depends on: HR14
- [ ] Edits: `src/interviewloop/voice/{conductor,playback}.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: once all of a line's audio is sent, the server takes it as played 5 s after its length if the browser has said nothing
- [ ] Result: a browser that loses the report delays the interviewer by seconds, not for the rest of the interview
- [ ] Unit: no report gives the floor back after the margin, and a report in time behaves as before
- [ ] Live: drop the playback report in Chromium. Pass when the next line is still spoken
- [ ] Perf: delay after a finished sentence, median of 10 with `voice-delay.spec.ts`. Fail if it rises more than 0.3 s

## HR16: Tell the voice when a timer changes the question

Row 56, wave M3. Read, not run, so reproduce it first.

- [ ] Depends on: HR15
- [ ] Edits: `src/interviewloop/voice/conductor.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: when the conductor sees that the timer started a question, it moves on as it does for the button
- [ ] Result: after a question times out, a check or line from the old question does not reach the new one
- [ ] Unit: a timer move during speech and during a line, on the scripted voice rig
- [ ] Live: a two-question spoken interview with short timers. Pass when the second question gets a reply about it
- [ ] Perf: none

## HR17: Count a hint only if it was heard, and keep a stopped line

Row 9, wave M3. The first half was checked by reading, the second was not.

- [ ] Depends on: HR16, D4
- [ ] Edits: `src/interviewloop/voice/{floor,conductor,playback}.py`, `tests/voice/test_floor.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: a hint is recorded only when some of its line was heard. A line stopped by the end or the next question is written, cut to the part heard
- [ ] Result: a hint talked over before its first word is not counted, and the last line of an interview is in the transcript
- [ ] Unit: a hint with nothing heard, a partly heard hint, and a line stopped by each of the two
- [ ] Live: end a spoken interview while a line plays. Pass when the event log holds the part heard
- [ ] Perf: time of the end request, median of 5. Fail if it rises more than 100 ms

## HR18: Keep a candidate who repeats the question

Row 32, wave M3. Read, not run, so reproduce it first.

- [ ] Depends on: HR17
- [ ] Edits: `src/interviewloop/voice/{floor,policy}.py`, `tests/voice/test_floor.py`, `docs/voice.md`, `CHANGELOG.md`
- [ ] Builds: only speech that began while the line was playing can be dropped as echo. Not tried: speech engines may report a start too late to tell
- [ ] Result: a candidate who repeats the question just after it ends is written to the log
- [ ] Unit: a repeat after the line, and an echo during it, with and without interim text
- [ ] Live: on the scripted voice rig through the server. Pass when the repeat is written and the echo is not
- [ ] Perf: none

## HR19: Count the voice's last audio when an interview ends

Row 36, wave M3. Read from code.

- [ ] Depends on: none. It shares `conductor.py` with HR15 to HR17, so the second to merge resolves that
- [ ] Edits: `src/interviewloop/api/voice.py`, `voice/conductor.py`, `speech/{base,fake}.py`, `main.py`, `tests/api/test_voice.py`, `tests/speech/`, `docs/speech.md`, `CHANGELOG.md`
- [ ] Builds: the server closes the voice when the last spoken interview ends and when it shuts down, so audio with no reported usage reaches the spend ledger. One voice object serves every interview, so it stays open while another runs
- [ ] Result: with paid speech, the month's total includes the audio of a voice that reported no usage
- [ ] Unit: one interview, two at once, and a shutdown, with a fake meter
- [ ] Live: a spoken interview on the scripted rig. Pass when the ledger holds the voice's audio after it ends
- [ ] Perf: none. It runs once per interview

## HR20: Find why the voice reconnect test failed once

Row 68. Cause unknown, so this is an investigation first.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `tests/api/test_voice.py`, `CHANGELOG.md` only if the app changes. Evidence: `git show --name-only 4aa16ee` lists only the test file
- [x] Builds: when the test's wait for the conductor gives up, it says what the conductor was doing: whether its loop had ended and what it was handling. If that shows a fault in the app, amend this section before fixing it. Evidence: commit 4aa16ee. It also corrects what the test waits for, which was the likely cause
- [x] Result: the next failure names its cause. Evidence: the message now says whether the loop had ended or which input it was handling (#246)
- [x] Unit: the message, for a conductor that has stopped. Evidence: `test_settle_says_what_a_stopped_conductor_was_doing` (#246)
- [x] Live: repeat the test under load on Python 3.11 and record the count. Evidence: 30 of 30 passed on Python 3.11 under load. With 10 ms added to each input, the old wait passed 0 of 10 and the new one 10 of 10 (#246)
- [x] Perf: none, tests only. Evidence: tests only

## HR21: Refuse two more resumes that would mix or lose results

Rows 62 and 63. Read, not run, so reproduce them first.

- [x] Depends on: none. Evidence: nothing to wait for
- [x] Edits: `src/interviewloop/simulate/runner.py`, `checks/store.py`, `tests/simulate/`, `tests/checks/`, `docs/{checking,cli}.md`, `CHANGELOG.md`. Evidence: `git show --name-only aea48e8` lists only these
- [x] Builds: `simulate` compares each saved run's script with the planned one. `check` refuses a run whose saved results are all from other sessions. Adding checks or sessions to a run still works. Evidence: commit aea48e8
- [x] Result: both stop before any model call, and the old report is unchanged. Evidence: both commands exited 1 with 0 calls and left the report unchanged (#245)
- [x] Unit: another scripts folder, other fixtures, and a partial overlap that must still run. Evidence: `test_another_scripts_folder_is_refused`, `test_the_sessions_of_other_fixtures_are_refused` and `test_fixtures_that_share_some_sessions_with_the_run_still_resume` (#245)
- [x] Live: both commands on a scripted provider. Pass when each refuses with 0 calls. Evidence: the real command with a scripted provider refused with 0 calls. Before, `check` made 36 calls and replaced the report (#245)
- [x] Perf: none. Evidence: nothing to measure

## HR22: Say which simulated runs used the fallback model

Row 64. Read, not run.

- [ ] Depends on: HR21, D5
- [ ] Edits: `src/interviewloop/models/chain.py`, `simulate/{driver,runner}.py`, `tests/models/`, `tests/simulate/`, `docs/checking.md`, `CHANGELOG.md`
- [ ] Builds: each saved run records whether any call went to the fallback model, and the report names those runs. A run saved before this says unknown
- [ ] Result: a report shows which runs the fallback model answered
- [ ] Unit: a run with and without a fallback, and an old record
- [ ] Live: `simulate` with a scripted first model that is out of quota. Pass when the report names the run
- [ ] Perf: none

## Mid rows, by wave

| Wave | Theme | Rows | Note |
|---|---|---|---|
| M1 | Changes to the scoring prompt and checks | 7, 11, 25, 27, 49, 51 | Land them together before the role checks in close-out.md, so the paid evaluator checks run once. Row 51 first |
| M2 | Interview and server faults | 21, 30, 38, 45, 46 | |
| M3 | Voice | 9, 32, 34, 36, 53, 54, 31 | Start with row 34, which is reproduced. Row 31 needs real people, which close-out.md does not provide |
| M4 | Tools and docs | 1, 19, 42 | Row 1, the docs consolidation, goes last so it covers the changes above |
| M5 | Before hosting | 8, 12 | Belongs to Phase 7.5 |

Rows 19, 34, 38 and 42 are done (HR10, HR9, HR11, HR12). Rows 56 to 68 were added after these waves and are not in one yet. HR13 to HR19 cover M3 except row 31, which needs real people. HR20 to HR22 cover rows 68, 62, 63 and 64. Rows 56 and 65 are in HR16 and HR13. Rows 57 and 58 are Low and not planned. Rows 69 to 80 were added later and are not in a wave yet.

## Risks

- HR3 and HR5 add fields to stored data. Old data still loads, but an older version of the app cannot read a log or evaluation written after them.
- HR3 can lower the level of a session scored again, which is its purpose.
- close-out.md edits some of the same docs and `CHANGELOG.md`. The second PR to merge resolves the conflict.
