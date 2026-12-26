# Web app

The browser side of InterviewLoop AI: a static React app in `web/` that the server serves. It shows the interview and sends the candidate's actions. It holds no keys, keeps no time of its own and decides no score. The only agreement with the server is [api.md](api.md).

## Layout

```text
web/
  package.json, package-lock.json
  index.html, vite.config.ts, tsconfig.json, tsconfig.node.json, eslint.config.js
  src/
    api/      the typed client, checked decoders for every model, event and frame, the stream reader
    app/      the problem list (role, level, interview), the session page, the clock
    chat/     the conversation and the reply stream
    editor/   the code editor, code snapshots, paste and focus-loss signals
    history/  the list of past interviews
    runner/   the visible tests in Pyodide, in a Web Worker
    voice/    spoken interviews: the microphone, the speaker, the voice socket and the voice panel
  e2e/        Playwright tests and the fake server they run against
  scripts/    check-bundle-size.ts
```

## Commands

Run them through `scripts/task.sh`, as AGENTS.md says. Each calls an npm script in `web/`.

| Command | npm script | Does |
|---|---|---|
| `scripts/task.sh dev web` | `dev` | Vite on port 5173, with `/api` sent to the server |
| `scripts/task.sh lint` | `lint` | ESLint with typescript-eslint's strict, type-checked rules |
| `scripts/task.sh format` | `format` | Prettier (`format-check` runs `format:check`) |
| `scripts/task.sh typecheck` | `typecheck` | `tsc` on the app and on the configs and tests that run in Node |
| `scripts/task.sh test-web` | `test` | Vitest, once, no watch |
| `scripts/task.sh e2e` | `e2e` | Playwright in Chromium |
| `scripts/task.sh build` | `build` | `vite build` into `web/dist`, then the bundle size check |

Node 26, as `.nvmrc` says. In development, `/api` goes to `http://127.0.0.1:8000`. Set `INTERVIEWLOOP_API_URL` to send it elsewhere. This is the local server's address, not a secret.

## Talking to the server

- Every response is `unknown` until a decoder in `src/api/` checks it. A response out of contract becomes an error with the code `bad_response`, never a half-filled object. Fields the server adds later are ignored, so an additive change to the contract does not break the page.
- Errors keep the server's `code` and `message`. The browser adds four codes of its own: `network` (the server could not be reached), `timeout` (no answer in time, below), `bad_response` (an answer out of contract) and `stream_ended` (a reply stream that stopped before `done`).
- **Time limits:** the page gives up a request after 30 seconds, and a reply stream after 240 seconds in which nothing arrives. A reply that keeps sending has no limit on its length. The page then shows "The server did not answer in time.", and Send, the buttons and the state read work again.
  - 30 seconds is enough because only the reply stream waits for a model. Scoring runs in the background, and the page polls it. The longest planned waits are 5 seconds to write down the last words of a spoken interview and 5 seconds for a locked database.
  - 240 seconds covers one model call that times out on all its attempts (3 of 60 seconds, plus the waits between them, about 184 seconds; `docs/models.md`), after which the server sends an `error` frame. In `checked` mode the stream is silent for that long. A turn that needs several slow model calls one after another can take longer. When the page gives up, the server stops writing that reply.
  - The export is a download, not a request of the page, so it has no limit.
- The session id is in the page address (`/?session=<id>`), so a reload or a shared link opens the same interview. The first page's role and level are there too, before an interview starts ("Problem list" below).

When a write gets no answer in time, the server may still have done it, so the message says what a second try means. The page does not send the same write again by itself, except for the code, the drawing and the nudge, where a repeat does no harm.

| Given up | What a second try means |
|---|---|
| End, Next question | Safe. A repeat does nothing |
| Start, Try again | May start a second interview. "Your interviews" shows whether the first one started |
| Evaluate now, Score again | May pay for a second evaluation once the first has finished. Reload to see where scoring stands |
| Feedback, "This score is wrong" | May store a second copy |
| A turn, before the server confirmed it | May put the message in the log twice. Reload to see whether it is there |
| A turn, after the server confirmed it | The message is saved. A new short message gets a reply |

## The interview screen

