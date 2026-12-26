# HTTP API

The contract between the browser and the server. Code is in `src/interviewloop/main.py` and `src/interviewloop/api/`. A test checks that this page lists every route, every field of every model, every stream frame and every error code, so the page cannot drift from the code.

Phase 2 runs on the owner's machine only. The API has no sign-in, so the server binds to `127.0.0.1`. Hosting waits for Phase 3.

## Who may call

Only pages that this server serves may use it. The code is in `src/interviewloop/api/origin.py`.

- Every request, the web app's files and the voice socket included, must name this machine in its `Host` header: `localhost`, `127.0.0.1` or another loopback address such as `[::1]`, with any port. Any other name gets 400 `bad_host`, and a voice socket is refused before it opens. A web page on another site could otherwise use DNS rebinding, pointing its own name at `127.0.0.1`, to read saved interviews, start paid model calls or open the voice socket.
- A request with an `Origin` header must come from this server's own origin, which is `http://` and the `Host` header. Browsers send `Origin` on writes and on every request from another site, so a form or `fetch` from another page gets 403 `bad_origin`. A same-origin `GET` carries no `Origin` and is answered.
- The Vite dev server and `vite preview` pass their own `Host` header through their proxy (`docs/web.md`), so the page they serve, such as `http://localhost:5173`, counts as the server's own origin.

- Everything is under `/api`. Bodies are JSON. Times are milliseconds. `elapsed_ms` and every `at_ms` count from the start of the session on the server's clock, so the browser never needs its own clock for deadlines.
- Request bodies reject unknown fields.
- The response never holds the rubric, a hint before it is given, a stage goal, or a key.
- A session id is a random 32 character string. Keep it in the page address.

## Routes

| Method | Path | Body | Success | Notes |
|---|---|---|---|---|
| `GET` | `/api/health` | | 200 `Health` | |
| `GET` | `/api/problems` | | 200 `ProblemList` | What a candidate may see of each problem |
| `GET` | `/api/roles` | | 200 `RoleList` | Each role and its rounds, in the order of the role folders |
| `POST` | `/api/sessions` | `CreateSession` | 201 `SessionOut` | Starts the first stage of the first question at time 0 |
| `GET` | `/api/sessions` | | 200 `SessionList` | Every past interview, newest first by when it started. Query `limit` (1 to 200, default 50) and `offset` (default 0). Ends any session whose planned time is over, as reading its state does |
| `GET` | `/api/sessions/{session_id}` | | 200 `SessionOut` | |
| `POST` | `/api/sessions/{session_id}/retry` | | 201 `SessionOut` | "Try again": a new session of the same questions, mode and job level, whose metadata records `retry_of` |
| `POST` | `/api/sessions/{session_id}/feedback` | `FeedbackIn` | 201 `FeedbackOut` | The tester's feedback on the interview. Stored, never scored. 503 `scoring_unavailable` on a server without scoring, where it has nowhere to go |
| `GET` | `/api/export` | | 200 `ExportOut`, as a file | Query `transcripts` (default false). Feedback, disputes, problem ids and levels of every session, sent as `interviewloop-export.json` to download. It never holds a key or a setting, and holds what was said only when `transcripts` is true |
| `GET` | `/api/sessions/{session_id}/state` | | 200 `StateOut` | Also makes any overdue change: the next question once the open one's time is over, or the end. Poll it for the timer |
| `GET` | `/api/sessions/{session_id}/events` | | 200 `EventList` | Query `after` (default 0) returns events with a larger `seq` |
| `POST` | `/api/sessions/{session_id}/turn` | `TurnIn` | 200 event stream | See "Reply stream" |
| `POST` | `/api/sessions/{session_id}/corrections` | `CorrectionIn` | 201 `Event` | New words for an earlier turn of the candidate's, while the interview is open. The event is a candidate `turn` whose `corrects` names that turn, and both stay in the log. 422 `refused` for an interviewer turn, an unknown `seq` or another correction; 409 `session_closed` after the end |
| `POST` | `/api/sessions/{session_id}/code` | `CodeIn` | 201 `Event` | A code snapshot |
| `POST` | `/api/sessions/{session_id}/test-runs` | `BrowserTestRun` | 201 `Event` | `provenance` is always `browser`. A hidden run before release gets 403 |
| `POST` | `/api/sessions/{session_id}/diagram` | `DiagramIn` | 201 `Event` | The Excalidraw scene |
| `POST` | `/api/sessions/{session_id}/integrity` | `IntegrityIn` | 201 `Event` | Paste and focus loss. Recorded and shown, never scored |
| `POST` | `/api/sessions/{session_id}/advance` | `AdvanceIn` | 200 `StateOut` | A repeat does nothing, so a retry is safe. The last stage of a question cannot be advanced; move to the next question, or end the interview after the last one |
| `POST` | `/api/sessions/{session_id}/next-question` | `NextQuestionIn` | 200 `StateOut` | Leave the open question for the next one, in a session with several. A repeat does nothing, so a retry is safe. 422 `refused` on the last question; end the interview instead. Words heard and not yet written in a spoken interview go in first |
| `POST` | `/api/sessions/{session_id}/end` | | 200 `StateOut` | A repeat does nothing |
| `POST` | `/api/sessions/{session_id}/nudge` | | 200 `NudgeOut` | Call it while the candidate is quiet, for example every 10 seconds while the page is open. After the offer time (a setting for each interview type) the interviewer offers a hint and `offer` holds the event. It writes at most one offer, so a repeat does nothing. After the end it returns `offer` null and does not fail |
| `GET` | `/api/sessions/{session_id}/evaluation` | | 200 `EvaluationOut` | Poll it after asking for an evaluation. Ending a session starts none. Needs scoring, see "Scoring" |
| `GET` | `/api/sessions/{session_id}/scorecard` | | 200 `Scorecard` or `ScorecardFailed` | The latest evaluation, or the one named by the query `evaluation_id`. 409 `evaluation_not_ready` while none is stored. A failed evaluation is a `ScorecardFailed` and holds no score |
| `POST` | `/api/sessions/{session_id}/rescore` | `RescoreIn` | 202 `EvaluationOut` | Evaluate the ended session, the first time or again, with the named model or the default. It adds an evaluation and keeps every older one. 409 `evaluation_running` while one runs |
| `POST` | `/api/sessions/{session_id}/score-disputes` | `DisputeIn` | 201 `DisputeOut` | "This score is wrong". Stores the reason, and changes no score and no event |
| `GET` | `/api/sessions/{session_id}/visible-tests` | | 200 `TestSuiteOut` | The visible tests of the open question, from its start, in every stage and after the end. Query `question` (from 0) asks for another question's. Writes nothing to the log. 404 `no_tests` for a design problem. 422 `refused` for a question the session does not have |
| `GET` | `/api/sessions/{session_id}/hidden-tests` | | 200 `TestSuiteOut` | The hidden tests of the open question, once `hidden_tests_released` is true: the session has left the problem's `hidden_tests_stage`, or ended. Query `question` (from 0) asks for another question's, which are open once that question is finished. Writes nothing to the log. 403 `hidden_tests_locked` before then. 404 `no_tests` for a problem with no hidden tests. 422 `refused` for a question the session does not have |

