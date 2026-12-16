import unittest

from mauritius_payroll.payroll.paye_no_edf import (
    calculate_no_edf_payment,
)


class TestNoEDFPAYE(unittest.TestCase):

    def calculate(self, current, previous=0,
                  previous_paye=0, **kwargs):

        return calculate_no_edf_payment(
            current_taxable=current,
            previous_month_taxable=previous,
            previous_month_paye=previous_paye,
            **kwargs,
        )

    def test_below_threshold(self):

        result = self.calculate(30000)
        self.assertEqual(result["current_paye"], 0)

    def test_exact_threshold(self):

        result = self.calculate(38462)
        self.assertEqual(result["current_paye"], 0)

    def test_above_threshold(self):

        result = self.calculate(40000)
        self.assertEqual(result["current_paye"], 6000)

    def test_multiple_payments_below_threshold(self):

        result = self.calculate(5000, 30000)
        self.assertEqual(result["current_paye"], 0)

    def test_multiple_payments_cross_threshold(self):

        result = self.calculate(20000, 30000)

        self.assertEqual(
            result["cumulative_month_taxable"], 50000
        )

        self.assertEqual(result["current_paye"], 7500)

    def test_previous_paye_deducted(self):

        result = self.calculate(20000, 40000, 6000)

        self.assertEqual(
            result["cumulative_month_paye"], 9000
        )

        self.assertEqual(result["current_paye"], 3000)

    def test_voluntary_15_below_threshold(self):

        result = self.calculate(
            30000, election_rate=15
        )

        self.assertEqual(result["current_paye"], 4500)

    def test_voluntary_20_below_threshold(self):

        result = self.calculate(
            30000, election_rate=20
        )

        self.assertEqual(result["current_paye"], 6000)

    def test_voluntary_15_multiple_payments(self):

        result = self.calculate(
            20000, 30000, 4500,
            election_rate=15,
        )

        self.assertEqual(result["current_paye"], 3000)

    def test_voluntary_20_multiple_payments(self):

        result = self.calculate(
            20000, 30000, 6000,
            election_rate=20,
        )

        self.assertEqual(result["current_paye"], 4000)

    def test_voluntary_20_above_threshold(self):

        result = self.calculate(
            20000, 40000, 8000,
            election_rate=20,
        )

        self.assertEqual(result["current_paye"], 4000)

    def test_three_monthly_payments(self):

        first = self.calculate(20000)

        second = self.calculate(
            20000,
            20000,
            first["current_paye"],
        )

        third = self.calculate(
            10000,
            40000,
            second["cumulative_month_paye"],
        )

        self.assertEqual(first["current_paye"], 0)
        self.assertEqual(second["current_paye"], 6000)
        self.assertEqual(third["current_paye"], 1500)

    def test_excess_previous_paye(self):

        result = self.calculate(5000, 40000, 9000)

        self.assertEqual(result["current_paye"], 0)
        self.assertEqual(result["excess_previous_paye"], 2250)

    def test_configurable_threshold(self):

        result = self.calculate(
            45000, threshold=50000
        )

        self.assertEqual(result["current_paye"], 0)

    def test_configurable_default_rate(self):

        result = self.calculate(
            50000, default_rate=10
        )

        self.assertEqual(result["current_paye"], 5000)

    def test_invalid_election(self):

        with self.assertRaises(ValueError):
            self.calculate(50000, election_rate=17)

    def test_invalid_default_rate(self):

        with self.assertRaises(ValueError):
            self.calculate(50000, default_rate=101)

    def test_negative_current_taxable(self):

        with self.assertRaises(ValueError):
            self.calculate(-5000)

    def test_negative_previous_taxable(self):

        with self.assertRaises(ValueError):
            self.calculate(5000, -10000)

    def test_negative_previous_paye(self):

        with self.assertRaises(ValueError):
            self.calculate(5000, 40000, -1000)

    def test_zero_emoluments(self):

        result = self.calculate(0)
        self.assertEqual(result["current_paye"], 0)

    def test_whole_rupee_rounding(self):

        result = self.calculate(40001)
        self.assertEqual(result["current_paye"], 6000)



    def test_eoy_emima_exempt_employee(self):
        result = self.calculate(
            58100, prescribed_bonus=29050
        )
        self.assertEqual(result["current_paye"], 0)
        self.assertEqual(result["regular_taxable"], 29050)
        self.assertTrue(
            result["prescribed_bonus_exempt_from_withholding"]
        )

    def test_eoy_exact_threshold(self):
        result = self.calculate(
            76924, prescribed_bonus=38462
        )
        self.assertEqual(result["current_paye"], 0)

    def test_eoy_taxable_employee(self):
        result = self.calculate(
            80000, prescribed_bonus=40000
        )
        self.assertEqual(result["current_paye"], 12000)

    def test_eoy_with_overtime_crossing_threshold(self):
        result = self.calculate(
            69050, prescribed_bonus=29050
        )
        self.assertEqual(result["current_paye"], 10357)

    def test_non_prescribed_bonus_remains_taxable(self):
        result = self.calculate(58100)
        self.assertEqual(result["current_paye"], 8715)

    def test_eoy_invalid_bonus(self):
        with self.assertRaises(ValueError):
            self.calculate(30000, prescribed_bonus=40000)

    def test_eoy_separate_bonus_review(self):
        with self.assertRaises(ValueError):
            self.calculate(29050, prescribed_bonus=29050)

    def test_eoy_previous_payment_review(self):
        with self.assertRaises(ValueError):
            self.calculate(
                29050, previous=29050,
                prescribed_bonus=29050
            )

    def test_eoy_election_review(self):
        with self.assertRaises(ValueError):
            self.calculate(
                58100, prescribed_bonus=29050,
                election_rate=15
            )

    def test_eoy_director_review(self):
        with self.assertRaises(ValueError):
            self.calculate(
                58100, prescribed_bonus=29050,
                fees_only=True
            )


if __name__ == "__main__":
    unittest.main()
