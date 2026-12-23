# Event log

A session is one append-only log of numbered events, stored in SQLite by `interviewloop.events`. The session service is the only writer. The evaluator only reads.

Each event has a `kind` and `at_ms`, the milliseconds since the session started. The store assigns `seq`, starting at 1 for each session. Unknown fields and unknown kinds are rejected. The session metadata holds `mode` (`text` or `voice`; sessions saved before spoken interviews are `text`) and `job_level` (`mid` or `senior`, which picks the rubric; sessions saved before job levels are `senior`). It also holds `deadline_mode` and `grace_seconds` for sessions saved before the planned end became the only clock rule; see [session.md](session.md).

| Kind | Fields | Notes |
|---|---|---|
| `turn` | `speaker` (candidate or interviewer), `text`, `source` (typed or speech; optional, default typed), `corrects` (optional) | The conversation. `corrects` is the `seq` of an earlier candidate turn whose words this one replaces |
| `code_snapshot` | `language`, `code` | |
| `test_run` | `suite` (visible or hidden), `code_seq`, `passed`, `failed`, `failures`, `provenance` | `code_seq` is the `seq` of the code snapshot the tests ran on. Results from the browser can be faked, so `provenance` (browser or imported) stays with the event |
| `diagram` | `scene` | Excalidraw scene as JSON |
| `hint` | `level` (1 to 3), `text` | |
| `phase_entered` | `phase`, `reason` (start, timer, candidate or interviewer; optional) | Older logs have no reason |
| `session_ended` | `reason` (timer or candidate) | Nothing is written after it |
| `probe` | `topic`, `text` | A follow-up question. A spoken redirect is a probe with topic `redirect`, shown and never scored by itself |
| `stated_number` | `label`, `value`, `unit` | An estimate the candidate gave |
| `integrity_signal` | `signal` (paste or focus_loss), `chars`, `duration_ms` | Recorded and shown, never scored |

## Corrections

In a spoken interview the candidate can correct a turn while the interview is open (`POST .../corrections`, see [api.md](api.md)). The log keeps the turn as it was heard and adds a candidate turn whose `corrects` names it. `apply_corrections` (`events/corrections.py`) gives the log as every reader sees it: the corrected turn at its own `seq` with the newest words, and the correction dropped, so it is not an event of its own. The interviewer, the evaluator's prompt and the quote check all read through it, so a quote from a corrected turn must match the corrected words. A correction that names anything but a candidate turn changes nothing.

## Storage

Two tables: `sessions` (id and metadata) and `events` (session id, seq, kind, JSON payload). Database triggers abort any update or delete on both tables. `EventStore.append` takes the next `seq` inside one write transaction.

`EventStore.read` raises `CorruptEventError` if a stored event no longer parses, and `UnknownSessionError` for a missing session. Neither error carries event text.
