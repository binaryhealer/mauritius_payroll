import unittest

from mauritius_payroll.payroll.paye_employment import (
    calculate_paye_employment_context,
)


class TestPAYEEmployment(unittest.TestCase):

    def test_mra_illustration_5_first_employment(self):

        scenarios = [
            ("2026-02-28", 9, 1),
            ("2026-03-31", 10, 2),
            ("2026-04-30", 11, 3),
            ("2026-05-31", 12, 4),
            ("2026-06-30", 13, 5),
        ]

        for payroll_date, tax_period, elapsed in scenarios:

            with self.subTest(payroll_date=payroll_date):

                context = calculate_paye_employment_context(
                    joining_date="2026-02-01",
                    payroll_date=payroll_date,
                    income_year_period=tax_period,
                    classification="First Employment",
                )

                self.assertEqual(
                    context["tax_band_period"],
                    tax_period,
                )

                self.assertEqual(
                    context["edf_divisor"], 5
                )

                self.assertEqual(
                    context["edf_elapsed_periods"],
                    elapsed,
                )

                relief = (
                    110000
                    * context["edf_elapsed_periods"]
                    / context["edf_divisor"]
                )

                self.assertEqual(
                    relief, elapsed * 22000
                )

    def test_mra_illustration_6_first_employment_august(self):

        context = calculate_paye_employment_context(
            joining_date="2025-08-01",
            payroll_date="2025-10-31",
            income_year_period=4,
            classification="First Employment",
        )

        self.assertEqual(context["tax_band_period"], 4)
        self.assertEqual(context["edf_divisor"], 12)
        self.assertEqual(context["edf_elapsed_periods"], 3)

        relief = (
            110000
            * context["edf_elapsed_periods"]
            / context["edf_divisor"]
        )

        self.assertAlmostEqual(relief, 27500, places=2)

    def test_previously_employed_october(self):

        scenarios = [
            ("2025-10-31", 4, 1),
            ("2025-11-30", 5, 2),
            ("2025-12-31", 7, 4),
            ("2026-03-31", 10, 7),
            ("2026-06-30", 13, 10),
        ]

        for payroll_date, calendar_period, elapsed in scenarios:

            with self.subTest(payroll_date=payroll_date):

                context = calculate_paye_employment_context(
                    joining_date="2025-10-01",
                    payroll_date=payroll_date,
                    income_year_period=calendar_period,
                    classification="Previously Employed",
                    has_previous_employment=True,
                )

                self.assertEqual(
                    context["tax_band_period"], elapsed
                )

                self.assertEqual(
                    context["edf_divisor"], 13
                )

                self.assertEqual(
                    context["edf_elapsed_periods"], elapsed
                )

    def test_continuing_employment(self):

        context = calculate_paye_employment_context(
            joining_date="2024-01-01",
            payroll_date="2026-03-31",
            income_year_period=10,
            classification="Not Confirmed",
        )

        self.assertEqual(
            context["employment_type"],
            "Continuing Employment",
        )

        self.assertEqual(context["edf_divisor"], 13)
        self.assertEqual(context["edf_elapsed_periods"], 10)
        self.assertEqual(context["tax_band_period"], 10)

    def test_december_without_bonus(self):

        context = calculate_paye_employment_context(
            joining_date="2024-01-01",
            payroll_date="2025-12-31",
            income_year_period=6,
            classification="Not Confirmed",
        )

        self.assertEqual(context["tax_band_period"], 6)
        self.assertEqual(context["edf_elapsed_periods"], 6)

    def test_december_with_bonus(self):

        context = calculate_paye_employment_context(
            joining_date="2024-01-01",
            payroll_date="2025-12-31",
            income_year_period=7,
            classification="Not Confirmed",
        )

        self.assertEqual(context["tax_band_period"], 7)
        self.assertEqual(context["edf_elapsed_periods"], 7)


if __name__ == "__main__":
    unittest.main()
