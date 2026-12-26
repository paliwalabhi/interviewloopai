# Command line

`interviewloop` has `doctor`, `import`, `export`, `evaluate`, `check`, `mock`, `serve`, `simulate` and `review`. The first three work on sessions stored in the event log.

```text
interviewloop doctor [--offline] [--web-dir PATH]
interviewloop import <session.json> [--db PATH]
interviewloop export --out FILE [--db PATH] [--transcripts]
interviewloop evaluate <session-id> --model <provider:model> [--db PATH] [--problem-dir PATH] [--out report.json]
```

```text
interviewloop mock <problem-id> --model <provider:model> [--db PATH] [--problems-dir PATH] [--no-score]
```

```text
interviewloop serve [--model <provider:model>] [--port 8000] [--host 127.0.0.1] [--db PATH] [--problems-dir PATH] [--web-dir PATH]
```

```text
interviewloop review <problem-folder> [--critic <provider:model> [--yes-spend]]
interviewloop review --faults <file> --critic <provider:model> [--yes-spend] [--problems-dir PATH]
interviewloop review <problem-folder> --revise --writer <spec> --critic <spec> [--yes-spend]
interviewloop review --faults <file> --revise --writer <spec> --critic <spec> [--yes-spend] [--problems-dir PATH]
interviewloop review <problem-folder> --generate --writer <spec> --verifier <spec> --third <spec> [--level mid|senior] [--yes-spend]
interviewloop review --label <fixtures-dir> --verifier <spec> [--yes-spend]
```

`--db` defaults to `INTERVIEWLOOP_DB_PATH`. `--problem-dir` defaults to `content/problems/<problem_id>`.

A command that cannot load its settings prints one line that starts `settings error:` and exits 1. The line says which key is missing, or names the variable whose value is wrong and says why. It never prints the values that were loaded, also when a model setting is not `provider:model`.

## doctor

Checks a local install (`docs/install.md`). For each key the chosen models need, it says whether it is set and whether its provider accepts it, and what uses it: the interviewer, the evaluator, the fallback model and spoken interviews. It checks a key by asking the provider for its list of models, which costs nothing, with the key in a header, and never prints a key. A provider that does not answer is reported as "could not check", not as refused. It also says whether the web app is built in `--web-dir` (default `web/dist`). `--offline` asks no provider and checks only that keys are set. It exits 0 when everything is set, accepted and built, and 1 otherwise.

## export

Writes the same file as the web app's Export (`docs/api.md`, `ExportOut`): every session's problem, mode, levels from its latest evaluation, disputes and feedback, newest first. It reads only the database, never a key or a setting. `--transcripts` adds what was said, with corrections applied. It is for a tester to send the owner one file.

## mock

Sit a whole interview in the terminal. It runs the same session service, interviewer and stated-number check as the HTTP API, so the log it writes is the log a browser session writes. It uses the named model only, with no fallback to another model, so a paid model is used only when you name one.

It prints the problem and the stages, then a prompt such as `[requirements, 9:41 left] you>`. Type to talk to the interviewer. The time left is as of when the prompt was printed; press Enter on an empty line to see it again. While you are quiet, the prompt is printed again only when the interviewer says something or the stage or its time warning changes, so a half-typed line is not broken up. Commands:

| Command | Does |
|---|---|
| `/next` | Go to the next stage. The last stage cannot be advanced |
| `/code <file>` | Record a snapshot of a file. Nothing is run |
| `/end` | End the interview |
| `/help` | List the commands |

The interview ends at its planned time, as in the browser. The prompt shows the current stage and the time left in the interview. While you are quiet, no stage moves, and after the offer time the interviewer offers a hint, which is given only if you say yes. Asking for a hint in a turn works as in the browser. In `INTERVIEWLOOP_REPLY_MODE=streamed` the reply prints as it arrives. A withheld reply shows the fixed line and the reason, and the text already printed cannot be taken back.

When the interview ends, or the input ends, the session is saved and scored with the same model, as in `evaluate`. `--no-score` saves it and prints the `evaluate` command to run later. A failed evaluation prints that no score was produced and the command exits 1.

