from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from finance import closing, contracts, ledger, reports, revenue, store
from finance.errors import (
    IdempotencyConflict,
    NotFoundError,
    PeriodClosedError,
    ValidationError,
)
from finance.ledger import CONTRACT_LIABILITY, RECEIVABLE, REVENUE


class AmendmentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.conn = store.connect(Path(self._tmp.name) / "finance.db")
        self.addCleanup(self.conn.close)

    def create(self, contract_id="C-1", start="2026-01", end="2026-03", total=90000):
        return contracts.create_contract(
            self.conn,
            contract_id=contract_id,
            customer_id="CUST-1",
            start_period=start,
            end_period=end,
            total_cents=total,
        )

    def amounts(self, contract_id="C-1"):
        return {
            row["period"]: row["amount_cents"]
            for row in contracts.get_schedule(self.conn, contract_id)
        }

    def test_price_increase_effective_next_period(self):
        self.create()
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        amendment = contracts.amend_contract(
            self.conn,
            "C-1",
            "2026-03",
            "2026-03",
            120000,
            "scope increase",
            "sales-ops",
        )
        self.assertEqual(amendment["catch_up_cents"], 0)
        self.assertEqual(self.amounts()["2026-03"], 60000)

        revenue.recognize_period(self.conn, "C-1", "2026-03")
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 120000)
        self.assertEqual(summary["deferred_cents"], 0)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])
        balances = ledger.balances(self.conn)
        self.assertEqual(balances[RECEIVABLE], 120000)
        self.assertEqual(balances[CONTRACT_LIABILITY], 0)
        self.assertEqual(balances[REVENUE], -120000)

    def test_term_extension_reallocates_the_remaining_amount(self):
        self.create(end="2026-02", total=90000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-04", 90000, "extend", "sales-ops"
        )
        self.assertEqual(
            self.amounts(),
            {
                "2026-01": 45000,
                "2026-02": 15000,
                "2026-03": 15000,
                "2026-04": 15000,
            },
        )
        for period in ("2026-02", "2026-03", "2026-04"):
            revenue.recognize_period(self.conn, "C-1", period)
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 90000)
        self.assertEqual(summary["deferred_cents"], 0)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])

    def test_price_reduction_posts_negative_catch_up_in_open_period(self):
        self.create(end="2026-06", total=120000)
        for period in ("2026-01", "2026-02", "2026-03"):
            revenue.recognize_period(self.conn, "C-1", period)
        amendment = contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-06", 96000, "discount", "sales-ops"
        )
        self.assertEqual(amendment["catch_up_cents"], -9600)
        self.assertEqual(self.amounts()["2026-02"], 15200)
        self.assertEqual(self.amounts()["2026-03"], 15200)
        self.assertEqual(self.amounts()["2026-06"], 15200)

        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 50400)
        self.assertEqual(summary["deferred_cents"], 45600)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])
        balances = ledger.balances(self.conn)
        self.assertEqual(balances[RECEIVABLE], 96000)
        self.assertEqual(balances[CONTRACT_LIABILITY], -45600)
        self.assertEqual(balances[REVENUE], -50400)

    def test_new_price_below_recognized_before_effective_is_rejected(self):
        self.create(end="2026-06", total=120000)
        for period in ("2026-01", "2026-02", "2026-03"):
            revenue.recognize_period(self.conn, "C-1", period)
        count = len(contracts.list_amendments(self.conn))
        with self.assertRaises(ValidationError):
            contracts.amend_contract(
                self.conn, "C-1", "2026-04", "2026-06", 59999, "too low", "sales-ops"
            )
        self.assertEqual(len(contracts.list_amendments(self.conn)), count)

    def test_closed_period_cannot_be_changed_by_an_amendment(self):
        self.create(end="2026-06", total=120000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        closing.close_period(self.conn, "2026-01", "controller")
        with self.assertRaises(PeriodClosedError):
            contracts.amend_contract(
                self.conn, "C-1", "2026-01", "2026-06", 132000, "raise", "sales-ops"
            )
        self.assertEqual(
            len(contracts.list_amendments(self.conn)),
            0,
        )

    def test_closed_period_outside_the_effective_window_is_untouched(self):
        self.create(end="2026-06", total=120000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        closing.close_period(self.conn, "2026-01", "controller")
        amendment = contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-06", 132000, "raise", "sales-ops"
        )
        self.assertEqual(amendment["catch_up_cents"], 2400)
        self.assertEqual(self.amounts()["2026-01"], 20000)
        self.assertEqual(self.amounts()["2026-02"], 22400)
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 42400)
        self.assertEqual(summary["deferred_cents"], 89600)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])

    def test_shortening_the_term_removes_stale_schedule_rows(self):
        self.create(end="2026-04", total=80000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-03", 60000, "shorten", "sales-ops"
        )
        self.assertEqual(
            self.amounts(),
            {"2026-01": 20000, "2026-02": 20000, "2026-03": 20000},
        )
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        revenue.recognize_period(self.conn, "C-1", "2026-03")
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 60000)
        self.assertEqual(summary["deferred_cents"], 0)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])

    def test_amendment_is_idempotent_and_conflicting_reuse_is_rejected(self):
        self.create(end="2026-03", total=90000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        first = contracts.amend_contract(
            self.conn,
            "C-1",
            "2026-02",
            "2026-03",
            100000,
            "raise",
            "sales-ops",
            idempotency_key="amend-key-1",
        )
        entry_count = len(ledger.entries(self.conn, "C-1"))
        second = contracts.amend_contract(
            self.conn,
            "C-1",
            "2026-02",
            "2026-03",
            100000,
            "raise",
            "sales-ops",
            idempotency_key="amend-key-1",
        )
        self.assertEqual(first["amendment_id"], second["amendment_id"])
        self.assertEqual(len(ledger.entries(self.conn, "C-1")), entry_count)
        self.assertEqual(len(contracts.list_amendments(self.conn)), 1)

        with self.assertRaises(IdempotencyConflict):
            contracts.amend_contract(
                self.conn,
                "C-1",
                "2026-02",
                "2026-03",
                110000,
                "raise more",
                "sales-ops",
                idempotency_key="amend-key-1",
            )
        self.assertEqual(len(contracts.list_amendments(self.conn)), 1)

    def test_two_sequential_amendments_rebuild_the_schedule(self):
        self.create(end="2026-04", total=80000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-04", 90000, "first", "sales-ops"
        )
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        contracts.amend_contract(
            self.conn, "C-1", "2026-03", "2026-05", 110000, "second", "sales-ops"
        )
        self.assertEqual(
            self.amounts(),
            {
                "2026-01": 20000,
                "2026-02": 23333,
                "2026-03": 22222,
                "2026-04": 22222,
                "2026-05": 22223,
            },
        )
        for period in ("2026-03", "2026-04", "2026-05"):
            revenue.recognize_period(self.conn, "C-1", period)
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 110000)
        self.assertEqual(summary["deferred_cents"], 0)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])

    def test_rounding_remainder_is_put_in_the_last_remaining_period(self):
        self.create(end="2026-03", total=10000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        amendment = contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-04", 10000, "extend", "sales-ops"
        )
        self.assertEqual(amendment["catch_up_cents"], -1111)
        self.assertEqual(
            self.amounts(),
            {
                "2026-01": 3333,
                "2026-02": 2222,
                "2026-03": 2222,
                "2026-04": 2223,
            },
        )
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 5555)
        self.assertEqual(summary["deferred_cents"], 4445)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])

    def test_invalid_amendment_inputs_are_rejected(self):
        self.create(end="2026-03", total=90000)
        for period in ("2026-01", "2026-02", "2026-03"):
            revenue.recognize_period(self.conn, "C-1", period)

        with self.assertRaises(ValidationError):
            contracts.amend_contract(
                self.conn, "C-1", "2025-12", "2026-03", 90000, "too early", "ops"
            )
        with self.assertRaises(ValidationError):
            contracts.amend_contract(
                self.conn, "C-1", "2026-03", "2026-02", 90000, "bad end", "ops"
            )
        with self.assertRaises(ValidationError):
            contracts.amend_contract(
                self.conn, "C-1", "2026-02", "2026-02", 90000, "too short", "ops"
            )
        with self.assertRaises(ValidationError):
            contracts.amend_contract(
                self.conn, "C-1", "2026-03", "2026-03", 59999, "too low", "ops"
            )
        with self.assertRaises(NotFoundError):
            contracts.amend_contract(
                self.conn, "C-404", "2026-03", "2026-03", 90000, "missing", "ops"
            )
        self.assertEqual(len(contracts.list_amendments(self.conn)), 0)

    def test_amendment_after_period_close_and_close_again(self):
        self.create(end="2026-02", total=40000)
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        closing.close_period(self.conn, "2026-01", "controller")
        contracts.amend_contract(
            self.conn, "C-1", "2026-02", "2026-03", 60000, "extend", "sales-ops"
        )
        revenue.recognize_period(self.conn, "C-1", "2026-02")
        closing.close_period(self.conn, "2026-02", "controller")
        revenue.recognize_period(self.conn, "C-1", "2026-03")
        closing.close_period(self.conn, "2026-03", "controller")
        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 60000)
        self.assertEqual(summary["deferred_cents"], 0)
        self.assertTrue(reports.check_invariants(self.conn)["ok"])


if __name__ == "__main__":
    unittest.main()
