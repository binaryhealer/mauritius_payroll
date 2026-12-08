"""Read-only annual ROE preview API."""

from datetime import date, datetime
from decimal import Decimal
from collections import Counter

import frappe

from frappe.utils import getdate, today

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)

from mauritius_payroll.payroll.annual_reporting import (
    get_income_year_dates,
)

from mauritius_payroll.payroll.annual_reporting_reconciliation import (
    build_annual_employer_reconciliation,
    summarise_reporting_issues,
)

from mauritius_payroll.payroll.mra_roe_master_data import (
    collect_roe_master_data,
)

from mauritius_payroll.payroll.annual_reporting_allocation import (
    FINANCIAL_FIELDS,
)


API_VERSION = "1.0"


def normalise_preview(value):

    if isinstance(value, Decimal):

        if not value.is_finite():
            frappe.throw("Invalid preview financial value.")

        return format(value, "f")

    if isinstance(value, (date, datetime)):
        return str(value)

    if isinstance(value, dict):

        return {
            key: normalise_preview(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):

        return [
            normalise_preview(item)
            for item in value
        ]

    return value


def public_issue(item):

    allowed = (
        "code",
        "message",
        "severity",
        "month",
        "field",
        "source_name",
        "source_doctype",
        "source_field",
        "salary_component",
    )

    result = {
        key: item[key]
        for key in allowed
        if key in item
    }

    result.setdefault("severity", "Blocking")

    result.setdefault(
        "message",
        str(result.get("code", "Review required"))
        .replace("_", " ")
        .capitalize(),
    )

    return result


def mask_identifier(value):

    if not value:
        return None

    value = str(value)

    if len(value) <= 4:
        return "*" * len(value)

    return "*" * (len(value) - 4) + value[-4:]


def public_employee_identity(identity):

    values = identity["values"]

    return {
        "employee": identity["employee"],
        "surname": values.get("surname"),
        "other_names": values.get("other_names"),
        "employee_id_masked": mask_identifier(
            values.get("employee_id")
        ),
        "id_type": identity["id_type"],
        "identity_complete":
            identity["identity_complete"],
        "issues": [
            public_issue(item)
            for item in identity["issues"]
        ],
    }


def build_source_preview(row):

    results = []

    for source, allocation in zip(
        row["resolved_sources"],
        row["financial_allocations"],
    ):

        results.append({
            "source_type": source["source_type"],
            "source_name": source["source_name"],
            "source_detail": source.get("source_detail"),
            "payroll_month": source["payroll_month"],
            "evidence_type": source["evidence_type"],
            "evidence_available": source["evidence_available"],
            "verification_document":
                source.get("verification_document"),
            "allocation_complete":
                allocation["allocation_complete"],
            "classified_total":
                allocation["classified_total"],
            "financial_breakdown":
                allocation["financial_breakdown"],
            "issues": [
                public_issue(item)
                for item in (
                    source["issues"]
                    + allocation["issues"]
                )
            ],
        })

    return results


def build_employee_preview(row, identity):

    issues = [
        public_issue(item)
        for item in row["issues"]
    ]

    issues.extend([
        public_issue(item)
        for item in identity["issues"]
    ])

    blocking = sum(
        item["severity"] != "Warning"
        for item in issues
    )

    coverage = Counter(
        month["status"]
        for month in row["months"]
    )

    return {
        "employee": row["employee"],
        "identity": public_employee_identity(identity),
        "months": row["months"],
        "coverage_summary": dict(coverage),
        "sources": build_source_preview(row),
        "source_record_count": row["source_record_count"],
        "evidence_available_count":
            row["evidence_available_count"],
        "unverified_source_count":
            row["unverified_source_count"],
        "allocated_source_count":
            row["allocated_source_count"],
        "unallocated_source_count":
            row["unallocated_source_count"],
        "recorded_gross_subtotal":
            row["recorded_gross_subtotal"],
        "classified_subtotal":
            row["classified_subtotal"],
        "financial_category_totals":
            row["financial_category_totals"],
        "recorded_paye":
            row["paye_totals"]["recorded_paye_subtotal"],
        "recorded_edf":
            row["recorded_edf_amount"],
        "edf_status":
            row["edf_evidence"]["declaration_status"],
        "edf_declaration":
            row["edf_evidence"]["declaration"],
        "reviewed_exemption_totals":
            row["exemption_totals"],
        "historical_paye_totals":
            row["historical_paye_totals"],
        "verified_annual_total": None,
        "verified_annual_paye": None,
        "verified_annual_edf": None,
        "verified_annual_exempt_emoluments": None,
        "blocking_issue_count": blocking,
        "issues": issues,
        "status": (
            "Review Required"
            if blocking
            else "Pending Filing Validation"
        ),
        "export_ready": False,
    }


@frappe.whitelist()
def get_roe_preview(
    company,
    income_year,
    as_of_date=None,
):

    if not isinstance(company, str) or not company.strip():

        frappe.throw("Company is required.")

    company = company.strip()

    validate_reporting_access(company)

    try:

        start, end = get_income_year_dates(
            income_year
        )

    except (ValueError, TypeError):

        frappe.throw("Income year must be YYYY.")

    year = end.year

    if year < 2025:

        frappe.throw(
            "The current ROE format supports "
            "income year 2025 onwards."
        )

    current_date = getdate(today())

    try:

        cutoff = getdate(
            as_of_date or current_date
        )

    except (ValueError, TypeError):

        frappe.throw("Invalid reporting cutoff date.")

    if cutoff > current_date:

        frappe.throw(
            "Reporting cutoff cannot be in the future."
        )

    if cutoff < start:

        frappe.throw(
            "Reporting cutoff precedes the income year."
        )

    # Until strict as-of filtering is implemented,
    # do not offer arbitrary retrospective cutoffs.

    if cutoff != current_date and cutoff < end:

        frappe.throw(
            "Retrospective interim cutoffs are not yet supported."
        )

    report = build_annual_employer_reconciliation(
        company,
        year,
        as_of_date=min(cutoff, end),
    )

    master = collect_roe_master_data(
        company,
        year,
        [
            row["employee"]
            for row in report["rows"]
        ],
    )

    identities = {
        row["employee"]: row
        for row in master["employees"]
    }

    rows = [
        build_employee_preview(
            row,
            identities[row["employee"]],
        )
        for row in report["rows"]
    ]

    coverage = Counter()

    for row in rows:

        coverage.update(
            row["coverage_summary"]
        )

    employer = master["employer"]

    employer_values = dict(
        employer["values"]
    )

    employer_values["ern"] = mask_identifier(
        employer_values.get("ern")
    )

    employer_values["brn"] = mask_identifier(
        employer_values.get("brn")
    )

    employer_values["total_paye"] = None

    employer_issues = [
        public_issue(item)
        for item in report["employer_issues"]
        + employer["issues"]
    ]

    employer_issues.append(public_issue({
        "code": "ROE_PREVIEW_ONLY",
        "severity": "Blocking",
        "message": (
            "Annual reporting is under validation. "
            "Recorded figures are not approved filing amounts."
        ),
    }))

    if not report["year_complete"]:

        employer_issues.append(public_issue({
            "code": "ROE_INTERIM_COVERAGE_REVIEW",
            "severity": "Blocking",
            "message": (
                "Financial totals exclude payroll periods ending "
                "after the cutoff. Actual payment attribution "
                "and statutory verification remain outstanding."
            ),
        }))

    reconciliation = report["employer_reconciliation"]

    excluded_sources = {
        (
            source["source_type"],
            source["source_name"],
            source.get("source_row"),
        )
        for row in rows
        for month in row["months"]
        for source in month["sources"]
        if source.get("included_in_totals") is False
    }

    result = {
        "api_version": API_VERSION,
        "return_type": "ROE",
        "company": company,
        "income_year": year,
        "start_date": report["start_date"],
        "end_date": report["end_date"],
        "as_of_date": report["as_of_date"],
        "year_complete": report["year_complete"],
        "preview_only": True,
        "strict_as_of_filtering": False,
        "completed_period_filtering": True,
        "actual_payment_attribution_verified": False,
        "currency": "MUR",
        "financial_fields": list(FINANCIAL_FIELDS),
        "filing_status": "Blocked",
        "export_ready": False,
        "summary": {
            "employee_count": len(rows),
            "source_record_count":
                report["source_record_count"],
            "recorded_gross":
                reconciliation["recorded_gross_subtotal"],
            "recorded_paye":
                report["paye_totals"]["recorded_paye_subtotal"],
            "opening_paye":
                report["paye_totals"]["opening_paye_subtotal"],
            "salary_slip_paye":
                reconciliation["salary_slip_paye_subtotal"],
            "cutoff_excluded_source_count":
                len(excluded_sources),
            "recorded_edf":
                report["edf_totals"]["known_subtotal"],
            "edf_known_count":
                report["edf_totals"]["known_records"],
            "edf_missing_count":
                report["edf_totals"]["missing_records"],
            "classified_subtotal":
                report["classified_subtotal"],
            "evidence_available_count":
                report["evidence_available_count"],
            "unverified_source_count":
                report["unverified_source_count"],
            "allocated_source_count":
                report["allocated_source_count"],
            "unallocated_source_count":
                report["unallocated_source_count"],
            "missing_payroll_months":
                coverage.get("Missing Payroll", 0),
            "coverage_summary": dict(coverage),
            "master_data_complete":
                master["master_data_complete"],
            "complete_employee_identity_count":
                master["complete_employee_count"],
            "incomplete_employee_identity_count":
                master["incomplete_employee_count"],
            "internal_totals_reconciled":
                reconciliation["internal_totals_reconciled"],
            "verified_annual_total": None,
            "verified_annual_paye": None,
        },
        "employer": {
            "company_setup": employer["company_setup"],
            "values": employer_values,
            "identity_complete":
                employer["identity_complete"],
            "issues": employer_issues,
        },
        "reconciliation": {
            "internal_totals_reconciled":
                reconciliation["internal_totals_reconciled"],
            "check_count": reconciliation["check_count"],
            "passed_checks": reconciliation["passed_checks"],
            "failed_checks": reconciliation["failed_checks"],
            "bank_reconciled": False,
            "gl_reconciled": False,
            "mra_remittance_reconciled": False,
        },
        "financial_category_totals":
            report["financial_category_totals"],
        "issue_summary":
            summarise_reporting_issues(rows),
        "rows": rows,
    }

    return normalise_preview(result)
