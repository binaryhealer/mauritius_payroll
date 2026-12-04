import unittest

from decimal import Decimal

from mauritius_payroll.payroll.paye_cumulative_tax import (
    get_cumulative_tax_bands_2026,
    calculate_schedule_tax_2026,
    calculate_schedule_withholding_2026,
)


class TestPAYECumulativeTax(unittest.TestCase):

    def tax(self, amount, period=13):

        return calculate_schedule_tax_2026(
            amount, period
        )

    def withholding(self, amount, period, previous=0):

        return calculate_schedule_withholding_2026(
            amount, period, previous
        )

    def test_zero_income(self):

        self.assertEqual(self.tax(0), 0)

    def test_negative_chargeable_income(self):

        self.assertEqual(self.tax(-10000), 0)

    def test_annual_tax_free_threshold(self):

        self.assertEqual(self.tax(500000), 0)

    def test_annual_second_band(self):

        self.assertEqual(self.tax(1000000), 50000)

    def test_annual_third_band(self):

        self.assertEqual(self.tax(12000000), 2250000)

    def test_annual_fourth_band(self):

        self.assertEqual(self.tax(13000000), 2600000)

    def test_july_tax_free_threshold(self):

        self.assertEqual(
            self.tax(38462, 1), 0
        )

    def test_july_second_band_boundary(self):

        self.assertEqual(
            self.tax(76924, 1),
            Decimal("3846.20"),
        )

    def test_july_third_band_boundary(self):

        self.assertEqual(
            self.tax(923078, 1),
            Decimal("173077.00"),
        )

    def test_july_fourth_band(self):

        self.assertEqual(
            self.tax(923178, 1),
            Decimal("173112.00"),
        )

    def test_march_published_threshold(self):

        self.assertEqual(
            self.tax(384620, 10), 0
        )

    def test_march_above_threshold(self):

        self.assertEqual(
            self.tax(384630, 10), 1
        )

    def test_all_published_band_widths(self):

        first = (
            38462, 76924, 115386, 153848,
            192310, 230772, 269234, 307696,
            346158, 384620, 423082, 461544,
            500000,
        )

        third = (
            846154, 1692308, 2538462, 3384615,
            4230769, 5076923, 5923077, 6769231,
            7615385, 8461539, 9307692,
            10153846, 11000000,
        )

        for period in range(1, 14):

            bands = get_cumulative_tax_bands_2026(
                period
            )

            self.assertEqual(
                bands[0][0], first[period - 1]
            )

            self.assertEqual(
                bands[1][0], first[period - 1]
            )

            self.assertEqual(
                bands[2][0], third[period - 1]
            )

            self.assertIsNone(bands[3][0])

    def test_round_down(self):

        self.assertEqual(
            self.withholding("38501.99", 1),
            3,
        )

    def test_previous_paye_offset(self):

        self.assertEqual(
            self.withholding(1000000, 13, 40000),
            10000,
        )

    def test_no_negative_withholding(self):

        self.assertEqual(
            self.withholding(500000, 13, 10000),
            0,
        )

    def test_invalid_periods(self):

        for value in (0, 14, -1, 1.5, "1"):

            with self.assertRaises(ValueError):

                self.tax(100000, value)

    def test_invalid_amounts(self):

        for value in (
            None, "invalid", "NaN", "Infinity"
        ):

            with self.assertRaises(ValueError):

                self.tax(value)

    def test_negative_previous_paye_rejected(self):

        with self.assertRaises(ValueError):

            self.withholding(100000, 1, -100)

    def test_existing_edf_transition_july(self):

        relief = Decimal(190000) / Decimal(13)

        self.assertEqual(
            self.withholding(
                Decimal(100000) - relief,
                1,
            ),
            5538,
        )


if __name__ == "__main__":
    unittest.main()
