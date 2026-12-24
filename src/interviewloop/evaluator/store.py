"""SQLite storage for evaluations, score disputes and feedback. Every table only appends.

They sit in the same database file as the session log, and ``CREATE TABLE IF NOT EXISTS`` adds
them to a database made before they existed. No session row or event changes.
"""

import sqlite3
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter

from interviewloop.evaluator.evaluate import SessionEvaluation

_SCHEMA = """
CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    created_at_ms INTEGER NOT NULL,
    model_spec TEXT NOT NULL,
    status TEXT NOT NULL,
    result TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS evaluations_by_session ON evaluations (session_id, id);
CREATE TABLE IF NOT EXISTS score_disputes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    evaluation_id INTEGER NOT NULL REFERENCES evaluations(id),
    dimension_id TEXT,
    reason TEXT NOT NULL,
    created_at_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    text TEXT NOT NULL,
    created_at_ms INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS feedback_no_update BEFORE UPDATE ON feedback
BEGIN SELECT RAISE(ABORT, 'feedback is append-only'); END;
CREATE TRIGGER IF NOT EXISTS feedback_no_delete BEFORE DELETE ON feedback
BEGIN SELECT RAISE(ABORT, 'feedback is append-only'); END;
CREATE TRIGGER IF NOT EXISTS evaluations_no_update BEFORE UPDATE ON evaluations
BEGIN SELECT RAISE(ABORT, 'evaluations are append-only'); END;
CREATE TRIGGER IF NOT EXISTS evaluations_no_delete BEFORE DELETE ON evaluations
BEGIN SELECT RAISE(ABORT, 'evaluations are append-only'); END;
CREATE TRIGGER IF NOT EXISTS score_disputes_no_update BEFORE UPDATE ON score_disputes
BEGIN SELECT RAISE(ABORT, 'score disputes are append-only'); END;
CREATE TRIGGER IF NOT EXISTS score_disputes_no_delete BEFORE DELETE ON score_disputes
BEGIN SELECT RAISE(ABORT, 'score disputes are append-only'); END;
"""

_ADAPTER: TypeAdapter[SessionEvaluation] = TypeAdapter(SessionEvaluation)


class StoredEvaluation(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    session_id: str
    created_at_ms: int
    model_spec: str
    evaluation: SessionEvaluation


class StoredDispute(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    session_id: str
    evaluation_id: int
    dimension_id: str | None
    reason: str
    created_at_ms: int


class StoredFeedback(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    session_id: str
    rating: int
    text: str
    created_at_ms: int


class EvaluationStore:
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

    def add(
        self, session_id: str, model_spec: str, created_at_ms: int, evaluation: SessionEvaluation
    ) -> StoredEvaluation:
        result = _ADAPTER.dump_json(evaluation).decode()
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO evaluations (session_id, created_at_ms, model_spec, status, result) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, created_at_ms, model_spec, evaluation.status, result),
            )
        return StoredEvaluation(
            id=int(cursor.lastrowid or 0),
            session_id=session_id,
            created_at_ms=created_at_ms,
            model_spec=model_spec,
            evaluation=evaluation,
        )

    def _row(self, row: tuple[int, str, int, str, str]) -> StoredEvaluation:
        return StoredEvaluation(
            id=row[0],
            session_id=row[1],
            created_at_ms=row[2],
            model_spec=row[3],
            evaluation=_ADAPTER.validate_json(row[4]),
        )

    def latest(self, session_id: str) -> StoredEvaluation | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, session_id, created_at_ms, model_spec, result FROM evaluations "
                "WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        return None if row is None else self._row(row)

    def get(self, session_id: str, evaluation_id: int) -> StoredEvaluation | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, session_id, created_at_ms, model_spec, result FROM evaluations "
                "WHERE session_id = ? AND id = ?",
                (session_id, evaluation_id),
            ).fetchone()
        return None if row is None else self._row(row)

    def count(self, session_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM evaluations WHERE session_id = ?", (session_id,)
            ).fetchone()
        return int(row[0])

    def add_dispute(
        self,
        session_id: str,
        evaluation_id: int,
        dimension_id: str | None,
        reason: str,
        created_at_ms: int,
    ) -> StoredDispute:
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO score_disputes "
                "(session_id, evaluation_id, dimension_id, reason, created_at_ms) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, evaluation_id, dimension_id, reason, created_at_ms),
            )
        return StoredDispute(
            id=int(cursor.lastrowid or 0),
            session_id=session_id,
            evaluation_id=evaluation_id,
            dimension_id=dimension_id,
            reason=reason,
            created_at_ms=created_at_ms,
        )

    def disputes(self, session_id: str) -> list[StoredDispute]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, session_id, evaluation_id, dimension_id, reason, created_at_ms "
                "FROM score_disputes WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [
            StoredDispute(**dict(zip(StoredDispute.model_fields, r, strict=True))) for r in rows
        ]

    def add_feedback(
        self, session_id: str, rating: int, text: str, created_at_ms: int
    ) -> StoredFeedback:
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO feedback (session_id, rating, text, created_at_ms) "
                "VALUES (?, ?, ?, ?)",
                (session_id, rating, text, created_at_ms),
            )
        return StoredFeedback(
            id=int(cursor.lastrowid or 0),
            session_id=session_id,
            rating=rating,
            text=text,
            created_at_ms=created_at_ms,
        )

    def feedback(self, session_id: str) -> list[StoredFeedback]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, session_id, rating, text, created_at_ms "
                "FROM feedback WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [
            StoredFeedback(**dict(zip(StoredFeedback.model_fields, r, strict=True))) for r in rows
        ]