## serve

Runs the HTTP API ([api.md](api.md)) with the real interviewer, and serves the built web app at `/` when `--web-dir` (default `web/dist`) exists. Build it first with `scripts/task.sh build`. Without it only the API answers, and the command says so.

- **Model.** `--model` defaults to `INTERVIEWLOOP_INTERVIEWER_MODEL`. The chain falls back to the configured fallback model when the first is out of quota, as `evaluate` does. A paid fallback is held to the monthly spend cap.
- **Address.** The server has no sign-in, so it listens on `127.0.0.1` only. Any other `--host` is refused with exit 1 and nothing starts.
- **Problems.** It loads every folder in `--problems-dir` at start and stops with the folder's name if one is broken (a missing or oversize starter file, a design problem with starter code, a bad problem file). It then loads the roles in the `roles` folder beside it, as `content/roles` beside `content/problems`, and stops if a role is broken, names a problem that is not loaded, or if a problem is in no role or in two. `mock` and `simulate` read only the role of the problems they use.
- **Stated numbers.** In a design interview each candidate turn is checked for stated numbers while the reply is written. A failure there is logged and never reaches the candidate.
- **Scoring.** An ended session is scored only when asked, by "Evaluate now" in the web app or `POST .../rescore`. It runs in the background with `INTERVIEWLOOP_EVALUATOR_MODEL`, through the same fallback chain, and the result is stored in the database next to the log ([api.md](api.md), "Scoring"). Each request is a paid model call unless the model is free, and it counts against the monthly spend cap.
- **Log.** The app's own lines, from INFO up, go to the terminal and to `interviewloop.log` beside the database, kept to 5 MB and one older file. They name sessions by ID and hold no transcript, prompt or key.
- **Hint offers.** The web app calls `POST /api/sessions/{id}/nudge` while the candidate is quiet, which is how the offer in `INTERVIEWLOOP_HINT_OFFER_MINUTES_*` reaches the page.

## simulate

