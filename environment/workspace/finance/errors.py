"""Domain exceptions for the finance middle-platform vertical slice."""

from __future__ import annotations


class FinanceError(Exception):
    """Base class for all finance-domain errors."""


class ValidationError(FinanceError):
    """Raised when input violates a domain invariant."""


class NotFoundError(FinanceError):
    """Raised when a contract or period cannot be found."""


class PeriodClosedError(FinanceError):
    """Raised when a closed period would be changed or posted into."""


class PeriodCloseBlockedError(FinanceError):
    """Raised when a period still has unrecognized contract revenue."""


class IdempotencyConflict(FinanceError):
    """Raised when one idempotency key is reused for a different request."""
