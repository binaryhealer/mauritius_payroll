import unittest

from mauritius_payroll.payroll.paye_no_edf import (
    calculate_no_edf_payment,
)


class TestPAYEDirectorFees(unittest.TestCase):

    def tax(self, amount, **kwargs):

        return calculate_no_edf_payment(
            current_taxable=amount,
            **kwargs,
        )["current_paye"]

    def test_salaried_director_below_threshold(self):
        self.assertEqual(self.tax(30000), 0)

    def test_salaried_director_exact_threshold(self):
        self.assertEqual(self.tax(38462), 0)

    def test_salaried_director_above_threshold(self):
        self.assertEqual(self.tax(40000), 6000)

    def test_fees_only_below_threshold(self):

        self.assertEqual(
            self.tax(30000, fees_only=True),
            4500,
        )

    def test_fees_only_exact_threshold(self):

        self.assertEqual(
            self.tax(38462, fees_only=True),
            5769,
        )

    def test_small_director_fee(self):

        self.assertEqual(
            self.tax(1000, fees_only=True),
            150,
        )

    def test_fees_only_above_threshold(self):

        self.assertEqual(
            self.tax(60000, fees_only=True),
            9000,
        )

    def test_fees_only_authorised_20_percent(self):

        self.assertEqual(
            self.tax(
                30000,
                fees_only=True,
                election_rate=20,
            ),
            6000,
        )

    def test_combined_salary_and_fees_below_threshold(self):

        self.assertEqual(
            self.tax(30000 + 5000),
            0,
        )

    def test_combined_salary_and_fees_above_threshold(self):

        self.assertEqual(
            self.tax(30000 + 10000),
            6000,
        )

    def test_combined_remuneration_with_authorisation(self):

        self.assertEqual(
            self.tax(
                30000 + 5000,
                election_rate=20,
            ),
            7000,
        )

    def test_multiple_director_fee_payments(self):

        first = self.tax(
            10000,
            fees_only=True,
        )

        second = self.tax(
            20000,
            fees_only=True,
            previous_month_taxable=10000,
            previous_month_paye=first,
        )

        self.assertEqual(first, 1500)
        self.assertEqual(second, 3000)
        self.assertEqual(first + second, 4500)

    def test_zero_director_fee(self):

        self.assertEqual(
            self.tax(0, fees_only=True),
            0,
        )

    def test_fees_only_classification_recorded(self):

        result = calculate_no_edf_payment(
            current_taxable=30000,
            fees_only=True,
        )

        self.assertTrue(result["fees_only"])


if __name__ == "__main__":
    unittest.main()
