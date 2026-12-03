import unittest

import frappe

from mauritius_payroll.payroll.paye_tax_slab import (
    validate_existing_tax_slab,
)

from mauritius_payroll.tests.test_paye_tax_bands import (
    EXPECTED_BANDS,
)


class TestPAYETaxSlab(unittest.TestCase):

    def setUp(self):

        self.rules = frappe._dict({
            "name": "Test Rule Set",
            "effective_from": "2026-07-01",
            "effective_to": "2027-06-30",
            "paye_tax_bands": EXPECTED_BANDS,
        })

        self.slab = frappe._dict({
            "company": "Test Company",
            "currency": "MUR",
            "docstatus": 1,
            "disabled": 0,
            "effective_from": "2026-07-01",
            "allow_tax_exemption": 1,
            "standard_tax_exemption_amount": 0,
            "slabs": [
                frappe._dict({
                    "from_amount": row["from_amount"],
                    "to_amount": row["to_amount"],
                    "percent_deduction": row["tax_rate"],
                })
                for row in EXPECTED_BANDS
            ],
        })

    def issues(self):

        return validate_existing_tax_slab(
            self.slab,
            self.rules,
            "Test Company",
        )

    def test_correct_slab(self):
        self.assertEqual(self.issues(), [])

    def test_wrong_company(self):
        self.slab.company = "Another Company"
        self.assertIn(
            "Incorrect company",
            self.issues(),
        )

    def test_wrong_currency(self):
        self.slab.currency = "USD"
        self.assertIn(
            "Incorrect currency",
            self.issues(),
        )

    def test_disabled_slab(self):
        self.slab.disabled = 1
        self.assertIn(
            "Tax slab is disabled",
            self.issues(),
        )

    def test_draft_slab(self):
        self.slab.docstatus = 0
        self.assertIn(
            "Tax slab is not submitted",
            self.issues(),
        )

    def test_cancelled_slab(self):
        self.slab.docstatus = 2
        self.assertIn(
            "Tax slab is not submitted",
            self.issues(),
        )

    def test_outdated_slab(self):
        self.slab.effective_from = "2025-07-01"
        self.assertIn(
            "Incorrect effective date",
            self.issues(),
        )

    def test_future_slab(self):
        self.slab.effective_from = "2027-07-01"
        self.assertIn(
            "Incorrect effective date",
            self.issues(),
        )

    def test_edf_disabled(self):
        self.slab.allow_tax_exemption = 0
        self.assertIn(
            "Tax exemption must be enabled",
            self.issues(),
        )

    def test_unexpected_standard_exemption(self):
        self.slab.standard_tax_exemption_amount = 100000
        self.assertIn(
            "Unexpected standard tax exemption",
            self.issues(),
        )

    def test_wrong_rate(self):
        self.slab.slabs[-1].percent_deduction = 30
        self.assertIn(
            "Tax bands differ from the Statutory Rule Set",
            self.issues(),
        )

    def test_wrong_threshold(self):
        self.slab.slabs[0].to_amount = 600000
        self.assertIn(
            "Tax bands differ from the Statutory Rule Set",
            self.issues(),
        )

    def test_missing_band(self):
        self.slab.slabs.pop()
        self.assertIn(
            "Tax bands differ from the Statutory Rule Set",
            self.issues(),
        )

    def test_wrong_order(self):
        self.slab.slabs.reverse()
        self.assertIn(
            "Tax bands differ from the Statutory Rule Set",
            self.issues(),
        )


if __name__ == "__main__":
    unittest.main()
