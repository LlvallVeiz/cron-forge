"""cron-forge: a crontab-expression toolkit (Vixie cron semantics).

Parse 5-field crontab expressions, validate them with precise
error messages, test whether a datetime matches, compute next
fire times, simulate fires over a window, and generate
human-readable descriptions.  Standard library only; datetimes
are naive local times, like classic cron.
"""

from .parser import CronError, CronExpr, NoFireError, parse_expression

__all__ = ["CronExpr", "CronError", "NoFireError", "parse_expression"]
__version__ = "1.0.0"
