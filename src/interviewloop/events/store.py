"""SQLite storage for session logs. It only appends."""

import logging
import sqlite3
import uuid
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from interviewloop.events.types import Event, NewEvent, SessionId, SessionMeta

logger = logging.getLogger(__name__)

_EVENT_ADAPTER: TypeAdapter[NewEvent] = TypeAdapter(NewEvent)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    meta TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (session_id, seq)
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS sessions_no_update BEFORE UPDATE ON sessions
BEGIN SELECT RAISE(ABORT, 'sessions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS sessions_no_delete BEFORE DELETE ON sessions
BEGIN SELECT RAISE(ABORT, 'sessions are append-only'); END;
"""


class UnknownSessionError(LookupError):
    """No session has this id."""


class CorruptEventError(ValueError):
    """A stored event does not parse. The log is damaged."""


class EventStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, isolation_level=None)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")
        return conn

    def create_session(self, meta: SessionMeta) -> SessionId:
        session_id = SessionId(uuid.uuid4().hex)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, meta) VALUES (?, ?)",
                (session_id, meta.model_dump_json()),
            )
        logger.info("created session session_id=%s", session_id)
        return session_id

    def list_sessions(self, limit: int, offset: int = 0) -> list[tuple[SessionId, SessionMeta]]:
        """Sessions by when they started, newest first, then by when they were stored."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, meta FROM sessions "
                "ORDER BY json_extract(meta, '$.started_at') DESC, rowid DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [(SessionId(row[0]), SessionMeta.model_validate_json(row[1])) for row in rows]

    def get_meta(self, session_id: SessionId) -> SessionMeta:
        with self._connect() as conn:
            row = conn.execute("SELECT meta FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise UnknownSessionError(session_id)
        return SessionMeta.model_validate_json(row[0])

    def append(self, session_id: SessionId, event: NewEvent) -> Event:
        payload = _EVENT_ADAPTER.dump_json(event).decode()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if (
                conn.execute("SELECT 1 FROM sessions WHERE id = ?", (session_id,)).fetchone()
                is None
            ):
                raise UnknownSessionError(session_id)
            row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            seq = int(row[0])
            conn.execute(
                "INSERT INTO events (session_id, seq, kind, payload) VALUES (?, ?, ?, ?)",
                (session_id, seq, event.kind, payload),
            )
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        logger.debug("appended event session_id=%s seq=%d kind=%s", session_id, seq, event.kind)
        return Event(seq=seq, event=event)

    def read(self, session_id: SessionId) -> list[Event]:
        with self._connect() as conn:
            if (
                conn.execute("SELECT 1 FROM sessions WHERE id = ?", (session_id,)).fetchone()
                is None
            ):
                raise UnknownSessionError(session_id)
            rows = conn.execute(
                "SELECT seq, payload FROM events WHERE session_id = ? ORDER BY seq",
                (session_id,),
            ).fetchall()
        events: list[Event] = []
        for seq, payload in rows:
            try:
                events.append(Event(seq=seq, event=_EVENT_ADAPTER.validate_json(payload)))
            except ValidationError as exc:
                raise CorruptEventError(
                    f"session {session_id}, seq {seq}: stored event is invalid"
                ) from exc
        return events
