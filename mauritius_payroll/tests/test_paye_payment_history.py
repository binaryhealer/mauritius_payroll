import unittest

from mauritius_payroll.payroll.paye_payment_history import (
    summarise_payment_history,
    get_income_year_bounds,
)


def event(reference, payment_date, taxable, paye=0, **kwargs):

    row = {
        "reference": reference,
        "employee": "EMP-1",
        "company": "COMPANY-1",
        "payment_date": payment_date,
        "taxable_emoluments": taxable,
        "paye": paye,
        "prescribed_bonus": 0,
        "docstatus": 1,
    }

    row.update(kwargs)

    return row


class TestPAYEPaymentHistory(unittest.TestCase):

    def summary(self, rows, payment_date="2026-12-31",
                current_reference=None):

        return summarise_payment_history(
            rows,
            employee="EMP-1",
            company="COMPANY-1",
            payment_date=payment_date,
            current_reference=current_reference,
        )

    def test_empty_history(self):
        self.assertEqual(
            self.summary([])["previous_taxable"], 0
        )

    def test_previous_month(self):

        result = self.summary([
            event("A", "2026-11-30", 60000, 9000)
        ])

        self.assertEqual(result["previous_taxable"], 60000)
        self.assertEqual(result["previous_paye"], 9000)
        self.assertEqual(result["same_month_taxable"], 0)

    def test_same_month_payment(self):

        result = self.summary([
            event("A", "2026-12-15", 30000)
        ])

        self.assertEqual(result["same_month_taxable"], 30000)

    def test_multiple_payments(self):

        result = self.summary([
            event("A", "2026-12-10", 30000),
            event("B", "2026-12-15", 20000, 7500),
        ])

        self.assertEqual(result["same_month_taxable"], 50000)
        self.assertEqual(result["same_month_paye"], 7500)

    def test_prescribed_bonus_history(self):

        result = self.summary([
            event("A", "2026-12-15", 45000, 6750,
                  prescribed_bonus=45000)
        ])

        self.assertEqual(
            result["previous_prescribed_bonus"], 45000
        )

    def test_july_same_month_payment(self):

        result = self.summary([
            event("A", "2026-07-10", 30000)
        ], payment_date="2026-07-31")

        self.assertEqual(result["same_month_taxable"], 30000)

    def test_previous_income_year_excluded(self):

        result = self.summary([
            event("A", "2026-06-30", 60000)
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_future_payment_excluded(self):

        result = self.summary([
            event("A", "2027-01-31", 60000)
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_cancelled_payment_excluded(self):

        result = self.summary([
            event("A", "2026-12-15", 30000, docstatus=2)
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_draft_payment_excluded(self):

        result = self.summary([
            event("A", "2026-12-15", 30000, docstatus=0)
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_other_company_excluded(self):

        result = self.summary([
            event("A", "2026-12-15", 30000,
                  company="COMPANY-2")
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_other_employee_excluded(self):

        result = self.summary([
            event("A", "2026-12-15", 30000,
                  employee="EMP-2")
        ])

        self.assertEqual(result["previous_taxable"], 0)

    def test_current_reference_excluded(self):

        result = self.summary([
            event("A", "2026-12-31", 60000)
        ], current_reference="A")

        self.assertEqual(result["previous_taxable"], 0)

    def test_duplicate_reference_rejected(self):

        with self.assertRaises(ValueError):

            self.summary([
                event("A", "2026-12-15", 30000),
                event("A", "2026-12-15", 30000),
            ])

    def test_negative_payment_rejected(self):

        with self.assertRaises(ValueError):

            self.summary([
                event("A", "2026-12-15", -30000)
            ])

    def test_income_year_bounds(self):

        start, end = get_income_year_bounds("2027-03-31")

        self.assertEqual(str(start), "2026-07-01")
        self.assertEqual(str(end), "2027-06-30")

    def test_mixed_month_history(self):

        result = self.summary([
            event("A", "2026-10-31", 60000, 9000),
            event("B", "2026-11-30", 60000, 9000),
            event("C", "2026-12-15", 45000, 6750,
                  prescribed_bonus=45000),
        ])

        self.assertEqual(result["previous_taxable"], 165000)
        self.assertEqual(result["previous_paye"], 24750)
        self.assertEqual(result["same_month_taxable"], 45000)
        self.assertEqual(result["same_month_paye"], 6750)


if __name__ == "__main__":
    unittest.main()
