"""Separate monthly MRA PAYE and CONT returns.

Reuses the shared PACO reporting infrastructure.
Development previews only. Production export disabled.
"""

import csv
import io

from collections import Counter

from mauritius_payroll.payroll import (
    mra_paco_schema as schema,
    mra_paco_csv as pc,
)


PAYE_FIELDS = (
    "employee_id",
    "surname",
    "other_names",
    "emoluments_excluding_travelling",
    "paye",
    "full_time_employment",
    "solidarity_levy",
    "emoluments_excluding_exemptions",
)

CONT_FIELDS = (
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
    "eoy_qualifying_bonus",
    "eoy_csg",
)


PAYE_HEADERS = (
    "Employee ID",
    "Surname of Employee",
    "Other Names of Employee",
    pc.EMPLOYEE_HEADERS[12],
    "PAYE for Income Tax(MUR)",
    "Full Time Employment",
    "PAYE for Solidarity Levy(MUR)",
    pc.EMPLOYEE_HEADERS[18],
)


CONT_HEADERS = (
    "Employee ID",
    "Surname of Employee",
    "Other Names of Employee",
    "Wage Bill excluding Wage Relativity Adjustment and Special Allowance 2024 (MUR)",
    "Wage Relativity Adjustment (MUR)",
    "Total Wage Bill (MUR)",
    "Contribution Code",
    "Pay Code",
    "Frequency ",
    "Contribution Sociale Genéralisée Amount (CSG) (MUR)",
    "National Savings Fund Amount (NSF) (MUR)",
    "LEVY Applicable? (Y/N)",
    "End of Year Bonus excluding Special Allowance 2024 (MUR)",
    "Contribution Sociale Genéralisée Amount (CSG) on End of Year Bonus (MUR)",
)


FORMATS = {
    "PAYE": {
        "fields": PAYE_FIELDS,
        "headers": PAYE_HEADERS,
        "width": 8,
    },
    "CONT": {
        "fields": CONT_FIELDS,
        "headers": CONT_HEADERS,
        "width": 14,
    },
}


def get_format(return_type):

    if return_type not in FORMATS:

        raise ValueError(
            "Unsupported separate return type."
        )

    return FORMATS[return_type]


def project_employee_values(return_type, values):

    config = get_format(return_type)

    return {
        field: values.get(field)
        for field in config["fields"]
    }


def validate_employee(return_type, values):

    get_format(return_type)

    issues = []

    schema.validate_text(
        values,
        "employee_id",
        14,
        issues,
        pattern=r"[A-Z0-9]{1,14}",
    )

    schema.validate_text(
        values, "surname", 80, issues
    )

    schema.validate_text(
        values, "other_names", 80, issues
    )

    fields = get_format(return_type)["fields"]

    amounts = {
        field: schema.validate_whole_rupees(
            values,
            field,
            schema.FINANCIAL_WIDTHS[field],
            issues,
        )
        for field in fields
        if field in schema.FINANCIAL_WIDTHS
    }

    if return_type == "PAYE":

        if schema.as_text(
            values.get("full_time_employment")
        ) not in ("Y", "N"):

            issues.append(
                schema.issue(
                    "INVALID_YES_NO_VALUE",
                    "full_time_employment",
                    "Value must be Y or N.",
                )
            )

        if amounts["solidarity_levy"] not in (
            None, 0
        ):

            issues.append(
                schema.issue(
                    "INVALID_SOLIDARITY_LEVY",
                    "solidarity_levy",
                    "Solidarity levy must be zero or blank.",
                )
            )

    else:

        code = schema.as_text(
            values.get("contribution_code")
        )

        allowed = (
            *schema.STANDARD_CONTRIBUTION_CODES,
            *schema.SPECIAL_CONTRIBUTION_CODES,
        )

        if code not in allowed:

            issues.append(
                schema.issue(
                    "INVALID_CONTRIBUTION_CODE",
                    "contribution_code",
                    "Contribution code is missing or invalid.",
                )
            )

        elif code != "S":

            issues.append(
                schema.issue(
                    "SPECIAL_CONTRIBUTION_REVIEW",
                    "contribution_code",
                    "Special contribution treatment requires review.",
                )
            )

        if schema.as_text(
            values.get("pay_code")
        ) != "M":

            issues.append(
                schema.issue(
                    "UNSUPPORTED_PAY_CODE",
                    "pay_code",
                    "Only monthly payroll is supported.",
                )
            )

        if schema.as_text(
            values.get("frequency")
        ) != "1":

            issues.append(
                schema.issue(
                    "INVALID_MONTHLY_FREQUENCY",
                    "frequency",
                    "Monthly frequency must be 1.",
                )
            )

        if schema.as_text(
            values.get("levy_applicable")
        ) not in ("Y", "N"):

            issues.append(
                schema.issue(
                    "INVALID_YES_NO_VALUE",
                    "levy_applicable",
                    "Value must be Y or N.",
                )
            )

        before = amounts[
            "wage_bill_before_relativity"
        ]

        adjustment = amounts[
            "wage_relativity_adjustment"
        ]

        total = amounts["total_wage_bill"]

        if all(
            amount is not None
            for amount in (
                before, adjustment, total
            )
        ):

            if before + adjustment != total:

                issues.append(
                    schema.issue(
                        "WAGE_BILL_RECONCILIATION_FAILED",
                        "total_wage_bill",
                        "Wage bill amounts do not reconcile.",
                    )
                )

        if (
            total == 0
            and amounts["eoy_qualifying_bonus"] == 0
        ):

            issues.append(
                schema.issue(
                    "ZERO_WAGE_BILL_REVIEW",
                    "total_wage_bill",
                    "Zero wage bill requires review.",
                )
            )

    return issues


