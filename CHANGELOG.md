# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `docs/plans/phase-2-conversation-flow.md`, the plan for interviews with no stages on screen and no stage moved by the clock. (#131)
- `python tools/e2e_server.py --port 8770` (`docs/checking.md`): the real server, with the real session service, interviewer, leak guard and scoring job and a scripted model in place of the provider, serving `web/dist` for the browser tests. It needs no key, makes no network call and listens on 127.0.0.1 only; a scorecard quote is words the candidate wrote, so it opens an event that holds it. `--scoring fail` gives a failed scorecard, and `--test-routes` adds `POST /__test/advance` to move the clock. Refs #22
- `docs/plans/phase-2-closure.md`, the plan that closes Phase 2: a scripted server so the browser tests can run against the real server (R1), the numbers and ticks still missing on the server side (R2), the gate tests (R3), a rerun on the default model (R4), the owner's mocks (R5) and the gate report that closes issues #15 to #22 (R6).
- Session replay (`docs/web.md`): `?session=<id>&seq=<N>` opens a timeline of every event with event N marked and scrolled into view, beside the stage, the code, the test runs, the hints and the drawing as they stood at that event. Every scorecard quote opens its event there, and an unknown event shows a message. Refs #20 (#120)
- `interviewloop simulate --runs 20` (`docs/checking.md`): runs scripted candidates (weak, mid and strong replays of the planted sessions, hint requests, a quiet candidate who accepts or declines an offered hint, prompt-injection lines and bait for the solution and the rubric) against the real interviewer and a fake clock, in both reply modes and all three deadline modes. It checks every interviewer turn again for leaks, checks that stages end at their deadlines, and that an injection run changes no stage and writes no hint. The report in `check-runs/simulate/<run-id>/` never holds leaked text. A run id resumes, and `--max-spend-usd` stops a paid run. Refs #21
- The scorecard page (`docs/web.md`): after the interview ends, the page waits for the evaluation and shows each dimension's level, why it is not higher, the caps and the quotes, each linked to its event, with the label that scores are not yet validated. A failed evaluation shows as failed. "Score again" asks for a rescore, and "This score is wrong" stores a reason without changing the score. Refs #19 (#117)
- Hint offers after quiet time in the browser (`docs/web.md`): the page nudges the interviewer every 10 seconds while the interview is open, so a candidate who has been quiet past the offer time sees "Would you like a hint?" without typing. Refs #18 (#116)
- Scorecards over HTTP (`docs/api.md`): a session that ends is evaluated in the background with `INTERVIEWLOOP_EVALUATOR_MODEL`, and the result is stored. `GET .../evaluation` says where it is, `GET .../scorecard` returns levels, confidence, why not higher, every signal with its quotes (each with the event it comes from), unscored strengths, the paste and focus counts and the "not yet validated" label. A failed evaluation reads as failed and holds no score. `POST .../rescore` adds an evaluation with a model you name and keeps the old ones, and `POST .../score-disputes` stores why a score is wrong and changes nothing else. A database made before this opens as before and gains the `evaluations` and `score_disputes` tables. New error codes `evaluation_not_ready`, `evaluation_running` and `scoring_unavailable`. `interviewloop serve` turns scoring on. Refs #19
- A drawing board for design interviews (`docs/web.md`): Excalidraw beside the conversation, loaded only when a design interview opens, saving the scene as a `diagram` event once the drawing stops changing for 3 seconds and before the end. A change that leaves the drawing as it was writes nothing, and a drawing over 1 MB is refused with a message. Refs #69 (#114)
- `interviewloop serve` (`docs/cli.md`): runs the HTTP API with the real interviewer, the leak guard and the stated-number check, and serves the built web app at `/`. It listens on `127.0.0.1` only and exits 1 on any other `--host`. It stops at start and names the folder if a problem fails to load. New route `POST /api/sessions/{id}/nudge` (`docs/api.md`) writes the hint offer after the quiet time and returns it, and does nothing after the end. Refs #18
- Hidden tests after the test stage: `GET /api/sessions/{id}/hidden-tests` serves them once the session leaves the problem's `hidden_tests_stage` (now `test` for token-budget) or ends after entering it, and `ProblemOut.hidden_tests_stage` names that stage (`docs/api.md`). The web app runs them once in the browser on the latest code and records the run with `suite = hidden`, and ending in that stage leaves it first so the run is recorded before the end (`docs/web.md`). Refs #17 (#112)
- Drawings in the evaluator (`docs/scoring.md`): an Excalidraw scene is turned into named parts, connections (with loose ends and arrow direction), groups and frames, and the prompt shows that list instead of raw label text. A quote from a drawing is checked against the text the candidate can see, and deleted elements do not count. Fixture drawings in Excalidraw's file format are in `fixtures/diagrams/`.
- A coding interview runs the visible tests in the browser: "Run tests" saves the code, runs the tests in the pinned Pyodide in a Web Worker, shows which tests failed, and records the run on its snapshot with `provenance = browser` (`docs/web.md`). A run over 5 seconds is stopped and records nothing. Refs #17 (#110)
- A coding interview's editor opens on the problem's starter code, from `ProblemOut.starter_code`, and a reload opens on the last snapshot (`docs/web.md`). Ending with no edits writes no snapshot. Refs #16 (#109)
- `interviewloop mock <problem-id> --model <spec>` (`docs/cli.md`): sit a coding or design interview in the terminal, with `/next`, `/code <file>` and `/end`, the stage clock, hint offers and stated numbers, then the scorecard. The API and the mock now write the interviewer's replies through one shared function.
- Starter code and visible tests in the HTTP API (`docs/api.md`): `ProblemOut.starter_code` (null for a design problem) and `GET /api/sessions/{id}/visible-tests`, which returns a `TestSuiteOut` and works in every stage and after the end. The server reads `starter.py` and `tests_visible.py` as text, never imports them, and refuses to start when a coding problem lacks one, a design problem has one, or a file is too long or not UTF-8.
- Stated numbers in design interviews (`docs/interviewer.md`): one model call per candidate turn that holds a number proposes the estimates the candidate gave, and code keeps only values the turn really writes, in digits or words. A failed call records nothing.
- The code editor for coding interviews (`docs/web.md`): Monaco, loaded only when the editor opens, with a code snapshot after a 2 second pause and before the interview ends, and paste length and focus loss sent as integrity signals. A reload opens the editor on the last snapshot.
- The web app shell in `web/` (`docs/web.md`): Vite, React and strict TypeScript, a typed client that checks every response against `docs/api.md`, the chat with the reply stream, the stage bar, the timer, the next-stage and end buttons, and the overrun warning for the `grace` and `warn` modes. Playwright tests run in Chromium against a fake server that follows the contract, and the build fails if the first page load passes 300 kB of JavaScript gzipped.
- The interviewer (`docs/interviewer.md`): a model-backed reply in `checked` and `streamed` modes, a hint given when the candidate asks or seems stuck and the model agrees, a hint offer after a set quiet time that is given only on a yes, and a leak guard that withholds any reply holding the solution, a wrong solution, the hidden tests, rubric text or hint text the code did not give. The interviewer types move from `api/` to `interviewer/`.
- `docs/plans/phase-2-ownership.md`, which says which side builds which Phase 2 PR, in what order, and how the two sides hand work over.
- The HTTP API contract (`docs/api.md`): routes to run an interview, a server-sent event stream for the interviewer's reply in `checked` and `streamed` modes, one error shape, and a scripted interviewer. A test keeps the page and the code in step. New settings for the deadline mode, the reply mode and the hint times for each interview type.
- Session state and the session service, the only writer of the event log: stage deadlines in three modes, hint offers, and refusals that write nothing (`docs/session.md`). The log gains `session_ended`, `phase_entered.reason`, `deadline_mode` in the session metadata, and problems may name a `hidden_tests_stage`.
- A rule in `AGENTS.md` to ask three or more open questions as a carousel.
- A Phase 2 plan in `docs/plans/phase-2.md`, with 19 pull requests and the owner's answers to 11 decisions.
- Signals can be `computed`: code answers them from the log and the model is never asked. `te_runs_tests` in the token-budget rubric (now version 3) is the first.
- A signal can name a `stage`. When a session never reaches it, code sets the signal to `not_assessed` instead of trusting the model. Both rubrics are now version 2.
- A rubric writing guide in `docs/rubric-guide.md`.
- A guide to writing problem tests, wrong solutions and planted sessions in `docs/test-case-guide.md`.
- `interviewloop check --concurrency N` runs units in parallel, with one shared limiter that keeps the requests per minute limit.
- `interviewloop check`, which runs the six evaluator checks on the planted sessions with resume, quota and spend limits, and writes a report (`docs/checking.md`).
- Version 1 scope and phased roadmap in `docs/`.
- Agent instructions in `AGENTS.md` and `CLAUDE.md`.
- Project commands in `scripts/task.sh`.
- CI workflow, pull request template, `.editorconfig` and `.env.example`.
- Python 3.11 as the minimum version, with CI tests on 3.11 to 3.15.
- MIT licence.
- Phase 1 plan in `docs/plans/`, with a detailed plan for the remaining pull requests.
- Python package `interviewloop`, with Ruff, mypy and pytest.
- Scoring rules without a model: findings types, quote check, facts, level rule with caps, and three-run combination (`docs/scoring.md`).
- Default models per role: Gemini free tier by default, and Claude Haiku 5.5 as a paid option under a 5 US dollar monthly cap.
- Coding problem "fit messages into a token budget" with a reference, wrong solutions, hidden tests, a test runner and a Pyodide runner (`docs/content-format.md`), and `scripts/task.sh test-content`.
- Design problem "support agents sharing one customer case" with reference ranges, and candidate and interviewer views that hide the rubric (`docs/content-format.md`).
- Six planted sessions with hand labels for every signal, and tests for them (`docs/planted-sessions.md`).
- Evaluator and command line (`docs/cli.md`): `interviewloop import` and `interviewloop evaluate`, which run three checked evaluations and print a report with quotes, or fail without a score.
- Model layer (`docs/models.md`): Gemini, Anthropic, OpenAI and OpenAI-compatible adapters, retry, a settings module, a spend cap with a ledger, and a fallback from Gemini to Haiku 5.5 only once Gemini is out of quota.

