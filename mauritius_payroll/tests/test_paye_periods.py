import unittest

from mauritius_payroll.payroll.paye_periods import (
    get_regular_income_year_period,
    calculate_regular_paye_period_context,
)


class TestPAYEPeriods(unittest.TestCase):

    def period(self, value, current=0, previous=0):

        return calculate_regular_paye_period_context(
            value,
            current_prescribed_bonus=current,
            previous_prescribed_bonus=previous,
        )

    def test_all_regular_months(self):

        months = [
            "2026-07-31", "2026-08-31",
            "2026-09-30", "2026-10-31",
            "2026-11-30", "2026-12-31",
            "2027-01-31", "2027-02-28",
            "2027-03-31", "2027-04-30",
            "2027-05-31", "2027-06-30",
        ]

        for expected, month in enumerate(months, 1):

            with self.subTest(month=month):

                self.assertEqual(
                    get_regular_income_year_period(month),
                    expected,
                )

    def test_july(self):

        self.assertEqual(
            self.period("2026-07-31")["income_year_period"],
            1,
        )

    def test_november(self):

        self.assertEqual(
            self.period("2026-11-30")["income_year_period"],
            5,
        )

    def test_december_without_bonus(self):

        self.assertEqual(
            self.period("2026-12-31")["income_year_period"],
            6,
        )

    def test_december_with_bonus(self):

        result = self.period("2026-12-31", current=60000)

        self.assertEqual(result["income_year_period"], 7)
        self.assertEqual(result["new_bonus_period"], 1)

    def test_december_previous_bonus(self):

        result = self.period("2026-12-31", previous=60000)

        self.assertEqual(result["income_year_period"], 7)
        self.assertEqual(result["new_bonus_period"], 0)

    def test_repeated_bonus_no_duplicate_period(self):

        result = self.period(
            "2026-12-31", current=15000, previous=45000
        )

        self.assertEqual(result["bonus_period"], 1)
        self.assertEqual(result["income_year_period"], 7)
        self.assertEqual(result["new_bonus_period"], 0)

    def test_january_without_bonus(self):

        self.assertEqual(
            self.period("2027-01-31")["income_year_period"],
            7,
        )

    def test_january_with_previous_bonus(self):

        self.assertEqual(
            self.period(
                "2027-01-31", previous=60000
            )["income_year_period"],
            8,
        )

    def test_march_without_bonus(self):

        self.assertEqual(
            self.period("2027-03-31")["income_year_period"],
            9,
        )

    def test_march_with_previous_bonus(self):

        self.assertEqual(
            self.period(
                "2027-03-31", previous=60000
            )["income_year_period"],
            10,
        )

    def test_june_without_bonus(self):

        self.assertEqual(
            self.period("2027-06-30")["income_year_period"],
            12,
        )

    def test_june_with_bonus(self):

        self.assertEqual(
            self.period(
                "2027-06-30", previous=60000
            )["income_year_period"],
            13,
        )

    def test_negative_current_bonus(self):

        with self.assertRaises(ValueError):

            self.period("2026-12-31", current=-1000)

    def test_negative_previous_bonus(self):

        with self.assertRaises(ValueError):

            self.period("2026-12-31", previous=-1000)

    def test_new_income_year(self):

        result = self.period("2027-07-31")

        self.assertEqual(result["income_year_period"], 1)
        self.assertEqual(
            result["income_year_start"], "2027-07-01"
        )

    def test_preview_only(self):

        self.assertTrue(
            self.period("2026-12-31")["preview_only"]
        )


if __name__ == "__main__":
    unittest.main()
