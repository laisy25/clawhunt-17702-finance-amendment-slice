"""Contract lifecycle, including the reference contract-amendment implementation."""

from __future__ import annotations

import sqlite3

from . import ledger
from .errors import (
    IdempotencyConflict,
    NotFoundError,
    PeriodClosedError,
    ValidationError,
)
from .ledger import CONTRACT_LIABILITY, RECEIVABLE, REVENUE
from .money import allocate, require_cents
from .periods import (
    first_open_period,
    parse_period,
    period_index,
    period_range,
)
from .store import digest, next_sequence, record_audit, transaction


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
    rows = conn.execute("SELECT * FROM contracts ORDER BY created_seq").fetchall()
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
        rows = conn.execute("SELECT * FROM amendments ORDER BY created_seq").fetchall()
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


def _closed_periods(conn: sqlite3.Connection) -> set[str]:
    return {
        row["period"] for row in conn.execute("SELECT period FROM period_closures")
    }


def _recognized_through(rows: list[dict]) -> str | None:
    periods = [row["period"] for row in rows if row["recognized"]]
    if not periods:
        return None
    return max(periods, key=period_index)


def _request_hash(
    contract_id: str,
    effective_period: str,
    new_end_period: str,
    new_total_cents: int,
    reason: str,
    actor: str,
) -> str:
    return digest(
        {
            "contract_id": contract_id,
            "effective_period": effective_period,
            "new_end_period": new_end_period,
            "new_total_cents": new_total_cents,
            "reason": reason,
            "actor": actor,
        }
    )


