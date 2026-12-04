# cron-forge

A crontab-expression toolkit in pure Python (standard library only):
parse and validate 5-field cron expressions, test whether a datetime
matches, compute next fire times, simulate fires over a window, and
generate human-readable descriptions. Semantics follow Vixie cron,
including its famous day-of-month/day-of-week OR rule.

## Features

- **Parser** for the classic 5 fields — `*`, values, ranges (`a-b`),
  steps (`*/n`, `a-b/n`, and `a/n` meaning `a-max/n`), lists
  (`a,b,c`), month names (`JAN`-`DEC`) and weekday names
  (`SUN`-`SAT`), all case-insensitive. Weekday `0` and `7` both mean
  Sunday.
- **Aliases**: `@yearly`/`@annually`, `@monthly`, `@weekly`,
  `@daily`/`@midnight`, `@hourly`. `@reboot` is rejected with a
  clear error because it is not time-based.
- **Validation** with precise errors: every failure raises
  `CronError` (a `ValueError`) naming the offending field —
  out-of-range values, zero/negative/non-numeric steps, reversed
  ranges, wrong field count, unknown names/aliases, empty list items.
- **Matching** at minute granularity (seconds are ignored).
- **Next-fire search** that jumps field by field (month → day →
  hour → minute) instead of stepping minute by minute, so sparse
  schedules like February 29 resolve instantly. Search is bounded
  to 8 years; impossible schedules (e.g. February 31) raise
  `NoFireError`.
- **`next_n` and `fires_between`** for listing and simulating fires.
- **`describe()`** — deterministic human-readable descriptions.
- **CLI** with `next`, `list`, `describe`, and `validate` subcommands.

## Requirements

Python 3.10+ (developed on 3.12). No third-party dependencies.

Run it straight from the repository root:

```sh
python -m cron_forge --help
```

or install it (`pip install .`) to get the `cron-forge` command.

## Expression syntax

```
minute hour day-of-month month day-of-week
```

| Field         | Range | Names                       |
|---------------|-------|-----------------------------|
| minute        | 0-59  | —                           |
| hour          | 0-23  | —                           |
| day-of-month  | 1-31  | —                           |
| month         | 1-12  | `JAN` `FEB` … `DEC`         |
| day-of-week   | 0-7   | `SUN` `MON` … `SAT` (0 and 7 = Sunday) |

| Syntax  | Meaning                                             |
|---------|-----------------------------------------------------|
| `*`     | every allowed value                                 |
| `a`     | a single value (number or name)                     |
| `a-b`   | inclusive range                                     |
| `*/n`   | every `n`-th value of the full range                |
| `a-b/n` | every `n`-th value within the range                 |
| `a/n`   | every `n`-th value from `a` to the maximum          |
| `a,b,c` | list of any of the above items                      |

Ranges do not wrap around: `FRI-MON` and `DEC-JAN` are reversed-range
errors. Write `FRI,SAT,SUN` (or `5-7`) for Friday through Sunday.

### Aliases

| Alias                 | Equivalent     |
|-----------------------|----------------|
| `@yearly`, `@annually`| `0 0 1 1 *`    |
| `@monthly`            | `0 0 1 * *`    |
| `@weekly`             | `0 0 * * 0`    |
| `@daily`, `@midnight` | `0 0 * * *`    |
| `@hourly`             | `0 * * * *`    |

`@reboot` has no fire times, so it is rejected:
`@reboot is not supported: it is not time-based and has no next fire time`.

## The day-of-month / day-of-week rule (Vixie OR semantics)

This is the most misunderstood part of cron, so cron-forge implements
it exactly as Vixie cron does. Each day field has a **star flag**,
set when the field text starts with `*` (so `*` and `*/1` set it,
but `1-31` does not):

- If **either** day field has the star flag, a day matches when
  **both** fields match (AND).
- If **neither** has the star flag (both are restricted), a day
  matches when **either** field matches (OR).

Example — `0 0 13 * 5` fires on the 13th **and** on every Friday,
because both day fields are restricted:

```console
$ python -m cron_forge list "0 0 13 * 5" --from 2026-12-01T00:00 --to 2026-12-31T23:59
2026-12-04 00:00
2026-12-11 00:00
2026-12-13 00:00
2026-12-18 00:00
2026-12-25 00:00
```

December 2026 Fridays are the 4th, 11th, 18th, and 25th; the 13th is
a Sunday that fires through the day-of-month side of the OR.

Two consequences worth knowing:

- `0 0 */1 * 5` fires **only on Fridays**: `*/1` starts with `*`, so
  the star flag is set and AND applies.
- `0 0 1-31 * 5` fires **every day**: `1-31` has no star flag, OR
  applies, and the day-of-month side always matches.

`describe()` reflects this: it joins the two day clauses with "or"
under OR semantics and "and" under AND semantics.

## Library usage

