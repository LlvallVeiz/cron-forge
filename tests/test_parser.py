"""Parser tests: field grammar, names, aliases, validation errors."""

import unittest

from cron_forge import CronError, CronExpr, NoFireError, parse_expression


class TestFieldGrammar(unittest.TestCase):
    def test_star_fields_are_full(self):
        e = CronExpr("* * * * *")
        self.assertEqual(set(e.minutes), set(range(60)))
        self.assertEqual(set(e.hours), set(range(24)))
        self.assertEqual(set(e.doms), set(range(1, 32)))
        self.assertEqual(set(e.months), set(range(1, 13)))
        self.assertEqual(set(e.dows), set(range(7)))

    def test_single_values(self):
        e = CronExpr("30 2 15 6 3")
        self.assertEqual(set(e.minutes), {30})
        self.assertEqual(set(e.hours), {2})
        self.assertEqual(set(e.doms), {15})
        self.assertEqual(set(e.months), {6})
        self.assertEqual(set(e.dows), {3})

    def test_step_on_star(self):
        e = CronExpr("*/15 * * * *")
        self.assertEqual(set(e.minutes), {0, 15, 30, 45})

    def test_step_on_range(self):
        e = CronExpr("0-30/10 * * * *")
        self.assertEqual(set(e.minutes), {0, 10, 20, 30})

    def test_step_on_single_value_means_to_max(self):
        # Vixie cron: "5/15" is "5-59/15".
        e = CronExpr("5/15 * * * *")
        self.assertEqual(set(e.minutes), {5, 20, 35, 50})

    def test_range(self):
        e = CronExpr("0 9-17 * * *")
        self.assertEqual(set(e.hours), set(range(9, 18)))

    def test_list(self):
        e = CronExpr("0,30 9,17 1,15 * *")
        self.assertEqual(set(e.minutes), {0, 30})
        self.assertEqual(set(e.hours), {9, 17})
        self.assertEqual(set(e.doms), {1, 15})

    def test_mixed_list_items(self):
        e = CronExpr("0,15-30/5,45 * * * *")
        self.assertEqual(set(e.minutes), {0, 15, 20, 25, 30, 45})

    def test_extra_whitespace(self):
        e = CronExpr("  30   2\t*  * *  ")
        self.assertEqual(set(e.minutes), {30})
        self.assertEqual(set(e.hours), {2})

    def test_leading_zeros(self):
        e = CronExpr("05 09 * * *")
        self.assertEqual(set(e.minutes), {5})
        self.assertEqual(set(e.hours), {9})


class TestNames(unittest.TestCase):
    def test_month_names(self):
        e = CronExpr("0 0 * JAN *")
        self.assertEqual(set(e.months), {1})
        e = CronExpr("0 0 * DEC *")
        self.assertEqual(set(e.months), {12})

    def test_weekday_names(self):
        e = CronExpr("0 0 * * MON")
        self.assertEqual(set(e.dows), {1})
        e = CronExpr("0 0 * * SUN")
        self.assertEqual(set(e.dows), {0})
        e = CronExpr("0 0 * * SAT")
        self.assertEqual(set(e.dows), {6})

    def test_name_ranges(self):
        e = CronExpr("0 9 * * MON-FRI")
        self.assertEqual(set(e.dows), {1, 2, 3, 4, 5})
        e = CronExpr("0 0 * JAN-MAR *")
        self.assertEqual(set(e.months), {1, 2, 3})

    def test_name_range_with_step(self):
        e = CronExpr("0 0 * JAN-JUN/2 *")
        self.assertEqual(set(e.months), {1, 3, 5})
        e = CronExpr("0 9 * * MON-FRI/2")
        self.assertEqual(set(e.dows), {1, 3, 5})

    def test_name_lists(self):
        e = CronExpr("0 9 * * MON,WED,FRI")
        self.assertEqual(set(e.dows), {1, 3, 5})

    def test_names_case_insensitive(self):
        e = CronExpr("0 9 * jan mon")
        self.assertEqual(set(e.months), {1})
        self.assertEqual(set(e.dows), {1})
        e = CronExpr("0 9 * JaN mOn")
        self.assertEqual(set(e.months), {1})
        self.assertEqual(set(e.dows), {1})


class TestSundayZeroAndSeven(unittest.TestCase):
    def test_zero_is_sunday(self):
        self.assertEqual(set(CronExpr("0 0 * * 0").dows), {0})

    def test_seven_is_sunday(self):
        self.assertEqual(set(CronExpr("0 0 * * 7").dows), {0})

    def test_zero_and_seven_together(self):
        self.assertEqual(set(CronExpr("0 0 * * 0,7").dows), {0})

    def test_range_ending_at_seven_wraps_to_sunday(self):
        self.assertEqual(set(CronExpr("0 0 * * 5-7").dows), {5, 6, 0})

    def test_full_week_range(self):
        self.assertEqual(set(CronExpr("0 0 * * 0-7").dows), set(range(7)))
        self.assertEqual(set(CronExpr("0 0 * * SUN-SAT").dows), set(range(7)))


