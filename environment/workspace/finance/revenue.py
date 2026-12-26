"""Monthly contract revenue recognition."""

from __future__ import annotations

import sqlite3

from . import ledger
from .contracts import get_contract, get_schedule
from .errors import NotFoundError, PeriodClosedError, ValidationError
from .ledger import CONTRACT_LIABILITY, REVENUE
from .periods import parse_period
from .store import record_audit, transaction


def recognized_total(conn: sqlite3.Connection, contract_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(recognized_cents), 0) AS total "
        "FROM revenue_schedule WHERE contract_id = ?",
        (contract_id,),
    ).fetchone()
    return int(row["total"])


def deferred_total(conn: sqlite3.Connection, contract_id: str) -> int:
    contract = get_contract(conn, contract_id)
    return int(contract["total_cents"]) - recognized_total(conn, contract_id)


def is_closed(conn: sqlite3.Connection, period: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM period_closures WHERE period = ?", (period,)
    ).fetchone()
    return row is not None


def recognize_period(
    conn: sqlite3.Connection, contract_id: str, period: str
) -> dict:
    """Recognize one month of contract revenue.

    Recognition is sequential (a later period cannot be recognized before an
    earlier one). Calling it twice for the same period is idempotent.
    """

    parse_period(period)
    contract = get_contract(conn, contract_id)
    if contract["status"] != "active":
        raise ValidationError(f"contract {contract_id!r} is not active")

    row = conn.execute(
        "SELECT * FROM revenue_schedule WHERE contract_id = ? AND period = ?",
        (contract_id, period),
    ).fetchone()
    if row is None:
        raise NotFoundError(
            f"period {period!r} is not in the revenue schedule of {contract_id!r}"
        )

    if is_closed(conn, period):
        raise PeriodClosedError(f"period {period} is closed")

    if row["recognized"]:
        return {
            "contract_id": contract_id,
            "period": period,
            "amount_cents": int(row["amount_cents"]),
            "recognized_cents": int(row["recognized_cents"]),
            "already_recognized": True,
        }

    earlier = conn.execute(
        "SELECT COUNT(*) AS total FROM revenue_schedule "
        "WHERE contract_id = ? AND period < ? AND recognized = 0",
        (contract_id, period),
    ).fetchone()
    if int(earlier["total"]):
        raise ValidationError(
            f"period {period} cannot be recognized before earlier periods"
        )

    amount = int(row["amount_cents"])
    with transaction(conn):
        if amount:
            ledger.post_entry(
                conn,
                entry_key=f"revenue:{contract_id}:{period}",
                contract_id=contract_id,
                period=period,
                kind="revenue_recognition",
                memo=f"recognize {period} contract revenue",
                lines=[
                    (CONTRACT_LIABILITY, amount, 0),
                    (REVENUE, 0, amount),
                ],
            )
        conn.execute(
            "UPDATE revenue_schedule SET recognized = 1, recognized_cents = ? "
            "WHERE contract_id = ? AND period = ?",
            (amount, contract_id, period),
        )
        record_audit(
            conn,
            "revenue_recognized",
            contract_id=contract_id,
            payload={"period": period, "amount_cents": amount},
        )
    return {
        "contract_id": contract_id,
        "period": period,
        "amount_cents": amount,
        "recognized_cents": amount,
        "already_recognized": False,
    }


def next_unrecognized_period(
    conn: sqlite3.Connection, contract_id: str
) -> str | None:
    row = conn.execute(
        "SELECT period FROM revenue_schedule "
        "WHERE contract_id = ? AND recognized = 0 ORDER BY period LIMIT 1",
        (contract_id,),
    ).fetchone()
    return None if row is None else row["period"]


def schedule_with_totals(conn: sqlite3.Connection, contract_id: str) -> dict:
    rows = get_schedule(conn, contract_id)
    return {
        "contract_id": contract_id,
        "schedule": rows,
        "amount_total_cents": sum(int(row["amount_cents"]) for row in rows),
        "recognized_total_cents": sum(int(row["recognized_cents"]) for row in rows),
    }
