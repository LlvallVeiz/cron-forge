"""Schedule tests: matching, Vixie day semantics, next-fire search.

Reference calendar facts (verified against datetime): 2026-12-04 is
a Friday; December 2026 Fridays are 4, 11, 18, 25; 2026-12-13 is a
Sunday; 2026-12-07 is a Monday; 2028 is a leap year.
"""

import unittest
from datetime import datetime

from cron_forge import CronError, CronExpr, NoFireError


def dt(year, month, day, hour=0, minute=0, second=0, microsecond=0):
    return datetime(year, month, day, hour, minute, second, microsecond)


class TestMatching(unittest.TestCase):
    def test_daily_match_and_miss(self):
        e = CronExpr("30 2 * * *")
        self.assertTrue(e.matches(dt(2026, 12, 5, 2, 30)))
        self.assertFalse(e.matches(dt(2026, 12, 5, 2, 31)))
        self.assertFalse(e.matches(dt(2026, 12, 5, 3, 30)))

    def test_seconds_and_microseconds_ignored(self):
        e = CronExpr("30 2 * * *")
        self.assertTrue(e.matches(dt(2026, 12, 5, 2, 30, 45)))
        self.assertTrue(e.matches(dt(2026, 12, 5, 2, 30, 59, 999999)))

    def test_month_restriction(self):
        e = CronExpr("0 0 * 1 *")
        self.assertTrue(e.matches(dt(2027, 1, 15)))
        self.assertFalse(e.matches(dt(2026, 12, 15)))

    def test_weekday_matching(self):
        e = CronExpr("0 9 * * MON-FRI")
        self.assertTrue(e.matches(dt(2026, 12, 4, 9, 0)))   # Friday
        self.assertFalse(e.matches(dt(2026, 12, 5, 9, 0)))  # Saturday
        self.assertTrue(e.matches(dt(2026, 12, 7, 9, 0)))   # Monday

    def test_sunday_zero_and_seven_match_same_day(self):
        sunday = dt(2026, 12, 13)  # Sunday
        self.assertTrue(CronExpr("0 0 * * 0").matches(sunday))
        self.assertTrue(CronExpr("0 0 * * 7").matches(sunday))
        self.assertTrue(CronExpr("0 0 * * SUN").matches(sunday))
        self.assertFalse(CronExpr("0 0 * * 0").matches(dt(2026, 12, 12)))

    def test_non_datetime_rejected(self):
        with self.assertRaises(TypeError):
            CronExpr("* * * * *").matches("2026-12-04")


class TestVixieDaySemantics(unittest.TestCase):
    def test_or_semantics_13th_or_friday(self):
        e = CronExpr("0 0 13 * 5")
        self.assertTrue(e.matches(dt(2026, 12, 11)))   # Friday, not 13th
        self.assertTrue(e.matches(dt(2026, 12, 13)))   # 13th, a Sunday
        self.assertTrue(e.matches(dt(2026, 12, 4)))    # Friday
        self.assertFalse(e.matches(dt(2026, 12, 12)))  # Saturday, not 13th
        self.assertFalse(e.matches(dt(2026, 12, 5)))   # Saturday

    def test_star_dom_means_weekday_only(self):
        e = CronExpr("0 0 * * 5")
        self.assertTrue(e.matches(dt(2026, 12, 11)))
        self.assertFalse(e.matches(dt(2026, 12, 13)))

    def test_star_dow_means_dom_only(self):
        e = CronExpr("0 0 13 * *")
        self.assertTrue(e.matches(dt(2026, 12, 13)))
        self.assertFalse(e.matches(dt(2026, 12, 11)))

    def test_star_step_dom_still_uses_and(self):
        # "*/1" starts with '*', so the star flag is set: AND semantics.
        e = CronExpr("0 0 */1 * 5")
        self.assertTrue(e.matches(dt(2026, 12, 11)))   # Friday
        self.assertFalse(e.matches(dt(2026, 12, 13)))  # Sunday 13th: no

    def test_full_range_dom_uses_or_and_matches_daily(self):
        # "1-31" has no star flag: OR semantics, and dom always
        # matches, so every day fires.
        e = CronExpr("0 0 1-31 * 5")
        self.assertTrue(e.matches(dt(2026, 12, 5)))    # Saturday
        self.assertTrue(e.matches(dt(2026, 12, 13)))
        self.assertTrue(e.matches(dt(2027, 2, 28)))

    def test_stepped_dom_with_weekday_uses_and(self):
        # "*/2" (odd days) AND Friday.
        e = CronExpr("0 0 */2 * 5")
        self.assertTrue(e.matches(dt(2026, 12, 11)))   # Fri 11th (odd)
        self.assertFalse(e.matches(dt(2026, 12, 4)))   # Fri 4th (even)
        self.assertFalse(e.matches(dt(2026, 12, 13)))  # Sun 13th (odd)

    def test_both_star_matches_every_day(self):
        e = CronExpr("0 0 * * *")
        for day in (1, 5, 13, 28, 31):
            self.assertTrue(e.matches(dt(2026, 12, day)))


