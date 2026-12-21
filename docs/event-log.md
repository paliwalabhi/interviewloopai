# Event log

A session is one append-only log of numbered events, stored in SQLite by `interviewloop.events`. The session service is the only writer. The evaluator only reads.

Each event has a `kind` and `at_ms`, the milliseconds since the session started. The store assigns `seq`, starting at 1 for each session. Unknown fields and unknown kinds are rejected. The session metadata also holds `deadline_mode` and `grace_seconds` for sessions saved before the planned end became the only clock rule; see [session.md](session.md).

| Kind | Fields | Notes |
|---|---|---|
| `turn` | `speaker` (candidate or interviewer), `text` | The conversation |
| `code_snapshot` | `language`, `code` | |
| `test_run` | `suite` (visible or hidden), `code_seq`, `passed`, `failed`, `failures`, `provenance` | `code_seq` is the `seq` of the code snapshot the tests ran on. Results from the browser can be faked, so `provenance` (browser or imported) stays with the event |
| `diagram` | `scene` | Excalidraw scene as JSON |
| `hint` | `level` (1 to 3), `text` | |
| `phase_entered` | `phase`, `reason` (start, timer, candidate or interviewer; optional) | Older logs have no reason |
| `session_ended` | `reason` (timer or candidate) | Nothing is written after it |
| `probe` | `topic`, `text` | A follow-up question |
| `stated_number` | `label`, `value`, `unit` | An estimate the candidate gave |
| `integrity_signal` | `signal` (paste or focus_loss), `chars`, `duration_ms` | Recorded and shown, never scored |

## Storage

Two tables: `sessions` (id and metadata) and `events` (session id, seq, kind, JSON payload). Database triggers abort any update or delete on both tables. `EventStore.append` takes the next `seq` inside one write transaction.

`EventStore.read` raises `CorruptEventError` if a stored event no longer parses, and `UnknownSessionError` for a missing session. Neither error carries event text.
