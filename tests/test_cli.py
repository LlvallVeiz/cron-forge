"""CLI tests: run ``python -m cron_forge`` in a subprocess."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    return subprocess.run(
        [sys.executable, "-m", "cron_forge", *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )


class TestValidateCommand(unittest.TestCase):
    def test_valid_expression(self):
        result = run_cli("validate", "30 2 * * *")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "OK")

    def test_valid_alias(self):
        result = run_cli("validate", "@weekly")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "OK")

    def test_invalid_expression(self):
        result = run_cli("validate", "60 * * * *")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("minute", result.stderr)

    def test_reboot_rejected(self):
        result = run_cli("validate", "@reboot")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reboot", result.stderr.lower())


class TestNextCommand(unittest.TestCase):
    def test_next_daily(self):
        result = run_cli("next", "30 2 * * *", "--from", "2026-12-04T09:44")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "2026-12-05 02:30")

    def test_next_count(self):
        result = run_cli(
            "next", "*/15 * * * *", "--from", "2026-12-04 09:44", "-n", "3"
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.strip().splitlines(),
            ["2026-12-04 09:45", "2026-12-04 10:00", "2026-12-04 10:15"],
        )

    def test_next_is_strictly_after_from(self):
        result = run_cli("next", "30 2 * * *", "--from", "2026-12-05T02:30")
        self.assertEqual(result.stdout.strip(), "2026-12-06 02:30")

    def test_next_invalid_expression(self):
        result = run_cli("next", "* * * *", "--from", "2026-12-04T09:44")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected 5", result.stderr)

    def test_next_never_fires(self):
        result = run_cli("next", "0 0 31 2 *", "--from", "2026-01-01T00:00")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no fire time", result.stderr)

    def test_next_invalid_datetime(self):
        result = run_cli("next", "* * * * *", "--from", "not-a-date")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("invalid datetime", result.stderr)


class TestListCommand(unittest.TestCase):
    def test_list_with_to(self):
        result = run_cli(
            "list", "0 0 13 * 5",
            "--from", "2026-12-01T00:00", "--to", "2026-12-31T23:59",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.strip().splitlines(),
            ["2026-12-04 00:00", "2026-12-11 00:00", "2026-12-13 00:00",
             "2026-12-18 00:00", "2026-12-25 00:00"],
        )

    def test_list_with_days(self):
        # Window is --from .. --from + 2 days = Dec 4 00:00 .. Dec 6 00:00,
        # so the Dec 6 02:30 fire falls outside it.
        result = run_cli(
            "list", "30 2 * * *", "--from", "2026-12-04T00:00", "--days", "2"
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.strip().splitlines(),
            ["2026-12-04 02:30", "2026-12-05 02:30"],
        )

    def test_list_requires_window(self):
        result = run_cli("list", "* * * * *", "--from", "2026-12-04T00:00")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--to or --days", result.stderr)


class TestDescribeCommand(unittest.TestCase):
    def test_describe(self):
        result = run_cli("describe", "0 9 * * MON-FRI")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.strip(), "At 09:00, Monday through Friday"
        )

    def test_describe_or_case(self):
        result = run_cli("describe", "0 0 13 * 5")
        self.assertIn(" or ", result.stdout)


if __name__ == "__main__":
    unittest.main()
