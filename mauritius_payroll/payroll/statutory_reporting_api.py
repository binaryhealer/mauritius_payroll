"""Read-only Mauritius statutory reporting API."""

import frappe

from datetime import date
from decimal import Decimal


RETURN_TYPES = (
    "PACO",
    "PAYE",
    "CONT",
    "PRGF",
)


def validate_month(month):

    if not isinstance(month, str):

        frappe.throw(
            "Reporting month is required."
        )

    month = month.strip()

    if len(month) == 7:
        month += "-01"

    try:
        parsed = date.fromisoformat(month)

    except ValueError:
        frappe.throw(
            "Invalid reporting month."
        )

    return parsed.replace(day=1).isoformat()


def normalise_output(value):

    if isinstance(value, Decimal):
        return format(value, "f")

    if isinstance(value, dict):
        return {
            key: normalise_output(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            normalise_output(item)
            for item in value
        ]

    return value


def normalise_report(report):

    rows = report.get("rows") or []

    for row in rows:

        if "validation_issues" in row:

            row["issues"] = [
                *row.get("validation_issues", []),
                *row.get("shared_review_issues", []),
            ]

        row["review_issue_count"] = len(
            row.get("issues") or []
        )

        row["export_ready"] = False

    report["summary"] = {
        "employee_count": len(rows),
        "complete_rows": report.get(
            "financially_complete_rows",
            report.get("complete_rows", 0),
        ),
        "review_rows": sum(
            bool(row.get("issues"))
            for row in rows
        ),
        "employer_issue_count": len(
            report.get("employer", {}).get(
                "issues", []
            )
        ),
        "return_issue_count": len(
            report.get("issues") or []
        ),
    }

    report["export_ready"] = False

    return normalise_output(report)


@frappe.whitelist()
def get_reporting_preview(
    company,
    month,
    return_type="PACO",
):

    from mauritius_payroll.payroll import (
        statutory_reporting as sr,
        mra_paco_return as paco,
        mra_separate_returns as separate,
        mra_prgf_return as prgf,
    )

    if not isinstance(company, str) or not company.strip():

        frappe.throw(
            "Company is required."
        )

    company = company.strip()

    sr.validate_reporting_access(company)

    if return_type not in RETURN_TYPES:

        frappe.throw(
            "Unsupported statutory return."
        )

    month = validate_month(month)

    if return_type == "PACO":

        report = paco.prepare_monthly_paco_return(
            company, month
        )

    elif return_type in ("PAYE", "CONT"):

        report = separate.prepare_monthly_separate_return(
            company, month, return_type
        )

    else:

        report = prgf.prepare_monthly_prgf_return(
            company, month
        )

    return normalise_report(report)
