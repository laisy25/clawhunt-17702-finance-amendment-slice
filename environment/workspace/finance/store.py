"""SQLite storage and schema for the finance slice."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS contracts (
    contract_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    start_period TEXT NOT NULL,
    end_period TEXT NOT NULL,
    total_cents INTEGER NOT NULL CHECK (total_cents > 0),
    status TEXT NOT NULL,
    created_seq INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS revenue_schedule (
    contract_id TEXT NOT NULL,
    period TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    recognized_cents INTEGER NOT NULL DEFAULT 0 CHECK (recognized_cents >= 0),
    recognized INTEGER NOT NULL DEFAULT 0 CHECK (recognized IN (0, 1)),
    PRIMARY KEY (contract_id, period),
    FOREIGN KEY (contract_id) REFERENCES contracts(contract_id)
);

CREATE TABLE IF NOT EXISTS period_closures (
    period TEXT PRIMARY KEY,
    closed_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS amendments (
    amendment_id TEXT PRIMARY KEY,
    contract_id TEXT NOT NULL,
    effective_period TEXT NOT NULL,
    new_end_period TEXT NOT NULL,
    old_total_cents INTEGER NOT NULL,
    new_total_cents INTEGER NOT NULL,
    old_end_period TEXT NOT NULL,
    catch_up_cents INTEGER NOT NULL,
    reason TEXT NOT NULL,
    actor TEXT NOT NULL,
    idempotency_key TEXT,
    created_seq INTEGER NOT NULL,
    FOREIGN KEY (contract_id) REFERENCES contracts(contract_id)
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    request_hash TEXT NOT NULL,
    response_kind TEXT NOT NULL,
    response_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_entries (
    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_key TEXT NOT NULL UNIQUE,
    contract_id TEXT NOT NULL,
    period TEXT NOT NULL,
    kind TEXT NOT NULL,
    memo TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal_lines (
    entry_id INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    account TEXT NOT NULL,
    debit_cents INTEGER NOT NULL CHECK (debit_cents >= 0),
    credit_cents INTEGER NOT NULL CHECK (credit_cents >= 0),
    PRIMARY KEY (entry_id, line_no),
    FOREIGN KEY (entry_id) REFERENCES journal_entries(entry_id)
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    contract_id TEXT,
    amendment_id TEXT,
    payload TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS journal_entries_no_update
BEFORE UPDATE ON journal_entries
BEGIN
    SELECT RAISE(ABORT, 'journal_entries is append-only');
END;

CREATE TRIGGER IF NOT EXISTS journal_entries_no_delete
BEFORE DELETE ON journal_entries
BEGIN
    SELECT RAISE(ABORT, 'journal_entries is append-only');
END;

CREATE TRIGGER IF NOT EXISTS journal_lines_no_update
BEFORE UPDATE ON journal_lines
BEGIN
    SELECT RAISE(ABORT, 'journal_lines is append-only');
END;

CREATE TRIGGER IF NOT EXISTS journal_lines_no_delete
BEFORE DELETE ON journal_lines
BEGIN
    SELECT RAISE(ABORT, 'journal_lines is append-only');
END;
"""


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    """All-or-nothing unit of work. Nested calls are not supported."""

    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def next_sequence(conn: sqlite3.Connection, table: str) -> int:
    if table not in {"contracts", "amendments"}:
        raise ValueError(f"sequence table not allowed: {table}")
    row = conn.execute(
        f"SELECT COALESCE(MAX(created_seq), 0) + 1 AS next_seq FROM {table}"
    ).fetchone()
    return int(row["next_seq"])


def canonical_json(value) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )


def digest(value) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def record_audit(
    conn: sqlite3.Connection,
    event_type: str,
    *,
    contract_id: str | None = None,
    amendment_id: str | None = None,
    payload=None,
) -> None:
    conn.execute(
        "INSERT INTO audit_events(event_type, contract_id, amendment_id, payload) "
        "VALUES (?, ?, ?, ?)",
        (event_type, contract_id, amendment_id, canonical_json(payload or {})),
    )