## Questions

A session asks one question or several, each a problem, one after another (`docs/session.md`, "Questions"). With several, the routes about the problem, the stages, hints and tests are about the question open now: `SessionOut.problem` is its problem and `StateOut` names it in `question_index`. When `question_index` changes, read the session again for the new problem. The browser moves on with `next-question`, and the server moves on by itself when a question's time is over. A finished coding question accepts one hidden run on its last code snapshot, as an ended session does. The questions of one session come from one role and share its job level.

There is no hint route. The interviewer offers hints in the reply stream, and the candidate asks for one in a turn.

## Errors

Every error has this body, with an HTTP status that goes with the code. No error holds a stack trace, a file path, the request text or a key.

```json
{"error": {"code": "session_closed", "message": "The interview is over."}}
```

| Code | Status | When |
|---|---|---|
| `unknown_session` | 404 | No session has this id |
| `unknown_problem` | 404 | No problem has this id |
| `session_closed` | 409 | The interview is over, so nothing more can be written |
| `no_tests` | 404 | The problem has no tests of the kind asked for, as a design problem has none |
| `hidden_tests_locked` | 403 | Hidden tests were asked for or reported before their stage has ended |
| `evaluation_not_ready` | 409 | A scorecard or a dispute was asked for and no evaluation is stored yet |
| `evaluation_running` | 409 | An evaluation of this session is already running |
| `scoring_unavailable` | 503 | The server was started without a model to score with |
| `refused` | 422 | The action is not allowed: an empty or too long turn, code over 100,000 characters, a drawing over 1 MB, `code_seq` that is not a code snapshot of the open question, advancing the last stage, moving on from the last question, a session with no question, more than 5, the same problem twice or problems from two roles, a rescore before the end, a model that is not `provider:model`, a dispute that names a dimension the scorecard lacks or gives an empty or over-long reason. Nothing was written |
| `invalid_request` | 422 | The body does not fit the model. The message lists field paths and reasons only |
| `not_found` | 404 | No such route |
| `method_not_allowed` | 405 | The route does not take that method |
| `bad_host` | 400 | The `Host` header does not name this machine. See "Who may call" |
| `bad_origin` | 403 | The `Origin` header names another site. See "Who may call" |
| `http_error` | 4xx | Any other HTTP level refusal |
| `interviewer_failed` | in a stream | The interviewer could not answer. The candidate's turn is kept. See "Reply stream" |
| `internal` | 500 | An unexpected error. The message is always the same |

