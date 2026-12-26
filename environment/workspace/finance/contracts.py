"""Contract lifecycle.

Baseline capabilities: create a contract, read it, and list amendments (the
amendments table starts empty). Contract amendments are the feature the solver
must implement in :func:`amend_contract`.
"""

from __future__ import annotations

import sqlite3

from . import ledger
from .errors import NotFoundError, ValidationError
from .ledger import CONTRACT_LIABILITY, RECEIVABLE
from .money import allocate, require_cents
from .periods import parse_period, period_index, period_range
from .store import next_sequence, record_audit, transaction


def get_contract(conn: sqlite3.Connection, contract_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM contracts WHERE contract_id = ?", (contract_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"contract {contract_id!r} not found")
    return dict(row)


def get_schedule(conn: sqlite3.Connection, contract_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT period, amount_cents, recognized_cents, recognized "
        "FROM revenue_schedule WHERE contract_id = ? ORDER BY period",
        (contract_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_contracts(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM contracts ORDER BY created_seq"
    ).fetchall()
    return [dict(row) for row in rows]


def create_contract(
    conn: sqlite3.Connection,
    *,
    contract_id: str,
    customer_id: str,
    start_period: str,
    end_period: str,
    total_cents: int,
) -> dict:
    if not contract_id or not customer_id:
        raise ValidationError("contract_id and customer_id are required")
    parse_period(start_period)
    parse_period(end_period)
    require_cents(total_cents, field="total_cents")
    periods = period_range(start_period, end_period)

    closed = {
        row["period"] for row in conn.execute("SELECT period FROM period_closures")
    }
    if start_period in closed:
        raise ValidationError(f"cannot create a contract in closed period {start_period}")

    existing = conn.execute(
        "SELECT * FROM contracts WHERE contract_id = ?", (contract_id,)
    ).fetchone()
    if existing is not None:
        if (
            existing["customer_id"] == customer_id
            and existing["start_period"] == start_period
            and existing["end_period"] == end_period
            and existing["total_cents"] == total_cents
        ):
            return dict(existing)
        raise ValidationError(f"contract {contract_id!r} already exists with different terms")

    amounts = allocate(total_cents, periods)
    with transaction(conn):
        conn.execute(
            "INSERT INTO contracts(contract_id, customer_id, start_period, end_period, "
            "total_cents, status, created_seq) VALUES (?, ?, ?, ?, ?, 'active', ?)",
            (
                contract_id,
                customer_id,
                start_period,
                end_period,
                total_cents,
                next_sequence(conn, "contracts"),
            ),
        )
        for period in periods:
            conn.execute(
                "INSERT INTO revenue_schedule(contract_id, period, amount_cents, "
                "recognized_cents, recognized) VALUES (?, ?, ?, 0, 0)",
                (contract_id, period, amounts[period]),
            )
        ledger.post_entry(
            conn,
            entry_key=f"contract:{contract_id}:inception",
            contract_id=contract_id,
            period=start_period,
            kind="contract_inception",
            memo=f"contract {contract_id} receivable and contract liability",
            lines=[
                (RECEIVABLE, total_cents, 0),
                (CONTRACT_LIABILITY, 0, total_cents),
            ],
        )
        record_audit(
            conn,
            "contract_created",
            contract_id=contract_id,
            payload={
                "customer_id": customer_id,
                "start_period": start_period,
                "end_period": end_period,
                "total_cents": total_cents,
            },
        )
    return get_contract(conn, contract_id)


def list_amendments(
    conn: sqlite3.Connection, contract_id: str | None = None
) -> list[dict]:
    if contract_id is None:
        rows = conn.execute(
            "SELECT * FROM amendments ORDER BY created_seq"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM amendments WHERE contract_id = ? ORDER BY created_seq",
            (contract_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_amendment(conn: sqlite3.Connection, amendment_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM amendments WHERE amendment_id = ?", (amendment_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"amendment {amendment_id!r} not found")
    return dict(row)


def amend_contract(
    conn: sqlite3.Connection,
    contract_id: str,
    effective_period: str,
    new_end_period: str,
    new_total_cents: int,
    reason: str,
    actor: str,
    idempotency_key: str | None = None,
) -> dict:
    """Apply a contract amendment.

    This is the feature to implement. See ``instruction.md`` for the complete
    contract: period rules, reallocation, catch-up, closed-period protection,
    ledger postings and idempotency.
    """

    raise NotImplementedError("contract amendments are not implemented")


__all__ = [
    "amend_contract",
    "create_contract",
    "get_amendment",
    "get_contract",
    "get_schedule",
    "list_amendments",
    "list_contracts",
]