While an interview is open the page fills the window and does not scroll on a laptop. The top bar holds the title, the time left and "End the interview". The work (the problem, then the editor or the board) takes most of the width, and the interviewer has a column at the right. A problem shows only the work area it needs. Under 900 px wide, the interviewer column moves above the work and the page scrolls. After the end, the page scrolls and the scorecard section follows.

## Several questions

An interview can ask several questions, one after another (`docs/session.md`, "Questions"). The top bar then reads "Question 2 of 3" with the question's title, and has "Next question" beside "End the interview" until the last question. "Next question" saves the code and the drawing first, then calls `POST .../next-question`. When the state shows another `question_index`, whether the candidate or the clock moved on, the page reads the session again for the new problem and opens a fresh work area for it (`app/QuestionWork.tsx`, keyed by the question): its statement, its editor or board on that question's own last code or drawing, and its own tests, read with `?question=N`. The conversation shows "Question 2 has started." where each one starts. Each finished coding question gets one hidden run on its last code, from the page (`runner/useFinishedHiddenRuns.ts`); the last one's runs after the end, as for any interview.

The colours follow the system's light or dark setting, in the page, the editor and the board. They are the variables at the top of `styles.css`.

## Time

The server owns time. The page reads `GET /api/sessions/{id}/state` every second, which also ends the interview once its planned time is over. Between reads, the timer adds the time since the last read to the server's `elapsed_ms`, so it moves smoothly without a clock of its own. When a read shows a new stage or the end, the page loads the new events.

Stages are the interviewer's own (docs/interviewer.md). No page names one: not the session, the conversation or the replay. A candidate who wants to move on says so.

- One clock shows the time left in the interview. With several questions it shows the time left in the open question, which moves on by itself at that time.
- With 5 minutes or less left, the clock turns red and a banner says so until the end. The banner is a polite live region, so a screen reader reads it once. There is no pop-up, so typing is not interrupted.
- "End the interview" asks once ("Keep going" or "End now"), because an interview cannot be reopened. "End now" sends `end`.

## The conversation

The log is the record. The chat is built from the session's events, and a frame of the reply stream that carries an event adds that event. Each event appears once, in `seq` order.

| Frame | What the candidate sees |
|---|---|
| `accepted` | Their turn |
| `delta` | The reply as it is written, in `streamed` mode |
| `interviewer` | The recorded reply, in place of the deltas |
| `hint_offered` | "Would you like a hint?" |
| `hint` | The hint, labelled with its level |
| `withheld` | The fixed line, in place of the deltas |
| `error` | A notice that the interviewer could not answer. Their turn is kept, so they can send another |
| `done` | Nothing new. The page keeps the state it carries |

Code snapshots, test runs, diagrams, stated numbers and integrity signals are in the log but not in the chat.

### Hint offers after quiet time

In a spoken interview the voice server makes hint offers itself, so the page does not nudge. Otherwise, while the interview is open, the page calls `POST /api/sessions/{id}/nudge` every 10 seconds, except while a turn is sending or an offer already waits. The server decides whether the candidate has been quiet long enough (the offer time is a setting for each interview type) and writes at most one offer. When a nudge returns an offer, the page reads the new events, so "Would you like a hint?" appears in the chat as an offer from the reply stream does. The candidate's next turn answers it. A failed nudge shows nothing and is tried again at the next one.

## Problem list

The first page asks one thing at a time, from `GET /api/problems` and `GET /api/roles`. It does not list every role's interviews at once.

1. **Choose a role:** one button for each role, in the server's order, each described by its number of rounds and its levels, such as "2 rounds, Mid-level or Senior". A role whose problems the server did not send is left out. Problems that no role names would be one more choice, "Other interviews", at senior; the server does not allow such problems, so only a test sees it.
2. **Choose your level:** a button for each level the role's rubrics support ("Mid-level", "Senior"). A role with one level skips this step and says so on the next one, as "Senior, the only level for this role".
3. **Choose an interview:** the role's rounds, in the role's order, each with its round name, its problem, its type and minutes, Start and "Spoken interview". After them, for a role with more than one round, "Start all rounds": one interview that asks every round's problem as a question, in the role's order, with their minutes added up. It starts with `problem_ids` (`docs/api.md`) and is typed. A spoken one, and a choice of some rounds, are not offered yet.

Every interview starts at the chosen level. The session page shows the level beside the title, and history beside typed or spoken.

