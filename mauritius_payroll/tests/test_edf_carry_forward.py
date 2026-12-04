import unittest

from mauritius_payroll.payroll.edf_carry_forward import (
    is_eligible_carry_forward_month,
)


class TestEDFCarryForwardEligibility(unittest.TestCase):

    def eligible(
        self,
        start,
        end,
        joining="2025-01-01",
    ):

        return is_eligible_carry_forward_month(
            start,
            end,
            "2026-07-01",
            joining,
        )

    def test_july_continuing_employee(self):

        self.assertTrue(
            self.eligible(
                "2026-07-01", "2026-07-31"
            )
        )

    def test_august_continuing_employee(self):

        self.assertTrue(
            self.eligible(
                "2026-08-01", "2026-08-31"
            )
        )

    def test_september_not_eligible(self):

        self.assertFalse(
            self.eligible(
                "2026-09-01", "2026-09-30"
            )
        )

    def test_new_employee_july(self):

        self.assertFalse(
            self.eligible(
                "2026-07-01",
                "2026-07-31",
                "2026-07-01",
            )
        )

    def test_new_employee_august(self):

        self.assertFalse(
            self.eligible(
                "2026-08-01",
                "2026-08-31",
                "2026-08-01",
            )
        )

    def test_missing_joining_date(self):

        self.assertFalse(
            self.eligible(
                "2026-07-01",
                "2026-07-31",
                None,
            )
        )

    def test_cross_month_period(self):

        self.assertFalse(
            self.eligible(
                "2026-07-01", "2026-08-31"
            )
        )

    def test_wrong_income_year(self):

        self.assertFalse(
            self.eligible(
                "2027-07-01", "2027-07-31"
            )
        )

    def test_reversed_period(self):

        self.assertFalse(
            self.eligible(
                "2026-07-31", "2026-07-01"
            )
        )

    def test_employee_joining_previous_june(self):

        self.assertTrue(
            self.eligible(
                "2026-07-01",
                "2026-07-31",
                "2026-06-30",
            )
        )


if __name__ == "__main__":
    unittest.main()