class TestAliases(unittest.TestCase):
    def test_yearly_and_annually(self):
        for alias in ("@yearly", "@annually"):
            e = CronExpr(alias)
            self.assertEqual(e.expanded, "0 0 1 1 *")
            self.assertEqual(set(e.months), {1})
            self.assertEqual(set(e.doms), {1})

    def test_monthly(self):
        self.assertEqual(CronExpr("@monthly").expanded, "0 0 1 * *")

    def test_weekly(self):
        e = CronExpr("@weekly")
        self.assertEqual(e.expanded, "0 0 * * 0")
        self.assertEqual(set(e.dows), {0})

    def test_daily_and_midnight(self):
        for alias in ("@daily", "@midnight"):
            self.assertEqual(CronExpr(alias).expanded, "0 0 * * *")

    def test_hourly(self):
        e = CronExpr("@hourly")
        self.assertEqual(e.expanded, "0 * * * *")
        self.assertEqual(set(e.hours), set(range(24)))

    def test_alias_case_insensitive(self):
        self.assertEqual(CronExpr("@DAILY").expanded, "0 0 * * *")

    def test_reboot_rejected(self):
        with self.assertRaises(CronError) as ctx:
            CronExpr("@reboot")
        self.assertIn("reboot", str(ctx.exception).lower())
        self.assertIn("not time-based", str(ctx.exception))

    def test_unknown_alias_rejected(self):
        with self.assertRaises(CronError) as ctx:
            CronExpr("@foo")
        self.assertIn("unknown alias", str(ctx.exception))


class TestStarFlags(unittest.TestCase):
    def test_plain_star_sets_flag(self):
        e = CronExpr("0 0 * * 5")
        self.assertTrue(e.dom_star)
        self.assertFalse(e.dow_star)

    def test_star_step_sets_flag(self):
        # Vixie: the star flag is set when the field starts with '*'.
        e = CronExpr("0 0 */1 * 5")
        self.assertTrue(e.dom_star)
        e = CronExpr("0 0 */2 * *")
        self.assertTrue(e.dom_star)

    def test_full_range_does_not_set_flag(self):
        e = CronExpr("0 0 1-31 * 5")
        self.assertFalse(e.dom_star)
        self.assertEqual(set(e.doms), set(range(1, 32)))


class TestValidationErrors(unittest.TestCase):
    def assertCronError(self, expr, *needles):
        with self.assertRaises(CronError) as ctx:
            CronExpr(expr)
        message = str(ctx.exception)
        for needle in needles:
            self.assertIn(needle, message, f"{expr!r}: {message!r}")

    def test_cron_error_is_value_error(self):
        self.assertTrue(issubclass(CronError, ValueError))
        self.assertTrue(issubclass(NoFireError, CronError))
        with self.assertRaises(ValueError):
            CronExpr("60 * * * *")

    def test_out_of_range_values_name_the_field(self):
        cases = [
            ("60 * * * *", "minute"),
            ("* 24 * * *", "hour"),
            ("* * 0 * *", "day-of-month"),
            ("* * 32 * *", "day-of-month"),
            ("* * * 0 *", "month"),
            ("* * * 13 *", "month"),
            ("* * * * 8", "day-of-week"),
        ]
        for expr, field in cases:
            with self.subTest(expr=expr):
                self.assertCronError(expr, field, "out of range")

    def test_bad_steps(self):
        for expr in ("*/0 * * * *", "*/-1 * * * *", "*/x * * * *",
                     "*/ * * * *", "1-5/0 * * * *", "* */0 * * *"):
            with self.subTest(expr=expr):
                self.assertCronError(expr, "step")

    def test_reversed_ranges(self):
        self.assertCronError("30-10 * * * *", "minute", "reversed")
        self.assertCronError("* * * * FRI-MON", "day-of-week", "reversed")
        self.assertCronError("* * * DEC-JAN *", "month", "reversed")

    def test_wrong_field_count(self):
        for expr in ("* * * *", "* * * * * *", "* *", "30 2"):
            with self.subTest(expr=expr):
                self.assertCronError(expr, "expected 5")

    def test_empty_expression(self):
        self.assertCronError("", "empty")
        self.assertCronError("   ", "empty")

    def test_unknown_names(self):
        self.assertCronError("* * * FOO *", "month", "FOO")
        self.assertCronError("* * * * FOO", "day-of-week", "FOO")
        self.assertCronError("JAN * * * *", "minute", "JAN")
        self.assertCronError("* * MON * *", "day-of-month", "MON")

    def test_empty_list_items(self):
        for expr in ("1,,2 * * * *", ",1 * * * *", "1, * * * *",
                     "* * * * MON,,FRI"):
            with self.subTest(expr=expr):
                self.assertCronError(expr, "empty list item")

    def test_malformed_items(self):
        for expr in ("1- * * * *", "-5 * * * *", "1-2-3 * * * *",
                     "*/15/2 * * * *", "1.5 * * * *", "abc * * * *",
                     "/5 * * * *", "+5 * * * *"):
            with self.subTest(expr=expr):
                with self.assertRaises(CronError):
                    CronExpr(expr)

    def test_non_string_rejected(self):
        with self.assertRaises(TypeError):
            CronExpr(42)


class TestParseExpressionHelper(unittest.TestCase):
    def test_parse_expression(self):
        e = parse_expression("30 2 * * *")
        self.assertIsInstance(e, CronExpr)
        self.assertEqual(str(e), "30 2 * * *")
        self.assertIn("30 2", repr(e))


if __name__ == "__main__":
    unittest.main()