```python
from datetime import datetime
from cron_forge import CronExpr, CronError, NoFireError

expr = CronExpr("30 2 * * *")

expr.matches(datetime(2026, 12, 5, 2, 30, 45))     # True (seconds ignored)
expr.next_after(datetime(2026, 12, 4, 9, 44))       # 2026-12-05 02:30
expr.next_after(datetime(2026, 12, 5, 2, 30), inclusive=True)  # same instant
expr.next_n(datetime(2026, 12, 4, 9, 44), 3)        # next 3 fire times
expr.fires_between(datetime(2026, 12, 1), datetime(2026, 12, 31, 23, 59))
expr.describe()                                     # "At 02:30 every day"

try:
    CronExpr("60 * * * *")
except CronError as e:
    print(e)  # value 60 out of range for minute field (allowed 0-59)

try:
    CronExpr("0 0 31 2 *").next_after(datetime(2026, 1, 1))
except NoFireError as e:
    print(e)  # no fire time within 8 years ...
```

Semantics of the scheduling methods:

- `matches(dt)` uses the minute fields only; `dt` may carry
  seconds/microseconds without affecting the result.
- `next_after(dt, inclusive=False)` returns the first fire time
  strictly greater than `dt`. With `inclusive=True`, a fire time
  equal to `dt` is returned (only possible when `dt` is
  minute-aligned; a `dt` with non-zero seconds has already passed
  its minute's fire instant). Results always have
  `second=0, microsecond=0`. Raises `NoFireError` if nothing fires
  within 8 years.
- `next_n(dt, n, inclusive=False)` returns the next `n` fire times
  in ascending order (`n=0` gives `[]`).
- `fires_between(start, end)` returns every fire time `t` with
  `start <= t <= end` (both ends inclusive); an empty window or a
  never-firing expression gives `[]`.

Datetimes are **naive local times**, like classic cron: there is no
timezone or DST handling, and month lengths/leap years follow the
proleptic Gregorian calendar via `datetime`.

## Descriptions

`describe()` builds a description from a time part, a day part, and
a month part. Examples (all produced by the code above):

| Expression          | Description                                             |
|---------------------|---------------------------------------------------------|
| `30 2 * * *`        | At 02:30 every day                                      |
| `*/15 * * * *`      | Every 15 minutes                                        |
| `0 9 * * MON-FRI`   | At 09:00, Monday through Friday                         |
| `0 0 1 * *`         | At 00:00 on day 1 of the month                          |
| `0 0 29 2 *`        | At 00:00 on February 29                                 |
| `0 0 13 * 5`        | At 00:00 on day 13 of the month or on Friday            |
| `30 4 1,15 * 5`     | At 04:30 on days 1 and 15 of the month or on Friday     |
| `0 9,17 * * *`      | At 09:00 and 17:00 every day                            |
| `0 0 * * SAT,SUN`   | At 00:00 on Saturday and Sunday                         |
| `0 0 */2 * 5`       | At 00:00 on days 1 through 31 in steps of 2 of the month and on Friday |

## CLI usage

Fire times print as `YYYY-MM-DD HH:MM`, one per line. `--from`
defaults to now (naive local time); datetimes use ISO format
(`2026-12-04T09:44` or `2026-12-04 09:44`).

```console
$ python -m cron_forge next "30 2 * * *" --from 2026-12-04T09:44 -n 3
2026-12-05 02:30
2026-12-06 02:30
2026-12-07 02:30

$ python -m cron_forge next "0 0 29 2 *" --from 2025-03-01T00:00
2028-02-29 00:00

$ python -m cron_forge describe "0 9 * * MON-FRI"
At 09:00, Monday through Friday

$ python -m cron_forge describe "0 0 13 * 5"
At 00:00 on day 13 of the month or on Friday

$ python -m cron_forge validate "*/15 * * * *"
OK

$ python -m cron_forge validate "60 * * * *"
Error: value 60 out of range for minute field (allowed 0-59)
```

`next` prints fire times strictly after `--from` (`-n` defaults to
1). `list` prints the inclusive window `--from` .. `--to`, or
`--from` plus `--days N`. `validate` exits 0 and prints `OK` for a
valid expression; invalid input (and never-firing `next` queries)
print an error to stderr and exit non-zero.

## Limitations

- No seconds field (classic 5-field cron only).
- No `L`, `W`, or `#` extensions (Quartz-style), and no `@reboot`.
- Naive local time only: no timezones, no DST transitions.
- Ranges do not wrap (`FRI-MON` is an error; use `FRI,SAT,SUN` or `5-7`).
- Day-of-month values that don't exist in a month (e.g. the 31st in
  February) simply don't fire that month, as in classic cron.

## Project layout

```
cron_forge/
  parser.py    field grammar, CronExpr, CronError/NoFireError, aliases
  schedule.py  matching (Vixie day rule), next_after/next_n/fires_between
  describe.py  human-readable description generator
  cli.py       argparse CLI (next/list/describe/validate)
  __main__.py  python -m cron_forge entry point
tests/
  test_parser.py    grammar, names, aliases, validation errors
  test_schedule.py  matching, OR/AND semantics, next-fire cases
  test_describe.py  exact description strings
  test_cli.py       subprocess CLI smoke tests
```

## Tests

```sh
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