def prepare_monthly_separate_return(
    company, month, return_type
):

    from mauritius_payroll.payroll import (
        mra_paco_return as paco,
    )

    config = get_format(return_type)

    joint = paco.prepare_monthly_paco_return(
        company, month
    )

    rows = []

    for original in joint["rows"]:

        values = project_employee_values(
            return_type,
            original["values"],
        )

        issues = validate_employee(
            return_type,
            values,
        )

        pending = [
            field
            for field in config["fields"]
            if (
                values[field] is None
                or values[field] == ""
            )
            and field != "solidarity_levy"
        ]

        rows.append({
            "employee": original["employee"],
            "employee_name": original["employee_name"],
            "source_name": original["source_name"],
            "values": values,
            "validation_issues": issues,
            "shared_review_issues": original["issues"],
            "pending_fields": pending,
            "columns_complete": not pending,
            "reporting_status": "Review Required",
            "export_ready": False,
        })

    counts = Counter(
        schema.as_text(
            row["values"].get("employee_id")
        )
        for row in rows
        if schema.as_text(
            row["values"].get("employee_id")
        )
    )

    for row in rows:

        employee_id = schema.as_text(
            row["values"].get("employee_id")
        )

        if employee_id and counts[employee_id] > 1:

            row["validation_issues"].append(
                schema.issue(
                    "DUPLICATE_EMPLOYEE_ID",
                    "employee_id",
                    "Duplicate employee identification.",
                )
            )

    return {
        "return_type": return_type,
        "format_version": schema.FORMAT_VERSION,
        "company": company,
        "reporting_month": joint["reporting_month"],
        "tax_period": joint["tax_period"],
        "employer": joint["employer"],
        "columns": list(config["fields"]),
        "rows": rows,
        "employee_row_count": len(rows),
        "complete_rows": sum(
            row["columns_complete"]
            for row in rows
        ),
        "rows_requiring_review": len(rows),
        "totals": {
            field: total
            for field, total in joint["totals"].items()
            if field in config["fields"]
        },
        "issues": list(joint["issues"]),
        "reporting_status": "Development Preview",
        "export_ready": False,
    }


def _render_csv_bytes(
    return_type, employer, employees
):

    config = get_format(return_type)

    width = config["width"]

    if schema.validate_employer(employer):

        raise ValueError(
            "Employer validation failed."
        )

    if not employees:

        raise ValueError(
            "Employee records are required."
        )

    def pad(values):

        values = list(values)

        if len(values) > width:

            raise ValueError(
                "CSV record width exceeded."
            )

        return values + [""] * (
            width - len(values)
        )

    records = [
        pad([
            "MRA",
            return_type,
            schema.FORMAT_VERSION,
        ]),
        pad(pc.EMPLOYER_HEADERS),
        pad([
            schema.as_text(employer.get(field))
            for field in schema.EMPLOYER_FIELDS
        ]),
        list(config["headers"]),
    ]

    seen = set()

    for employee in employees:

        issues = validate_employee(
            return_type, employee
        )

        if issues:

            raise ValueError(
                "Employee validation failed: "
                + str(issues)
            )

        employee_id = schema.as_text(
            employee.get("employee_id")
        )

        if employee_id in seen:

            raise ValueError(
                "Duplicate employee identification."
            )

        seen.add(employee_id)

        record = []

        for field in config["fields"]:

            value = employee.get(field)

            if field in schema.FINANCIAL_WIDTHS:

                record.append(
                    pc.format_amount(value, field)
                )

            else:

                record.append(
                    schema.as_text(value)
                )

        records.append(record)

    if any(
        len(record) != width
        for record in records
    ):

        raise ValueError(
            "Unexpected record width."
        )

    stream = io.StringIO(newline="")

    writer = csv.writer(
        stream,
        delimiter=",",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator=pc.FORMAT_LINE_ENDING,
    )

    writer.writerows(records)

    return stream.getvalue().encode(
        pc.FORMAT_ENCODING,
        errors="strict",
    )


def generate_production_csv(report):

    raise PermissionError(
        "Production separate return export is not enabled."
    )
