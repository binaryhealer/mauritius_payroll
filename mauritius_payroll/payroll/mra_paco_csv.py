"""MRA PACO development CSV formatting.

No production filing or download endpoint is enabled.
"""

import csv
import io

from decimal import Decimal

from mauritius_payroll.payroll import (
    mra_paco_schema as schema,
)


FORMAT_ENCODING = "iso-8859-1"

FORMAT_LINE_ENDING = chr(13) + chr(10)


EMPLOYER_HEADERS = (
    "Employer Registration Number",
    "Employer Business Registration Number ",
    "Employer Name",
    "Tax Period",
    "Telephone Number",
    "Mobile Number",
    "Name of Declarant",
    "Email Address",
)


EMPLOYEE_HEADERS = (
    "Employee ID",
    "Surname of Employee",
    "Other Names of Employee",
    "Wage Bill excluding Wage Relativity Adjustment and Special Allowance 2024(MUR) ",
    "Wage Relativity Adjustment (MUR)",
    "Total Wage Bill (MUR)",
    "Contribution Code",
    "Pay Code",
    "Frequency ",
    "Contribution Sociale Généralisée Amount (CSG) on Wage Bill (MUR)",
    "National Savings Fund Amount (NSF) (MUR)",
    "LEVY Applicable? (Y/N)",
    "Emoluments including Wage Relativity Adjustment but excluding travelling and Special Allowance 2024 (MUR)",
    "Full Time Employment (Y/N)",
    "PAYE for Income Tax (MUR)",
    "PAYE for Solidarity Levy (MUR)",
    "End of Year Bonus excluding Special Allowance 2024 (MUR)",
    "Contribution Sociale Généralisée Amount (CSG) on End-of-Year Bonus (MUR)",
    "Emoluments including Wage Relativity Adjustment but excluding Exempt Emoluments, Statutory End-of-Year Bonus, and Special Allowance 2024 (MUR)",
)


def pad_record(record):

    record = list(record)

    if len(record) > schema.COLUMN_COUNT:

        raise ValueError(
            "CSV record exceeds permitted width."
        )

    return record + [""] * (
        schema.COLUMN_COUNT - len(record)
    )


def format_amount(value, field):

    if (
        field == "solidarity_levy"
        and value in (None, "")
    ):

        return ""

    if value is None or value == "":

        raise ValueError(
            "Unknown financial amount: " + field
        )

    amount = Decimal(str(value))

    if (
        not amount.is_finite()
        or amount < 0
        or amount != amount.to_integral_value()
    ):

        raise ValueError(
            "Invalid whole-rupee amount: " + field
        )

    return str(int(amount))


def format_employee_record(values):

    issues = schema.validate_employee(values)

    if issues:

        raise ValueError(
            "Employee validation failed: "
            + str(issues)
        )

    record = []

    for field in schema.EMPLOYEE_FIELDS:

        if field in schema.FINANCIAL_WIDTHS:

            value = format_amount(
                values[field], field
            )

        else:

            value = schema.as_text(
                values.get(field)
            )

        record.append(value)

    return record


def _render_csv_bytes(employer, employees):

    employer_issues = schema.validate_employer(
        employer
    )

    if employer_issues:

        raise ValueError(
            "Employer validation failed: "
            + str(employer_issues)
        )

    if not employees:

        raise ValueError(
            "Employee records are required."
        )

    records = [
        pad_record(
            ["MRA", "PACO", schema.FORMAT_VERSION]
        ),
        pad_record(EMPLOYER_HEADERS),
        pad_record([
            schema.as_text(employer.get(field))
            for field in schema.EMPLOYER_FIELDS
        ]),
        list(EMPLOYEE_HEADERS),
    ]

    seen = set()

    for employee in employees:

        record = format_employee_record(
            employee
        )

        employee_id = record[0]

        if employee_id in seen:

            raise ValueError(
                "Duplicate employee identification."
            )

        seen.add(employee_id)

        records.append(record)

    if any(
        len(record) != schema.COLUMN_COUNT
        for record in records
    ):

        raise ValueError(
            "Unexpected CSV record width."
        )

    stream = io.StringIO(newline="")

    writer = csv.writer(
        stream,
        delimiter=",",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator=FORMAT_LINE_ENDING,
    )

    writer.writerows(records)

    return stream.getvalue().encode(
        FORMAT_ENCODING,
        errors="strict",
    )


def generate_production_csv(report):

    # Deliberately disabled until evidence,
    # permission and filing requirements are met.

    raise PermissionError(
        "Production PACO export is not enabled."
    )
