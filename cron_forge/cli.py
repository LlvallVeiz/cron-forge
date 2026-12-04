"""Command-line interface for cron-forge.

Subcommands:

* ``next "<expr>" [--from ISO] [-n N]`` -- print the next N fire
  times strictly after ``--from`` (default: now, naive local time;
  default N: 1).
* ``list "<expr>" [--from ISO] (--to ISO | --days N)`` -- print
  every fire time in the inclusive window ``--from`` .. ``--to``
  (or ``--from`` plus N days).
* ``describe "<expr>"`` -- print a human-readable description.
* ``validate "<expr>"`` -- print ``OK`` and exit 0 if the
  expression is valid; print the error and exit non-zero otherwise.

Datetimes are ISO format (``datetime.fromisoformat``), e.g.
``2026-12-04T09:44`` or ``2026-12-04 09:44``.  They are naive local
times; any UTC offset in the input is dropped (wall-clock fields
are used), matching classic cron.  Fire times are printed as
``YYYY-MM-DD HH:MM``, one per line.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

from .parser import CronError, CronExpr

__all__ = ["main", "build_parser"]


def _parse_iso(text: str) -> datetime:
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"invalid datetime {text!r}: expected ISO format "
            "like 2026-12-04T09:44"
        ) from None
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt


def _format(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cron-forge",
        description="Crontab-expression toolkit: parse, validate, "
                    "describe, and compute fire times.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_next = sub.add_parser(
        "next", help="print the next fire times after --from"
    )
    p_next.add_argument("expr", help="crontab expression, e.g. '30 2 * * *'")
    p_next.add_argument(
        "--from", dest="from_dt", metavar="ISO",
        help="start datetime (ISO); default: now. Fire times are "
             "strictly after this instant.",
    )
    p_next.add_argument(
        "-n", "--count", dest="n", type=int, default=1, metavar="N",
        help="how many fire times to print (default: 1)",
    )

    p_list = sub.add_parser(
        "list", help="print all fire times in a window"
    )
    p_list.add_argument("expr", help="crontab expression")
    p_list.add_argument(
        "--from", dest="from_dt", metavar="ISO",
        help="window start (ISO, inclusive); default: now",
    )
    p_list.add_argument(
        "--to", dest="to_dt", metavar="ISO",
        help="window end (ISO, inclusive)",
    )
    p_list.add_argument(
        "--days", type=int, metavar="N",
        help="window length in days from --from (alternative to --to)",
    )

    p_describe = sub.add_parser(
        "describe", help="print a human-readable description"
    )
    p_describe.add_argument("expr", help="crontab expression")

    p_validate = sub.add_parser(
        "validate", help="check an expression (prints OK when valid)"
    )
    p_validate.add_argument("expr", help="crontab expression")

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        expr = CronExpr(args.expr)
    except CronError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "validate":
        print("OK")
        return 0

    if args.command == "describe":
        print(expr.describe())
        return 0

    try:
        start = _parse_iso(args.from_dt) if args.from_dt else datetime.now()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.command == "next":
        if args.n < 0:
            print("Error: -n must be a non-negative integer", file=sys.stderr)
            return 2
        try:
            fires = expr.next_n(start, args.n)
        except CronError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        for fire in fires:
            print(_format(fire))
        return 0

    # list
    if args.to_dt and args.days is not None:
        print("Error: use either --to or --days, not both", file=sys.stderr)
        return 2
    if not args.to_dt and args.days is None:
        print("Error: list requires --to or --days", file=sys.stderr)
        return 2
    if args.days is not None and args.days < 0:
        print("Error: --days must be a non-negative integer", file=sys.stderr)
        return 2
    try:
        end = _parse_iso(args.to_dt) if args.to_dt else start + timedelta(days=args.days)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    for fire in expr.fires_between(start, end):
        print(_format(fire))
    return 0
