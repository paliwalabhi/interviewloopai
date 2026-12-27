# Next phase: collected suggestions

Status: collecting since 2026-12-26. Nothing here is agreed or planned yet. Rules: [AGENTS.md](../../AGENTS.md).

Each row is an idea to sort into a plan with `Depends on`, `Edits`, `Builds`, `Result`, `Unit`, `Live` and `Perf` fields later.

## Priority

A first pass, to change.

| Priority | Meaning | Count | Rows |
|---|---|---|---|
| High | Can make a score or scorecard wrong, or is tracked privately. Also row 33, already decided | 7 | 5, 6, 10, 33, 35, 48, 55 |
| Mid | A real fault or risk in a narrower case, or needed before hosting or wider testing | 30 | 1, 7, 8, 9, 11, 12, 19, 21, 25, 27, 30, 31, 32, 34, 36, 38, 42, 45, 46, 49, 51, 53, 54, 56, 64, 65, 68, 69, 70, 71 |
| Low | Cleanup, small or rare effect, or an idea that can wait | 43 | 2, 3, 4, 13, 14, 15, 16, 17, 18, 20, 22, 23, 24, 26, 28, 29, 37, 39, 40, 41, 43, 44, 47, 50, 52, 57, 58, 59, 60, 61, 62, 63, 66, 67, 72, 73, 74, 75, 76, 77, 78, 79, 80 |

## Suggestions

