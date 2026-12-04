import unittest

from decimal import Decimal

from mauritius_payroll.payroll.edf_transition import (
    calculate_edf_transition,
)


class TestEDFTransition(unittest.TestCase):

    def test_one_temporary_period(self):

        result = calculate_edf_transition(
            275000, 15000, 1, 2
        )

        self.assertEqual(
            result["remaining_periods"], 12
        )

        self.assertAlmostEqual(
            result["cumulative_relief"],
            Decimal("36666.6666666667"),
            places=8,
        )

    def test_two_temporary_periods(self):

        result = calculate_edf_transition(
            275000, 30000, 2, 3
        )

        self.assertEqual(
            result["remaining_periods"], 11
        )

        self.assertAlmostEqual(
            result["cumulative_relief"],
            Decimal("52272.7272727273"),
            places=8,
        )

    def test_previous_regression_amounts(self):

        result = calculate_edf_transition(
            275000,
            Decimal(380000) / Decimal(13),
            2,
            3,
        )

        self.assertAlmostEqual(
            result["cumulative_relief"],
            Decimal("51573.4265734266"),
            places=8,
        )

    def test_unchanged_annual_relief(self):

        result = calculate_edf_transition(
            190000,
            Decimal(380000) / Decimal(13),
            2,
            3,
        )

        self.assertAlmostEqual(
            result["cumulative_relief"],
            Decimal(570000) / Decimal(13),
            places=8,
        )

    def test_year_end_reconciliation(self):

        result = calculate_edf_transition(
            275000, 30000, 2, 13
        )

        self.assertEqual(
            result["cumulative_relief"],
            Decimal(275000),
        )

    def test_reduced_annual_relief(self):

        result = calculate_edf_transition(
            110000, 30000, 2, 3
        )

        self.assertAlmostEqual(
            result["cumulative_relief"],
            Decimal("37272.7272727273"),
            places=8,
        )

    def test_zero_remaining_relief(self):

        result = calculate_edf_transition(
            30000, 30000, 2, 3
        )

        self.assertEqual(
            result["monthly_relief"], 0
        )

    def test_zero_annual_and_previous_relief(self):

        result = calculate_edf_transition(
            0, 0, 2, 3
        )

        self.assertEqual(
            result["cumulative_relief"], 0
        )

    def test_excess_previous_relief_rejected(self):

        with self.assertRaises(ValueError):

            calculate_edf_transition(
                10000, 30000, 2, 3
            )

    def test_invalid_temporary_periods(self):

        for periods in (0, 3, -1):

            with self.assertRaises(ValueError):

                calculate_edf_transition(
                    275000, 30000, periods, 4
                )

    def test_invalid_current_period(self):

        for period in (1, 2, 14):

            with self.assertRaises(ValueError):

                calculate_edf_transition(
                    275000, 30000, 2, period
                )

    def test_invalid_relief_amount(self):

        for amount in (
            -1, "invalid", "NaN", "Infinity", None
        ):

            with self.assertRaises(ValueError):

                calculate_edf_transition(
                    amount, 30000, 2, 3
                )

    def test_invalid_total_periods(self):

        with self.assertRaises(ValueError):

            calculate_edf_transition(
                275000, 30000, 2, 3,
                total_periods=12,
            )


if __name__ == "__main__":
    unittest.main()
