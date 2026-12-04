"""Human-readable descriptions of crontab expressions.

The description is built systematically from three parts:

* a time part -- "Every minute", "Every 15 minutes", "Every hour",
  "At 02:30", "At 09:00 and 17:00", "At minutes 0 and 30 past
  every hour", ...;
* a day part -- "every day", "on Monday", ", Monday through
  Friday", "on day 1 of the month", "on February 29", and, when
  both day fields are restricted, an explicit "or" (Vixie OR
  semantics) or "and" (star-flag AND semantics) joining the two;
* a month part -- "in January", "in January and July", ... when
  the month field is restricted.

The output is deterministic: the same expression always produces
the same string, which the test suite pins down for known cases.
"""

from __future__ import annotations

from .parser import DOW_FULL_NAMES, MONTH_FULL_NAMES, CronExpr

__all__ = ["describe"]

# Weekdays in Monday-first display order (cron numbers: 0=Sunday).
_DOW_DISPLAY_ORDER = (1, 2, 3, 4, 5, 6, 0)


def _format_list(items) -> str:
    items = list(items)
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _is_contiguous(sorted_values) -> bool:
    return sorted_values == list(
        range(sorted_values[0], sorted_values[-1] + 1)
    )


def _ap_step(sorted_values):
    """Constant step > 1 of an arithmetic progression, else None."""
    if len(sorted_values) < 3:
        return None
    step = sorted_values[1] - sorted_values[0]
    if step <= 1:
        return None
    if all(
        sorted_values[i + 1] - sorted_values[i] == step
        for i in range(len(sorted_values) - 1)
    ):
        return step
    return None


def _number_phrase(sorted_values) -> str:
    """Phrase for a set of numbers: "5", "0 and 30", "9 through 17",
    "0 through 50 in steps of 10", or an explicit list."""
    if len(sorted_values) == 1:
        return str(sorted_values[0])
    if _is_contiguous(sorted_values) and len(sorted_values) >= 3:
        return f"{sorted_values[0]} through {sorted_values[-1]}"
    step = _ap_step(sorted_values)
    if step is not None and len(sorted_values) >= 4:
        return (
            f"{sorted_values[0]} through {sorted_values[-1]} "
            f"in steps of {step}"
        )
    return _format_list(str(v) for v in sorted_values)


def _minute_step(minutes_sorted):
    """N if the minute set means "every N minutes", else None.

    The set must start at 0, be evenly spaced, and tile the hour
    (last + N >= 60), e.g. {0, 15, 30, 45} -> 15, {0, 30} -> 30.
    """
    if len(minutes_sorted) < 2 or minutes_sorted[0] != 0:
        return None
    step = minutes_sorted[1] - minutes_sorted[0]
    if step <= 1:
        return None
    if not all(
        minutes_sorted[i + 1] - minutes_sorted[i] == step
        for i in range(len(minutes_sorted) - 1)
    ):
        return None
    if minutes_sorted[-1] + step < 60:
        return None
    return step


def _time_phrase(expr: CronExpr) -> str:
    minutes = sorted(expr.minutes)
    hours = sorted(expr.hours)
    full_minutes = len(minutes) == 60
    full_hours = len(hours) == 24

    if full_minutes and full_hours:
        return "Every minute"
    if full_hours:
        step = _minute_step(minutes)
        if step is not None:
            return f"Every {step} minutes"
        if len(minutes) == 1:
            if minutes[0] == 0:
                return "Every hour"
            return f"Every hour at minute {minutes[0]}"
        return f"At minutes {_number_phrase(minutes)} past every hour"
    if full_minutes:
        if len(hours) == 1:
            return f"Every minute during hour {hours[0]}"
        return f"Every minute during hours {_number_phrase(hours)}"

    times = [(h, m) for h in hours for m in minutes]
    if len(times) <= 4:
        return "At " + _format_list(
            f"{h:02d}:{m:02d}" for h, m in times
        )
    if len(minutes) == 1:
        return f"At minute {minutes[0]} past hours {_number_phrase(hours)}"
    if len(hours) == 1:
        return f"At minutes {_number_phrase(minutes)} past hour {hours[0]}"
    return (
        f"At minutes {_number_phrase(minutes)} "
        f"past hours {_number_phrase(hours)}"
    )