| # | Priority | Suggestion | Came up while looking at | Notes |
|---|---|---|---|---|
| 1 | Mid | Run a docs consolidation phase: bring docs back in sync with the code, remove duplication and cut to the right number of files | 1.1, product summary | Known case: `PRODUCT.md` says two problems and one role; `content/` has 12 problems and 5 roles |
| 2 | Low | Break the two-way dependency between `api` and `voice` | 1.2, server components | `voice/conductor.py` and `voice/listening.py` import `api/models.py`; `api/parts.py` and `api/voice.py` import `voice`. Likely fix: move the shared message shapes out of `api` |
| 3 | Low | Remove the unused `Settings.db_path` field | 2.1, startup | The server and CLI take the path from `StorageSettings.db_path` (`cli/common.py`). Check again before removing |
| 4 | Low | Declare `db_path` and `gemini_api_key` once across the settings classes | 2.1, startup | `db_path` is in `Settings` and `StorageSettings`; `gemini_api_key` is in `Settings` and `SpeechSettings` |
| 5 | High | Count only the tests from the problem, not the candidate's own `test_*` functions, and treat final code that fails to load as a fail or flag it | architecture review | First half checked: `tools/problem_runner/run_suite.py` counts every `test_*` in one namespace. A 0 of 0 run giving no cap checked in `evaluator/facts.py` and `levels.py`; web side checked in 2.12: a load error is sent as 0 of 0, and a timed-out run is not recorded at all (`runner/suites.ts`), so neither gets a cap |
| 6 | High | Record which problem and rubric content each session used, and render old scorecards from it | architecture review | Checked by reading in 2.13: `api/scorecard.py` builds a stored evaluation with the rubric installed now. `events/types.py`, `api/routes.py`, `api/scorecard.py` |
| 7 | Mid | Send the evaluator the final code and drawing plus a few milestones, not every snapshot | architecture review | Not checked. `evaluator/prompt.py`. The token size given by the review is an estimate. Re-validate scoring after |
| 8 | Mid | Stop re-reading the whole log on each append and voice tick, and move blocking calls off the event loop | architecture review | Matters for voice and hosting. Not checked. `session/service.py`, `voice/conductor.py`. Measure first |
| 9 | Mid | Apply a voice hint only if it was heard, and keep a line that is playing when the session ends | architecture review | First half checked: `voice/conductor.py` `_commit`. Second half not checked |
| 10 | High | Tracked privately | | |
| 11 | Mid | Tracked privately | | |
| 12 | Mid | Tracked privately | | |
| 13 | Low | Serialise turns within one session | architecture review, 1.4 | Not reproduced. Two tabs, or typing during voice. `api/routes.py` `post_turn` |
| 14 | Low | Add a second speech adapter before adding voice features | architecture review | Not checked. `speech/factory.py` accepts only Gemini. The `api`/`voice` half is #2 |
| 15 | Low | Make it clear or change that reading session state can write timer events | 2.2, API layer | `GET` state calls `SessionService.state`, which applies timers. Low |
| 16 | Low | Move the role and level checks from the route into the session service | 2.2, API layer | `create_session` in `api/routes.py`. Check how the CLI starts sessions first |
| 17 | Low | Remove `SessionService.tick()`, another name for `state()` | 2.3, session | Only `mock.py` and `tests/session/test_service.py` call it. Low |
| 18 | Low | Generate the TypeScript types from the Python models, instead of keeping a hand-written copy | Question after 2.4, event types | `web/src/api/schemas.ts` repeats the server's shapes; `web/src/test/contract.test.ts` guards drift. `/api/openapi.json` is one possible source. Runtime checks in the browser are still needed |
| 19 | Mid | Test what the running app actually sends, or remove `candidate_view` and `interviewer_view` | 2.5, content format | Misleading safety code: in `content_format/views.py`, both are used only by tests and that file's own command. `leaked_strings` in the same file is used by the live leak guard, so keep it |
| 20 | Low | Let the candidate choose an interviewer personality, since real interviewers differ | 2.5, content format | Open questions: which styles, where the choice is stored (likely the session's metadata, so replay and history show it), and keeping hints, leak guard and scoring the same across styles |
| 21 | Mid | Tracked privately | | |
| 22 | Low | Include `wrong/*.sql` in the leak guard's secret text | 2.6b, interviewer | `LeakGuard.from_folder` in `interviewer/leak.py` globs `wrong/*.py` only, leaving out 12 `.sql` files. Low: `solution.sql` is covered |
| 23 | Low | Make `openai:` and `openai-compatible:` models usable, or say in the docs that each needs a price line | 2.7, models | `models/prices.toml` has no entry for either, and `SpendGuard.check` refuses unlisted models. Read from code, not run |
| 24 | Low | Fix the stale `--no-fallback` mention in `models/live.py` | 2.7, models | The module docstring shows the option; `main` accepts one argument only. Low |
| 25 | Mid | Do not fail a whole evaluation over a bad quote in an unscored strength | 2.8a, evaluator | `check_quotes` in `evaluator/quotes.py` checks strengths too, and `evaluate` fails the run if a problem survives the retry. Dropping the bad strength is one option. Read from code, not reproduced |
| 26 | Low | Show the model its previous answer in the evaluator's retry, and check that it helps | 2.8a, evaluator | `retry_message` in `evaluator/evaluate.py` sends the first prompt and the problem list only |
| 27 | Mid | Make `prompt_hash` change whenever what the model is sent changes | 2.8a, evaluator | It covers the system prompt, the generic `RunFindings` schema and `rubric.version`, not rubric wording or event rendering The HR12 agent found that it also leaves out the question text (read, not run). |
| 28 | Low | Count the tokens of replies that did not fit the schema in the evaluation's usage | 2.8a, evaluator | `evaluate` drops the usage carried by the error. The spend ledger does record it. Low |
| 29 | Low | Work out "why not higher" from the capped level, or show the cap as the reason | 2.8b, evaluator | `missing_for_next` in `evaluator/levels.py` uses the level before caps. Low |
| 30 | Mid | Store a failed evaluation when the scoring job fails outside the model step | 2.8b, evaluator | `Scoring._run` in `evaluator/job.py` has only `finally`, so an error while waiting, splitting questions or saving leaves nothing stored. Read from code, not reproduced |
| 31 | Mid | Test the turn-taking timings with real people speaking | 2.9a, voice | `voice/policy.py` calls them starting values; only the drift rules were tried, on made-up text.  5 s mid-thought pause is too short: try longer for design and case rounds, and longer while typing or drawing |
| 32 | Mid | Do not drop a candidate's quick repeat of the interviewer's question as echo | 2.9a, voice | `is_echo` drops speech sharing 60% of its words with the line playing or just played. Read from code, not reproduced |
| 33 | High | Raise the mid-thought pause from 5 s to 10 s for every round type | 2.9a, voice | Decided by the owner on 2026-12-26. `UNFINISHED_SILENCE_MS` in `voice/policy.py`; update `docs/voice.md` and the tests with it. The other waits stay as they are |
| 34 | Mid | Keep voice working after "Next question": save the words heard without ending turn-taking | 2.9b, voice | Bug, reproduced on 2026-12-26 with the scripted voice rig: `VoiceHub.flush` sends `Ending`, which sets `ended` on the floor for good, so later speech is not written and gets no reply. The picker starts several-question interviews in text only, so today it needs a direct API call. Start with a failing test |
| 35 | High | Tracked privately | | |
| 36 | Mid | Close the voice when a spoken interview ends, so its last audio is counted | 2.10, speech | Nothing calls `GeminiVoice.aclose`, so `meter.close` never runs for the voice. Read from code |
| 37 | Low | Give each spoken interview its own voice connection, or serialise the shared one | 2.10, speech | `build_parts` makes one `GeminiVoice`, which keeps one socket; the lock is per session. Read from code, not reproduced |
| 38 | Mid | Add timeouts to the web app's requests, so one hung request cannot stop the state poll | 2.11, web client | `useSession.ts` skips a poll while the last is in flight, and `api/client.ts` sets no timeout. A stuck reply stream also leaves Send on "Sending". Read from code, not reproduced |
| 39 | Low | Remove the unused `TALK_OVER_STOP_MS`, or make the browser read its talk-over timing from the server | 2.12, web voice | `voice/policy.py` defines it and nothing reads it; `web/src/voice/talkover.ts` has its own `TALK_OVER_MS`. `CUT_IN_GRACE_MS` is also written in both |
| 40 | Low | Decide whether an unscored strength needs more than one run behind it | 2.13 scorecard | Checked by reading. `_strengths` in `api/scorecard.py` shows the union of all three runs, while a level needs agreement between runs. |
| 41 | Low | Name every question in the replay title of a session with several questions | 2.13 replay | Read, not run. `ReplayPage.tsx` shows the one title from `getSession`, taken to be the last question opened. |
| 42 | Mid | Keep a resumed check or simulation run from mixing models, prompts or rubric versions | 2.14 checks | Read, not run. A unit key in `checks/types.py` and a saved simulation record hold none of them, and the report is titled with the model of the latest pass. |
| 43 | Low | Record `check` calls against the daily quota as they happen | 2.14 checks | Read, not run. `cli/check.py` adds to the day ledger only after `run_checks` returns, so a crash or a stop loses the count. `review` already counts per call. |
| 44 | Low | Hold back the streamed reply by the same word count the leak guard uses | 3.1 one reply | Reproduced with a made-up secret line: `total = price ` was shown before the stop. `_safe_end` counts words split by spaces, the guard counts letter and number words. Streamed mode only. |
| 45 | Mid | Let a reply start from the accepted turn, not from the last event of a fresh read | 3.1 one reply | Read, not run. A code snapshot, drawing or focus-loss event written between `candidate_turn` and `turn_context` makes `reply()` raise, and the turn gets no answer. |
| 46 | Mid | End an unfinished session whose stage the problem file no longer has | 3.2 time and stages | Checked with a script: `state_from_events` gives no end time and `end_due` false for an unknown stage. Same root as row 6. |
| 47 | Low | Write "question started" and its first stage as one write | 3.2 time and stages | Read, not run. `_start_question` and `start` use two writes, so a crash between them leaves no stage and no timer. |
| 48 | High | Show on the scorecard that hidden tests never ran, so their cap was not applied | 3.3 scoring | Checked by reading. `evaluator/job.py` waits 60 s, then scores with no hidden pass rate. `docs/scoring.md` says an unknown rate triggers no cap, and the scorecard does not mention it. |
| 49 | Mid | Check that a quote supports its signal, not only that the words exist | 3.3 scoring | Read, not run. `evaluator/quotes.py` is a substring match, so part of a negated sentence passes. |
| 50 | Low | Revisit level 4 when most strong signals are not assessed | 3.3 scoring | Checked with a script: all core present and 1 of 4 strong present, 3 not assessed, gives level 4. This matches `docs/scoring.md`. |
| 51 | Mid | Add a one-line reason to every "present" answer, next to the quote | 3.3 scoring, user question | Keep the quote required. Estimate, not measured: about 10% more cost per scored question. Changes the prompt, so the evaluator checks run again. |
| 52 | Low | If bad matches show up after row 51, add a call that asks whether each quote shows its signal | 3.3 scoring, user question | Estimate, not measured: about 15% more cost as one call, about 45% if run on each of the 3 runs. |
| 53 | Mid | Keep the thinking time after a sound that brought no words | 3.4 voice floor | Reproduced on `voice/floor.py` alone: after "give me a minute", a speech start and stop with no words ends the 90 s hold, and a hint offer is then spoken. |
| 54 | Mid | Give the floor back when the browser never reports the end of playback | 3.4 voice floor | Reproduced on `voice/floor.py` alone: with no report, the interviewer still held the floor after 10 minutes. The conductor has a fallback only for failed speech synthesis. How often a browser fails to report is not checked. |
| 55 | High | Keep the test file's helper functions from replacing the candidate's own | HR2 implementation | Found on 2026-12-26. The `token-budget` tests define `count` and `msg` in the namespace the solution uses. The reference solution with its own helper named `count` passed 1 of 16 (run by the HR2 agent; the helpers were confirmed by reading). |
| 56 | Mid | Tell the voice when a timer moves the interview to the next question | HR9 implementation | Read, not run. Only the "Next question" request tells the voice (row 34). |
| 57 | Low | Keep words and numbers said just before "Next question" with the first question | HR9 implementation | Read, not run. A stated number, or a final transcript with no interim text before it, may be logged against the second question. |
| 58 | Low | Give speech to text the new question's vocabulary after "Next question" | HR9 implementation | It keeps the first question's vocabulary until the page is reloaded. `voice/listening.py`. |
| 59 | Low | Keep the typed message when sending fails before the server confirms it | HR11 implementation | Read, not run. The fault predates HR11. `web/src` `ChatPanel.tsx`. |
| 60 | Low | Say what happened when the connection drops partway through a reply | HR11 implementation | Read, not run. The page shows only "Something went wrong." |
| 61 | Low | Do not cut off a slow reply that needs many model calls | HR11 implementation | Read, not run. A reply is given up after 240 s in which nothing arrives. |
| 62 | Low | Refuse to resume a `simulate` run with another `--scripts-dir` | HR12 implementation | Read, not run. |
| 63 | Low | Do not overwrite `report.md` when a `check` run is resumed with other fixtures | HR12 implementation | Read, not run. Resuming with fixtures the run does not have replaces the report. |
| 64 | Mid | Notice on resume that the simulator used its fallback model | HR12 implementation | Read, not run. The gap left by row 42. |
| 65 | Mid | Release the microphone when the server closes the voice connection | HR7 implementation | Read, not run. The fault predates HR7. `web/src` voice `connection.ts`. |
| 66 | Low | Keep a solution that rebinds a builtin, such as `len`, from breaking the tests | HR8 implementation | Read, not run. The tests start from the solution's names. |
| 67 | Low | Make the speed tests hold on a loaded machine | HR1 to HR12 implementation | `test_200_sessions_list_in_under_200_ms` and `test_appending_1000_events_and_reading_them_back_is_fast` have failed under load and passed on a rerun. |
| 68 | Mid | Find out why a voice reconnect test once failed | HR7 implementation | Seen once in CI on Python 3.11: `test_a_lost_speech_connection_is_opened_again_and_audio_is_kept` waited 5 s for the conductor. Not reproduced in 30 runs under load. The cause is not known. |
| 69 | Mid | Release the microphone when speech fails and the page falls back to typing | HR13 implementation | Read, not run. The server sends `fallback` and keeps the socket open, so the page shows voice as off while `web/src` voice `connection.ts` keeps the microphone. A fix must keep any unmute that should still work. |
| 70 | Mid | Answer a candidate who speaks after a long quiet, not with a hint offer | HR14 implementation | Reproduced on the code before HR14: words at 72.0 s, "Would you like a hint?" at 73.2 s. The new words are not in the log yet, so the candidate still looks stuck. |
| 71 | Mid | Open an old scorecard after a problem's rubric for its job level is removed | HR5 implementation | Read, not run. The route reads the installed rubric first, so it would likely still fail. |
| 72 | Low | Do not write a smaller report when a run is resumed with fewer `--runs`, sessions or checks | HR21 implementation | Reproduced for `simulate --runs`: 2 runs resumed with `--runs 1` left 1 row. `--runs` defaults to 20. |
| 73 | Low | Keep the thinking time through the five-minute warning | HR14 implementation | Read, not run. A hint offer can follow the warning. |
| 74 | Low | Answer words said while a "give me a minute" judgement is on its way | HR14 implementation | Read, not run. They can go unanswered until the 90 s end. |
| 75 | Low | Keep the thinking time through a voice reconnect | HR14 implementation | Read, not run. |
| 76 | Low | Keep the question titles a scorecard was scored with | HR5 implementation | Read, not run. They come from the installed problem file, the same root as row 46. |
| 77 | Low | Say in the command-line evaluation report why hidden tests are unknown | HR4 implementation | Read, not run. It prints only "hidden tests unknown" or a percentage. |
| 78 | Low | Say in the replay and the interviewer's prompt that a run did not load or timed out | HR3 implementation | Read, not run. Both show 0 passed, 0 failed. |
| 79 | Low | Count a visible load error in the failing streak that triggers a hint | HR3 implementation | Read, not run. It counts 0 failed, so it breaks the streak. The fault predates HR3. `interviewer/hints.py`. |
| 80 | Low | Do not queue a voice tick while one is still waiting | HR20 implementation | Read, not seen. Only matters if handling one input takes more than 250 ms for a long time. |