class TestNextAfter(unittest.TestCase):
    def test_daily(self):
        e = CronExpr("30 2 * * *")
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44)),
                         dt(2026, 12, 5, 2, 30))

    def test_daily_same_day_still_ahead(self):
        e = CronExpr("30 2 * * *")
        self.assertEqual(e.next_after(dt(2026, 12, 4, 1, 0)),
                         dt(2026, 12, 4, 2, 30))

    def test_hourly(self):
        e = CronExpr("0 * * * *")
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44)),
                         dt(2026, 12, 4, 10, 0))

    def test_every_15_minutes(self):
        e = CronExpr("*/15 * * * *")
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44)),
                         dt(2026, 12, 4, 9, 45))
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 45)),
                         dt(2026, 12, 4, 10, 0))

    def test_every_minute(self):
        e = CronExpr("* * * * *")
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44)),
                         dt(2026, 12, 4, 9, 45))
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44), inclusive=True),
                         dt(2026, 12, 4, 9, 44))

    def test_weekly_monday(self):
        e = CronExpr("0 9 * * MON")
        # From Friday 2026-12-04 the next Monday is 2026-12-07.
        self.assertEqual(e.next_after(dt(2026, 12, 4, 9, 44)),
                         dt(2026, 12, 7, 9, 0))

    def test_weekday_range_skips_weekend(self):
        e = CronExpr("0 9 * * MON-FRI")
        # Friday 2026-12-04 10:00 -> Monday 2026-12-07 09:00.
        self.assertEqual(e.next_after(dt(2026, 12, 4, 10, 0)),
                         dt(2026, 12, 7, 9, 0))

    def test_feb_29_leap_year(self):
        e = CronExpr("0 0 29 2 *")
        self.assertEqual(e.next_after(dt(2025, 3, 1)), dt(2028, 2, 29))
        self.assertEqual(e.next_after(dt(2028, 2, 29)), dt(2032, 2, 29))
        self.assertEqual(e.next_after(dt(2028, 2, 28, 23, 59)),
                         dt(2028, 2, 29))

    def test_month_end_skips_short_months(self):
        e = CronExpr("0 0 31 * *")
        # February 2026 has 28 days: next 31st is 2026-03-31.
        self.assertEqual(e.next_after(dt(2026, 2, 1)), dt(2026, 3, 31))
        self.assertEqual(e.next_after(dt(2026, 1, 31)), dt(2026, 3, 31))
        self.assertEqual(
            e.next_after(dt(2026, 1, 31), inclusive=True), dt(2026, 1, 31)
        )

    def test_month_boundary_and_year_rollover(self):
        e = CronExpr("0 0 1 1 *")
        self.assertEqual(e.next_after(dt(2026, 12, 4)), dt(2027, 1, 1))
        e = CronExpr("59 23 31 12 *")
        self.assertEqual(e.next_after(dt(2026, 12, 31, 23, 59)),
                         dt(2027, 12, 31, 23, 59))

    def test_or_semantics_next_fires(self):
        e = CronExpr("0 0 13 * 5")
        # Fridays 4/11/18/25 plus Sunday the 13th.
        self.assertEqual(
            e.next_n(dt(2026, 12, 1), 5),
            [dt(2026, 12, 4), dt(2026, 12, 11), dt(2026, 12, 13),
             dt(2026, 12, 18), dt(2026, 12, 25)],
        )

    def test_inclusive_flag(self):
        e = CronExpr("30 2 * * *")
        fire = dt(2026, 12, 5, 2, 30)
        self.assertEqual(e.next_after(fire, inclusive=True), fire)
        self.assertEqual(e.next_after(fire, inclusive=False),
                         dt(2026, 12, 6, 2, 30))

    def test_inclusive_with_seconds_advances(self):
        # 02:30:45 is past the 02:30:00 fire instant even inclusively.
        e = CronExpr("30 2 * * *")
        self.assertEqual(
            e.next_after(dt(2026, 12, 5, 2, 30, 45), inclusive=True),
            dt(2026, 12, 6, 2, 30),
        )
        self.assertEqual(e.next_after(dt(2026, 12, 5, 2, 29, 59)),
                         dt(2026, 12, 5, 2, 30))

    def test_results_are_minute_aligned(self):
        e = CronExpr("*/7 * * * *")
        for fire in e.next_n(dt(2026, 12, 4, 9, 44, 30, 123456), 10):
            self.assertEqual(fire.second, 0)
            self.assertEqual(fire.microsecond, 0)

    def test_result_always_matches_and_is_after_start(self):
        e = CronExpr("17 3 1,15 */2 1-5")
        start = dt(2026, 12, 4, 9, 44)
        fire = e.next_after(start)
        self.assertGreater(fire, start)
        self.assertTrue(e.matches(fire))

    def test_never_fires_raises_no_fire_error(self):
        for expr in ("0 0 31 2 *", "0 0 30 2 *", "0 0 31 4 *"):
            with self.subTest(expr=expr):
                with self.assertRaises(NoFireError):
                    CronExpr(expr).next_after(dt(2026, 1, 1))

    def test_no_fire_error_is_cron_error(self):
        with self.assertRaises(CronError):
            CronExpr("0 0 31 2 *").next_after(dt(2026, 1, 1))

    def test_or_with_impossible_dom_still_fires_on_weekday(self):
        # Feb 31 never happens, but OR semantics save the Fridays.
        e = CronExpr("0 0 31 2 5")
        fire = e.next_after(dt(2026, 2, 1))
        self.assertEqual(fire.month, 2)
        self.assertEqual(fire.weekday(), 4)  # Friday
        self.assertTrue(e.matches(fire))


