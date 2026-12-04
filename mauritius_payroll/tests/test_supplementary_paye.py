import unittest

from decimal import Decimal

from mauritius_payroll.payroll.supplementary_paye import (
    calculate_supplementary_no_edf_paye,
    calculate_supplementary_edf_paye,
)


def history(
    taxable=0,
    paye=0,
    month_taxable=0,
    month_paye=0,
    verified=True,
):

    return {
        "verified": verified,
        "previous_taxable": taxable,
        "previous_paye": paye,
        "same_month_taxable": month_taxable,
        "same_month_paye": month_paye,
    }


def test_tax_calculator(chargeable, period):

    # Synthetic calculation for testing orchestration.
    # Not a statutory tax schedule.

    return max(
        Decimal(0),
        chargeable - Decimal(40000 * period),
    ) * Decimal("0.10")


class TestSupplementaryPAYE(unittest.TestCase):

    def test_no_edf_first_payment_below_threshold(self):

        result = calculate_supplementary_no_edf_paye(
            20000, history()
        )

        self.assertEqual(result["current_paye"], 0)

    def test_no_edf_second_payment_crosses_threshold(self):

        result = calculate_supplementary_no_edf_paye(
            40000,
            history(month_taxable=20000),
        )

        self.assertEqual(result["current_paye"], 9000)

    def test_no_edf_previous_paye_offset(self):

        result = calculate_supplementary_no_edf_paye(
            20000,
            history(
                month_taxable=40000,
                month_paye=6000,
            ),
        )

        self.assertEqual(result["current_paye"], 3000)

    def test_no_edf_twenty_percent_election(self):

        result = calculate_supplementary_no_edf_paye(
            20000,
            history(),
            election_rate=20,
        )

        self.assertEqual(result["current_paye"], 4000)

    def test_no_edf_prior_month_excluded(self):

        result = calculate_supplementary_no_edf_paye(
            20000,
            history(
                taxable=100000,
                paye=15000,
            ),
        )

        self.assertEqual(result["current_paye"], 0)

    def test_no_edf_unverified_history(self):

        with self.assertRaises(ValueError):

            calculate_supplementary_no_edf_paye(
                20000,
                history(verified=False),
            )

    def test_edf_first_payment(self):

        result = calculate_supplementary_edf_paye(
            100000,
            history(),
            10000,
            1,
            test_tax_calculator,
        )

        self.assertEqual(
            result["current_paye"], 5000
        )

    def test_edf_second_payment_same_period(self):

        result = calculate_supplementary_edf_paye(
            20000,
            history(
                taxable=100000,
                paye=5000,
                month_taxable=100000,
                month_paye=5000,
            ),
            10000,
            1,
            test_tax_calculator,
        )

        self.assertEqual(
            result["current_paye"], 2000
        )

        self.assertEqual(
            result["cumulative_edf_relief"], 10000
        )

    def test_edf_cumulative_history(self):

        result = calculate_supplementary_edf_paye(
            100000,
            history(taxable=200000, paye=10000),
            30000,
            3,
            test_tax_calculator,
        )

        self.assertEqual(
            result["cumulative_taxable"], 300000
        )

        self.assertEqual(
            result["current_paye"], 5000
        )

    def test_edf_excess_previous_paye(self):

        result = calculate_supplementary_edf_paye(
            10000,
            history(taxable=20000, paye=1000),
            10000,
            1,
            test_tax_calculator,
        )

        self.assertEqual(result["current_paye"], 0)

        self.assertEqual(
            result["excess_previous_paye"], 1000
        )

    def test_edf_rounding(self):

        result = calculate_supplementary_edf_paye(
            "40039.99",
            history(),
            0,
            1,
            test_tax_calculator,
        )

        self.assertEqual(result["current_paye"], 3)

    def test_edf_invalid_period(self):

        for period in (0, 14, 1.5, "1"):

            with self.assertRaises(ValueError):

                calculate_supplementary_edf_paye(
                    100000,
                    history(),
                    10000,
                    period,
                    test_tax_calculator,
                )

    def test_edf_negative_amount(self):

        with self.assertRaises(ValueError):

            calculate_supplementary_edf_paye(
                -1000,
                history(),
                10000,
                1,
                test_tax_calculator,
            )

    def test_edf_unverified_history(self):

        with self.assertRaises(ValueError):

            calculate_supplementary_edf_paye(
                100000,
                history(verified=False),
                10000,
                1,
                test_tax_calculator,
            )

    def test_edf_negative_tax_rejected(self):

        with self.assertRaises(ValueError):

            calculate_supplementary_edf_paye(
                100000,
                history(),
                10000,
                1,
                lambda amount, period: -1,
            )


if __name__ == "__main__":
    unittest.main()
