import copy
import unittest

from mauritius_payroll.payroll.paye_tax_bands import (
    validate_tax_bands,
    get_native_income_tax_bands,
)


EXPECTED_BANDS = [
    {
        "from_amount": 0,
        "to_amount": 500000,
        "tax_rate": 0,
        "open_ended": 0,
    },
    {
        "from_amount": 500001,
        "to_amount": 1000000,
        "tax_rate": 10,
        "open_ended": 0,
    },
    {
        "from_amount": 1000001,
        "to_amount": 12000000,
        "tax_rate": 20,
        "open_ended": 0,
    },
    {
        "from_amount": 12000001,
        "to_amount": 0,
        "tax_rate": 35,
        "open_ended": 1,
    },
]


class TestPAYETaxBands(unittest.TestCase):

    def setUp(self):
        self.rows = copy.deepcopy(EXPECTED_BANDS)

    def test_valid_bands(self):
        self.assertEqual(
            len(validate_tax_bands(self.rows)), 4
        )

    def test_empty_bands(self):
        with self.assertRaises(ValueError):
            validate_tax_bands([])

    def test_first_band_not_zero(self):
        self.rows[0]["from_amount"] = 1
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_overlapping_bands(self):
        self.rows[1]["from_amount"] = 500000
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_gap_between_bands(self):
        self.rows[1]["from_amount"] = 500002
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_negative_rate(self):
        self.rows[1]["tax_rate"] = -1
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_rate_above_100(self):
        self.rows[1]["tax_rate"] = 101
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_missing_rate(self):
        self.rows[1]["tax_rate"] = None
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_negative_amount(self):
        self.rows[0]["from_amount"] = -1
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_decreasing_rate(self):
        self.rows[2]["tax_rate"] = 5
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_early_open_ended_band(self):
        self.rows[1]["open_ended"] = 1
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_final_band_not_open_ended(self):
        self.rows[-1]["open_ended"] = 0
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_open_ended_with_upper_limit(self):
        self.rows[-1]["to_amount"] = 20000000
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_upper_limit_below_lower_limit(self):
        self.rows[1]["to_amount"] = 400000
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_fractional_band_boundary(self):
        self.rows[1]["from_amount"] = 500001.5
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_invalid_numeric_value(self):
        self.rows[1]["tax_rate"] = "NaN"
        with self.assertRaises(ValueError):
            validate_tax_bands(self.rows)

    def test_native_tax_slab_conversion(self):

        result = get_native_income_tax_bands(self.rows)

        self.assertEqual(result, [
            {
                "from_amount": 0,
                "to_amount": 500000,
                "percent_deduction": 0,
            },
            {
                "from_amount": 500001,
                "to_amount": 1000000,
                "percent_deduction": 10,
            },
            {
                "from_amount": 1000001,
                "to_amount": 12000000,
                "percent_deduction": 20,
            },
            {
                "from_amount": 12000001,
                "to_amount": 0,
                "percent_deduction": 35,
            },
        ])


if __name__ == "__main__":
    unittest.main()
