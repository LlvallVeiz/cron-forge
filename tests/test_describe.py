"""Description tests: exact strings for known expressions."""

import unittest

from cron_forge import CronExpr


class TestDescribeKnownCases(unittest.TestCase):
    CASES = {
        # Required reference cases.
        "30 2 * * *": "At 02:30 every day",
        "*/15 * * * *": "Every 15 minutes",
        "0 9 * * MON-FRI": "At 09:00, Monday through Friday",
        "0 0 1 * *": "At 00:00 on day 1 of the month",
        "0 0 29 2 *": "At 00:00 on February 29",
        "0 0 13 * 5": "At 00:00 on day 13 of the month or on Friday",
        # Time phrases.
        "* * * * *": "Every minute",
        "0 * * * *": "Every hour",
        "30 * * * *": "Every hour at minute 30",
        "0,30 * * * *": "Every 30 minutes",
        "5,35 * * * *": "At minutes 5 and 35 past every hour",
        "*/15 9 * * *": "At 09:00, 09:15, 09:30 and 09:45 every day",
        "0 9,17 * * *": "At 09:00 and 17:00 every day",
        "* 9 * * *": "Every minute during hour 9",
        "0 */2 * * *": "At minute 0 past hours 0 through 22 in steps of 2 every day",
        # Day phrases.
        "0 0 * * 0": "At 00:00 on Sunday",
        "0 0 * * 7": "At 00:00 on Sunday",
        "0 0 * * SAT,SUN": "At 00:00 on Saturday and Sunday",
        "0 9 * * MON,WED,FRI": "At 09:00 on Monday, Wednesday and Friday",
        "0 0 1,15 * *": "At 00:00 on days 1 and 15 of the month",
        "0 0 1-5 * *": "At 00:00 on days 1 through 5 of the month",
        # Month phrases.
        "0 0 1 1 *": "At 00:00 on January 1",
        "0 0 * 1 *": "At 00:00 every day in January",
        "0 0 1 1,7 *": "At 00:00 on day 1 of the month in January and July",
        "0 0 15 6 *": "At 00:00 on June 15",
        "0 9 * * MON-FRI": "At 09:00, Monday through Friday",
        "0 9 * 1 MON-FRI": "At 09:00, Monday through Friday in January",
        # Aliases describe as their expansions.
        "@daily": "At 00:00 every day",
        "@midnight": "At 00:00 every day",
        "@weekly": "At 00:00 on Sunday",
        "@monthly": "At 00:00 on day 1 of the month",
        "@yearly": "At 00:00 on January 1",
        "@annually": "At 00:00 on January 1",
        "@hourly": "Every hour",
        # Vixie OR / AND day combinations.
        "30 4 1,15 * 5": "At 04:30 on days 1 and 15 of the month or on Friday",
        "0 0 13 1 5": "At 00:00 in January, on day 13 or on Friday",
        "0 0 */2 * 5": "At 00:00 on days 1 through 31 in steps of 2 of the month and on Friday",
        "0 0 */1 * 5": "At 00:00 on Friday",
        "0 0 13 * */1": "At 00:00 on day 13 of the month",
        # OR with an always-true side fires every day.
        "0 0 1-31 * 5": "At 00:00 every day",
        "0 0 13 * 0-6": "At 00:00 every day",
    }

    def test_known_cases(self):
        for expr, expected in self.CASES.items():
            with self.subTest(expr=expr):
                self.assertEqual(CronExpr(expr).describe(), expected)

    def test_or_case_mentions_or(self):
        description = CronExpr("0 0 13 * 5").describe()
        self.assertIn(" or ", description)
        self.assertIn("13", description)
        self.assertIn("Friday", description)

    def test_and_case_does_not_claim_or(self):
        description = CronExpr("0 0 */2 * 5").describe()
        self.assertIn(" and ", description)
        self.assertNotIn(" or ", description)

    def test_feb_29_mentions_february_29(self):
        self.assertIn("February 29", CronExpr("0 0 29 2 *").describe())

    def test_describe_is_deterministic(self):
        e = CronExpr("17 3 1,15 */2 1-5")
        self.assertEqual(e.describe(), e.describe())
        self.assertEqual(e.describe(), CronExpr("17 3 1,15 */2 1-5").describe())


if __name__ == "__main__":
    unittest.main()
