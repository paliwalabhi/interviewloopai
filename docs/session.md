# Session state and the session service

Code in `src/interviewloop/session/`. The service is the only writer of the event log ([event-log.md](event-log.md)). The model never changes a stage, a deadline or a hint.

## State

`state_from_events(events, problem, policy, now_ms)` rebuilds a `SessionState` from the log, the problem file and a clock reading. Nothing is stored, so a restarted server and a replay agree with the live session.

| Field | Meaning |
|---|---|
| `stage`, `stage_ends_ms` | The current stage and when its time runs out. `None` after the end |
| `session_ends_ms` | When the interview ends if every later stage runs its full time |
| `hints_given` | 0 to 3 |
| `hint_offer_open`, `last_offer_at_ms` | An offer ("Would you like a hint?") is waiting for the candidate. A hint, a candidate turn or a new offer closes the old one |
| `stuck_for_ms` | Time since the last code snapshot, drawing or candidate turn. Interviewer turns do not count |
| `overrun_warning` | Past the deadline in `grace` or `warn` mode |
| `hidden_tests_released` | The stage named by `hidden_tests_stage` has ended |
| `ended` | A `session_ended` event exists |
| `due` | A stage change that is overdue now, and the time it should be recorded at |

## Deadline modes

The mode is stored in the session metadata (`deadline_mode`, `grace_seconds`), so a replay uses the mode the interview ran with.

| Mode | At a stage deadline |
|---|---|
| `auto` | The next stage starts at once. After the last stage the session ends |
| `grace` | `overrun_warning` is true. The stage changes after `grace_seconds` |
| `warn` | `overrun_warning` stays true. The stage never changes. The candidate ends the interview |

A late change is recorded at its own deadline, not at the time the server noticed. If a server was off for 30 minutes, each missed stage change is written at its own time, in order. An event never has a time earlier than the one before it, even if the clock goes back.

## Service

`SessionService(store, clock, problems, policy)`. Every action first makes any overdue stage change, then checks the action against the state, then writes. A refused action writes nothing and raises `ActionRefused` (or `SessionClosedError`, `HiddenTestsLockedError`).

| Method | Writes | Refused when |
|---|---|---|
| `start(problem_id)` | The session and `phase_entered` for the first stage, `reason = start` | The problem is unknown |
| `candidate_turn`, `interviewer_turn` | `turn` | Empty, or over 20,000 characters |
| `code_snapshot` | `code_snapshot` | Over 100,000 characters |
| `test_run(BrowserTestRun)` | `test_run`, always with `provenance = browser` | `code_seq` is not a code snapshot of this session, or a hidden run before release |
| `diagram` | `diagram` | The scene is over 1 MB |
| `integrity` | `integrity_signal` | |
| `stated_number` | `stated_number` | |
| `offer_hint` | A `probe` with topic `hint_offer`. No hint is given | An offer is already open. Returns `NoMoreHints` when the ladder is used up |
| `give_hint` | The next ladder step from the problem file, word for word | Returns `NoMoreHints` after the last step |
| `enter_stage(sid, target)` | `phase_entered`, `reason = interviewer`, for every stage after the current one up to `target` | Nothing is written if `target` is the current, an earlier or an unknown stage. Refused after the end |
| `advance(sid, from_stage)` | `phase_entered`, `reason = candidate` | It is the last stage. If the session is no longer in `from_stage`, nothing happens, so a retry is safe |
| `end` | `session_ended`, `reason = candidate` | Never. A second call changes nothing |
| `tick`, `state` | Any overdue stage change (`reason = timer`) | |

After the end, every action raises `SessionClosedError`. Calls for one session are serialised by a lock, so two requests cannot both pass the same check.

The service imports no provider and nothing from `models/`.

## Clock

`Clock.now_ms()` returns milliseconds since the Unix epoch. `SystemClock` is the real one. `FakeClock` only moves when told, so no test sleeps.
