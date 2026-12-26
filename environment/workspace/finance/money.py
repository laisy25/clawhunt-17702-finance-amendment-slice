"""Integer-cent money helpers.

All amounts in this slice are non-negative integer CNY cents. Never use
floating point for money. Monthly allocation puts the division remainder in the
last month so the schedule always sums exactly to the amount being allocated.
"""

from __future__ import annotations

from .errors import ValidationError


def require_cents(value, *, field: str = "amount", allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer number of cents")
    if value < 0:
        raise ValidationError(f"{field} must not be negative")
    if value == 0 and not allow_zero:
        raise ValidationError(f"{field} must be positive")
    return value


def allocate(total_cents: int, periods: list[str]) -> dict[str, int]:
    """Split ``total_cents`` evenly over ``periods``.

    The quotient goes to every period and the remainder goes to the last
    period. The result sums back to ``total_cents`` exactly.
    """

    require_cents(total_cents, field="total_cents", allow_zero=True)
    if not periods:
        raise ValidationError("at least one period is required")
    base, remainder = divmod(total_cents, len(periods))
    amounts = {period: base for period in periods}
    amounts[periods[-1]] = base + remainder
    return amounts


def format_cents(value: int) -> str:
    sign = "-" if value < 0 else ""
    whole, fraction = divmod(abs(value), 100)
    return f"{sign}{whole}.{fraction:02d}"
