"""Append-only double-entry ledger."""

from __future__ import annotations

import sqlite3

from .errors import NotFoundError, ValidationError
from .store import record_audit

RECEIVABLE = "RECEIVABLE"
CONTRACT_LIABILITY = "CONTRACT_LIABILITY"
REVENUE = "REVENUE"
ACCOUNTS = {RECEIVABLE, CONTRACT_LIABILITY, REVENUE}


def post_entry(
    conn: sqlite3.Connection,
    *,
    entry_key: str,
    contract_id: str,
    period: str,
    kind: str,
    memo: str,
    lines: list[tuple[str, int, int]],
) -> int:
    """Post balanced journal lines once for ``entry_key``.

    Re-posting the same key is a no-op and returns the existing entry id.
    """

    existing = conn.execute(
        "SELECT entry_id FROM journal_entries WHERE entry_key = ?", (entry_key,)
    ).fetchone()
    if existing is not None:
        return int(existing["entry_id"])

    clean: list[tuple[str, int, int]] = []
    for account, debit, credit in lines:
        if account not in ACCOUNTS:
            raise ValidationError(f"unknown account {account!r}")
        if debit < 0 or credit < 0:
            raise ValidationError("journal amounts must not be negative")
        if debit and credit:
            raise ValidationError(f"line {account} has both debit and credit")
        if debit or credit:
            clean.append((account, debit, credit))
    if len(clean) < 2:
        raise ValidationError("a journal entry needs at least two non-zero lines")
    if sum(line[1] for line in clean) != sum(line[2] for line in clean):
        raise ValidationError("journal entry is not balanced")

    cursor = conn.execute(
        "INSERT INTO journal_entries(entry_key, contract_id, period, kind, memo) "
        "VALUES (?, ?, ?, ?, ?)",
        (entry_key, contract_id, period, kind, memo),
    )
    entry_id = int(cursor.lastrowid)
    for line_no, (account, debit, credit) in enumerate(clean, start=1):
        conn.execute(
            "INSERT INTO journal_lines(entry_id, line_no, account, debit_cents, credit_cents) "
            "VALUES (?, ?, ?, ?, ?)",
            (entry_id, line_no, account, debit, credit),
        )
    record_audit(
        conn,
        "journal_entry_posted",
        contract_id=contract_id,
        payload={"entry_key": entry_key, "period": period, "kind": kind},
    )
    return entry_id


def balance(conn: sqlite3.Connection, account: str) -> int:
    if account not in ACCOUNTS:
        raise ValidationError(f"unknown account {account!r}")
    row = conn.execute(
        "SELECT COALESCE(SUM(debit_cents), 0) - COALESCE(SUM(credit_cents), 0) AS balance "
        "FROM journal_lines WHERE account = ?",
        (account,),
    ).fetchone()
    return int(row["balance"])


def balances(conn: sqlite3.Connection) -> dict[str, int]:
    return {account: balance(conn, account) for account in sorted(ACCOUNTS)}


def trial_balance(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        "SELECT COALESCE(SUM(debit_cents), 0) AS debit, "
        "COALESCE(SUM(credit_cents), 0) AS credit FROM journal_lines"
    ).fetchone()
    return {"debit_cents": int(row["debit"]), "credit_cents": int(row["credit"])}


def entries(conn: sqlite3.Connection, contract_id: str | None = None) -> list[dict]:
    if contract_id is None:
        rows = conn.execute(
            "SELECT * FROM journal_entries ORDER BY entry_id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM journal_entries WHERE contract_id = ? ORDER BY entry_id",
            (contract_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def lines_for_entry(conn: sqlite3.Connection, entry_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT account, debit_cents, credit_cents FROM journal_lines "
        "WHERE entry_id = ? ORDER BY line_no",
        (entry_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def require_entry(conn: sqlite3.Connection, entry_key: str) -> dict:
    row = conn.execute(
        "SELECT * FROM journal_entries WHERE entry_key = ?", (entry_key,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"journal entry {entry_key!r} not found")
    return dict(row)
