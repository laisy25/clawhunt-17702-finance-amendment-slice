"""Read-only reports and cross-module reconciliation checks."""

from __future__ import annotations

import sqlite3

from . import ledger
from .contracts import get_contract, get_schedule, list_contracts
from .ledger import CONTRACT_LIABILITY, RECEIVABLE, REVENUE


def contract_summary(conn: sqlite3.Connection, contract_id: str) -> dict:
    contract = get_contract(conn, contract_id)
    schedule = get_schedule(conn, contract_id)
    recognized = sum(int(row["recognized_cents"]) for row in schedule)
    total = int(contract["total_cents"])
    return {
        "contract_id": contract_id,
        "customer_id": contract["customer_id"],
        "start_period": contract["start_period"],
        "end_period": contract["end_period"],
        "total_cents": total,
        "recognized_cents": recognized,
        "deferred_cents": total - recognized,
        "schedule": schedule,
    }


def deferred_revenue_report(conn: sqlite3.Connection) -> list[dict]:
    return [
        {
            "contract_id": contract["contract_id"],
            "customer_id": contract["customer_id"],
            "total_cents": int(contract["total_cents"]),
            "recognized_cents": contract_summary(conn, contract["contract_id"])[
                "recognized_cents"
            ],
            "deferred_cents": contract_summary(conn, contract["contract_id"])[
                "deferred_cents"
            ],
        }
        for contract in list_contracts(conn)
    ]


def ledger_summary(conn: sqlite3.Connection) -> dict:
    balances = ledger.balances(conn)
    trial = ledger.trial_balance(conn)
    return {
        "account_balances_cents": balances,
        "trial_balance": trial,
        "balanced": trial["debit_cents"] == trial["credit_cents"],
    }


def check_invariants(conn: sqlite3.Connection) -> dict:
    contracts = list_contracts(conn)
    accounts = ledger.balances(conn)
    trial = ledger.trial_balance(conn)
    total_contract = sum(int(row["total_cents"]) for row in contracts)
    total_recognized = 0
    total_deferred = 0
    schedule_ok = True
    recognized_ok = True

    for contract in contracts:
        schedule = get_schedule(conn, contract["contract_id"])
        schedule_sum = sum(int(row["amount_cents"]) for row in schedule)
        recognized = sum(int(row["recognized_cents"]) for row in schedule)
        if schedule_sum != int(contract["total_cents"]):
            schedule_ok = False
        if recognized > int(contract["total_cents"]):
            recognized_ok = False
        total_recognized += recognized
        total_deferred += int(contract["total_cents"]) - recognized

    checks = {
        "trial_balance_balanced": trial["debit_cents"] == trial["credit_cents"],
        "schedule_sums_to_contract": schedule_ok,
        "recognized_not_above_price": recognized_ok,
        "receivable_matches_contracts": accounts[RECEIVABLE] == total_contract,
        "contract_liability_matches_deferred": (
            -accounts[CONTRACT_LIABILITY] == total_deferred
        ),
        "revenue_matches_recognized": -accounts[REVENUE] == total_recognized,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "total_contract_cents": total_contract,
        "total_recognized_cents": total_recognized,
        "total_deferred_cents": total_deferred,
        "account_balances_cents": accounts,
        "trial_balance": trial,
    }


def global_report(conn: sqlite3.Connection) -> dict:
    return {
        "contracts": [contract_summary(conn, row["contract_id"]) for row in list_contracts(conn)],
        "ledger": ledger_summary(conn),
        "invariants": check_invariants(conn),
    }
