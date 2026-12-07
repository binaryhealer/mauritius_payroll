"""Mauritius monthly PACO return preparation.

Read-only development preview.
Production filing remains disabled.
"""

from collections import Counter
from decimal import Decimal

import frappe

from frappe.utils import getdate, get_first_day

from mauritius_payroll.payroll import (
    statutory_reporting as sr,
    mra_paco_schema as schema,
    mra_paco_financials as financials,
)


def issue(code, field, message):

    return schema.issue(
        code, field, message
    )


def prepare_employer(company, month):

    company_doc = frappe.get_doc(
        "Company", company
    )

    company_doc.check_permission("read")

    setup_names = frappe.get_list(
        "Mauritius Payroll Company Setup",
        filters={"company": company},
        pluck="name",
        limit_page_length=2,
    )

    issues = []

    setup = None

    if len(setup_names) != 1:

        issues.append(
            issue(
                "PACO_COMPANY_SETUP_REQUIRED",
                "employer",
                "Exactly one readable payroll company "
                "setup is required.",
            )
        )

    else:

        setup = frappe.get_doc(
            "Mauritius Payroll Company Setup",
            setup_names[0],
        )

        setup.check_permission("read")

    def value(fieldname):

        if setup is None:
            return None

        return setup.get(fieldname)

    values = {
        "ern": value("mra_ern"),
        "brn": value("mra_brn"),
        "employer_name": company_doc.company_name,
        "tax_period": month.strftime("%y%m"),
        "telephone": value("mra_reporting_phone"),
        "mobile": value("mra_reporting_mobile"),
        "declarant": value("mra_declarant_name"),
        "email": value("mra_reporting_email"),
    }

    issues.extend(
        schema.validate_employer(values)
    )

    return {
        "values": values,
        "issues": issues,
        "master_data_source": "Current Company Setup",
        "export_ready": False,
    }


def prepare_employee_identity(row):

    employee = frappe.get_doc(
        "Employee", row["employee"]
    )

    employee.check_permission("read")

    issues = []

    if employee.company != row["company"]:

        issues.append(
            issue(
                "PACO_EMPLOYEE_COMPANY_MISMATCH",
                "employee_id",
                "Current employee company differs "
                "from submitted payroll.",
            )
        )

    employment_type = employee.get(
        "custom_mauritius_mra_employment_type"
    )

    full_time = {
        "Full Time": "Y",
        "Part Time": "N",
    }.get(employment_type)

    other_names = " ".join(
        str(value).strip()
        for value in (
            employee.first_name,
            employee.middle_name,
        )
        if value
    )

    id_type = employee.get(
        "custom_mauritius_mra_id_type"
    )

    if id_type not in (
        "National Identity Card (NIC)",
        "Non-Citizen Identification (NCID)",
        "MRA Issued Identification",
    ):

        issues.append(
            issue(
                "PACO_EMPLOYEE_ID_TYPE_REQUIRED",
                "employee_id",
                "Employee identification type "
                "requires verification.",
            )
        )

    values = {
        "employee_id": employee.get(
            "custom_mauritius_mra_employee_id"
        ),
        "surname": employee.last_name,
        "other_names": other_names,
        "contribution_code": employee.get(
            "custom_mauritius_mra_contribution_code"
        ),
        "pay_code": (
            "M"
            if row.get("payroll_frequency") == "Monthly"
            else None
        ),
        "frequency": (
            "1"
            if row.get("payroll_frequency") == "Monthly"
            else None
        ),
        "full_time_employment": full_time,
    }

    return values, issues


def prepare_employee_row(row):

    identity, identity_issues = (
        prepare_employee_identity(row)
    )

    financial = (
        financials.prepare_financial_columns(row)
    )

    values = {
        **identity,
        **financial["values"],
    }

    assert set(values) == set(
        schema.EMPLOYEE_FIELDS
    )

    values = {
        field: values[field]
        for field in schema.EMPLOYEE_FIELDS
    }

    issues = [
        *row.get("issues", []),
        *identity_issues,
        *financial["issues"],
        *schema.validate_employee(values),
    ]

    return {
        "employee": row["employee"],
        "employee_name": row["employee_name"],
        "source_name": row["source_name"],
        "values": values,
        "issues": issues,
        "financial_columns_complete": (
            financial["financial_columns_complete"]
        ),
        "pending_financial_fields": (
            financial["pending_fields"]
        ),
        "master_data_source": "Current Employee",
        "reporting_status": (
            "Review Required"
            if issues else "Preview Complete"
        ),
        "export_ready": False,
    }


def flag_duplicate_employee_ids(rows):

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

            row["issues"].append(
                issue(
                    "PACO_DUPLICATE_EMPLOYEE_ID",
                    "employee_id",
                    "Duplicate employee identification "
                    "within the proposed return.",
                )
            )

            row["reporting_status"] = (
                "Review Required"
            )


def summarise_financial_columns(rows):

    totals = {}

    for field in schema.FINANCIAL_WIDTHS:

        known = [
            row["values"][field]
            for row in rows
            if row["values"][field] is not None
        ]

        missing = len(rows) - len(known)

        subtotal = sum(
            known, Decimal(0)
        )

        totals[field] = {
            "known_subtotal": subtotal,
            "known_rows": len(known),
            "missing_rows": missing,
            "complete_total": (
                subtotal
                if rows and missing == 0
                else None
            ),
        }

    return totals


def prepare_monthly_paco_return(company, month):

    sr.validate_reporting_access(company)

    month = getdate(
        get_first_day(getdate(month))
    )

    employer = prepare_employer(
        company, month
    )

    report = sr.collect_monthly_salary_slips(
        company, month
    )

    rows = [
        prepare_employee_row(row)
        for row in report["rows"]
    ]

    flag_duplicate_employee_ids(rows)

    issues = list(
        report.get("issues") or []
    )

    issues.append(
        issue(
            "PACO_PREVIEW_ONLY",
            "return",
            "Production filing is not enabled.",
        )
    )

    issues.append(
        issue(
            "PACO_HISTORICAL_COVERAGE_REVIEW",
            "return",
            "Preview covers submitted Salary Slips. "
            "Imported history and supplementary payment "
            "coverage require separate reconciliation.",
        )
    )

    issues.append(
        issue(
            "PACO_MASTER_DATA_REVIEW",
            "return",
            "Current employer and employee details "
            "require confirmation for the reporting period.",
        )
    )

    if not rows:

        issues.append(
            issue(
                "PACO_NO_PAYROLL_ROWS",
                "return",
                "No submitted Salary Slips found.",
            )
        )

    return {
        "return_type": "MRA PACO",
        "format_version": schema.FORMAT_VERSION,
        "company": company,
        "reporting_month": str(month),
        "tax_period": month.strftime("%y%m"),
        "employer": employer,
        "columns": list(schema.EMPLOYEE_FIELDS),
        "rows": rows,
        "employee_row_count": len(rows),
        "financially_complete_rows": sum(
            row["financial_columns_complete"]
            for row in rows
        ),
        "rows_requiring_review": sum(
            bool(row["issues"])
            for row in rows
        ),
        "totals": summarise_financial_columns(rows),
        "issues": issues,
        "reporting_status": "Development Preview",
        "export_ready": False,
    }
