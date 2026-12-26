"""Period and date helpers.

The system works at monthly granularity. A period is the string ``YYYY-MM``.
Months are ordered lexicographically when zero-padded, but the helpers below
convert to an integer index so comparisons stay obvious.
"""

from __future__ import annotations

import re
from datetime import date

from .errors import ValidationError

_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_period(value: str) -> tuple[int, int]:
    if not isinstance(value, str) or not _PERIOD_RE.match(value):
        raise ValidationError(f"invalid period {value!r}; expected YYYY-MM")
    year, month = int(value[:4]), int(value[5:])
    if year < 1900 or year > 9999 or not 1 <= month <= 12:
        raise ValidationError(f"invalid period {value!r}")
    return year, month


def format_period(year: int, month: int) -> str:
    if not 1 <= month <= 12:
        raise ValidationError(f"invalid month {month}")
    return f"{year:04d}-{month:02d}"


def next_period(period: str) -> str:
    year, month = parse_period(period)
    if month == 12:
        return format_period(year + 1, 1)
    return format_period(year, month + 1)


def period_index(period: str) -> int:
    year, month = parse_period(period)
    return year * 12 + month


def period_range(start_period: str, end_period: str) -> list[str]:
    if period_index(end_period) < period_index(start_period):
        raise ValidationError(
            f"end period {end_period} is before start period {start_period}"
        )
    periods: list[str] = []
    current = start_period
    while period_index(current) <= period_index(end_period):
        periods.append(current)
        current = next_period(current)
    return periods


def first_open_period(start_period: str, closed_periods: set[str]) -> str:
    current = start_period
    while current in closed_periods:
        current = next_period(current)
    return current


def date_to_period(value: str) -> str:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise ValidationError(f"invalid date {value!r}; expected YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"invalid date {value!r}") from exc
    return f"{parsed.year:04d}-{parsed.month:02d}"


def period_start_date(period: str) -> str:
    year, month = parse_period(period)
    return f"{year:04d}-{month:02d}-01"