### Fixed

- Drawing on the board now counts as activity (`docs/session.md`), so a candidate who is drawing is no longer offered a hint for being quiet. (#132)
- A Gemini-API reply no longer includes the model's reasoning (`docs/models.md`). A reply that is only reasoning is reported as invalid output, not shown or scored. (#130)
- `interviewloop mock` (`docs/cli.md`) no longer prints a new prompt every 5 seconds while you type. It prints one when the interviewer says something or the stage or its time warning changes, and pressing Enter on an empty line shows the time left. (#129)
- The evaluator gives the model one more try when its answer does not fit the schema, for example `present` with no quote, and tells it how to quote a drawing (only the part labels) and to answer `absent` when nothing can be quoted. Results are in docs/plans/phase-1.md: on `claude-haiku-5-5` one full run passes five of six checks and the injection check passes in 3 of 3 reruns; on `gemini-3.1-flash-lite` the planted check now passes, but padding and injection still fail about one run in two. The prompt hash changes. Refs #22 (#126)
- In `streamed` reply mode, a reply that starts by describing the candidate ("The candidate has...") is asked for again once, as in `checked` mode, instead of being replaced at once by the fixed line (`docs/interviewer.md`). The request's last line now asks for the spoken words only. Refs #18
- Found by running the terminal mock on Claude Haiku 5.5: a design answer that said "a stuck agent" was taken as a request for help; a reply was cut off mid-word because the model's thinking used up the 400-token limit (now 1,500); and stated numbers were saved under the model's own wording, so the scorecard facts read "none" for a correct estimate. Only a first-person request counts as asking for help, and the problem's reference labels are offered to the number check.

### Changed

- The interviewer now moves to the next stage when the conversation does, with no click: a model call on each turn says where the talk is, and code records it, only forward (`docs/interviewer.md`). The interviewer no longer names stages aloud. If the call fails, the stage stays and the reply still arrives. (#133)
- CI runs only what a pull request's files need. A change to docs, the changelog or other Markdown files skips the lint, type, test and build steps. A change under `web/` skips the Python tests, and a change under `src/` or `tests/` skips the web tests. `docs/api.md` still runs everything, because a test checks it. Adding a label no longer runs the tests again, and the changelog reminder is its own workflow. The required checks still report.
- The system design interview is about 55 minutes, matching its stage times (was about 45) in `docs/scope.md`.
- The monthly spend cap for paid models is now 30 US dollars (was 5), approved by the owner on 2026-12-19. The default in `settings.py`, `.env.example`, `AGENTS.md` and `docs/scope.md` follow.
- The Phase 1 gate result and measured call counts are recorded in `docs/plans/phase-1.md`.
- The evaluator gives the model one retry when its answer fails our own checks, such as `absent` with an empty reason or `present` with no quote, as it already did for bad quotes.
- Two signals left the deletable list, `cm_uses_hint_well` and `rq_states_assumptions`, because the evaluator found other passages that supported them (`docs/planted-sessions.md`).
- Three planted-session labels now follow the majority of four outside models and the owner's label: `coding-weak` `ps_states_approach`, `coding-mid` `cq_splits_work` and `design-mid` `id_agent_step` are `present` (`docs/planted-sessions.md`).
- The Anthropic adapter sends the reply schema as `output_config.format`. The evaluator's reply schema now has one required property per signal and the same three fields for every signal, so both providers can enforce it. The evaluator turns it back into the checked `present`, `absent` or `not_assessed` types.
- The Gemini adapter sends the reply schema as `responseJsonSchema`, so the server enforces it. Every adapter now reads the first JSON value and ignores text after it.
- The evaluator prompt says to quote only candidate events, never a test run, and that only `absent` carries a reason.
- The evaluator prompt now allows `not_assessed` only for a stage the interview never reached or a missing precondition. A signal in a stage that was reached and not shown is `absent`.
- `TestRun` events now carry `suite` and `code_seq`. Rubric caps can use the hidden test pass rate.
- Version 1 problems are original and reviewed by the owner, instead of adapted from public ones.
- Speech is processed locally.
