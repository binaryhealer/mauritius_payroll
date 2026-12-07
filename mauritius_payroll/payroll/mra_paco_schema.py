"""MRA monthly PACO return structure.

Reference:
https://www.mra.mu/download/SpecsMonthlyPACODec2024.pdf

Applicable format from December 2024.

Structural validation only. This module does not
authorise statutory filing or calculate contributions.
"""

import re

from decimal import Decimal, InvalidOperation
from datetime import date


FORMAT_VERSION = "V1.0"

FORMAT_EFFECTIVE_FROM = date(2024, 12, 1)

COLUMN_COUNT = 19

SOURCE_URL = (
    "https://www.mra.mu/download/"
    "SpecsMonthlyPACODec2024.pdf"
)


EMPLOYER_FIELDS = (
    "ern",
    "brn",
    "employer_name",
    "tax_period",
    "telephone",
    "mobile",
    "declarant",
    "email",
)


EMPLOYEE_FIELDS = (
    "employee_id",
    "surname",
    "other_names",
    "wage_bill_before_relativity",
    "wage_relativity_adjustment",
    "total_wage_bill",
    "contribution_code",
    "pay_code",
    "frequency",
    "regular_csg",
    "nsf",
    "levy_applicable",
    "emoluments_excluding_travelling",
    "full_time_employment",
    "paye",
    "solidarity_levy",
    "eoy_qualifying_bonus",
    "eoy_csg",
    "emoluments_excluding_exemptions",
)


FINANCIAL_WIDTHS = {
    "wage_bill_before_relativity": 7,
    "wage_relativity_adjustment": 7,
    "total_wage_bill": 7,
    "regular_csg": 7,
    "nsf": 7,
    "emoluments_excluding_travelling": 10,
    "paye": 10,
    "solidarity_levy": 10,
    "eoy_qualifying_bonus": 7,
    "eoy_csg": 7,
    "emoluments_excluding_exemptions": 7,
}


STANDARD_CONTRIBUTION_CODES = (
    "S", "D", "G", "N", "V", "X",
)

SPECIAL_CONTRIBUTION_CODES = (
    "B", "C",
)

# Special categories require additional statutory
# verification before production filing.

SUPPORTED_PAY_CODE = "M"
SUPPORTED_FREQUENCY = "1"


def issue(code, field, message):

    return {
        "code": code,
        "field": field,
        "message": message,
        "severity": "Blocking",
    }


def as_text(value):

    if value is None:
        return ""

    return str(value).strip()


def validate_text(
    values,
    field,
    width,
    issues,
    required=True,
    pattern=None,
):

    raw = values.get(field)

    raw_text = "" if raw is None else str(raw)

    if any(
        ord(character) < 32
        or 127 <= ord(character) <= 159
        for character in raw_text
    ):

        issues.append(
            issue(
                "INVALID_CONTROL_CHARACTER",
                field,
                "Control characters are not permitted.",
            )
        )

    value = raw_text.strip()

    if not value:

        if required:

            issues.append(
                issue(
                    "REQUIRED_FIELD",
                    field,
                    "Mandatory field is missing.",
                )
            )

        return value

    if len(value) > width:

        issues.append(
            issue(
                "FIELD_WIDTH_EXCEEDED",
                field,
                "Maximum length is " + str(width),
            )
        )

    if pattern and not re.fullmatch(pattern, value):

        issues.append(
            issue(
                "INVALID_FIELD_FORMAT",
                field,
                "Field format is invalid.",
            )
        )

    return value


def validate_employer(values):

    issues = []

    validate_text(
        values, "ern", 8, issues,
        pattern=r"[0-9]{1,8}",
    )

    validate_text(
        values, "brn", 9, issues,
        required=False,
        pattern=r"[A-Z0-9]{1,9}",
    )

    validate_text(
        values, "employer_name", 80, issues
    )

    tax_period = validate_text(
        values, "tax_period", 4, issues,
        pattern=r"[0-9]{4}",
    )

    if re.fullmatch(r"[0-9]{4}", tax_period):

        month = int(tax_period[2:])

        if not 1 <= month <= 12:

            issues.append(
                issue(
                    "INVALID_TAX_PERIOD",
                    "tax_period",
                    "Tax period month must be 01 to 12.",
                )
            )

        elif tax_period < "2412":

            issues.append(
                issue(
                    "UNSUPPORTED_HISTORICAL_FORMAT",
                    "tax_period",
                    "This schema applies from December 2024.",
                )
            )

    telephone = validate_text(
        values, "telephone", 7, issues,
        required=False,
        pattern=r"[0-9]{7}",
    )

    mobile = validate_text(
        values, "mobile", 8, issues,
        required=False,
        pattern=r"5[0-9]{7}",
    )

    if not telephone and not mobile:

        issues.append(
            issue(
                "CONTACT_NUMBER_REQUIRED",
                "telephone",
                "Telephone or mobile number is required.",
            )
        )

    validate_text(
        values, "declarant", 80, issues
    )

    validate_text(
        values, "email", 50, issues,
        pattern=r"[^@\s]+@[^@\s]+\.[^@\s]+",
    )

    return issues