def _existing_idempotent_response(
    conn: sqlite3.Connection, idempotency_key: str, request_hash: str
) -> dict | None:
    row = conn.execute(
        "SELECT * FROM idempotency_keys WHERE idempotency_key = ?",
        (idempotency_key,),
    ).fetchone()
    if row is None:
        return None
    if row["request_hash"] != request_hash:
        raise IdempotencyConflict(
            f"idempotency key {idempotency_key!r} was used for a different request"
        )
    return get_amendment(conn, row["response_id"])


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
    """Apply a prospective contract amendment with a cumulative catch-up.

    Periods before ``effective_period`` are frozen. The remaining transaction
    price (``new_total_cents`` minus revenue recognized before the effective
    period) is allocated evenly over ``effective_period..new_end_period`` with
    the division remainder in the last period. Recognized periods inside that
    window are restated and the difference is posted as one cumulative
    catch-up into the first open period at or after ``effective_period``.

    Closed periods are never changed. An amendment that would change a closed
    period is rejected; a closed period entirely before the effective window is
    left untouched.
    """

    parse_period(effective_period)
    parse_period(new_end_period)
    require_cents(new_total_cents, field="new_total_cents")
    if not reason or not reason.strip():
        raise ValidationError("reason is required")
    if not actor or not actor.strip():
        raise ValidationError("actor is required")

    request_hash = _request_hash(
        contract_id,
        effective_period,
        new_end_period,
        new_total_cents,
        reason,
        actor,
    )
    if idempotency_key:
        existing = _existing_idempotent_response(conn, idempotency_key, request_hash)
        if existing is not None:
            return existing

    contract = get_contract(conn, contract_id)
    if contract["status"] != "active":
        raise ValidationError(f"contract {contract_id!r} is not active")
    if period_index(effective_period) < period_index(contract["start_period"]):
        raise ValidationError(
            f"effective period {effective_period} is before contract start"
        )
    if period_index(new_end_period) < period_index(effective_period):
        raise ValidationError(
            f"new end period {new_end_period} is before effective period {effective_period}"
        )

    with transaction(conn):
        if idempotency_key:
            existing = _existing_idempotent_response(
                conn, idempotency_key, request_hash
            )
            if existing is not None:
                return existing

        contract = get_contract(conn, contract_id)
        rows = get_schedule(conn, contract_id)
        by_period = {row["period"]: row for row in rows}
        closed = _closed_periods(conn)

        recognized_through = _recognized_through(rows)
        if recognized_through is not None and period_index(new_end_period) < period_index(
            recognized_through
        ):
            raise ValidationError(
                f"new end period {new_end_period} is before recognized period {recognized_through}"
            )

        recognized_before = sum(
            int(row["recognized_cents"])
            for row in rows
            if period_index(row["period"]) < period_index(effective_period)
        )
        if new_total_cents < recognized_before:
            raise ValidationError(
                "new total price cannot be below revenue already recognized before "
                "the effective period"
            )

        new_periods = period_range(effective_period, new_end_period)
        amounts = allocate(new_total_cents - recognized_before, new_periods)

        affected = set(amounts) | {
            row["period"]
            for row in rows
            if period_index(row["period"]) >= period_index(effective_period)
        }
        for period in sorted(affected, key=period_index):
            if period not in closed:
                continue
            old_amount = int(by_period[period]["amount_cents"]) if period in by_period else 0
            new_amount = int(amounts.get(period, 0))
            if new_amount != old_amount:
                raise PeriodClosedError(
                    f"amendment would change closed period {period}"
                )

        catch_up = 0
        for row in rows:
            if row["recognized"] and period_index(row["period"]) >= period_index(
                effective_period
            ):
                catch_up += int(amounts.get(row["period"], 0)) - int(
                    row["recognized_cents"]
                )

        amendment_id = f"AMD-{contract_id}-{next_sequence(conn, 'amendments'):04d}"
        old_total = int(contract["total_cents"])
        old_end = contract["end_period"]

        conn.execute(
            "INSERT INTO amendments(amendment_id, contract_id, effective_period, "
            "new_end_period, old_total_cents, new_total_cents, old_end_period, "
            "catch_up_cents, reason, actor, idempotency_key, created_seq) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                amendment_id,
                contract_id,
                effective_period,
                new_end_period,
                old_total,
                new_total_cents,
                old_end,
                catch_up,
                reason,
                actor,
                idempotency_key,
                next_sequence(conn, "amendments"),
            ),
        )
        if idempotency_key:
            conn.execute(
                "INSERT INTO idempotency_keys(idempotency_key, request_hash, "
                "response_kind, response_id) VALUES (?, ?, 'amendment', ?)",
                (idempotency_key, request_hash, amendment_id),
            )

        for period in sorted(by_period, key=period_index):
            if period_index(period) < period_index(effective_period):
                continue
            if period not in amounts:
                conn.execute(
                    "DELETE FROM revenue_schedule WHERE contract_id = ? AND period = ?",
                    (contract_id, period),
                )

        for period in new_periods:
            amount = int(amounts[period])
            existing_row = by_period.get(period)
            if existing_row is None:
                conn.execute(
                    "INSERT INTO revenue_schedule(contract_id, period, amount_cents, "
                    "recognized_cents, recognized) VALUES (?, ?, ?, 0, 0)",
                    (contract_id, period, amount),
                )
            else:
                recognized = int(existing_row["recognized"])
                conn.execute(
                    "UPDATE revenue_schedule SET amount_cents = ?, recognized_cents = ? "
                    "WHERE contract_id = ? AND period = ?",
                    (amount, amount if recognized else 0, contract_id, period),
                )

        conn.execute(
            "UPDATE contracts SET total_cents = ?, end_period = ? WHERE contract_id = ?",
            (new_total_cents, new_end_period, contract_id),
        )

        posting_period = first_open_period(effective_period, closed)
        value_delta = new_total_cents - old_total
        if value_delta:
            if value_delta > 0:
                value_lines = [
                    (RECEIVABLE, value_delta, 0),
                    (CONTRACT_LIABILITY, 0, value_delta),
                ]
            else:
                value_lines = [
                    (CONTRACT_LIABILITY, -value_delta, 0),
                    (RECEIVABLE, 0, -value_delta),
                ]
            ledger.post_entry(
                conn,
                entry_key=f"amendment:{amendment_id}:value",
                contract_id=contract_id,
                period=posting_period,
                kind="contract_value_adjustment",
                memo=f"amendment {amendment_id} contract value adjustment",
                lines=value_lines,
            )

        if catch_up:
            if catch_up > 0:
                catch_up_lines = [
                    (CONTRACT_LIABILITY, catch_up, 0),
                    (REVENUE, 0, catch_up),
                ]
            else:
                catch_up_lines = [
                    (REVENUE, -catch_up, 0),
                    (CONTRACT_LIABILITY, 0, -catch_up),
                ]
            ledger.post_entry(
                conn,
                entry_key=f"amendment:{amendment_id}:catchup",
                contract_id=contract_id,
                period=posting_period,
                kind="revenue_catch_up",
                memo=f"amendment {amendment_id} cumulative revenue catch-up",
                lines=catch_up_lines,
            )

        record_audit(
            conn,
            "contract_amended",
            contract_id=contract_id,
            amendment_id=amendment_id,
            payload={
                "effective_period": effective_period,
                "new_end_period": new_end_period,
                "old_total_cents": old_total,
                "new_total_cents": new_total_cents,
                "catch_up_cents": catch_up,
                "posting_period": posting_period,
            },
        )

    return get_amendment(conn, amendment_id)


__all__ = [
    "amend_contract",
    "create_contract",
    "get_amendment",
    "get_contract",
    "get_schedule",
    "list_amendments",
    "list_contracts",
]