## Voice

`WS /api/sessions/{session_id}/voice` carries a spoken interview (`docs/voice.md`). The session must have been started with `mode` `voice`. Browsers do not apply CORS to WebSockets, so the server checks the `Origin` header itself: it must be this server's own origin (the scheme and the `Host` header), or one listed in `INTERVIEWLOOP_VOICE_ORIGINS`. Either way the `Host` header must name this machine (see "Who may call"), because after DNS rebinding a foreign page's `Host` and `Origin` agree with each other. A wrong origin, an unknown session, a text session, an ended session or a second connection to the same session is refused before the socket opens (HTTP 403). When the monthly spending cap does not cover paid speech for the time left, the socket opens and closes at once with code 4402 and a reason to show the candidate, who types instead. One connection per session. A reconnect rebuilds where the interview stands from the log.

Typed turns, code, drawings and the end still use the HTTP routes. Before `POST .../end` ends a spoken session, any words heard and not yet written are written, and the same happens when the clock ends it or the socket closes. Events written by any route are sent on the socket too.

| From the browser | Meaning |
|---|---|
| binary | 16 kHz mono signed 16-bit little-endian audio, about 100 ms a frame |
| `{"type": "mute"}`, `{"type": "unmute"}` | On mute the server closes its speech connection, and reopens it on unmute |
| `{"type": "played", "utterance_id": int, "ms": int, "done": bool}` | Playback of a line ended: `ms` of it played, and `done` when it played to the end |
| `{"type": "talked_over", "utterance_id": int, "ms": int, "level": number}` | The candidate spoke over the line for 300 ms, so the browser stopped it after `ms`. `level` is the loudest microphone level in that time, optional and only logged. Not sent in the first 3 s of a `cut_in` |

| From the server | Meaning |
|---|---|
| `{"type": "ready"}` | The socket is open and speech is listening. Sent again after a lost speech connection is replaced |
| `{"type": "caption", "text": str, "final": bool}` | What speech to text heard. A final caption replaces the interim ones before it |
| `{"type": "say", "utterance_id": int, "text": str, "kind": str}`, then binary frames | A line to play, with its text to show. The binary frames after it, until the next `say` or `stop`, are its audio: 24 kHz mono signed 16-bit little-endian. `kind` is `reply`, `go_on`, `take_your_time`, `ask`, `cut_in`, `five_minutes` or `hint_offer` |
| `{"type": "stop", "utterance_id": int}` | Stop playing that line now |
| `{"type": "event", "event": Event}` | An event written to the log, as in `EventList` |
| `{"type": "state", "state": StateOut}` | The state after events, as in the reply stream. A candidate's own turn alone comes with none |
| `{"type": "fallback", "reason": str}` | Speech is off, because it failed, has no key or ended. The candidate types instead |

Every line the server speaks has passed the leak guard, or is one of the fixed lines in `voice/policy.py`. A line is written to the log when its playback ends, cut to the part the candidate heard: a reply as the interviewer's turn, a redirect (`ask` or `cut_in`) as a probe with topic `redirect`, a hint offer as the offer probe. "Go on." is never written.

## Reply stream

`POST /api/sessions/{session_id}/turn` records the candidate's turn, then answers with `text/event-stream`. A refused turn is an ordinary HTTP error before the stream starts. The stream ends after the `done` frame. Each frame is one server-sent event. The event name is the frame's `type`, and the data is the frame as JSON.

```text
event: accepted
data: {"type": "accepted", "event": {"seq": 7, "event": {"kind": "turn", "at_ms": 61000, "speaker": "candidate", "text": "..."}}}

event: interviewer
data: {"type": "interviewer", "event": {"seq": 8, "event": {...}}}

event: done
data: {"type": "done", "state": {...}}
```

The server setting `INTERVIEWLOOP_REPLY_MODE` decides how the reply arrives.
- `checked`: the whole reply is checked, then sent. There are no `delta` frames. Draw a typing effect in the browser if you want one.
- `streamed`: `delta` frames arrive as the text is written, then one `interviewer` frame holds the recorded reply. Replace the deltas with it.

Order: `accepted`, then any `delta`, `interviewer`, `hint_offered`, `hint` or `withheld` frames, then `done`. An `error` frame, if any, comes just before `done`. A `hint` or `hint_offered` frame may come with or without an `interviewer` frame.

