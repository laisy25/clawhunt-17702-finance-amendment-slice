"""Compact finance middle-platform vertical slice.

Modules:
  contracts  - contract lifecycle and (to be implemented) amendments
  revenue    - monthly revenue schedule and recognition
  closing    - month-end close
  ledger     - append-only double-entry journal
  reports    - deferred-revenue and reconciliation reports
"""

from . import closing, contracts, ledger, money, periods, reports, revenue, store
from .errors import (
    FinanceError,
    IdempotencyConflict,
    NotFoundError,
    PeriodCloseBlockedError,
    PeriodClosedError,
    ValidationError,
)

__all__ = [
    "FinanceError",
    "IdempotencyConflict",
    "NotFoundError",
    "PeriodCloseBlockedError",
    "PeriodClosedError",
    "ValidationError",
    "closing",
    "contracts",
    "ledger",
    "money",
    "periods",
    "reports",
    "revenue",
    "store",
]
