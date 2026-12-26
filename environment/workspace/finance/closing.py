"""Month-end closing."""

from __future__ import annotations

import sqlite3

from .errors import PeriodCloseBlockedError, ValidationError
from .periods import parse_period
from .store import record_audit, transaction


def closed_periods(conn: sqlite3.Connection) -> set[str]:
    return {
        row["period"] for row in conn.execute("SELECT period FROM period_closures")
    }


def is_closed(conn: sqlite3.Connection, period: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM period_closures WHERE period = ?", (period,)
    ).fetchone()
    return row is not None


def close_period(conn: sqlite3.Connection, period: str, closed_by: str) -> dict:
    """Close a period once all active contracts have recognized its revenue.

    A period with unrecognized positive revenue cannot be closed. Closing the
    same period twice is idempotent.
    """

    parse_period(period)
    if not closed_by:
        raise ValidationError("closed_by is required")
    if is_closed(conn, period):
        return {"period": period, "already_closed": True}

    blocking = conn.execute(
        "SELECT rs.contract_id, rs.period, rs.amount_cents "
        "FROM revenue_schedule rs JOIN contracts c ON c.contract_id = rs.contract_id "
        "WHERE rs.period = ? AND rs.amount_cents > 0 AND rs.recognized = 0 "
        "AND c.status = 'active' "
        "ORDER BY rs.contract_id",
        (period,),
    ).fetchall()
    if blocking:
        names = ", ".join(row["contract_id"] for row in blocking)
        raise PeriodCloseBlockedError(
            f"cannot close {period}: unrecognized revenue for {names}"
        )

    with transaction(conn):
        conn.execute(
            "INSERT INTO period_closures(period, closed_by) VALUES (?, ?)",
            (period, closed_by),
        )
        record_audit(
            conn,
            "period_closed",
            payload={"period": period, "closed_by": closed_by},
        )
    return {"period": period, "already_closed": False}