def validate_whole_rupees(
    values, field, width, issues
):

    raw = values.get(field)

    if field == "solidarity_levy" and raw in (
        None, ""
    ):
        return Decimal(0)

    if raw is None or raw == "":

        issues.append(
            issue(
                "MISSING_FINANCIAL_AMOUNT",
                field,
                "Required financial amount is unknown.",
            )
        )

        return None

    try:

        amount = Decimal(str(raw))

    except (InvalidOperation, ValueError, TypeError):

        issues.append(
            issue(
                "INVALID_FINANCIAL_AMOUNT",
                field,
                "Financial amount is invalid.",
            )
        )

        return None

    if not amount.is_finite() or amount < 0:

        issues.append(
            issue(
                "INVALID_FINANCIAL_AMOUNT",
                field,
                "Amount must be finite and non-negative.",
            )
        )

        return None

    if amount != amount.to_integral_value():

        issues.append(
            issue(
                "ROUNDING_REVIEW_REQUIRED",
                field,
                "Whole-rupee conversion requires review.",
            )
        )

        return None

    if amount >= Decimal(10) ** width:

        issues.append(
            issue(
                "FINANCIAL_WIDTH_EXCEEDED",
                field,
                "Amount exceeds permitted field width.",
            )
        )

        return None

    return amount


def validate_employee(values):

    issues = []

    validate_text(
        values, "employee_id", 14, issues,
        pattern=r"[A-Z0-9]{1,14}",
    )

    validate_text(
        values, "surname", 80, issues
    )

    validate_text(
        values, "other_names", 80, issues
    )

    contribution_code = as_text(
        values.get("contribution_code")
    )

    if contribution_code not in (
        *STANDARD_CONTRIBUTION_CODES,
        *SPECIAL_CONTRIBUTION_CODES,
    ):

        issues.append(
            issue(
                "INVALID_CONTRIBUTION_CODE",
                "contribution_code",
                "Contribution code is missing or invalid.",
            )
        )

    elif contribution_code != "S":

        issues.append(
            issue(
                "SPECIAL_CONTRIBUTION_REVIEW",
                "contribution_code",
                "Special contribution treatment requires review.",
            )
        )

    if as_text(values.get("pay_code")) != SUPPORTED_PAY_CODE:

        issues.append(
            issue(
                "UNSUPPORTED_PAY_CODE",
                "pay_code",
                "Current reporting supports monthly payroll only.",
            )
        )

    if as_text(values.get("frequency")) != SUPPORTED_FREQUENCY:

        issues.append(
            issue(
                "INVALID_MONTHLY_FREQUENCY",
                "frequency",
                "Monthly frequency must be 1.",
            )
        )

    for field in (
        "levy_applicable",
        "full_time_employment",
    ):

        if as_text(values.get(field)) not in ("Y", "N"):

            issues.append(
                issue(
                    "INVALID_YES_NO_VALUE",
                    field,
                    "Value must be Y or N.",
                )
            )

    amounts = {
        field: validate_whole_rupees(
            values, field, width, issues
        )
        for field, width in FINANCIAL_WIDTHS.items()
    }

    wage = amounts["total_wage_bill"]

    wage_before_relativity = amounts[
        "wage_bill_before_relativity"
    ]

    relativity = amounts[
        "wage_relativity_adjustment"
    ]

    if all(
        amount is not None
        for amount in (
            wage,
            wage_before_relativity,
            relativity,
        )
    ):

        if wage_before_relativity + relativity != wage:

            issues.append(
                issue(
                    "WAGE_BILL_RECONCILIATION_FAILED",
                    "total_wage_bill",
                    "Total wage bill must equal wage bill "
                    "before relativity plus wage relativity adjustment.",
                )
            )

    bonus = amounts["eoy_qualifying_bonus"]

    for field in (
        "emoluments_excluding_travelling",
        "emoluments_excluding_exemptions",
    ):

        amount = amounts[field]

        if amount is None:
            continue

        if amount == 0:

            issues.append(
                issue(
                    "ZERO_EMOLUMENTS_REVIEW",
                    field,
                    "Zero emoluments require reporting review.",
                )
            )

        if wage is not None and amount < wage:

            issues.append(
                issue(
                    "EMOLUMENTS_BELOW_WAGE_BILL",
                    field,
                    "Emoluments cannot be below total wage bill.",
                )
            )

    if wage == 0 and bonus == 0:

        issues.append(
            issue(
                "ZERO_WAGE_BILL_REVIEW",
                "total_wage_bill",
                "Zero wage bill without EOY bonus requires review.",
            )
        )

    if amounts["solidarity_levy"] not in (
        None, Decimal(0)
    ):

        issues.append(
            issue(
                "INVALID_SOLIDARITY_LEVY",
                "solidarity_levy",
                "Solidarity levy must be zero or blank.",
            )
        )

    return issues
