# Plan: code cleanup

Status: every step is merged: RF1 (#200), RF2 (#201), RF3a (#203), RF3b (#208), RF3c (#209), RF4 (#210), RF5a (#204), RF5b (#207), RF5c (#211), RF6 (#215), RF7 (#205) and RF8 (#202). Written 2026-12-24 against `main` at `babadc1`. Rules: [AGENTS.md](../../AGENTS.md).

## Goal

Fix a voice stall and a silent logging gap, then make the two largest files safe to change. Behavior stays the same except where a PR says otherwise.

## Order

| PR | Change | Depends on | Branches from | Owner reviews behavior |
|---|---|---|---|---|
| RF1 | Time out a silent voice | none | `main` | yes |
| RF2 | Log a failed final write in a spoken interview | none | `main` | no |
| RF3a | Pin the command parser and make `cli` a package | none | `main` | no |
| RF3b | Move `review` out of the package entry | RF3a | parent | no |
| RF3c | Move the other commands out | RF3b | parent | no |
| RF4 | Refuse `review` flags that a mode ignores | RF3c | parent | yes |
| RF5a | Pin the conductor's failure paths | RF1, RF2 | `main` after both merge | no |
| RF5b | Extract listening from the conductor | RF5a | parent | no |
| RF5c | Extract playback from the conductor | RF5b | parent | yes, a spoken interview |
| RF6 | Build the turn context in one place | RF5c | parent | no |
| RF7 | Split the Gemini speech adapter | RF1 | `main` after it merges | no |
| RF8 | Check the web decoders against the server's models | none | `main` | no |

RF1, RF2, RF3a and RF8 are independent. RF1 and RF2 both add to `tests/api/test_voice.py` and `CHANGELOG.md`, so the second to merge resolves a small conflict.

```mermaid
graph LR
  RF1 --> RF5a
  RF2 --> RF5a
  RF5a --> RF5b --> RF5c --> RF6
  RF1 --> RF7
  RF3a --> RF3b --> RF3c --> RF4
  RF8
```

## Worktrees and PRs

Each PR has its own branch and worktree beside the repo, in `../interviewloopai-wt/<id>`. RF0 is this plan on its own, and merges first, so that every later PR can tick its boxes without carrying the file.

| Wave | PR | Branch | Based on | PR title | Can start when |
|---|---|---|---|---|---|
| 0 | RF0 | `docs/refactor-plan` | `main` | `docs: plan the code cleanup` | now |
| 1 | RF1 | `fix/voice-speak-timeout` | `main` | `fix(speech): give up on a voice that stops answering` | built |
| 1 | RF2 | `fix/voice-final-write-log` | `main` | `fix(voice): log a failed final write` | now |
| 1 | RF3a | `refactor/cli-package` | `main` | `refactor(cli): make cli a package` | now |
| 1 | RF8 | `test/web-contract` | `main` | `test(web): check decoders against the server models` | now |
| 2 | RF3b | `refactor/cli-review` | RF3a | `refactor(cli): move review to its own module` | RF3a is pushed |
| 2 | RF3c | `refactor/cli-commands` | RF3b | `refactor(cli): move each command out` | RF3b is pushed |
| 2 | RF4 | `fix/review-flags` | RF3c | `fix(review)!: refuse flags a mode ignores` | RF3c is pushed |
| 2 | RF7 | `refactor/speech-split` | `main` | `refactor(speech): split the Gemini adapter` | RF1 is merged |
| 2 | RF5a | `test/conductor-failures` | `main` | `test(voice): pin the conductor's failure paths` | RF1 and RF2 are merged |
| 3 | RF5b | `refactor/voice-listening` | RF5a | `refactor(voice): extract listening` | RF5a is pushed |
| 3 | RF5c | `refactor/voice-playback` | RF5b | `refactor(voice): extract playback` | RF5b is pushed |
| 3 | RF6 | `refactor/turn-context` | RF5c | `refactor(interviewer): build the turn context once` | RF5c is pushed |

### Start a worktree

```bash
git fetch origin
git worktree add ../interviewloopai-wt/rf2 -b fix/voice-final-write-log origin/main
cd ../interviewloopai-wt/rf2
scripts/task.sh install
```

A stacked PR names its parent branch in place of `origin/main`.

For a live box that needs a key, link the settings file without reading it, and send spend to the one ledger the cap counts:

```bash
ln -s ../../interviewloopai/.env .env
export INTERVIEWLOOP_SPEND_DB_PATH=../../interviewloopai/interviewloop-spend.db
```

### Raise the PR

1. Run `scripts/task.sh check` and the PR's live and perf boxes.
2. Push the branch and open the PR with `gh pr create --base <parent or main>`, filling in the template. A stacked PR names its parent. No AI credit.
3. Add the PR number to the changelog entry in one more commit.
4. The owner merges. An agent never does.
5. After a parent is squash merged, merge `origin/main` into the child, set its base to `main` and check CI. Never rebase a pushed branch.
6. Remove the worktree once its PR is merged. First look for ignored files worth keeping, such as a spend ledger or `check-runs/`.

### What cannot run side by side

- Browser tests. `web/playwright.config.ts` fixes ports 8765 and 4173, so one worktree runs them at a time.
- Perf measurements and calls to real speech. Both skew when they share the machine or the rate limit.
- `CHANGELOG.md` (RF1, RF2, RF4) and `tests/api/test_voice.py` (RF1, RF2, RF5a) are shared. The later PR merges `main` and resolves it.

## Every PR

- [ ] The failing test, or the characterization test, is its own first commit.
- [ ] `scripts/task.sh check` passes.
- [ ] A move is cut and paste. No rename or cleanup in the same commit as a move.
- [ ] Live boxes run in the PR's own worktree. There is no project verify skill, so each drives the real command or server as written below.
- [ ] A refactor with no visible change gets the `skip-changelog` label with that reason. A PR with no doc change gets `skip-docs` the same way.
- [ ] Each PR may also edit this plan, to tick its boxes with evidence.

Tools for live boxes: `tools/e2e_server.py` is the real server with scripted speech and a scripted model. It needs no key. Throwaway probe scripts go in `research-notes/`.

## RF1: Time out a silent voice

`GeminiVoice.speak` waits without limit for the next message. The fixed lines and every reply then queue behind it.

One limit for every message would cut off healthy lines. Gemini sends all the audio, then `generationComplete`, then waits about as long as the audio takes to play before `turnComplete`. Measured on the free tier on 2026-12-24 with 45 scripted lines, on one machine:

| Wait | Seen |
|---|---|
| Any message up to `generationComplete` | at most 0.72 s (1,323 waits) |
| From `generationComplete` to `turnComplete` | 0.77 to 1.09 times the audio length (45 lines) |

A separate 12.4 s line waited 10.8 s after `generationComplete`. So the limit is 10 s up to that message, and the audio length plus 10 s after it. The probe and its logs are in `research-notes/`, which is not committed.

- [x] Depends on: none. Evidence: no parent PR
- [x] Edits: `src/interviewloop/speech/gemini.py`, `tests/speech/test_gemini_voice.py`, `tests/speech/speech_fakes.py`, `tests/api/test_voice.py`, `docs/speech.md`, `CHANGELOG.md`. Evidence: `git diff --stat origin/main` lists only these and this plan
- [x] Builds: a `reply_timeout_s` argument to `GeminiVoice`, default 10. Each `recv()` in `speak` runs under it until `generationComplete` arrives, and under it plus the audio received so far after that. `speak` still reads to `turnComplete`, so nothing is left in the connection for the next line. A timeout raises `SpeechUnavailable`. The `yield` is outside the timeout. The dropped connection is closed, as on any early stop. Evidence: `tests/speech/test_gemini_voice.py`
- [x] Result: with a voice that goes silent, the log shows `fixed line not prepared ... error=SpeechUnavailable` or `voice failed ... error=SpeechUnavailable`, and later captions and state arrive. Evidence: the live box below
- [x] Unit: red first, a fake socket that completes setup and then waits (`WAIT_CLOSED`) makes `speak` raise. A line longer than the limit, whose `turnComplete` comes after a wait as long as its audio, still succeeds. A conductor test that a voice raising mid-line still ends the line and delivers the next frame. Evidence: the three silent cases failed with `TimeoutError` before the fix, and `scripts/task.sh check` passed after it
- [x] Live: start a local WebSocket server that completes setup and then says nothing. Run the real app with `GeminiVoice` connected to it through the real `websocket_connect`, and open the voice socket. Pass when the `fixed line not prepared` line appears within 15 s. On `main` it does not appear within 30 s. Evidence: 2026-12-24, `main` logged nothing in 30 s, the branch logged the line at 10.0 s
- [x] Live (key, owner, at most $0.50): `tools/live_checks/speech.py --max-usd 0.50 --runs 3`. Pass when no line ends with `SpeechUnavailable`. Include one line over 20 s, which the check does not have today. Evidence: 2026-12-24, free tier. 45 lines, no `SpeechUnavailable`, 40 read as written (the misses are three `five` heard as `5`, one `case` as `K`, one dropped `first`). Four longer lines of 8.6 to 46.6 s all completed. On one of them a wait before `generationComplete` reached 5.3 s, so the 10 s limit has about twice the margin, not the fourteen times the first 45 lines suggested
- [x] Perf: seconds from connect to the log line in the first live box. Trunk baseline: never, as above. Fails above 11 s. Evidence: 10.0 s

Not solved here. `speak` returns only at `turnComplete`, so from reading the code, a healthy line holds `_voice_lock` and the outbox for about as long as it plays, and later captions and state wait behind it. That is on `main` today and has not been checked in a browser. Ending a line at `generationComplete` would need the leftover messages drained. A stalled line now blocks for 10 s, or its audio length plus 10 s. RF5c moves playback and keeps that order. Changing it is a separate decision. A line that times out is written as fully heard, as any voice failure is today.

## RF2: Log a failed final write

`Conductor._run_floor` catches and logs a failed step, but the branch that writes the last words only has `try/finally`. A failure there ends the floor task with no log line.

- [x] Depends on: none. Branched from `8f6079c`, without RF1
- [x] Edits: `src/interviewloop/voice/conductor.py`, `tests/api/test_voice.py`, `docs/voice.md`, `CHANGELOG.md`. Commits `7971159` and `734dc58` touch only these, besides this plan
- [x] Builds: the final branch logs `voice step failed session_id=... type=...` and the loop keeps running. `734dc58`. Both branches of the loop now share one handler
- [x] Result: a failing final write leaves that log line, and ending the interview still answers 200. Seen in the live run below
- [x] Unit: red first, a session service that raises during the final write. `test_a_failed_final_write_is_logged_and_the_interview_still_ends`: red on `7971159` with `nothing logged 'voice step failed'`, green on `734dc58`
- [x] Live: run the real app with that fault injected, speak one scripted line, then end. Pass when the log line appears and the end request returns 200. Run on port 8802: `end: 200 ended=True`, `voice step failed ... type=OperationalError`, and the ended state arrived on the socket. With the conductor of `8f6079c`: 200, no log line, no ended state within 5 s
- [x] Perf: time of the end request. Trunk baseline measured first, 5 runs. Fails above baseline plus 100 ms. Evidence: 2026-12-25, after the merge, `cd0cf46` against `0f63623`, 5 alternated runs a side, scripted speech: 72.9, 72.3, 81.0, 87.3 and 80.2 ms before, 95.4, 77.3, 88.8, 80.1 and 73.4 ms after. Medians 80.2 and 80.1 ms

## RF3a: Pin the parser and make `cli` a package

- [x] Depends on: none. Evidence: `96eba74` sits on `8f6079c`, the plan's own commit
- [x] Edits: `src/interviewloop/cli.py` (becomes `src/interviewloop/cli/__init__.py` and `__main__.py`), `tests/test_cli.py`, `AGENTS.md` (the layout line). Evidence: `git diff --stat 8f6079c 9f4a62a` lists only these
- [x] Builds: first commit, a test listing every command with its options, defaults, choices and help strings, read from the parser object and not from `--help` text. Then pin the exit code and stderr of each uncovered error path. Last commit, the move. Evidence: commits `96eba74`, `397abf7` and `9f4a62a`, in that order
- [x] Result: `interviewloop --help` and every command behave as before. `from interviewloop.cli import Connection, main, _providers` still works. Evidence: the live box below, and `python -c 'from interviewloop.cli import Connection, main, _providers'` exits 0 on `9f4a62a`
- [x] Unit: the pin tests pass before and after the move, unchanged. Evidence: `pytest tests/test_cli.py` gave 28 passed at `397abf7` and at `9f4a62a`, on Python 3.11 to 3.15, and `git diff 397abf7 9f4a62a -- tests` is empty
- [x] Live: a script runs the commands that need no key (`--help` for each, `doctor --offline`, `review` on each content folder, `export`, `import`, `evaluate` with an unknown id) on `main` and on the branch. Pass when stdout, stderr and exit codes match, ignoring timestamps and temporary paths. Evidence: `research-notes/rf3a_live.sh` (not committed) against `origin/main` at `cd0cf46`: 44 commands a side, `PASS: stdout, stderr and exit codes match`
- [x] Perf: median of 10 runs of `interviewloop --help`. Trunk baseline 0.65 s on 8 cores. Fails above 0.75 s. Evidence: on an idle machine, 10 alternating runs, median 0.485 s on the RF3a base and 0.50 s on the RF3a branch

## RF3b: Move `review`

- [x] Depends on: RF3a. Evidence: `8efbf5a` (#203) is on `main`
- [x] Edits: `src/interviewloop/cli/`. Evidence: `git diff --stat origin/main` lists only `cli/__init__.py`, `cli/common.py`, `cli/review.py` and this plan
- [x] Builds: `cli/review.py` holds `_review`, `_critic`, `_generate`, `_label`, `_revise`, `_review_command` and their helpers. Shared parts (`Connection`, `_say`, `_complain`) go to `cli/common.py`. Evidence: `1d0a893`. `Connect`, the type of a model connection, went to `common.py` too, and `GENERATED_DIR` to `review.py`. All 41 top-level definitions of the old file are in the new ones, byte for byte
- [x] Result: as RF3a. Evidence: the live box below, and `from interviewloop.cli import Connection, main, _providers, _parser` works
- [x] Unit: `tests/review/` and `tests/test_cli.py` pass unchanged. Evidence: 126 passed, and `git diff origin/main -- tests` is empty
- [x] Live: the RF3a script. Evidence: 2026-12-24, against `f5b94fb`, with every `review` mode added up to its refusal or its model connection (`research-notes/rf3b_live.sh`, not committed): 61 commands a side, `PASS: stdout, stderr and exit codes match`
- [x] Perf: as RF3a. Evidence: 2026-12-24, 8 cores, load average 1.2 to 1.4 with no test run going, sides alternated, three batches of 10 runs a side. Medians on `main` at `f5b94fb` 0.52, 0.53 and 0.57 s, on the branch 0.52, 0.51 and 0.56 s

## RF3c: Move the other commands

- [x] Depends on: RF3b. Evidence: `f7aa2d2` (#208) is on `main`
- [x] Edits: `src/interviewloop/cli/`, `tests/test_cli.py`. Evidence: `git diff --stat origin/main` lists only these and this plan
- [x] Builds: one commit for each of `serve`, `mock`, `simulate`, `check` and `evaluate`, then one that replaces the four copies of the spend line with one function. A test pins that line first. The stray Gemini comment above `LOG_NAME` goes. Evidence: `7cdd0d3` (comment), `eff3b0c`, `a69571e`, `0f6904f`, `eddb2b5`, `8d33540`, the pin `97ede53`, the function `0190e6f`. All 29 top-level definitions of the old `__init__.py` and `common.py` were byte for byte the same after the moves. `_db_path`, `_write`, `_score` and `PROBLEMS_DIR` went to `common.py`. `import`, `export` and `doctor` stay in `__init__.py`
- [x] Result: as RF3a. Evidence: the live box below, and `from interviewloop.cli import Connection, main, _providers, _parser` works
- [x] Unit: existing tests pass unchanged. Evidence: `scripts/task.sh check` exit 0, 1780 pytest and 270 Vitest passed. `tests/test_cli.py` only gains the pin test and the imports it needs. Its 4 cases pass on `origin/main` too, and each fails when its own copy of the line is changed
- [x] Live: the RF3a script, plus `serve` on the branch answering `/api/health` with 200. Evidence: 2026-12-24, against `f7aa2d2`: RF3a script 44 commands a side, and with the `review` modes and each moved command's refusals 76 a side, both `PASS: stdout, stderr and exit codes match`. `serve` with a placeholder Anthropic key answered 200 and printed the same lines on both sides (scripts in `research-notes/rf3c/`, not committed)
- [x] Perf: as RF3a. Evidence: 2026-12-24, 8 cores, sides alternated, six batches of 10 runs a side of `interviewloop --help`. Medians on `main` 0.71, 0.75, 0.76, 0.67, 0.74 and 0.73 s, on the branch 0.70, 0.74, 0.78, 0.68, 0.73 and 0.75 s: no measurable difference. One batch passed the 0.75 s limit on both sides. The machine ran both slower than in the RF3b box, and the cause is not known

## RF4: Refuse ignored `review` flags

`review --label ... --critic ...` accepts `--critic` and never uses it.

| Mode | Picked by | Also takes |
|---|---|---|
| Rules | a folder alone | nothing else |
| Critic | `--critic` with a folder or `--faults` | `--problems-dir`, `--yes-spend`, `--runs-dir`, `--limits` |
| Revise | `--revise` with a folder or `--faults` | `--writer`, `--critic`, and the critic's four |
| Generate | `--generate` with a folder | `--level`, `--writer`, `--verifier`, `--third`, `--yes-spend`, `--runs-dir`, `--limits` |
| Label | `--label` | `--verifier`, `--problems-dir`, `--yes-spend`, `--runs-dir`, `--limits` |

A flag left at its default counts as not given.

- [x] Depends on: RF3c. Evidence: branched from `36e649e` (#209), RF3c's merge
- [x] Edits: `src/interviewloop/cli/`, `tests/review/`, `tests/test_cli.py` (two refusal messages it pins change), `docs/cli.md`, `docs/content-review.md`, `CHANGELOG.md`. Evidence: `git diff --stat origin/main` lists only these and this plan. `tests/test_cli.py` was added to the list in `143fa1f`
- [x] Builds: arguments are parsed once into one type per mode. Any other flag exits 1 with a message naming it, before a model is connected. Evidence: `ec5d252`: `cli/review_args.py` returns one of `Rules`, `Critic`, `Revise`, `Generate` and `Label`, and `tests/review/test_flags.py` asserts that a refused run connects no model
- [x] Result: `review --label X --verifier m --critic c` exits 1 and names `--critic`. Evidence: `test_flags.py`, case `--label---critic`, and the live box
- [x] Unit: red first, one case for each refused pair, and one for each valid mode. Evidence: `tests/review/test_flags.py`. At `143fa1f` 28 tests failed (26 refused cases and the 2 re-pinned messages in `tests/test_cli.py`). `scripts/task.sh check` on `ec5d252` gave 1816 passed and 270 web tests
- [x] Live: run each valid mode up to its first model call, and each refused pair. Pass when valid modes behave as on `main` and refused pairs name the flag. Evidence: `research-notes/rf4/rf4_live.py` (not committed) against `origin/main` at `36e649e`, with no key. 12 valid runs gave the same stdout, stderr, exit code and created files on both, up to the model connection. 25 refused runs on the branch each exited 1 with the one message and created nothing
- [x] Perf: as RF3a. Evidence: one machine, 8 cores, 10 alternating runs of `interviewloop --help`: median 0.60 s on `36e649e` and 0.61 s on the branch, under the 0.75 s bar

## RF5a: Pin the conductor's failure paths

- [x] Depends on: RF1, RF2. Evidence: `cd0cf46` (#200) and `0f63623` (#201) are on `main`
- [x] Edits: `tests/api/test_voice.py`. Evidence: `git diff --stat origin/main` lists only it and this plan
- [x] Builds: tests for unmute after mute, a browser frame that does not parse, preparing the fixed lines failing, speech lost while audio is being sent, a turn or line refused by the session service, and a listener or nudge that raises. No source change. Odd behavior is pinned and noted, not fixed. Evidence: 12 new tests, `git diff origin/main -- src` is empty
- [x] Result: `coverage` on `voice/conductor.py` rises from 85%. Evidence: 2026-12-24, `tests/api/test_voice.py` alone, `pytest --cov=interviewloop.voice.conductor`: statements 90% to 94%, with `--cov-branch` 86% to 91%
- [x] Unit: each new test fails when the behavior it pins is broken by hand. Record the edit and the failure. Evidence: the table below
- [x] Live: none, no behavior changes. Evidence is the line above
- [x] Perf: wall time of `tests/api/test_voice.py`. Fails above 1.5 times trunk, 5 runs. Evidence: 2026-12-24, one machine, runs of trunk and branch in turn: trunk 6.57 to 6.62 s (median 6.60), branch 9.76 to 9.86 s (median 9.79), 1.48 times. This is close to the limit

Each edit was made to `voice/conductor.py`, the named tests were run, and the file was restored.

| Edit | Failure |
|---|---|
| Send audio while muted | the muted words are written |
| Mute does not cancel the listener | no second connection |
| Unmute does not call `_listen` | no second connection |
| Mute also puts `SpeechStopped` on the queue | a turn is written while muted |
| Mute keeps the interim words | they come back, marked `[inaudible]`, at the next lost connection |
| Mute forgets the closed transcription and holds audio | no `speech lost` line while unmute connects |
| Unmute also listens when the old listener is still closing | a second connection opens at once |
| A frame that does not parse is not caught | the socket closes |
| Preparing goes on after a failed line | four lines are asked of the voice, not one |
| A failed fixed line is not caught | no `fixed line not prepared` line |
| The chunk that failed to send is not held | the turn is never written |
| A failed send is not caught | the turn is never written |
| Held audio has 100 times the limit | the oldest words are written |
| A refused turn is not caught | the reply is never spoken |
| A refused line is not caught | no `spoken line not written` line |
| A listener that raises is not caught | no `listener failed` line |
| A failed listener counts as a finished point | the reply comes after 3 s, not 5 s |
| A nudge that raises is not caught | no `nudge failed` line |

Pinned, not fixed. These are on `main` today and were seen with scripted speech, not in a browser.

- Muting mid-sentence does not tell turn-taking that speech stopped. Nothing is written or answered until the candidate speaks again, and the half sentence is dropped.
- After unmute, audio that arrives before the new connection is ready goes to the closed one. It is logged as `speech lost`, and the connection being opened is abandoned for another. The words are kept.
- Unmute while the muted connection is still closing opens nothing. The next audio frame finds the closed connection and reconnects the same way.
- A reply to a turn the session service refused is still spoken and written.
- One fixed line that cannot be prepared stops the preparing of the others.

## RF5b: Extract listening

- [x] Depends on: RF5a. Evidence: `f8e8d4b` (#204) is on `main`
- [x] Edits: `src/interviewloop/voice/`, `docs/voice.md`. Evidence: `git diff --stat origin/main...HEAD` lists only `voice/conductor.py`, `voice/listening.py`, `docs/voice.md` and this plan
- [x] Builds: one object owns the transcription, reconnects, held audio, interim words and mute. It reports only by putting inputs on the conductor's queue and frames on its outbox. Evidence: `41dab28` names the methods inside the conductor, `8e12b84` moves them to `voice/listening.py`. Compared by syntax tree, the moved methods are identical except three lines that now read what the object was given. It reports through two calls, one that puts a frame on the outbox and one that puts an input on the queue. `HELD_BYTES` and `RECONNECT_DELAYS_S` are still importable from the conductor
- [x] Result: no change. Evidence: the distinct log lines of `tests/api/test_voice.py`, with logger name and level and with IDs and millisecond counts masked, are the same 36 on `main` at `3aa7436` and on the branch
- [x] Unit: `tests/api/test_voice.py` passes with no assertion edited. Evidence: 34 passed, and `git diff origin/main...HEAD -- tests` is empty
- [x] Live: `npx playwright test real-voice` against `tools/e2e_server.py`. Pass when 3 of 3 pass. Evidence: 2026-12-24, scripted speech, port 8771, no test routes. 3 of 3 passed in each of 5 runs
- [x] Perf: duration of each `real-voice` test, 5 runs on trunk first. One run gave 12.3 s, 5.3 s and 5.7 s. Fails when a median is over 1.2 times trunk. Evidence: 2026-12-24, one machine of 8 cores, load 1.0 to 3.3, a new server each run, all trunk runs before the branch runs. Medians on `main` at `3aa7436`: 12.3 s (12.0 to 12.6), 5.4 s (5.1 to 5.5), 5.5 s (5.3 to 5.7). Branch: 12.3 s (12.1 to 12.4), 5.3 s (5.2 to 5.3), 5.5 s (5.3 to 5.8). No measurable difference. The durations are mostly the fake microphone's cycle and the server's silences, so this would show a stall and not a small CPU cost

## RF5c: Extract playback

- [x] Depends on: RF5b. Evidence: `6800a23` (#207) is on `main`
- [x] Edits: `src/interviewloop/voice/`, `docs/voice.md`, `tests/api/test_voice.py` (added for the pins). Evidence: `git diff --stat origin/main...HEAD` lists only `voice/conductor.py`, `voice/playback.py`, `docs/voice.md`, the test file and this plan
- [x] Builds: one object owns the outbox, audio streaming, the voice lock, fixed lines and the stopped and finished utterances. The floor loop and every log write stay in the conductor. `floor.py` is not touched. Evidence: `50365d8` pins five behaviors the tests did not, each failing when broken by hand. `30e5137` names and groups the methods inside the conductor, `1cc2f4d` moves them to `voice/playback.py`. Compared by syntax tree, the moved methods, `_Audio`, `FIXED_LINES` and `CHARS_PER_SECOND` are identical. A failed voice is reported through one call, and the conductor still works out how long the line lasted. Evidence: `voice/playback.py` in #211 (`3135048`) holds these, the floor loop and the log writes are in `voice/conductor.py`, and #211 does not change `voice/floor.py`
- [x] Result: no change. Evidence: the distinct log lines of the tests that were there before, with logger name and level and with IDs and millisecond counts masked, are the same 38 on `main` at `36e649e` and on the branch
- [x] Unit: as RF5b. Evidence: 39 passed, 34 from before and 5 pins, and `git diff origin/main...HEAD -- tests` only adds lines
- [x] Live: as RF5b, and the server log shows `voice line ended ... reason=played`. Evidence: 2026-12-24, scripted speech, port 8771, no test routes. 3 of 3 passed in each of 5 runs. The 5 server logs hold 10 `voice line ended` lines, all `kind=reply reason=played`, and no warning or error
- [x] Live (key, owner): one spoken interview with a reply talked over and one ended by the button. Pass when captions, the cut line and the end look as before. Evidence: 2026-12-24, the owner's interview on this branch, real speech. The log shows two lines ended `reason=talked_over`, cut to 7 of 38 and 24 of 41 words, and the session ended by the button. The words of the first talk-over never reached the transcript. The owner accepted this as a separate problem, in code this PR does not change. Not compared with `main`
- [x] Perf: as RF5b. Evidence: 2026-12-24, one machine of 8 cores, load 0.8 to 2.1, a new server each run, all trunk runs before the branch runs. Medians on `main` at `36e649e`: 12.5 s (12.1 to 12.7), 5.3 s (5.3 to 5.3), 5.6 s (5.5 to 5.7). Branch: 12.5 s (12.1 to 12.5), 5.3 s (5.3 to 5.3), 5.6 s (5.6 to 5.7). No measurable difference. As in RF5b, this would show a stall and not a small CPU cost

## RF6: One turn context

- [x] Depends on: RF5c. Evidence: `3135048` (#211) is on `main`
- [x] Edits: `src/interviewloop/interviewer/`, `src/interviewloop/api/routes.py`, `src/interviewloop/voice/`, `src/interviewloop/mock.py`, `tests/`. Evidence: `git diff --stat origin/main` lists only these and this plan
- [x] Builds: one function reads events, state and elapsed time and returns `TurnContext`, with `mode` and `spoken` as arguments. It serves both routes, the conductor and `mock.py`. `tools/live_checks/replay.py` is left, as it also runs against older checkouts. Evidence: `d7026ce`, `interviewer/context.py`. A caller that has already read the state or the events passes them in: the nudge route its state, the conductor its events, which hold words not yet written. A probe of the session reads and their threads, before and after, differs in one place: the turn route now reads the session's metadata before its state. The metadata never changes and is cached by then. The reads inside one call now share one worker thread hop
- [x] Result: no change. Evidence: the pins below, which were written against the old code and are unedited
- [x] Unit: first commit pins the context each of the four callers hands a fake interviewer. Evidence: `a76c1c6`, six tests. 38 hand breaks of the old code, one field of one caller at a time, each failed its pin (`research-notes/rf6/break_pins.py`, not committed). `scripts/task.sh check` after merging #213: exit 0, 1831 pytest and 270 Vitest passed
- [x] Live: `real-server` with `--test-routes`, and `real-voice` without. Pass when 2 of 2 and 3 of 3 pass. Evidence: 2026-12-24, scripted model and speech, port 8770, a new server each run, the branch with `b3cbdd2` merged. `real-server` 2 of 2 in each of 10 runs, `real-voice` 3 of 3 in each of 5 runs
- [x] Perf: duration of each `real-server` test, 5 runs on trunk first. Fails when a median is over 1.2 times trunk. Evidence: 2026-12-24, one machine of 8 cores, shared with other sessions' tests. The first series, 5 runs of `main` at `52d6b18` and then 5 of the branch, failed on the coding test: medians 9.04 s (8.14 to 10.65) and 11.30 s (7.96 to 13.31), a ratio of 1.25. The design test gave 12.74 s and 13.82 s. The ranges overlap widely, so it was measured again with the two sides back to back, the first side alternating, 10 runs each, `main` at `b3cbdd2`. Coding: 10.64 s (9.49 to 11.73) and 11.03 s (9.75 to 12.22), a ratio of 1.04. Design: 13.61 s (13.23 to 14.35) and 13.54 s (13.17 to 14.16). The branch was slower on the coding test in 8 of the 10 pairs. These are point estimates, with no interval. The cause of the first result is not known. A third series on the idle machine, 10 alternating pairs against `b3cbdd2`: medians 10.06 s against 10.14 s and 13.42 s against 13.38 s (ratios 0.99 and 1.00), all runs passed

## RF7: Split the Gemini adapter

- [x] Depends on: RF1. Evidence: #200, `cd0cf46` on `main`
- [x] Edits: `src/interviewloop/speech/`, `tests/speech/`, `docs/speech.md`. Evidence: `git diff --stat origin/main` lists only these and this plan
- [x] Builds: first commit pins closing while a hand-over is still opening, and a setup failure in `speak`. Then socket and messages, transcription, and voice move to separate files under `speech/`. Evidence: pins in `e2175f5`, each failing when the behavior was broken by hand. The move is `24adcbf`: `gemini_live.py`, `gemini_listen.py`, `gemini_voice.py`, with `gemini.py` re-exporting
- [x] Result: no change. Evidence: all 46 top-level definitions of the old file are in the new ones, and only `logger` differs: it takes a fixed name, so log lines read as before
- [x] Unit: `tests/speech/` passes with no assertion edited. Evidence: 31 passed, and the move commit touches no test
- [x] Live: the local WebSocket server from RF1, now also answering with the recorded messages in `tests/speech/gemini_messages.json`, driven through the real `websocket_connect`. Pass when transcription and speech both complete. `real-voice` is not evidence here, as it uses scripted speech. Evidence: 2026-12-24, port 8812, `research-notes/rf7_live.py`. 10 of 10 runs on each side got 122,882 bytes of audio and the recorded final transcript
- [x] Live (key, owner, at most $0.50): the speech live check on `main` and on the branch. Pass when no line ends with `SpeechUnavailable` and the branch reads no fewer lines as written than `main`. The check's own `result: PASS` is not the bar: the last recorded run read 41 of 45 lines against a bar of 45 (`check-runs/live/S1-speech.log`, not committed). One run each is a point estimate. Evidence: 2026-12-24, free tier, 45 lines each, back to back. No `SpeechUnavailable` or crash on either. `main` read 41 as written and the branch 42
- [x] Perf: in the local server run, seconds to first audio, 10 runs on trunk first. Fails above 1.2 times trunk. Evidence: 2026-12-24, one machine, sides alternated. `main` at `0f63623` median 4.8 ms (3.4 to 5.5), branch 4.3 ms (3.6 to 5.8). No measurable difference. Loopback only, so it says nothing about the real service

## RF8: Web decoders against server models

- [x] Depends on: none. Evidence: branched from `main` at `8f6079c`
- [x] Edits: `tests/api/`, `web/src/api/`, `web/src/test/`. Evidence: 73c0c4f and 5f1036a add `tests/api/test_web_contract.py`, `web/src/test/contract.json` and `web/src/test/contract.test.ts`, and change no source file
- [x] Builds: a Python test builds one example of each response model, with optional fields filled, and compares it with a committed JSON file. A Vitest test decodes each entry with its decoder. No new dependency. Decoders ignore extra fields, so this catches a missing, renamed or retyped field, not an added one. Evidence: 73c0c4f, 5f1036a
- [x] Result: renaming a response field fails a test. Evidence: the live box below
- [x] Unit: the two tests. Evidence: `test_web_contract.py` (2 passed on Python 3.11, 3.12, 3.13, 3.14 and 3.15) and `contract.test.ts`
- [x] Live: in a throwaway worktree rename one field of `StateOut`. Pass when `scripts/task.sh test` fails. Separately, decode every GET response of a running `e2e_server.py` with the same decoders. Evidence, as an uncommitted edit in the PR's worktree: with `stage` renamed to `current_stage`, `scripts/task.sh test` exits 1 and both tests in `test_web_contract.py` fail. With the example renamed and `contract.json` written again, `npm --prefix web test` fails 5 entries (`StateOut`, `NudgeOut`, `SessionOut`, `Done`, `StateFrame`). A probe against `e2e_server.py --port 8808` decoded every JSON GET route the app calls with 0 failures and no field sent and unread. `/api/export` is a download the app does not decode
- [x] Perf: Vitest duration. Trunk baseline 2.2 s, one run. Fails above 3.5 s. Evidence: five paired runs on one machine under other load, median 2.55 s with the new test (2.28 to 3.57 s) and 2.40 s without it. The one run above 3.5 s was at a load average near 9 on 8 cores. Vitest inside `scripts/task.sh check` took 1.57 s

## Not in this plan

`api/routes.py`, `session/service.py`, `voice/floor.py`, `tools/live_checks/` and the web page components stay as they are. Add web unit tests when a component next changes.
