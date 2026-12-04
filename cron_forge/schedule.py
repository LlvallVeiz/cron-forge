"""Matching and next-fire computation for parsed crontab expressions.

Day matching follows Vixie cron exactly.  Let ``dom_match`` be "the
day-of-month is in the day-of-month set" and ``dow_match`` be "the
day-of-week is in the day-of-week set".  If either field carries the
star flag (its text starts with ``*``), the day matches when both
match (AND).  If neither field has the star flag -- both are
restricted -- the day matches when either matches (OR).  That is why
``0 0 13 * 5`` fires on the 13th *and* on every Friday, while
``0 0 */1 * 5`` (star flag set) fires only on Fridays.

Next-fire search jumps field by field (month, then day, then hour,
then minute) instead of stepping minute by minute, so sparse
schedules such as February 29 are found in a few hundred iterations.
The search is bounded to 8 years; expressions that can never fire
(such as ``0 0 31 2 *``, February 31) raise :class:`NoFireError`.

Datetimes are treated as naive local wall-clock times.  Matching
uses the minute fields only; seconds/microseconds never affect
matching, and results are minute-aligned (second=0, microsecond=0).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .parser import CronExpr, NoFireError

__all__ = ["matches", "next_after", "next_n", "fires_between", "SEARCH_YEARS"]

SEARCH_YEARS = 8
_MAX_ITERATIONS = 500_000
_ONE_MINUTE = timedelta(minutes=1)
_ONE_DAY = timedelta(days=1)


def _require_datetime(dt, name: str) -> None:
    if not isinstance(dt, datetime):
        raise TypeError(f"{name} must be a datetime, got {type(dt).__name__}")


def _cron_dow(dt: datetime) -> int:
    """Cron day-of-week (0=Sunday..6=Saturday) for a datetime."""
    return (dt.weekday() + 1) % 7


def _day_matches(expr: CronExpr, dt: datetime) -> bool:
    dom_match = dt.day in expr.doms
    dow_match = _cron_dow(dt) in expr.dows
    if expr.dom_star or expr.dow_star:
        return dom_match and dow_match
    return dom_match or dow_match


def matches(expr: CronExpr, dt: datetime) -> bool:
    """Return True if ``dt`` matches ``expr`` at minute granularity."""
    _require_datetime(dt, "dt")
    return (
        dt.minute in expr.minutes
        and dt.hour in expr.hours
        and dt.month in expr.months
        and _day_matches(expr, dt)
    )


def _add_years(dt: datetime, years: int) -> datetime:
    try:
        return dt.replace(year=dt.year + years)
    except ValueError:  # Feb 29 landing in a non-leap year
        return dt.replace(year=dt.year + years, day=28)


def _next_month_start(dt: datetime) -> datetime:
    if dt.month == 12:
        return dt.replace(year=dt.year + 1, month=1, day=1,
                          hour=0, minute=0, second=0, microsecond=0)
    return dt.replace(month=dt.month + 1, day=1,
                      hour=0, minute=0, second=0, microsecond=0)


def _next_day_start(dt: datetime) -> datetime:
    return (dt + _ONE_DAY).replace(hour=0, minute=0, second=0, microsecond=0)


def _first_greater(sorted_values, current: int):
    for value in sorted_values:
        if value > current:
            return value
    return None


def next_after(expr: CronExpr, dt: datetime, inclusive: bool = False) -> datetime:
    """Return the next fire time of ``expr`` after ``dt``.

    The result is strictly greater than ``dt``, unless
    ``inclusive=True`` and ``dt`` is itself a minute-aligned fire
    time, in which case ``dt`` (normalized) is returned.  A ``dt``
    with non-zero seconds/microseconds always advances past its own
    minute, because that minute's fire instant (second=0) is already
    in the past.  Raises :class:`NoFireError` when no fire time
    exists within 8 years after ``dt``.
    """
    _require_datetime(dt, "dt")
    candidate = dt.replace(second=0, microsecond=0)
    if dt.second or dt.microsecond or not inclusive:
        candidate += _ONE_MINUTE
    deadline = _add_years(candidate, SEARCH_YEARS)

    for _ in range(_MAX_ITERATIONS):
        if candidate > deadline:
            break
        if candidate.month not in expr.months:
            candidate = _next_month_start(candidate)
            continue
        if not _day_matches(expr, candidate):
            candidate = _next_day_start(candidate)
            continue
        if candidate.hour not in expr.hours:
            nxt = _first_greater(expr._hours_sorted, candidate.hour)
            candidate = (
                candidate.replace(hour=nxt, minute=0)
                if nxt is not None
                else _next_day_start(candidate)
            )
            continue
        if candidate.minute not in expr.minutes:
            nxt = _first_greater(expr._minutes_sorted, candidate.minute)
            candidate = (
                candidate.replace(minute=nxt)
                if nxt is not None
                else candidate.replace(minute=0) + timedelta(hours=1)
            )
            continue
        return candidate
    raise NoFireError(
        f"no fire time within {SEARCH_YEARS} years for expression "
        f"{expr.expression!r} after {dt.isoformat(sep=' ')}"
    )


def next_n(expr: CronExpr, dt: datetime, n: int, inclusive: bool = False) -> list:
    """Return the next ``n`` fire times after ``dt``, ascending."""
    _require_datetime(dt, "dt")
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError(f"n must be a non-negative integer, got {n!r}")
    results = []
    current = dt
    first_inclusive = inclusive
    for _ in range(n):
        current = next_after(expr, current, inclusive=first_inclusive)
        results.append(current)
        first_inclusive = False
    return results


def fires_between(expr: CronExpr, start: datetime, end: datetime) -> list:
    """Return every fire time ``t`` with ``start <= t <= end``.

    Both ends are inclusive.  An empty or reversed window yields an
    empty list, as does a window in which the expression never fires
    (including expressions that can never fire at all).
    """
    _require_datetime(start, "start")
    _require_datetime(end, "end")
    if end < start:
        return []
    try:
        current = next_after(expr, start, inclusive=True)
    except NoFireError:
        return []
    results = []
    while current <= end:
        results.append(current)
        try:
            current = next_after(expr, current, inclusive=False)
        except NoFireError:
            break
    return results
