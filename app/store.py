"""SQLite storage for uploaded documents, their analysis and the reviewers' decisions."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from typing import Any

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, filename TEXT NOT NULL, path TEXT NOT NULL, uploaded_at TEXT NOT NULL,
    status TEXT NOT NULL, clauses_total INTEGER NOT NULL, clauses_done INTEGER NOT NULL DEFAULT 0,
    error TEXT, result TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    clause_id TEXT NOT NULL, decision TEXT NOT NULL, note TEXT, decided_at TEXT NOT NULL,
    PRIMARY KEY (document_id, clause_id)
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(get_settings().database_path)) as con, con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA)
        yield con


def add_document(doc_id: str, filename: str, path: str, clauses_total: int) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO documents (id, filename, path, uploaded_at, status, clauses_total)"
            " VALUES (?, ?, ?, ?, 'analyzing', ?)",
            (doc_id, filename, path, now(), clauses_total),
        )


def set_progress(doc_id: str, done: int) -> None:
    with connect() as con:
        con.execute("UPDATE documents SET clauses_done = ? WHERE id = ?", (done, doc_id))


def finish(doc_id: str, result: dict[str, Any] | None, error: str | None = None) -> None:
    with connect() as con:
        con.execute(
            "UPDATE documents SET status = ?, result = ?, error = ? WHERE id = ?",
            ("failed" if error else "done", json.dumps(result) if result else None, error, doc_id),
        )


def get_document(doc_id: str) -> dict[str, Any] | None:
    with connect() as con:
        row = con.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if row is None:
            return None
        decisions = con.execute(
            "SELECT clause_id, decision, note, decided_at FROM decisions WHERE document_id = ?",
            (doc_id,),
        ).fetchall()
    doc = dict(row)
    doc["result"] = json.loads(doc["result"]) if doc["result"] else None
    doc["decisions"] = {d["clause_id"]: dict(d) for d in decisions}
    return doc


def list_documents() -> list[dict[str, Any]]:
    with connect() as con:
        rows = con.execute(
            "SELECT id, filename, uploaded_at, status, clauses_total, clauses_done"
            " FROM documents ORDER BY uploaded_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def delete_document(doc_id: str) -> str | None:
    """Deletes the document and its decisions; returns the stored file's path."""
    with connect() as con:
        row = con.execute("SELECT path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        con.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return row["path"] if row else None


def save_decision(doc_id: str, clause_id: str, decision: str, note: str | None) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?) ON CONFLICT (document_id, clause_id)"
            " DO UPDATE SET decision = excluded.decision, note = excluded.note,"
            " decided_at = excluded.decided_at",
            (doc_id, clause_id, decision, note, now()),
        )
