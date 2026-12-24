# Session state and the session service

Code in `src/interviewloop/session/`. The service is the only writer of the event log ([event-log.md](event-log.md)). Time changes no stage, and the model never changes the planned end or a hint.

## State

`session_state(events, problems, now_ms)` rebuilds a `SessionState` from the log, the problem file of every question and a clock reading. `state_from_events(events, problem, now_ms, started_at_ms=0)` does it for one question's events. Nothing is stored, so a restarted server and a replay agree with the live session.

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
| `question_index`, `question_count` | The open question, from 0 (the last one after the end), and how many the session asks. The stage, hints, offer, stuck time and hidden tests above are the open question's |
| `question_ends_ms` | When the open question's time is over. With one question, `session_ends_ms` |
| `next_question_due` | The open question's time is over and a later question waits |

## The clock

The interview ends at its planned time, the sum of the stage minutes: 45 minutes for the coding problem and 55 for the design problem. No stage moves by time. A stage moves when the conversation does (`enter_stage`, see [interviewer.md](interviewer.md)) or when the candidate asks (`advance`).

An end noticed late is recorded at the planned time, not at the time the server noticed. An event never has a time earlier than the one before it, even if the clock goes back.

## Questions

A session asks one question or several, each a problem (`SessionService.start` takes one problem id or a list of up to five, each once). The first question starts with the session. Each later one starts with a `question_started` event and a `phase_entered` for its first stage, written when the candidate moves on (`next_question`) or when the open question's time is over. Each question has the planned minutes of its own stages, counted from when it started, so a question left early ends the interview that much earlier. The session ends when the last question's time is over, or when the candidate ends it.

`split_questions(events, problem_ids)` (`session/questions.py`) cuts the log into one slice per question that has started. An event belongs to the question open when it was written, except a test run, which belongs to the question of the code it ran on. Seqs stay as they are, so a quote names the same event in a slice and in the log. Stages, hints, the hint offer, the stuck time and the hidden tests work on the open question's slice exactly as they work on a session of one question, so each question has its own stages and its own three hints. The interviewer is given only the open question's problem and slice (`interviewer/context.py`), so an earlier question's talk and code stay out of its prompt. A finished coding question accepts one hidden run on its last code snapshot, as an ended session does (`awaited_hidden_runs`), and scoring waits for each.

A session of one question writes exactly what it wrote before questions, so every saved session loads and reads the same.

Sessions saved before this rule hold `deadline_mode` and `grace_seconds` in their metadata, and `phase_entered` events with `reason = timer`. They still load, and nothing reads the two settings.

## Service

`SessionService(store, clock, problems)`. Every action first ends a session whose planned time is over, then checks the action against the state, then writes. A refused action writes nothing and raises `ActionRefused` (or `SessionClosedError`, `HiddenTestsLockedError`).

| Method | Writes | Refused when |
|---|---|---|
| `start(problem_id, mode)` | The session, with `mode` `text` (default) or `voice`, and `phase_entered` for the first stage, `reason = start`. `problem_id` may be a list of problems, the session's questions in order | A problem is unknown, or the list is empty, longer than 5 or names a problem twice |
| `next_question(sid, from_question)` | `question_started`, `reason = candidate`, and `phase_entered` for the next problem's first stage | It is the last question. If the session is no longer on `from_question`, nothing happens, so a retry is safe |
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
| `advance(sid, from_stage)` | `phase_entered`, `reason = candidate` | It is the last stage of the question. If the session is no longer in `from_stage`, nothing happens, so a retry is safe |
| `end` | `session_ended`, `reason = candidate` | Never. A second call changes nothing |
| `tick`, `state` | `question_started`, `reason = timer`, at the open question's planned end when a later question waits, and `session_ended`, `reason = timer`, once the planned time is over | |

After the end, every action raises `SessionClosedError`, with one exception. A coding session accepts one hidden test run on its last code snapshot, if no hidden run exists for that snapshot. In a session with several questions, so does each finished coding question, before or after the end. A visible or hidden run on code of a question that is not open is refused otherwise. The browser can only run the hidden tests once it knows the interview is over. `awaited_hidden_run(events, problem)` says which snapshot that is. Calls for one session are serialised by a lock, so two requests cannot both pass the same check.

The service imports no provider and nothing from `models/`.

## Clock

`Clock.now_ms()` returns milliseconds since the Unix epoch. `SystemClock` is the real one. `FakeClock` only moves when told, so no test sleeps.