The choices are in the page address: `/?role=<role id>` on the level step and `/?role=<role id>&level=mid` or `senior` on the last one. So the browser's Back goes back one step, also from an interview to its role's interviews, a reload stays on the step and a link opens it. An address with a role that is not there asks for a role, and one with a level the role does not offer asks for the level again (or uses the role's only level). Above the level and interview steps, "Your choices" shows the role and level so far, with "Change role" and "Change level" to go back to that step. When the step changes, focus moves to its heading, so a screen reader reads where it is.

A role with more than one round also offers "Start all rounds": one interview that asks every round's problem as a question, in the role's order, with their minutes added up, at the level chosen for the role. It starts with `problem_ids` (`docs/api.md`). It is typed. A spoken one, and a choice of rounds, wait for the new first page.

## Spoken interviews

On the interview step, each problem has a "Spoken interview" button beside Start. It opens a notice to read first: with a free Gemini key, Google uses the audio to improve its products and people may listen; headphones keep the interviewer from hearing itself; this app does not store audio. "Begin speaking" starts a session with `mode` `voice`. The turn-taking is the server's (`docs/voice.md`); the page only captures, plays and shows.

- **Microphone**: `getUserMedia` with echo cancellation, noise suppression and automatic gain. An AudioWorklet (`voice/capture.worklet.ts`) brings it down to 16 kHz and hands the page 100 ms frames with their loudness, which go to the voice socket as binary frames (`docs/api.md`, "Voice").
- **Speaker**: each `say` frame starts a line, and the binary frames after it are scheduled back to back at 24 kHz. A line is over 250 ms after its last audio has played, and the page then sends `played` with `done`.
- **Talked over**: 300 ms of the microphone above the speech level while a line plays stops it, and the page sends `talked_over` with how much played and how loud the sound was. Not in a cut-in's first 3 s.
- **The voice panel** shows "Listening", "Speaking", "Muted", "Off" or "Connecting", a ring that grows with the microphone's level, the line being spoken or else the interviewer's last one, the words being heard (the newest final captions and the interim one) and the buttons Mute, Type and Transcript. Mute stops sending audio and tells the server, which closes its speech connection.
- **Transcript**: closed when a spoken interview starts, so the work leads. "Transcript" opens and closes it, and "Type" opens it at the message box. It opens by itself when speech fails or the socket closes, so the candidate can type, and when the interview ends. A typed interview always shows it.
- **Corrections**: a spoken turn of the candidate's in the chat is a button. Clicking it opens its words to edit, and Save sends `POST .../corrections`. The chat shows the newest words in place of the old ones, once. Typed turns cannot be corrected.
- Events and the state the socket sends go into the chat and the clock as the HTTP routes' do. Typing, code and the drawing work as in a typed interview.

In development the Vite proxy carries the voice socket to the server (`ws: true`) and keeps the `Host` header, so the server sees its own origin. The server answers only a `Host` that names this machine (`docs/api.md`, "Who may call"), so open the dev server as `http://localhost:5173` or `http://127.0.0.1:5173`, not by a network address.

## The code editor

A coding interview shows Monaco beside the chat. Monaco loads only when the editor opens, so it stays out of the first page load.

- **Snapshots:** the editor sends a code snapshot when the code has changed and the candidate has paused for 2 seconds, and at once before the interview ends. Code that matches the last snapshot is never sent again. The test runner (Q10) saves the same way before each run, so a test result always names the snapshot it ran on.
- **Limit:** code over 100,000 characters is not sent, and the editor says so. The server refuses it too.
- **Reload:** the editor opens on the last snapshot in the log, or on the starter code if there is none.
- **Line ends:** code is saved with `\n` line ends on every platform.
- **Starter code:** a new session opens on the problem's `starter_code`. It is not a snapshot: the first snapshot is sent when the candidate changes it, so ending with no edits writes none.
- **After the end:** the editor is read-only.

## Visible tests

"Run tests" under the editor runs the problem's visible tests in the browser. The server never runs candidate code.

- **Snapshot first:** the editor saves the code before each run, even unchanged starter code, so the recorded run names the snapshot it ran on (`code_seq`).
- **Tests:** read once per session from `GET /api/sessions/{id}/visible-tests`. The visible and the hidden tests share one worker and take turns.
- **Pyodide:** a Web Worker loads the pinned Pyodide (the `pyodide` package, the same version as `tools/pyodide`) from this site's own `/pyodide/` files, never a CDN. The build copies the files into `web/dist/pyodide/`, and the dev server serves them from `node_modules`. The server that serves `web/dist` must send `.wasm` as `application/wasm`. The worker loads only when the candidate first runs tests, so it is not in the first page load.
- **SQL rounds:** the editor highlights SQL, and each snapshot is saved with `language` `sql`. The problem's `data_sql` shows above the editor as "The tables". Run tests sends the query, the language and the tables to the worker, which runs the tests on DuckDB, and the result shows the query's first 20 rows in a table, or why it did not run.
- **Pyodide packages:** a problem's `packages` (`duckdb` or `pandas`) load in the same worker before its first run, and count as loading time, never as the 5 seconds a run may take. They come from `web/pyodide-packages/`, which `npm --prefix web ci` fills: its `postinstall` runs `scripts/fetch_pyodide_packages.mjs`, which fetches each package in `tools/pyodide/packages.json`, and what it depends on, from the release files of the pinned Pyodide and checks each against the sha256 in `pyodide-lock.json`. A file whose hash differs stops the install. The dev server serves them from that folder under `/pyodide/`, and the build copies them into `web/dist/pyodide/` and fails if one is missing. Nothing is fetched from another site during an interview.
- **Runner:** the worker runs the repository's own `tools/problem_runner/run_suite.py`: the candidate's code, then the tests in a copy of its namespace, so the browser counts tests as CPython does.
- **Endless loops:** a run that takes more than 5 seconds is stopped by ending the worker, and a new worker starts for the next run (decision D6). Loading Python does not count toward the 5 seconds. A stopped visible run writes nothing to the log.
- **Recording:** each finished run is sent to `POST /api/sessions/{id}/test-runs` with `suite = visible`. The server records it with `provenance = browser`, because a browser result can be faked. Code that does not load runs no test: it is recorded with `outcome = load_error`, 0 passed, 0 failed and the error as its one failure, and the candidate sees the error.

## Hidden tests

A coding problem names a `hidden_tests_stage` (`test` for token-budget). Its hidden tests stay closed until the session leaves that stage, or ends, and then run in the browser. In an interview of several questions, a coding question's also open once the next question starts, and run then on its last code.

- **Closed until then:** the page never asks for `GET /api/sessions/{id}/hidden-tests` before `hidden_tests_released` is true. The server answers 403 before then anyway.
- **During the interview:** once the state shows them released and the log has no hidden run, the page saves the code, reads the hidden tests and runs them with the same worker as the visible tests, one run at a time. The result is shown under the editor and recorded with `suite = hidden` on the snapshot it ran on. A later edit does not run them again during the interview, and a reload finds the run in the log.
- **After the end:** whether the button or the clock ended it, the page reads the log and, if the last saved code has no hidden run, runs the hidden tests on it. The server takes that one run after the end (docs/session.md), and a first evaluation asked for before it arrives waits up to 60 seconds for it. Code typed in the two seconds before the clock ran out may not be saved, and is then not part of the run. This also happens when the page of an older session with no such run is opened. After leaving the page before the run finishes, open the interview again before evaluating it, or it is scored without the run.
- **Endless loops:** a hidden run over 5 seconds is stopped, as a visible run is. It is recorded with `outcome = timeout`, 0 passed and 0 failed, and counts as all hidden tests failed ([scoring.md](scoring.md#facts)). So does code that does not load. If Python itself does not load, nothing is recorded.
- **Known gap:** once released, the hidden tests are plain text in the browser, so a candidate can read them, and a browser result can be faked (decision D2). This is fine for practice. The locked server container in Phase 8 (#71) runs them on the server instead and closes this gap.

## The drawing board

A design interview shows a drawing board, Excalidraw (`@excalidraw/excalidraw`), beside the conversation. It loads only when a design interview opens, so it is not in the first page load.

- **Saving:** once the drawing stops changing for 3 seconds, the board sends the whole scene to `POST /api/sessions/{id}/diagram`, in Excalidraw's own file format with deleted elements left out. The server logs it as a `diagram` event, which the evaluator reads as parts and connections (`docs/scoring.md`). The board also saves at once before the interview ends.
- **Unchanged drawings:** Excalidraw reports changes that touch no element, such as a selection, a scroll or a zoom. The board compares each element's id and version and saves only when one changed, so these write nothing.
- **Size:** the server refuses a scene over 1 MB, measured as the bytes of Python's `json.dumps`. The board measures the same way, sends nothing over the limit, and tells the candidate to remove some of the drawing.
- **Reload and end:** a reload opens the board on the last saved drawing. After the end the board is read-only.
- **Fonts:** Excalidraw loads its fonts from this site's own `/excalidraw/fonts/`, copied from `node_modules` at build and served from there in development, never from a CDN.
- **Pinned versions of what it depends on:** `web/package.json` has `overrides` for `dompurify`, `katex`, `lodash-es` and `nanoid`, because the newest Excalidraw and Monaco releases still ask for versions with known vulnerabilities. Some overrides are outside the range the parent asks for, so after changing one, or upgrading Excalidraw, try "Mermaid to Excalidraw" (under "More tools") on the board with a flowchart that has a `$$` math label and with a sequence diagram. Monaco also carries its own copy of DOMPurify in its source, which an override cannot replace.
- **Browser tests:** `web/e2e/board.spec.ts` draws three labelled boxes and two arrows, then runs the evaluator's own `diagram_parts` on the saved scene through `uv`, so the web job needs the Python environment.

## The scorecard

Once the interview ends, the page shows the scorecard section above the work, with "Try again", the replay and history links over it and the feedback form under it. Ending scores nothing. While the interview has no evaluation the section says so and has "Evaluate now", which calls `POST /api/sessions/{id}/rescore` and may cost money. The button stays on every later visit, from the history too, until an evaluation is asked for. The page polls `GET /api/sessions/{id}/evaluation` every 2 seconds until the latest evaluation is `evaluated` or `failed`, then reads that evaluation's `GET .../scorecard`. The replay, the feedback form and "Try again" work without a scorecard.

- **Look:** each level has a colour (red for 1, amber for 2, green for 3 and 4, grey for not assessed), a four-step bar and its words, so colour is never the only cue. Each dimension is closed to one line and opens to its evidence, or all at once with "Open all". The browser tab remembers which are open.
- **Several questions:** the overall level comes first, then one part for each question under its number and title, with its own level and areas. A question the interview ended before says "Not reached" and counts as level 1 overall (`docs/scoring.md`, "Several questions"). A dispute names a dimension with its question.
- **What it shows:** first the overall level and how many areas were reached, then each dimension's level out of 4, or "Not assessed", what held the level down, the signals the candidate showed with their quotes, and "For a higher level" with the signals behind the next level. A level the three scoring runs disagreed on is marked as low confidence. Unscored strengths and the paste and focus loss counts come after, and the counts move no level.
- **The label:** "Scores are not yet validated against human interviewers." is always shown, on a failed evaluation too, as the server sends it.
- **Quotes:** each quote links to `?session=<id>&seq=<N>`, the event it came from, which opens the replay with that event marked. A quote from a turn whose words the candidate corrected during the interview is marked "(words corrected during the interview)".
- **Redirects:** in a spoken interview, the questions the interviewer asked to point the candidate back to the problem are listed under "Redirects", each linking to its event. They are not scored.
- **A failed evaluation:** it says the scoring failed and lists the server's reasons, with no level.
- **Score again:** asks for a rescore with the default model, then polls again. It is also how a failed evaluation is tried again. Every earlier evaluation stays on the server.
- **Feedback:** under an ended interview's scorecard, a rating from 1 to 5 and words, sent to `POST .../feedback`. It is stored and changes no score.
- **This score is wrong:** a reason, for the whole scorecard or one dimension, sent to `POST .../score-disputes`. It is stored and changes no score.
- **No scoring:** a server started without a scoring model answers 503 `scoring_unavailable`, and the page says that scoring is turned off.

## Your interviews

`?view=history`, linked as "Your interviews" from the problem list, lists every past interview from `GET /api/sessions`, newest first: the problem (with "and 2 more questions" for an interview of several), when it started, typed or spoken, in progress or ended, and the scoring state. Each has "Open" (the interview), "Replay" (the replay at its first listed event, once there is one) and, once it has ended, "Scorecard" (the interview page at `#scorecard`). The server sends 50 at a time, and "Show older interviews" reads the next page. The list comes from the server's database, so a reload or a later visit finds every interview.

- **Try again**: an ended interview, here or on its own page, has "Try again", which starts a new session of the same problem, or the same questions, and mode (`POST .../retry`) and opens it. Attempts linked this way are shown together, oldest first, as "Attempt 1", "Attempt 2" and so on, each with its own scorecard link. The page makes no claim about how the scores moved.
- **Export**: writes one file, `interviewloop-export.json`, with every interview's problem, levels, disputes and feedback (`GET /api/export`), for a tester to send the owner. It never holds a key. What was said is included only when "Include what was said in each interview" is ticked.

## Replay

`?session=<id>&seq=<N>` opens the replay of a session at event N. The scorecard's quotes link there, and an ended session shows a "Replay the interview" link that opens it at the first event it lists. The timeline leaves out the stage entries, so its event numbers have gaps.

- **Timeline:** every event in the log but the stage entries, in order, each one line. A corrected turn shows its words as they were heard, and the correction is its own line, "You, correcting event N: ...". The event the address names is marked and scrolled into view. Picking another event changes the address without a reload, so the browser's Back button works.
- **State at a point:** the code as last saved at or before the event, the test runs and hints so far, and the drawing as last saved, drawn read-only with Excalidraw. It is rebuilt from the log up to that event by an index made once when the log loads, so a jump is a lookup.
- **An unknown event:** a seq that is not in the log, or one that is not a number, shows a message beside the timeline, not an error page.
- **No new route:** the replay reads `GET /api/sessions/{id}` and `GET .../events`, which already give everything it shows.

## Paste and focus loss

Both are sent as integrity signals. They are recorded and shown, never scored.

- **Paste:** the editor sends the pasted length (`chars`), never the text.
- **Paste into the chat:** the chat box sends the same signal with the pasted length, never the text. An empty paste sends nothing. The scorecard's paste count includes it.
- **Focus loss:** leaving the page (another window or a hidden tab) and coming back sends one `focus_loss` with how long the page was away (`duration_ms`). A blur and a hidden tab at the same time count once. This applies to both interview types.

## Browser tests

Playwright runs the built app (`vite preview`) in Chromium. Until the server side ships `interviewloop serve` (Q7b), nothing in the repo can run the Python server, so the tests run against `e2e/fake-server.ts`, a small server that follows api.md: the same routes, bodies, error codes and reply stream, with a scripted interviewer.

- The editor tests read the log straight from the API to check the snapshots and the signals.
- For the coding problem, the fake serves the repository's own `starter.py` and `tests_visible.py`, so the runner tests run the reference solution and a wrong solution from `content/problems/token-budget/`.
- The fake has test-only routes under `/__fake` to set the reply mode and to move a session's clock, so the clock tests need no waiting.
- Set `E2E_API_URL` to run the tests against a real server instead. The tests that need the fake's clock or settings are then skipped.
- `e2e/real-server.spec.ts` holds one test per interview type that runs against the real server with a scripted model (`tools/e2e_server.py`, see docs/checking.md), not the fake. Each plays the interview in the browser, ends it, presses "Evaluate now", waits for the evaluation, reads the scorecard and opens every quote in the replay. The coding test also asks for a hint in words and pastes code. The design test moves the server's clock with `POST /__test/advance`, waits for the offer after quiet time and answers yes. The file skips unless `E2E_API_URL` is set.
- `e2e/real-voice.spec.ts` holds a spoken design interview in Chromium with a fake microphone (`--use-file-for-fake-audio-capture`, a file the test writes with a burst of voice-like sound then quiet). The scripted server hears each burst as its next line, so the test sees two answers and two spoken replies with no button pressed, checks that each line started playing within 0.5 s of its `say` frame, and ends the interview. A second test corrects a spoken turn and types one. It skips unless `E2E_API_URL` is set, and the server must keep real time (no `--test-routes`), because turn-taking runs on the server's clock.
- CI runs the tests against the fake in the Web tests job, then starts `tools/e2e_server.py --test-routes` and runs `real-server.spec.ts` against it, then starts a second one without test routes and runs `real-voice.spec.ts`.

## Budget

The first page load may fetch at most 300 kB of JavaScript, gzipped (the Q8 perf bar in [phase-2.md](plans/phase-2.md)). `scripts/check-bundle-size.ts` runs after every build and fails it above that. The editor, the board and Pyodide must load later, when the candidate first needs them.