class TestNextN(unittest.TestCase):
    def test_count_and_order(self):
        e = CronExpr("0 12 * * *")
        fires = e.next_n(dt(2026, 12, 4, 9, 44), 3)
        self.assertEqual(
            fires,
            [dt(2026, 12, 4, 12), dt(2026, 12, 5, 12), dt(2026, 12, 6, 12)],
        )
        self.assertEqual(fires, sorted(fires))

    def test_zero(self):
        self.assertEqual(CronExpr("* * * * *").next_n(dt(2026, 1, 1), 0), [])

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            CronExpr("* * * * *").next_n(dt(2026, 1, 1), -1)

    def test_inclusive_first(self):
        e = CronExpr("30 2 * * *")
        fires = e.next_n(dt(2026, 12, 5, 2, 30), 2, inclusive=True)
        self.assertEqual(fires, [dt(2026, 12, 5, 2, 30), dt(2026, 12, 6, 2, 30)])

    def test_matches_iterated_next_after(self):
        e = CronExpr("45 23 * * SAT")
        start = dt(2026, 12, 4, 9, 44)
        expected = []
        current = start
        for _ in range(4):
            current = e.next_after(current)
            expected.append(current)
        self.assertEqual(e.next_n(start, 4), expected)


class TestFiresBetween(unittest.TestCase):
    def test_daily_window_inclusive_both_ends(self):
        e = CronExpr("30 2 * * *")
        fires = e.fires_between(dt(2026, 12, 4, 2, 30), dt(2026, 12, 6, 2, 30))
        self.assertEqual(
            fires,
            [dt(2026, 12, 4, 2, 30), dt(2026, 12, 5, 2, 30),
             dt(2026, 12, 6, 2, 30)],
        )

    def test_window_start_with_seconds_excludes_that_minute(self):
        e = CronExpr("30 2 * * *")
        fires = e.fires_between(dt(2026, 12, 4, 2, 30, 30), dt(2026, 12, 6))
        self.assertEqual(fires, [dt(2026, 12, 5, 2, 30)])

    def test_hourly_count(self):
        e = CronExpr("0 * * * *")
        fires = e.fires_between(dt(2026, 12, 4, 9), dt(2026, 12, 4, 12))
        self.assertEqual(len(fires), 4)  # 09, 10, 11, 12

    def test_or_window_over_december(self):
        e = CronExpr("0 0 13 * 5")
        fires = e.fires_between(dt(2026, 12, 1), dt(2026, 12, 31, 23, 59))
        self.assertEqual(
            fires,
            [dt(2026, 12, 4), dt(2026, 12, 11), dt(2026, 12, 13),
             dt(2026, 12, 18), dt(2026, 12, 25)],
        )

    def test_empty_and_reversed_windows(self):
        e = CronExpr("0 0 29 2 *")
        self.assertEqual(e.fires_between(dt(2026, 3, 1), dt(2026, 3, 31)), [])
        self.assertEqual(e.fires_between(dt(2026, 3, 31), dt(2026, 3, 1)), [])

    def test_never_firing_expression_gives_empty_list(self):
        e = CronExpr("0 0 31 2 *")
        self.assertEqual(e.fires_between(dt(2026, 1, 1), dt(2030, 1, 1)), [])


if __name__ == "__main__":
    unittest.main()
