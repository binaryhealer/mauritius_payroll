import unittest

from mauritius_payroll.payroll.director_remuneration import (
    validate_director_classification,
    validate_director_employment_relationship,
    STANDARD_EMPLOYEE,
    FEES_ONLY,
    COMBINED_REMUNERATION,
    EXECUTIVE,
    NON_EXECUTIVE,
    NOT_APPLICABLE,
    NOT_CONFIRMED,
)


class TestDirectorClassification(unittest.TestCase):

    def test_ordinary_employee(self):
        result = validate_director_classification(
            STANDARD_EMPLOYEE, NOT_APPLICABLE
        )
        self.assertFalse(result["is_director"])

    def test_default_employee_classification(self):
        result = validate_director_classification(
            None, None
        )
        self.assertEqual(
            result["remuneration_type"],
            STANDARD_EMPLOYEE,
        )

    def test_salaried_executive(self):
        result = validate_director_classification(
            STANDARD_EMPLOYEE, EXECUTIVE
        )
        self.assertTrue(result["is_director"])
        self.assertFalse(result["fees_only"])

    def test_fee_only_non_executive(self):
        result = validate_director_classification(
            FEES_ONLY, NON_EXECUTIVE
        )
        self.assertTrue(result["fees_only"])

    def test_combined_executive(self):
        result = validate_director_classification(
            COMBINED_REMUNERATION, EXECUTIVE
        )
        self.assertTrue(
            result["combined_remuneration"]
        )

    def test_non_executive_standard_employee(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                STANDARD_EMPLOYEE, NON_EXECUTIVE
            )

    def test_fee_only_executive(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                FEES_ONLY, EXECUTIVE
            )

    def test_fee_only_missing_capacity(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                FEES_ONLY, NOT_APPLICABLE
            )

    def test_fee_only_unconfirmed_capacity(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                FEES_ONLY, NOT_CONFIRMED
            )

    def test_combined_non_executive(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                COMBINED_REMUNERATION, NON_EXECUTIVE
            )

    def test_combined_missing_capacity(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                COMBINED_REMUNERATION, NOT_APPLICABLE
            )

    def test_invalid_remuneration_type(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                "Invalid", NOT_APPLICABLE
            )

    def test_invalid_director_capacity(self):
        with self.assertRaises(ValueError):
            validate_director_classification(
                STANDARD_EMPLOYEE, "Invalid"
            )


class TestDirectorEmploymentRelationship(
    unittest.TestCase
):

    def test_ordinary_employee(self):
        context = validate_director_classification(
            STANDARD_EMPLOYEE, NOT_APPLICABLE
        )

        self.assertTrue(
            validate_director_employment_relationship(
                context, "Not Confirmed"
            )
        )

    def test_fee_only_board_appointment(self):
        context = validate_director_classification(
            FEES_ONLY, NON_EXECUTIVE
        )

        self.assertFalse(
            validate_director_employment_relationship(
                context, "Board Appointment Only"
            )
        )

    def test_fee_only_employment_contract(self):
        context = validate_director_classification(
            FEES_ONLY, NON_EXECUTIVE
        )

        with self.assertRaises(ValueError):
            validate_director_employment_relationship(
                context, "Employment Contract"
            )

    def test_fee_only_unconfirmed_relationship(self):
        context = validate_director_classification(
            FEES_ONLY, NON_EXECUTIVE
        )

        with self.assertRaises(ValueError):
            validate_director_employment_relationship(
                context, "Not Confirmed"
            )

    def test_executive_employment_contract(self):
        context = validate_director_classification(
            STANDARD_EMPLOYEE, EXECUTIVE
        )

        self.assertTrue(
            validate_director_employment_relationship(
                context, "Employment Contract"
            )
        )

    def test_executive_board_appointment_only(self):
        context = validate_director_classification(
            STANDARD_EMPLOYEE, EXECUTIVE
        )

        with self.assertRaises(ValueError):
            validate_director_employment_relationship(
                context, "Board Appointment Only"
            )

    def test_combined_employment_contract(self):
        context = validate_director_classification(
            COMBINED_REMUNERATION, EXECUTIVE
        )

        self.assertTrue(
            validate_director_employment_relationship(
                context, "Employment Contract"
            )
        )

    def test_combined_unconfirmed_relationship(self):
        context = validate_director_classification(
            COMBINED_REMUNERATION, EXECUTIVE
        )

        with self.assertRaises(ValueError):
            validate_director_employment_relationship(
                context, "Not Confirmed"
            )

    def test_invalid_employment_relationship(self):
        context = validate_director_classification(
            FEES_ONLY, NON_EXECUTIVE
        )

        with self.assertRaises(ValueError):
            validate_director_employment_relationship(
                context, "Invalid"
            )


if __name__ == "__main__":
    unittest.main()
