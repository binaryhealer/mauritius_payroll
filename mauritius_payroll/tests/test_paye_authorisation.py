import unittest

from mauritius_payroll.payroll.paye_authorisation import (
    resolve_paye_authorisation,
)


class TestPAYEAuthorisation(unittest.TestCase):

    def resolve(self, **kwargs):

        values = {
            "payment_date": "2026-12-31",
            "monthly_taxable": 30000,
            "threshold": 38462,
            "effective_date": "2026-07-01",
            "evidence_verified": True,
        }

        values.update(kwargs)

        return resolve_paye_authorisation(**values)

    def test_no_authorisation(self):
        self.assertEqual(self.resolve()["rate"], 0)

    def test_section_a(self):

        result = self.resolve(
            fees_only=True,
            section_a=True,
        )

        self.assertEqual(result["rate"], 20)
        self.assertEqual(result["section"], "A")

    def test_section_b(self):

        result = self.resolve(
            monthly_taxable=50000,
            section_b=True,
        )

        self.assertEqual(result["rate"], 20)
        self.assertEqual(result["section"], "B")

    def test_section_b_not_applicable_below_threshold(self):

        self.assertEqual(
            self.resolve(section_b=True)["rate"], 0
        )

    def test_section_c_15(self):

        self.assertEqual(
            self.resolve(section_c=15)["rate"], 15
        )

    def test_section_c_20(self):

        self.assertEqual(
            self.resolve(section_c=20)["rate"], 20
        )

    def test_exact_threshold(self):

        result = self.resolve(
            monthly_taxable=38462,
            section_c=15,
        )

        self.assertEqual(result["section"], "C")
        self.assertEqual(result["rate"], 15)

    def test_separate_category_elections(self):

        result = self.resolve(
            monthly_taxable=50000,
            section_b=True,
            section_c=15,
        )

        self.assertEqual(result["rate"], 20)

        result = self.resolve(
            section_b=True,
            section_c=15,
        )

        self.assertEqual(result["rate"], 15)

    def test_future_authorisation(self):

        result = self.resolve(
            section_c=20,
            effective_date="2027-01-01",
        )

        self.assertEqual(result["rate"], 0)
        self.assertEqual(result["status"], "Not Yet Effective")

    def test_revoked_authorisation(self):

        result = self.resolve(
            section_c=20,
            revocation_date="2026-12-01",
        )

        self.assertEqual(result["rate"], 0)
        self.assertEqual(result["status"], "Revoked")

    def test_revocation_effective_date(self):

        result = self.resolve(
            section_c=20,
            revocation_date="2026-12-31",
        )

        self.assertEqual(result["rate"], 0)

    def test_authorisation_continues_next_income_year(self):

        result = self.resolve(
            section_c=20,
            payment_date="2027-07-31",
        )

        self.assertEqual(result["rate"], 20)

    def test_missing_effective_date(self):

        with self.assertRaises(ValueError):

            self.resolve(
                section_c=20,
                effective_date=None,
            )

    def test_missing_verified_evidence(self):

        with self.assertRaises(ValueError):

            self.resolve(
                section_c=20,
                evidence_verified=False,
            )

    def test_invalid_revocation_date(self):

        with self.assertRaises(ValueError):

            self.resolve(
                section_c=20,
                revocation_date="2026-06-01",
            )

    def test_edf_takes_precedence(self):

        result = self.resolve(
            section_c=20,
            edf_present=True,
        )

        self.assertEqual(result["rate"], 0)
        self.assertEqual(result["status"], "EDF Applicable")

    def test_fee_only_with_edf_requires_review(self):

        with self.assertRaises(ValueError):

            self.resolve(
                fees_only=True,
                edf_present=True,
            )

    def test_invalid_section_c_rate(self):

        with self.assertRaises(ValueError):

            self.resolve(section_c=17)


if __name__ == "__main__":
    unittest.main()