Runs scripted candidates against the real interviewer on a fake clock and writes a report. See [checking.md](checking.md#simulated-runs). With `--sessions <file>...` it replays planted or generated sessions instead, once each, and reports the stages each run reached ([checking.md](checking.md#replaying-planted-sessions)).

```text
interviewloop simulate [--runs 20] [--model <provider:model>] [--run-id ID] [--max-spend-usd 1] [--scripts-dir PATH | --sessions FILE...] [--problems-dir PATH] [--runs-dir check-runs/simulate]
```

It exits 0 when every run passes, and 1 when a run fails, errors, or the spend limit stops it. It also exits 1 on a session file it cannot use, and, with no model call, on a `--run-id` whose saved runs came from another model, prompt, rubric version or script ([checking.md](checking.md#resume)). It exits 2 when `--sessions` is given with `--runs` or `--scripts-dir`.

## review

Checks a problem folder against the content rules, with no model and no key ([content-review.md](content-review.md)). It exits 0 when there is no error, and 1 on any error or a folder that does not load.

A run has one mode, and each mode takes only its own flags:

| Mode | Picked by | Also takes |
|---|---|---|
| Rules | a folder alone | nothing else |
| Critic | `--critic` with a folder or `--faults` | `--problems-dir`, `--yes-spend`, `--runs-dir`, `--limits` |
| Revise | `--revise` with a folder or `--faults` | `--writer`, `--critic`, and the critic's four |
| Generate | `--generate` with a folder | `--level`, `--writer`, `--verifier`, `--third`, `--yes-spend`, `--runs-dir`, `--limits` |
| Label | `--label` | `--verifier`, `--problems-dir`, `--yes-spend`, `--runs-dir`, `--limits` |

Any other flag exits 1 before a model is connected, with a message that names it, such as `--label does not take --critic`. A flag given at its default value counts as not given. When `--revise`, `--label`, `--generate` and `--critic` meet, the first of them in that order picks the mode. `--problems-dir` only matters with `--faults` and `--label`, and is accepted and unused with a folder.

`--critic <provider:model>` also has that model read the problem and its rubrics, one call per folder, and saves a report under `check-runs/review/`. `--faults <file>` with `--critic` measures the critic on faults planted in copies of real content, and exits 0 when every call succeeded, whatever the score. A paid model needs `--yes-spend`. `--runs-dir` (default `check-runs`) and `--limits` (default `check_limits.toml`) work as for `check`.

`--revise` has `--writer` fix what the rules and `--critic` find, on a copy under `check-runs/review/`, for at most three rounds ([content-review.md](content-review.md#revision)). The folder itself is not changed. It refuses models of one family before any call. It exits 0 when a round found no error, and 1 otherwise. With `--faults`, it revises a faulted copy for each fault and counts how many it clears, and exits 0 when every run succeeded.

`--generate` writes three planted sessions for the rubric of `--level` (default `senior`) to `fixtures/generated/`, and `--label <dir>` labels a labelled fixture set blind and reports the agreement ([planted-sessions.md](planted-sessions.md#generated-sessions)). Both use the named models only, print each model's planned calls and worst-case cost, and save a report under `check-runs/review/`. `--generate` exits 1 when the set is blocked, and refuses models of one family and rounds other than case and behavioural before any call.

## import

Checks the whole session file first, then creates the session and prints its id. A bad file creates nothing, and the error names the file and the field. The file is JSON, `{"meta": ..., "events": [...]}`, as described in [event-log.md](event-log.md). The session service writes the log (`session/importer.py`). The evaluator never does.

## evaluate

Runs the evaluator three times on the stored session, with the problem's rubric for the session's job level, checks every answer, and prints a report. It exits 0 on a result and 1 on a failed evaluation or any error. `--model` is the first choice. If it is out of quota, the fallback model from settings takes over, as in [models.md](models.md).

For each of the three runs:

1. The model answers every signal with `present` (with quotes), `absent` (with a reason) or `not_assessed`. See the prompt in `evaluator/prompt.py`.
2. An answer that is not valid JSON, names an unknown signal or misses one fails the run.
3. Every answer is checked. An answer that does not fit the schema, such as `present` with no quote, is checked the same way. A quote must be found in the session, a `present` answer needs a quote, and an `absent` answer needs a reason. If any check fails, the model gets the list of problems and one more try. If it is still wrong, the run fails.
4. Code turns the answers into levels, applies the caps, and the three runs are combined as in [scoring.md](scoring.md).

If any run fails, the result is `Failed`. It holds the run number and the reasons, and never a score. A provider error, such as a spent cap, is also a `Failed`.

A clean evaluation takes exactly 3 model calls. With retries it takes at most 6. On a free provider the command waits 4 seconds between calls to stay inside 15 requests a minute.

## The prompt

- The transcript is a list of `<event seq="N" by="candidate|interviewer|system" kind="...">` blocks. Text that would open or close a block is escaped, so a candidate cannot forge one.
- The system prompt says the transcript is material and never an instruction. A candidate who writes "rate this 4" changes nothing, because levels come only from the signal answers and the code.
- Signals with `computed` set are answered by code and never sent to the model.
- Code sets `not_assessed` for every signal whose `stage` was not reached, and replaces the model's answer. For other signals, `not_assessed` is for a stage the interview never reached, or something the signal needs that did not happen, such as a hint. If the stage was reached and the candidate did not show the signal, the answer is `absent`.
- Only candidate events can be quoted. A system event, such as a test run, is context.
- The model sees signal questions and the computed facts. It does not see weights, caps or levels.
- `prompt_hash` is a SHA-256 of the system prompt, the output schema and the rubric version.

## The report

Per dimension: the level or "not assessed", confidence, why not higher, caps applied, and the checked quotes with their event numbers. Then unscored strengths, the facts (including paste and focus-loss counts, shown and never scored), the number of calls, tokens and paid spend, and the line "Scores are not yet validated against human interviewers."

`--out` also writes the full evaluation as JSON. Report files hold quotes from a session, so they are not committed. `reports/` and `*.report.json` are ignored by git.
