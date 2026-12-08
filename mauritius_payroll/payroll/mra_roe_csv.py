"""Annual MRA ROE CSV rendering.

Internal rendering only.
Production filing remains disabled.
"""

import csv
import io

from decimal import Decimal

import frappe

from mauritius_payroll.payroll import mra_roe_schema as schema


def format_text(value):

    if value is None:
        return ""

    return str(value).strip()


def format_money(value):

    if value is None or value == "":

        frappe.throw(
            "Missing ROE financial amount."
        )

    number = Decimal(str(value))

    if (
        not number.is_finite()
        or number < 0
        or number != number.to_integral_value()
    ):

        frappe.throw(
            "ROE financial amount requires "
            "whole-rupee validation."
        )

    if number == 0:
        return "0"

    return format(number, ".0f")


def pad_employer_row(values):

    values = list(values)

    if len(values) > schema.EMPLOYER_COLUMN_COUNT:

        frappe.throw(
            "Invalid ROE employer row width."
        )

    return values + [
        ""
    ] * (
        schema.EMPLOYER_COLUMN_COUNT
        - len(values)
    )


def _render_csv_bytes(employer, employees):

    employees = list(employees)

    validation = schema.validate_return(
        employer,
        employees,
    )

    if not validation["structure_valid"]:

        frappe.throw(
            "ROE CSV structural validation failed."
        )

    buffer = io.StringIO(newline="")

    writer = csv.writer(
        buffer,
        delimiter=",",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\r\n",
    )

    writer.writerow(
        pad_employer_row([
            schema.SOURCE,
            schema.STATEMENT_TYPE,
            schema.FORMAT_VERSION,
        ])
    )

    writer.writerow(
        pad_employer_row(
            schema.EMPLOYER_HEADERS
        )
    )

    employer_values = [
        format_money(employer[fieldname])
        if fieldname == "total_paye"
        else format_text(employer.get(fieldname))
        for fieldname in schema.EMPLOYER_FIELDS
    ]

    writer.writerow(
        pad_employer_row(employer_values)
    )

    writer.writerow(
        schema.EMPLOYEE_HEADERS
    )

    for employee in employees:

        values = [
            format_money(employee[fieldname])
            if fieldname in schema.FINANCIAL_FIELDS
            else format_text(employee.get(fieldname))
            for fieldname in schema.EMPLOYEE_FIELDS
        ]

        if len(values) != schema.EMPLOYEE_COLUMN_COUNT:

            frappe.throw(
                "Invalid ROE employee row width."
            )

        writer.writerow(values)

    return buffer.getvalue().encode("ascii")


def generate_roe_csv(company, income_year):

    # Deliberate release safeguard.
    # Never expose an incomplete annual return.

    frappe.throw(
        "Production ROE export is disabled pending "
        "statutory validation and filing approval."
    )
