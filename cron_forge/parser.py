"""Parser for classic 5-field crontab expressions (Vixie cron semantics).

A crontab expression has five fields::

    minute hour day-of-month month day-of-week

Each field supports ``*`` (every value), single values, ranges (``a-b``),
steps (``*/n`` and ``a-b/n``; ``a/n`` is treated as ``a-max/n``, as in
Vixie cron), and comma-separated lists of those items.  Month and weekday
fields also accept three-letter names (``JAN``-``DEC``, ``SUN``-``SAT``,
case-insensitive).  In the day-of-week field both ``0`` and ``7`` mean
Sunday.

The well-known aliases ``@yearly``/``@annually``, ``@monthly``,
``@weekly``, ``@daily``/``@midnight`` and ``@hourly`` are expanded to
their 5-field equivalents.  ``@reboot`` is rejected because it is not
time-based and therefore has no next-fire time.

All parse failures raise :class:`CronError` (a ``ValueError`` subclass)
with a message that names the offending field.
"""

from __future__ import annotations

from datetime import datetime

__all__ = [
    "CronError",
    "NoFireError",
    "CronExpr",
    "parse_expression",
    "ALIASES",
    "MONTH_NAMES",
    "DOW_NAMES",
    "MONTH_FULL_NAMES",
    "DOW_FULL_NAMES",
]


class CronError(ValueError):
    """Raised when a crontab expression is invalid."""


class NoFireError(CronError):
    """Raised when an expression has no fire time within the search limit."""


MONTH_NAMES = {
    name: index + 1
    for index, name in enumerate(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
         "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    )
}

DOW_NAMES = {
    name: index
    for index, name in enumerate(
        ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]
    )
}

MONTH_FULL_NAMES = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December",
}

DOW_FULL_NAMES = {
    0: "Sunday", 1: "Monday", 2: "Tuesday", 3: "Wednesday",
    4: "Thursday", 5: "Friday", 6: "Saturday",
}

ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

# (field name, minimum, maximum, name map or None)
_FIELD_SPECS = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, MONTH_NAMES),
    ("day-of-week", 0, 7, DOW_NAMES),
)

_FIELD_LIST = "minute hour day-of-month month day-of-week"


def _parse_value(token: str, field: str, lo: int, hi: int, names) -> int:
    """Parse one numeric or named value, range-checking it."""
    if token == "":
        raise CronError(f"empty value in {field} field")
    if token.isdigit():
        value = int(token)
    elif token.isalpha():
        if names is None or token.upper() not in names:
            raise CronError(
                f"unknown name {token!r} in {field} field"
            )
        value = names[token.upper()]
    else:
        raise CronError(f"invalid value {token!r} in {field} field")
    if not lo <= value <= hi:
        raise CronError(
            f"value {value} out of range for {field} field "
            f"(allowed {lo}-{hi})"
        )
    return value


def _parse_item(item: str, field: str, lo: int, hi: int, names) -> set:
    """Parse one list item: ``*``, ``a``, ``a-b``, each optionally ``/step``."""
    if item.count("/") > 1:
        raise CronError(
            f"invalid item {item!r} in {field} field: too many '/'"
        )
    has_step = "/" in item
    if has_step:
        base, step_text = item.split("/", 1)
        if step_text == "" or not step_text.isdigit():
            raise CronError(
                f"invalid step {step_text!r} in {field} field: "
                "step must be a positive integer"
            )
        step = int(step_text)
        if step == 0:
            raise CronError(
                f"invalid step 0 in {field} field: "
                "step must be a positive integer"
            )
    else:
        base, step = item, 1

    if base == "":
        raise CronError(f"invalid item {item!r} in {field} field")
    if base == "*":
        start, end = lo, hi
    elif "-" in base:
        parts = base.split("-")
        if len(parts) != 2 or parts[0] == "" or parts[1] == "":
            raise CronError(
                f"invalid range {base!r} in {field} field"
            )
        start = _parse_value(parts[0], field, lo, hi, names)
        end = _parse_value(parts[1], field, lo, hi, names)
        if start > end:
            raise CronError(
                f"reversed range {base!r} in {field} field: "
                f"start {start} is greater than end {end}"
            )
    else:
        value = _parse_value(base, field, lo, hi, names)
        if not has_step:
            return {value}
        # Vixie cron: "a/n" means "a-max/n".
        start, end = value, hi
    return set(range(start, end + 1, step))


def _parse_field(text: str, field: str, lo: int, hi: int, names):
    """Parse one field. Returns (value set, star flag).

    The star flag follows Vixie cron: it is set when the field text
    starts with ``*`` (so both ``*`` and ``*/1`` set it, while ``1-31``
    does not).  It drives the day-of-month/day-of-week OR semantics.
    """
    star = text.startswith("*")
    values: set = set()
    for item in text.split(","):
        if item == "":
            raise CronError(
                f"empty list item in {field} field: {text!r}"
            )
        values |= _parse_item(item, field, lo, hi, names)
    if field == "day-of-week":
        values = {0 if value == 7 else value for value in values}
    if not values:  # defensive: the grammar above always yields a value
        raise CronError(f"no values in {field} field: {text!r}")
    return values, star