| Frame | When |
|---|---|
| `accepted` | First. The candidate's turn is in the log |
| `delta` | `streamed` mode only. A piece of the reply |
| `interviewer` | The interviewer's reply is in the log |
| `hint_offered` | The interviewer asked "Would you like a hint?". No hint is given yet. The candidate's next turn answers it |
| `hint` | The next hint from the problem file is in the log, word for word |
| `withheld` | The reply was not allowed. The fixed line is in the log instead. `reason` is a short code. In `streamed` mode the browser throws away the `delta` text it showed for this reply and shows the fixed line |
| `error` | The interviewer failed. The turn is kept. Offer a retry by sending another turn |
| `done` | Last. Carries the state after the turn, which may include a new stage |

## Models

Fields marked optional can be left out of a request or can be `null` in a response.

#### `CreateSession`

| Field | Type |
|---|---|
| `problem_id` | string, one of `ProblemOut.id`. Send this or `problem_ids` |
| `problem_ids` | list of strings, optional: the problems to ask one after another, 1 to 5, each once and all from one role, as the session's questions. Send this or `problem_id`, not both (422 `invalid_request`) |
| `mode` | optional, `text` (default) or `voice`, a spoken interview |
| `job_level` | optional, `senior` (default) or `mid`. It picks the rubric the session is scored with. 422 `refused` for a level the problem's role does not offer (`RoleOut.levels`) |

#### `CorrectionIn`

| Field | Type |
|---|---|
| `seq` | integer, 1 or more: the candidate turn to correct |
| `text` | string, 1 to 20,000 characters after trimming: its new words |

#### `TurnIn`

| Field | Type |
|---|---|
| `text` | string, 1 to 20,000 characters after trimming |

#### `CodeIn`

| Field | Type |
|---|---|
| `code` | string, at most 100,000 characters |
| `language` | string, optional, default `python` |

#### `BrowserTestRun`