def _dow_content(expr: CronExpr):
    """(weekday phrase, is_range) e.g. ("Monday through Friday", True)."""
    ordered = [d for d in _DOW_DISPLAY_ORDER if d in expr.dows]
    indices = [_DOW_DISPLAY_ORDER.index(d) for d in ordered]
    if len(ordered) >= 3 and _is_contiguous(indices):
        return (
            f"{DOW_FULL_NAMES[ordered[0]]} through "
            f"{DOW_FULL_NAMES[ordered[-1]]}",
            True,
        )
    return _format_list(DOW_FULL_NAMES[d] for d in ordered), False


def _dom_content(expr: CronExpr) -> str:
    doms = sorted(expr.doms)
    if len(doms) == 1:
        return f"day {doms[0]}"
    return f"days {_number_phrase(doms)}"


def _month_content(expr: CronExpr) -> str:
    months = sorted(expr.months)
    if _is_contiguous(months) and len(months) >= 3:
        return (
            f"{MONTH_FULL_NAMES[months[0]]} through "
            f"{MONTH_FULL_NAMES[months[-1]]}"
        )
    step = _ap_step(months)
    if step is not None and len(months) >= 4:
        return (
            f"{MONTH_FULL_NAMES[months[0]]} through "
            f"{MONTH_FULL_NAMES[months[-1]]} in steps of {step}"
        )
    return _format_list(MONTH_FULL_NAMES[m] for m in months)


def describe(expr: CronExpr) -> str:
    """Return a human-readable description of ``expr``."""
    time_phrase = _time_phrase(expr)
    # "every day" is redundant after Every-phrases and after
    # "... past every hour" phrases.
    daily_implied = time_phrase.startswith("Every") or time_phrase.endswith(
        "past every hour"
    )
    dom_full = expr.doms == frozenset(range(1, 32))
    dow_full = expr.dows == frozenset(range(7))
    month_full = expr.months == frozenset(range(1, 13))

    # Under Vixie OR semantics (neither day field has the star
    # flag), an always-true side makes every day match: e.g.
    # "0 0 1-31 * 5" fires daily, not just on Fridays.
    if not (expr.dom_star or expr.dow_star) and (dom_full or dow_full):
        dom_full = dow_full = True

    if dom_full and dow_full:
        if month_full:
            return time_phrase if daily_implied else f"{time_phrase} every day"
        months = _month_content(expr)
        if daily_implied:
            return f"{time_phrase} in {months}"
        return f"{time_phrase} every day in {months}"

    if dom_full:  # weekday-restricted only
        dow_phrase, is_range = _dow_content(expr)
        base = (
            f"{time_phrase}, {dow_phrase}"
            if is_range
            else f"{time_phrase} on {dow_phrase}"
        )
        if month_full:
            return base
        return f"{base} in {_month_content(expr)}"

    if dow_full:  # day-of-month-restricted only
        if month_full:
            return f"{time_phrase} on {_dom_content(expr)} of the month"
        if len(expr.months) == 1 and len(expr.doms) == 1:
            month = next(iter(expr.months))
            day = next(iter(expr.doms))
            return f"{time_phrase} on {MONTH_FULL_NAMES[month]} {day}"
        if len(expr.months) == 1:
            month = next(iter(expr.months))
            return (
                f"{time_phrase} on {_dom_content(expr)} "
                f"of {MONTH_FULL_NAMES[month]}"
            )
        return (
            f"{time_phrase} on {_dom_content(expr)} of the month "
            f"in {_month_content(expr)}"
        )

    # Both day fields restricted: name the Vixie combination rule.
    joiner = "or" if not (expr.dom_star or expr.dow_star) else "and"
    dow_phrase, _ = _dow_content(expr)
    if month_full:
        return (
            f"{time_phrase} on {_dom_content(expr)} of the month "
            f"{joiner} on {dow_phrase}"
        )
    return (
        f"{time_phrase} in {_month_content(expr)}, "
        f"on {_dom_content(expr)} {joiner} on {dow_phrase}"
    )