class CronExpr:
    """A parsed crontab expression.

    Attributes:
        expression: the expression as supplied (stripped).
        expanded: the 5-field form (aliases expanded).
        field_texts: tuple of the five raw field strings.
        minutes, hours, doms, months, dows: frozensets of allowed
            values.  ``dows`` is normalized to 0-6 with 0 = Sunday.
        dom_star, dow_star: Vixie star flags (field text starts
            with ``*``); they select AND vs OR day matching.

    All datetimes are naive local times, like classic cron: there is
    no timezone or DST handling.  Matching works at minute
    granularity; seconds and microseconds are ignored when matching,
    and computed fire times always have ``second=0, microsecond=0``.
    """

    __slots__ = (
        "expression", "expanded", "field_texts",
        "minutes", "hours", "doms", "months", "dows",
        "dom_star", "dow_star",
        "_minutes_sorted", "_hours_sorted",
    )

    def __init__(self, expression: str):
        if not isinstance(expression, str):
            raise TypeError(
                f"cron expression must be a string, got {type(expression).__name__}"
            )
        stripped = expression.strip()
        if not stripped:
            raise CronError(
                f"empty cron expression: expected 5 fields ({_FIELD_LIST})"
            )
        if stripped.startswith("@"):
            key = stripped.lower()
            if key == "@reboot":
                raise CronError(
                    "@reboot is not supported: it is not time-based "
                    "and has no next fire time"
                )
            if key not in ALIASES:
                supported = ", ".join(sorted(ALIASES))
                raise CronError(
                    f"unknown alias {stripped!r}: supported aliases "
                    f"are {supported}"
                )
            field_texts = tuple(ALIASES[key].split())
        else:
            parts = stripped.split()
            if len(parts) != 5:
                raise CronError(
                    f"wrong number of fields: expected 5 fields "
                    f"({_FIELD_LIST}), got {len(parts)} in {stripped!r}"
                )
            field_texts = tuple(parts)

        parsed = [
            _parse_field(text, field, lo, hi, names)
            for text, (field, lo, hi, names) in zip(field_texts, _FIELD_SPECS)
        ]
        self.expression = stripped
        self.field_texts = field_texts
        self.expanded = " ".join(field_texts)
        self.minutes = frozenset(parsed[0][0])
        self.hours = frozenset(parsed[1][0])
        self.doms = frozenset(parsed[2][0])
        self.months = frozenset(parsed[3][0])
        self.dows = frozenset(parsed[4][0])
        self.dom_star = parsed[2][1]
        self.dow_star = parsed[4][1]
        self._minutes_sorted = tuple(sorted(self.minutes))
        self._hours_sorted = tuple(sorted(self.hours))

    # -- scheduling API (implemented in schedule.py / describe.py) --

    def matches(self, dt: datetime) -> bool:
        """Return True if ``dt``'s minute matches this expression.

        Seconds and microseconds in ``dt`` are ignored: a datetime
        with ``second != 0`` still matches its minute.
        """
        from .schedule import matches

        return matches(self, dt)

    def next_after(self, dt: datetime, inclusive: bool = False) -> datetime:
        """Return the next fire time after ``dt``.

        With ``inclusive=False`` (default) the result is strictly
        greater than ``dt``; with ``inclusive=True`` a fire time equal
        to ``dt`` (which must be minute-aligned) is returned.  The
        result always has ``second=0, microsecond=0``.  Raises
        :class:`NoFireError` if there is no fire time within 8 years.
        """
        from .schedule import next_after

        return next_after(self, dt, inclusive=inclusive)

    def next_n(self, dt: datetime, n: int, inclusive: bool = False) -> list:
        """Return the next ``n`` fire times after ``dt``, in order."""
        from .schedule import next_n

        return next_n(self, dt, n, inclusive=inclusive)

    def fires_between(self, start: datetime, end: datetime) -> list:
        """Return all fire times ``t`` with ``start <= t <= end``."""
        from .schedule import fires_between

        return fires_between(self, start, end)

    def describe(self) -> str:
        """Return a human-readable description of this expression."""
        from .describe import describe

        return describe(self)

    def __repr__(self) -> str:
        return f"CronExpr({self.expression!r})"

    def __str__(self) -> str:
        return self.expression


def parse_expression(expression: str) -> CronExpr:
    """Parse ``expression`` into a :class:`CronExpr` (raises CronError)."""
    return CronExpr(expression)
