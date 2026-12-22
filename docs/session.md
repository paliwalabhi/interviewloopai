# Session state and the session service

Code in `src/interviewloop/session/`. The service is the only writer of the event log ([event-log.md](event-log.md)). Time changes no stage, and the model never changes the planned end or a hint.

## State

`state_from_events(events, problem, now_ms)` rebuilds a `SessionState` from the log, the problem file and a clock reading. Nothing is stored, so a restarted server and a replay agree with the live session.

| Field | Meaning |
|---|---|
| `stage`, `stage_ends_ms` | The current stage and its planned end. The planned end of a stage is a guideline and moves nothing. `None` after the end |
| `session_ends_ms` | When the interview ends: the planned minutes of all stages, fixed from the first second. `None` after the end |
| `hints_given` | 0 to 3 |
| `hint_offer_open`, `last_offer_at_ms` | An offer ("Would you like a hint?") is waiting for the candidate. A hint, a candidate turn or a new offer closes the old one |
| `stuck_for_ms` | Time since the last code snapshot, drawing or candidate turn. Interviewer turns do not count |
| `hidden_tests_released` | The stage named by `hidden_tests_stage` has ended, or the interview has |
| `ended` | A `session_ended` event exists |
| `end_due` | The planned time is over and the end is not yet recorded |

## The clock

The interview ends at its planned time, the sum of the stage minutes: 45 minutes for the coding problem and 55 for the design problem. No stage moves by time. A stage moves when the conversation does (`enter_stage`, see [interviewer.md](interviewer.md)) or when the candidate asks (`advance`).

An end noticed late is recorded at the planned time, not at the time the server noticed. An event never has a time earlier than the one before it, even if the clock goes back.

Sessions saved before this rule hold `deadline_mode` and `grace_seconds` in their metadata, and `phase_entered` events with `reason = timer`. They still load, and nothing reads the two settings.

## Service

`SessionService(store, clock, problems)`. Every action first ends a session whose planned time is over, then checks the action against the state, then writes. A refused action writes nothing and raises `ActionRefused` (or `SessionClosedError`, `HiddenTestsLockedError`).

| Method | Writes | Refused when |
|---|---|---|
| `start(problem_id, mode)` | The session, with `mode` `text` (default) or `voice`, and `phase_entered` for the first stage, `reason = start` | The problem is unknown |
| `candidate_turn(text, source)`, `interviewer_turn` | `turn`. `source` is `typed` (default) or `speech` | Empty, or over 20,000 characters |
| `correct(seq, text)` | A candidate `turn` with `corrects = seq` | `seq` is not a candidate turn (an interviewer turn, another correction, or unknown), the text is empty or over 20,000 characters, or the interview is over |
| `code_snapshot` | `code_snapshot` | Over 100,000 characters |
| `test_run(BrowserTestRun)` | `test_run`, always with `provenance = browser` | `code_seq` is not a code snapshot of this session, a hidden run before release, or any run after the end but the one below |
| `diagram` | `diagram` | The scene is over 1 MB |
| `integrity` | `integrity_signal` | |
| `stated_number` | `stated_number` | |
| `redirect(text)` | A `probe` with topic `redirect`: a question asked aloud in a spoken interview that points back to the statement | Empty, or over 20,000 characters |
| `offer_hint` | A `probe` with topic `hint_offer`. No hint is given | An offer is already open. Returns `NoMoreHints` when the ladder is used up |
| `give_hint` | The next ladder step from the problem file, word for word | Returns `NoMoreHints` after the last step |
| `enter_stage(sid, target)` | `phase_entered`, `reason = interviewer`, for every stage after the current one up to `target` | Nothing is written if `target` is the current, an earlier or an unknown stage. Refused after the end |
| `advance(sid, from_stage)` | `phase_entered`, `reason = candidate` | It is the last stage. If the session is no longer in `from_stage`, nothing happens, so a retry is safe |
| `end` | `session_ended`, `reason = candidate` | Never. A second call changes nothing |
| `tick`, `state` | `session_ended`, `reason = timer`, once the planned time is over | |

After the end, every action raises `SessionClosedError`, with one exception. A coding session accepts one hidden test run on its last code snapshot, if no hidden run exists for that snapshot. The browser can only run the hidden tests once it knows the interview is over. `awaited_hidden_run(events, problem)` says which snapshot that is. Calls for one session are serialised by a lock, so two requests cannot both pass the same check.

The service imports no provider and nothing from `models/`.

## Clock

`Clock.now_ms()` returns milliseconds since the Unix epoch. `SystemClock` is the real one. `FakeClock` only moves when told, so no test sleeps.
