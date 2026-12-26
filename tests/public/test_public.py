from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from finance import closing, contracts, ledger, reports, revenue, store
from finance.errors import PeriodCloseBlockedError, PeriodClosedError, ValidationError
from finance.ledger import CONTRACT_LIABILITY, RECEIVABLE, REVENUE


class FinancePublicTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = Path(self._tmp.name) / "finance.db"
        self.conn = store.connect(self.db)
        self.addCleanup(self.conn.close)

    def make_contract(self, total_cents=90000, end_period="2026-03"):
        return contracts.create_contract(
            self.conn,
            contract_id="C-1",
            customer_id="CUST-1",
            start_period="2026-01",
            end_period=end_period,
            total_cents=total_cents,
        )

    def test_create_contract_builds_equal_schedule_and_initial_entry(self):
        self.make_contract()
        schedule = contracts.get_schedule(self.conn, "C-1")
        self.assertEqual([row["amount_cents"] for row in schedule], [30000, 30000, 30000])
        self.assertEqual(contracts.get_contract(self.conn, "C-1")["total_cents"], 90000)

        balances = ledger.balances(self.conn)
        self.assertEqual(balances[RECEIVABLE], 90000)
        self.assertEqual(balances[CONTRACT_LIABILITY], -90000)
        self.assertEqual(balances[REVENUE], 0)

    def test_recognition_updates_schedule_and_ledger(self):
        self.make_contract()
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        revenue.recognize_period(self.conn, "C-1", "2026-02")

        summary = reports.contract_summary(self.conn, "C-1")
        self.assertEqual(summary["recognized_cents"], 60000)
        self.assertEqual(summary["deferred_cents"], 30000)

        balances = ledger.balances(self.conn)
        self.assertEqual(balances[REVENUE], -60000)
        self.assertEqual(balances[CONTRACT_LIABILITY], -30000)

    def test_recognition_is_sequential_and_idempotent(self):
        self.make_contract()
        with self.assertRaises(ValidationError):
            revenue.recognize_period(self.conn, "C-1", "2026-02")
        first = revenue.recognize_period(self.conn, "C-1", "2026-01")
        second = revenue.recognize_period(self.conn, "C-1", "2026-01")
        self.assertFalse(first["already_recognized"])
        self.assertTrue(second["already_recognized"])
        entries = [
            entry
            for entry in ledger.entries(self.conn, "C-1")
            if entry["kind"] == "revenue_recognition"
        ]
        self.assertEqual(len(entries), 1)

    def test_close_blocks_unrecognized_revenue_and_blocks_later_recognition(self):
        self.make_contract()
        with self.assertRaises(PeriodCloseBlockedError):
            closing.close_period(self.conn, "2026-01", "controller")
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        closing.close_period(self.conn, "2026-01", "controller")
        self.assertTrue(closing.is_closed(self.conn, "2026-01"))
        with self.assertRaises(PeriodClosedError):
            revenue.recognize_period(self.conn, "C-1", "2026-01")

    def test_rounding_remainder_goes_to_last_period(self):
        self.make_contract(total_cents=10000, end_period="2026-03")
        schedule = contracts.get_schedule(self.conn, "C-1")
        self.assertEqual([row["amount_cents"] for row in schedule], [3333, 3333, 3334])
        self.assertEqual(sum(row["amount_cents"] for row in schedule), 10000)

    def test_global_report_is_consistent(self):
        self.make_contract()
        revenue.recognize_period(self.conn, "C-1", "2026-01")
        report = reports.global_report(self.conn)
        self.assertTrue(report["invariants"]["ok"])
        for check in report["invariants"]["checks"].values():
            self.assertTrue(check)


if __name__ == "__main__":
    unittest.main()