| Field | Type |
|---|---|
| `suite` | `visible` or `hidden` |
| `code_seq` | integer, the `seq` of a code snapshot of this session |
| `passed` | integer, 0 or more |
| `failed` | integer, 0 or more |
| `failures` | list of strings, at most 200 of at most 500 characters. Optional |
| `outcome` | `ran`, `load_error` or `timeout`. Optional, default `ran`. A hidden run that is not `ran` counts as all hidden tests failed, whatever `passed` and `failed` say ([scoring.md](scoring.md#facts)) |

#### `DiagramIn`

| Field | Type |
|---|---|
| `scene` | object, the Excalidraw scene as JSON, at most 1 MB |

#### `IntegrityIn`

| Field | Type |
|---|---|
| `signal` | `paste` or `focus_loss` |
| `chars` | integer, optional. For a paste, its length. The text is never sent |
| `duration_ms` | integer, optional. For a focus loss |

#### `AdvanceIn`

| Field | Type |
|---|---|
| `from_stage` | string, the stage the browser believes the session is in |

#### `NextQuestionIn`

| Field | Type |
|---|---|
| `from_question` | integer, the index (from 0) of the question the browser believes is open |

#### `StageOut`

| Field | Type |
|---|---|
| `id` | string |
| `name` | string |
| `minutes` | integer |

#### `ProblemOut`

| Field | Type |
|---|---|
| `id` | string |
| `title` | string |
| `interview_type` | `coding`, `design`, `case`, `behavioural` or `sql` (`docs/content-format.md`, "Round types") |
| `statement` | string |
| `stages` | list of `StageOut`, in order |
| `starter_code` | string, or `null` for a round with no code. The text of the problem's `starter.py`, or `starter.sql` for an SQL problem, with `\n` line ends. The editor opens on it, so a candidate who changes nothing matches it exactly |
| `hidden_tests_stage` | string, a stage id, or `null` when the problem has no hidden tests. The hidden tests open when the session leaves this stage, or ends |
| `packages` | list of strings: the Pyodide packages the browser loads before it runs the code or the tests, such as `duckdb`. Empty for most problems (`docs/content-format.md`) |
| `data_sql` | string, or `null` for any round but SQL. The problem's `data.sql`: the tables and rows the candidate's query runs on, shown beside the editor |

The tests are not in this model. Read them from `GET /api/sessions/{session_id}/visible-tests` and, once released, `GET /api/sessions/{session_id}/hidden-tests`.

Example in `GET /api/problems` (text shortened):

```json
{
  "id": "token-budget",
  "title": "Fit messages into a token budget",
  "interview_type": "coding",
  "statement": "Write fit_messages(...) ...",
  "stages": [{"id": "clarify", "name": "Clarify", "minutes": 5}],
  "starter_code": "from collections.abc import Callable\nfrom dataclasses import dataclass\n...",
  "hidden_tests_stage": "test",
  "packages": [],
  "data_sql": null
}
```

A design problem has `"starter_code": null` and `"hidden_tests_stage": null`.

`hidden_tests_stage` names the stage after which the hidden tests open. They also open when the session ends. An ended coding session accepts one hidden run, on its last code snapshot, if that snapshot has none. Any other run after the end gets 409 `session_closed`.

#### `TestSuiteOut`

| Field | Type |
|---|---|
| `suite` | `visible` from the visible-tests route, `hidden` from the hidden-tests route |
| `language` | string, `python` |
| `source` | string, the text of the test file with `\n` line ends. The browser runs the candidate's code in Pyodide and then this text in a copy of its namespace |

Example from `GET /api/sessions/{id}/visible-tests`:

```json
{"suite": "visible", "language": "python", "source": "from collections.abc import Callable\n..."}
```

#### `NudgeOut`

| Field | Type |
|---|---|
| `offer` | `Event`, the `probe` event of the hint offer ("Would you like a hint?") written by this call, or `null` |
| `state` | `StateOut`. `hint_offer_open` is true while the offer waits for the candidate's answer |

The offer is the same one the reply stream announces in a `hint_offered` frame. The candidate's next turn answers it, and a yes gives the hint in that turn's reply stream.

#### `StateOut`

| Field | Type |
|---|---|
| `stage` | string, or `null` after the end |
| `stage_ends_ms` | integer, the stage's planned end, a guideline that moves nothing, or `null` after the end |
| `session_ends_ms` | integer, when the interview ends: the planned minutes of all stages, of every question. A question left early moves it earlier. `null` after the end |
| `elapsed_ms` | integer, now on the server's clock. The time left in the interview is `session_ends_ms - elapsed_ms` |
| `hints_given` | integer, 0 to 3 |
| `hint_offer_open` | boolean, an offer waits for the candidate's answer |
| `hidden_tests_released` | boolean, for the open question |
| `ended` | boolean |
| `question_index` | integer, the open question, from 0, or the last one after the end. `stage`, `hints_given`, `hint_offer_open` and `hidden_tests_released` are that question's. Optional, 0 for a server before questions |
| `question_count` | integer, how many questions the session asks. Optional, 1 |
| `question_ends_ms` | integer, when the open question's time is over: its start plus the planned minutes of its stages. The next question then starts. With one question it is `session_ends_ms`. `null` after the end |

#### `ProblemList`

| Field | Type |
|---|---|
| `problems` | list of `ProblemOut` |

#### `RoundOut`

| Field | Type |
|---|---|
| `name` | string, the round's name in the role, such as `Coding` |
| `problem_id` | string, one of `ProblemOut.id` |

#### `RoleOut`

| Field | Type |
|---|---|
| `id` | string |
| `title` | string |
| `levels` | list of `mid` and `senior`, the job levels a session of this role may choose. Every problem of the role has a rubric for each |
| `rounds` | list of `RoundOut`, in the role's order |

#### `RoleList`

| Field | Type |
|---|---|
| `roles` | list of `RoleOut`. Every problem is in exactly one role's rounds |

Example from `GET /api/roles`:

```json
{"roles": [{"id": "ai-engineering", "title": "Senior Software Engineer (AI engineering)",
  "levels": ["senior"], "rounds": [{"name": "Coding", "problem_id": "token-budget"},
             {"name": "System design", "problem_id": "shared-case"}]}]}
```

#### `SessionOut`

| Field | Type |
|---|---|
| `session_id` | string |
| `problem` | `ProblemOut`, the open question's problem, or the last question's after the end |
| `state` | `StateOut` |
| `mode` | `text` or `voice` |
| `job_level` | `mid` or `senior`. A session saved before job levels is `senior` |
| `questions` | list of `QuestionOut`, every question in order. One for most sessions |

#### `QuestionOut`

| Field | Type |
|---|---|
| `index` | integer, from 0 |
| `problem_id` | string |
| `title` | string |
| `interview_type` | as in `ProblemOut` |

#### `SessionSummary`

| Field | Type |
|---|---|
| `session_id` | string |
| `problem_id` | string |
| `problem_title` | string |
| `started_at` | ISO 8601 time, as in the session's metadata |
| `mode` | `text` or `voice` |
| `ended` | boolean |
| `evaluation` | `not_started`, `running`, `evaluated`, `failed`, or `null` when the server has no scoring |
| `replay_seq` | integer, the first event the replay lists, or `null` when there is nothing to replay yet |
| `retry_of` | string, the session this one tries again, or `null` for a first attempt |
| `job_level` | `mid` or `senior` |
| `question_count` | integer, how many questions the session asks. `problem_id` and `problem_title` are the first question's |

#### `SessionList`

| Field | Type |
|---|---|
| `sessions` | list of `SessionSummary`, newest first |
| `next_offset` | integer to pass as `offset` for the next page, or `null` on the last page |

#### `FeedbackIn`

| Field | Type |
|---|---|
| `rating` | integer from 1 to 5: how useful the interview was |
| `text` | string, up to 5,000 characters, may be empty |

#### `FeedbackOut`

| Field | Type |
|---|---|
| `id` | integer |
| `rating` | integer from 1 to 5 |
| `text` | string |
| `created_at_ms` | integer |

#### `ExportOut`

| Field | Type |
|---|---|
| `format` | `interviewloop-export` |
| `version` | `1` |
| `exported_at` | ISO 8601 time |
| `transcripts_included` | boolean |
| `sessions` | list of `ExportSession`, newest first |

#### `ExportSession`

| Field | Type |
|---|---|
| `session_id` | string |
| `problem_id` | string |
| `started_at` | ISO 8601 time |
| `mode` | `text` or `voice` |
| `job_level` | `mid` or `senior` |
| `retry_of` | string or `null` |
| `ended` | boolean |
| `evaluation` | `evaluated`, `failed`, or `null` when none was stored |
| `levels` | object from dimension id to its level (1 to 4, or `null` for not assessed) in the latest evaluation, empty unless it was evaluated. With several questions each key is `<problem id>/<dimension id>` |
| `disputes` | list of `ExportDispute` |
| `feedback` | list of `FeedbackOut` |
| `transcript` | list of `ExportTurn` with corrections applied, or `null` unless asked for |
| `problem_ids` | list of strings, every question's problem in order when the session asks more than one, else empty |

#### `ExportDispute`

| Field | Type |
|---|---|
| `dimension_id` | string, or `null` for the whole scorecard. With several questions it is `<problem id>/<dimension id>` |
| `reason` | string |
| `created_at_ms` | integer |

#### `ExportTurn`

| Field | Type |
|---|---|
| `seq` | integer |
| `speaker` | `candidate` or `interviewer` |
| `text` | string |

#### `EventList`

| Field | Type |
|---|---|
| `events` | list of `Event`, in `seq` order |

`Event` is `{"seq": integer, "event": {...}}`. The inner object has a `kind` and the fields listed in [event-log.md](event-log.md).

#### `Health`

| Field | Type |
|---|---|
| `status` | `ok` |

#### `ErrorDetail`

| Field | Type |
|---|---|
| `code` | string, one of the codes above |
| `message` | string |

#### `ErrorBody`

| Field | Type |
|---|---|
| `error` | `ErrorDetail` |

### Frames

#### `Accepted`

| Field | Type |
|---|---|
| `type` | `accepted` |
| `event` | `Event`, the candidate's turn |

#### `Delta`

| Field | Type |
|---|---|
| `type` | `delta` |
| `text` | string |

#### `InterviewerSaid`

| Field | Type |
|---|---|
| `type` | `interviewer` |
| `event` | `Event`, the interviewer's turn |

#### `HintOffered`

| Field | Type |
|---|---|
| `type` | `hint_offered` |
| `event` | `Event`, a `probe` with topic `hint_offer` |

#### `HintGiven`

| Field | Type |
|---|---|
| `type` | `hint` |
| `event` | `Event`, a `hint` |

#### `Withheld`

| Field | Type |
|---|---|
| `type` | `withheld` |
| `event` | `Event`, the fixed line as an interviewer turn |
| `reason` | string |

#### `ErrorFrame`

| Field | Type |
|---|---|
| `type` | `error` |
| `error` | `ErrorDetail` |

#### `Done`

| Field | Type |
|---|---|
| `type` | `done` |
| `state` | `StateOut` |

### Voice frames

The JSON frames of the voice socket (see "Voice"). The browser's frames are checked, and one that does not parse is ignored.

#### `MuteIn`

| Field | Type |
|---|---|
| `type` | `mute` |

#### `UnmuteIn`

| Field | Type |
|---|---|
| `type` | `unmute` |

#### `PlayedIn`

| Field | Type |
|---|---|
| `type` | `played` |
| `utterance_id` | integer, 1 or more: the line from its `say` frame |
| `ms` | integer, 0 or more: how much of it played |
| `done` | boolean: it played to the end |

#### `TalkedOverIn`

| Field | Type |
|---|---|
| `type` | `talked_over` |
| `utterance_id` | integer, 1 or more |
| `ms` | integer, 0 or more: how much played before the browser stopped it |
| `level` | number, 0 or more, or null: the loudest microphone level that stopped it, optional |

#### `VoiceReady`

| Field | Type |
|---|---|
| `type` | `ready` |

#### `Caption`

| Field | Type |
|---|---|
| `type` | `caption` |
| `text` | string: words heard |
| `final` | boolean: false while the words may still change |

#### `SayOut`

| Field | Type |
|---|---|
| `type` | `say` |
| `utterance_id` | integer: names the line in `played`, `talked_over` and `stop` |
| `text` | string: the line, to show while it plays |
| `kind` | `reply`, `go_on`, `take_your_time`, `ask`, `cut_in`, `five_minutes` or `hint_offer` |

#### `StopOut`

| Field | Type |
|---|---|
| `type` | `stop` |
| `utterance_id` | integer |

#### `EventOut`

| Field | Type |
|---|---|
| `type` | `event` |
| `event` | `Event` |

#### `StateFrame`

| Field | Type |
|---|---|
| `type` | `state` |
| `state` | `StateOut` |

#### `FallbackOut`

| Field | Type |
|---|---|
| `type` | `fallback` |
| `reason` | string: why speech is off, to show the candidate |

## Scoring

Ending a session starts no evaluation, whether `POST .../end` ends it or its planned time does, so nothing is spent until someone asks. `POST .../rescore` asks, for the first evaluation too, and the web app's "Evaluate now" button calls it. The evaluation runs in the background with the model the request names, or `INTERVIEWLOOP_EVALUATOR_MODEL` (and the fallback model when the first is out of quota). For a coding session whose last code has no hidden run, an evaluation asked for while none is stored waits up to 60 seconds for the run, then scores without it and the hidden pass rate is unknown. `GET .../evaluation` says `running` while it waits. Once an evaluation is stored, a later one does not wait. `GET .../evaluation` says where it is, so the page can poll it, and `not_started` means none has been asked for. A second `rescore` while one runs gets 409 `evaluation_running` and starts nothing. A server restart during an evaluation loses the job, and the status goes back to what it was before the request (a `rescore` starts it again).

An evaluation is stored in the `evaluations` table, in the same database file as the log, and is never edited or deleted. A rescore adds another. A failed evaluation is stored as failed with its reasons, and holds no level. The "this score is wrong" reason goes to the `score_disputes` table and never into the session log, and it changes no score. Both tables are added when the server opens an older database, and no session in it changes.

An evaluation keeps the rubric's id, dimension names and signal questions, and whether the rubric has a hidden-test cap. The scorecard is built from that copy, so a later edit of the rubric does not change it. An evaluation stored before the copy existed is shown with the installed rubric. If that is another version, `wording_from_version` names it. A dimension or missing signal the installed rubric no longer has shows its id, and any other signal it no longer has is left out, with its quotes.

Every scorecard carries `label`: "Scores are not yet validated against human interviewers." Paste and focus loss appear as counts in `integrity` and move no level.

A server started without scoring answers these routes with 503 `scoring_unavailable`.

#### `EvaluationOut`

| Field | Type |
|---|---|
| `status` | `not_started`, `running`, `evaluated` or `failed`. The status of the latest evaluation |
| `evaluation_id` | integer, the latest stored evaluation, or `null` |
| `models` | array of strings, the models that answered it, or `[]` |
| `created_at_ms` | integer, when it was stored, or `null` |
| `attempts` | integer, how many evaluations are stored for the session |

While `status` is `running` for a later evaluation, `evaluation_id` is still the previous one.

#### `RescoreIn`

| Field | Type |
|---|---|
| `model` | string `provider:model`, or `null` for the default |

#### `Scorecard`

| Field | Type |
|---|---|
| `status` | `evaluated` |
| `evaluation_id` | integer |
| `created_at_ms` | integer |
| `models` | array of strings |
| `rubric_id` | string |
| `rubric_version` | string |
| `label` | string, "Scores are not yet validated against human interviewers." |
| `overall` | `OverallScore` |
| `dimensions` | array of `DimensionScore`, in rubric order |
| `unscored_strengths` | array of `StrengthOut` |
| `integrity` | `IntegrityOut` |
| `redirects` | array of `RedirectOut`, in log order: the questions a spoken interview asked to point the candidate back to the statement. Shown, never scored by themselves |
| `questions` | array of `QuestionScore`, one for each question in order, in a session with several. Then `overall` covers every question (`docs/scoring.md`, "Several questions"), `integrity` counts them all, and `rubric_id` and `rubric_version` are `""` and `dimensions` and `unscored_strengths` are empty. Empty for a session with one question |
| `hidden_tests` | `HiddenRan` or `HiddenNotCounted`: what the scoring saw of the hidden tests, or null in a session with several questions, where each `QuestionScore` has its own |
| `wording_from_version` | string: the installed rubric version whose names and questions are shown, for an evaluation that was scored with another version and kept no copy of it. `null` when the wording is the one it was scored with. In a session with several questions it is `null` here and each `QuestionScore` has its own |

#### `QuestionScore`

| Field | Type |
|---|---|
| `index` | integer, from 0 |
| `problem_id` | string |
| `title` | string |
| `reached` | boolean, false for a question the interview ended before. It has no levels, and counts as level 1 in the overall level |
| `rubric_id` | string, or `null` when not reached |
| `rubric_version` | string, or `null` when not reached |
| `overall` | `OverallScore` of this question alone |
| `dimensions` | array of `DimensionScore`, in its rubric's order |
| `unscored_strengths` | array of `StrengthOut` |
| `hidden_tests` | `HiddenRan` or `HiddenNotCounted`, or null for a question never reached |
| `wording_from_version` | string or `null`, as in `Scorecard` |

#### `HiddenRan`

A scorecard's `hidden_tests` says what the scoring saw of the hidden tests on the final code ([scoring.md](scoring.md#facts)). It is a `HiddenRan` or a `HiddenNotCounted`, told apart by `status`. A run reported after the evaluation does not change it: a rescore reads that run.

| Field | Type |
|---|---|
| `status` | `ran` |
| `passed` | integer |
| `failed` | integer |

#### `HiddenNotCounted`

| Field | Type |
|---|---|
| `status` | `load_error`: the final code did not load. `timeout`: the run was stopped at the time limit. Both count as every hidden test failed. `not_run`: no result, so no hidden-test cap was applied. `not_used`: the rubric has no hidden-test cap, as in a design round |

#### `ScorecardFailed`

| Field | Type |
|---|---|
| `status` | `failed` |
| `evaluation_id` | integer |
| `created_at_ms` | integer |
| `label` | string |
| `reasons` | array of strings, why it failed. There is no level to show |

#### `OverallScore`

| Field | Type |
|---|---|
| `level` | integer 1 to 4, or null when no dimension was assessed. A dimension not assessed counts as 1 (`docs/scoring.md`, "Overall level") |
| `areas_reached` | integer: the dimensions that have a level |
| `areas` | integer: all the dimensions |

#### `DimensionScore`

| Field | Type |
|---|---|
| `id` | string |
| `name` | string |
| `level` | integer 1 to 4, or `null` for not assessed |
| `confidence` | `high` when the three runs agreed, else `low` |
| `run_levels` | array of three integers or `null` |
| `why_not_higher` | array of `MissingSignal`, the signals behind the next level |
| `caps_applied` | array of strings, the rubric caps that held the level down |
| `signals` | array of `SignalOut`, every signal of the dimension with its evidence |

#### `MissingSignal`

| Field | Type |
|---|---|
| `id` | string |
| `question` | string |

#### `SignalOut`

| Field | Type |
|---|---|
| `id` | string |
| `question` | string |
| `answer` | `present`, `absent` or `not_assessed` |
| `evidence` | array of `EvidenceOut`, at least one when `present` |
| `reason` | string, why `absent`, else empty |

#### `EvidenceOut`

| Field | Type |
|---|---|
| `seq` | integer, the event the quote is from. The page can open it |
| `quote` | string, checked by code to be in that event |
| `corrected` | boolean, true when the candidate corrected the words of that turn during the interview, so the quote is from the corrected words |

#### `RedirectOut`

| Field | Type |
|---|---|
| `seq` | integer, the `probe` event with topic `redirect`. The page can open it |
| `text` | string, the question as it was heard |

#### `StrengthOut`

| Field | Type |
|---|---|
| `text` | string |
| `evidence` | array of `EvidenceOut` |

#### `IntegrityOut`

| Field | Type |
|---|---|
| `paste_count` | integer |
| `focus_loss_count` | integer |

Shown, never scored.

#### `DisputeIn`

| Field | Type |
|---|---|
| `reason` | string, 1 to 2000 characters. It is stored as written and never acted on |
| `dimension_id` | string, a dimension of the latest scorecard (of the installed rubric when that has no score), or `null` for the whole scorecard |
| `question` | integer, optional: in a session with several questions, the question (from 0) whose rubric has `dimension_id`. Needed with a dimension there. The stored dimension is `<problem id>/<dimension id>` |

#### `DisputeOut`

| Field | Type |
|---|---|
| `id` | integer |
| `evaluation_id` | integer, the evaluation the reason is about, the latest one |
| `dimension_id` | string or `null`. With several questions, `<problem id>/<dimension id>` |
| `reason` | string |
| `created_at_ms` | integer |

## Settings that change what the browser sees

Set in the server's environment, listed in `.env.example`.

| Variable | Default | Effect |
|---|---|---|
| `INTERVIEWLOOP_REPLY_MODE` | `checked` | `checked` or `streamed`, see "Reply stream" |
| `INTERVIEWLOOP_STUCK_MINUTES_CODING`, `_DESIGN`, `_CASE`, `_BEHAVIOURAL` | 3 | Time without new code or a candidate turn before the interviewer may offer a hint |
| `INTERVIEWLOOP_HINT_OFFER_MINUTES_CODING`, `_DESIGN`, `_CASE`, `_BEHAVIOURAL` | 6 | Time stuck before the interviewer offers a hint itself. 0 turns it off |

## Changing the contract

Change this page first, in the server pull request, then the web side uses it. A route, a field or a code that is not on this page fails `tests/api/test_api_docs.py`.
