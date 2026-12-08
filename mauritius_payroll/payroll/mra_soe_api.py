"""Read-only Mauritius SOE preview API."""

from collections import Counter

import frappe

from frappe.utils import getdate, today

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)

from mauritius_payroll.payroll.annual_reporting import (
    get_income_year_dates,
)

from mauritius_payroll.payroll.annual_reporting_financials import (
    make_issue,
)

from mauritius_payroll.payroll.soe_annual_reporting import (
    build_annual_soe_reporting,
)

from mauritius_payroll.payroll.soe_classification import (
    SOE_FIELDS,
    SOE_DETAIL_REQUIRED,
)

from mauritius_payroll.payroll.mra_roe_master_data import (
    collect_roe_master_data,
)

from mauritius_payroll.payroll.mra_roe_api import (
    normalise_preview,
    public_issue,
    public_employee_identity,
    mask_identifier,
)

from mauritius_payroll.payroll.annual_reporting_reconciliation import (
    summarise_reporting_issues,
)


API_VERSION = "1.0"


def project_fields(data, fields):

    return {
        field: data.get(field)
        for field in fields
    }


def safe_issue(item):

    result = public_issue(item)

    # Avoid exposing arbitrary supporting evidence
    # messages or confidential document contents.

    result["message"] = str(
        result.get("code", "Review required")
    ).replace("_", " ").capitalize()

    return result


def public_soe_identity(identity):

    result = public_employee_identity(identity)

    result["issues"] = [
        safe_issue(item)
        for item in identity["issues"]
    ]

    return result


def public_coverage(months):

    return [
        {
            "month": month["month"],
            "status": month["status"],
            "sources": [
                project_fields(source, (
                    "source_type",
                    "source_name",
                    "source_row",
                    "included_in_totals",
                ))
                for source in month["sources"]
            ],
        }
        for month in months
    ]


def public_financial_details(allocation):

    if not allocation["allocation_complete"]:

        return {
            field: []
            for field in SOE_DETAIL_REQUIRED
        }

    return {
        field: [
            project_fields(detail, (
                "description",
                "amount",
                "source",
                "roe_field",
            ))
            for detail in allocation["details"].get(
                field, []
            )
        ]
        for field in SOE_DETAIL_REQUIRED
    }


def build_soe_source_preview(row):

    sources = row["resolved_sources"]
    allocations = row["soe_allocations"]
    prgf_records = row["prgf_records"]
    paye_records = row["paye_records"]
    exemptions = row["exemption_records"]

    if len({
        len(sources),
        len(allocations),
        len(prgf_records),
        len(paye_records),
        len(exemptions),
    }) != 1:

        frappe.throw(
            "SOE preview evidence count mismatch."
        )

    results = []

    for source, allocation, prgf, paye, exempt in zip(
        sources,
        allocations,
        prgf_records,
        paye_records,
        exemptions,
    ):

        result = project_fields(source, (
            "source_type",
            "source_name",
            "source_detail",
            "payroll_month",
            "evidence_type",
            "evidence_available",
            "verification_document",
        ))

        result.update({
            "soe_verification_document":
                allocation["soe_verification_document"],

            "allocation_complete":
                allocation["allocation_complete"],

            "classified_total":
                allocation["classified_total"],

            "financial_breakdown":
                allocation["financial_breakdown"],

            "details":
                public_financial_details(allocation),

            "recorded_prgf":
                prgf["recorded_prgf"],

            "reviewed_prgf":
                prgf["reviewed_prgf"],

            "recorded_paye":
                paye.get("recorded_paye"),

            "reviewed_exempt_amount":
                exempt.get("reviewed_exempt_amount"),

            "issues": [
                safe_issue(item)
                for evidence in (
                    source,
                    allocation,
                    prgf,
                    paye,
                    exempt,
                )
                for item in evidence.get("issues", [])
            ],

            "issue_ready": False,
        })

        results.append(result)

    return results


def build_soe_employee_preview(row, identity):

    employee = frappe.get_doc(
        "Employee", row["employee"]
    )

    employee.check_permission("read")

    if employee.company != identity["company"]:

        frappe.throw(
            "SOE employee company mismatch."
        )

    issues = [
        safe_issue(item)
        for item in (
            row["issues"] + identity["issues"]
        )
    ]

    issues.append(make_issue(
        "SOE_ISSUANCE_NOT_ENABLED",
        "Production SOE issuance is not enabled.",
    ))

    sources = build_soe_source_preview(row)

    coverage = Counter(
        month["status"]
        for month in row["months"]
    )

    details = {
        field: []
        for field in SOE_DETAIL_REQUIRED
    }

    for source in sources:

        for field in SOE_DETAIL_REQUIRED:

            for detail in source["details"][field]:

                details[field].append({
                    **detail,
                    "payroll_month":
                        source["payroll_month"],
                    "source_name":
                        source["source_name"],
                })

    return {
        "employee": row["employee"],
        "employee_name": employee.employee_name,

        "identity": public_soe_identity(identity),

        "employment": {
            "date_of_joining":
                employee.date_of_joining,
            "relieving_date":
                employee.get("relieving_date"),
            "historical_dates_verified": False,
        },

        "months": public_coverage(row["months"]),
        "coverage_summary": dict(coverage),
        "sources": sources,

        "source_record_count":
            row["source_record_count"],

        "allocated_source_count":
            row["allocated_source_count"],

        "unallocated_source_count":
            row["unallocated_source_count"],

        "recorded_gross_subtotal":
            row["recorded_gross_subtotal"],

        "classified_subtotal":
            row["classified_subtotal"],

        "complete_source_total":
            row["complete_source_total"],

        "financial_category_totals":
            row["financial_category_totals"],

        "financial_details": details,

        "recorded_prgf":
            row["prgf_totals"]["recorded_subtotal"],

        "reviewed_prgf":
            row["prgf_totals"]["reviewed_subtotal"],

        "prgf_totals": row["prgf_totals"],

        "recorded_paye":
            row["recorded_paye_totals"][
                "known_subtotal"
            ],

        "recorded_edf":
            row["recorded_edf_amount"],

        "edf_status":
            row["edf_evidence"]["declaration_status"],

        "reviewed_exemption_totals":
            row["exemption_totals"],

        "tax_summary": project_fields(
            row["tax_summary"],
            (
                "classified_emoluments",
                "reviewed_exempt_emoluments",
                "emoluments_after_exemptions",
                "recorded_edf",
                "recorded_paye",
                "verified_annual_emoluments",
                "verified_annual_exempt_emoluments",
                "verified_annual_edf",
                "verified_annual_paye",
                "paye_remitted",
            ),
        ),

        "verified_annual_total": None,
        "verified_annual_prgf": None,
        "verified_annual_paye": None,

        "blocking_issue_count": sum(
            item.get("severity") != "Warning"
            for item in issues
        ),

        "issues": issues,
        "status": "Review Required",
        "issue_ready": False,
        "export_ready": False,
    }


@frappe.whitelist()
def get_soe_preview(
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

        frappe.throw(
            "Income year must be YYYY."
        )

    year = end.year

    if year < 2025:

        frappe.throw(
            "SOE preview currently supports "
            "income year 2025 onwards."
        )

    current_date = getdate(today())

    try:

        cutoff = getdate(
            as_of_date or current_date
        )

    except (ValueError, TypeError):

        frappe.throw(
            "Invalid reporting cutoff date."
        )

    if cutoff > current_date:

        frappe.throw(
            "Reporting cutoff cannot be in the future."
        )

    if cutoff < start:

        frappe.throw(
            "Reporting cutoff precedes the income year."
        )

    if cutoff != current_date and cutoff < end:

        frappe.throw(
            "Retrospective interim cutoffs "
            "are not yet supported."
        )

    report = build_annual_soe_reporting(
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
        build_soe_employee_preview(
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

    employer_values = project_fields(
        employer["values"],
        (
            "employer_name",
            "ern",
            "brn",
            "declarant",
            "income_year",
        ),
    )

    for field in ("ern", "brn"):

        employer_values[field] = mask_identifier(
            employer_values.get(field)
        )

    employer_issues = [
        safe_issue(item)
        for item in employer["issues"]
    ]

    employer_issues.append(make_issue(
        "SOE_PREVIEW_ONLY",
        "Recorded figures are not approved "
        "statutory statement amounts.",
    ))

    employer_issues.append(make_issue(
        "SOE_MASTER_DATA_REVIEW",
        "SOE-specific identification and "
        "signatory information require review.",
    ))

    if not report["year_complete"]:

        employer_issues.append(make_issue(
            "SOE_INCOME_YEAR_INCOMPLETE",
            "The income year is incomplete. "
            "Current results are interim figures.",
        ))

    excluded = {
        (
            source["source_type"],
            source["source_name"],
            source.get("source_row"),
        )
        for row in rows
        for month in row["months"]
        for source in month["sources"]
        if source["included_in_totals"] is False
    }

    result = {
        "api_version": API_VERSION,
        "return_type": "SOE",
        "company": company,
        "income_year": year,
        "currency": "MUR",

        "start_date": report["start_date"],
        "end_date": report["end_date"],
        "as_of_date": report["as_of_date"],
        "year_complete": report["year_complete"],

        "preview_only": True,
        "strict_as_of_filtering": False,
        "completed_period_filtering": True,

        "actual_payment_attribution_verified": False,

        "financial_fields": list(SOE_FIELDS),

        "detail_fields": sorted(
            SOE_DETAIL_REQUIRED
        ),

        "summary": {
            "employee_count": len(rows),

            "source_record_count":
                report["source_record_count"],

            "recorded_gross": sum(
                row["recorded_gross_subtotal"]
                for row in rows
            ),

            "classified_subtotal":
                report["classified_subtotal"],

            "allocated_source_count":
                report["allocated_source_count"],

            "unallocated_source_count":
                report["unallocated_source_count"],

            "recorded_prgf":
                report["prgf_totals"][
                    "recorded_subtotal"
                ],

            "reviewed_prgf":
                report["prgf_totals"][
                    "reviewed_subtotal"
                ],

            "recorded_paye":
                report["recorded_paye_totals"][
                    "known_subtotal"
                ],

            "recorded_edf":
                report["edf_totals"][
                    "known_subtotal"
                ],

            "edf_known_count":
                report["edf_totals"]["known_records"],

            "edf_missing_count":
                report["edf_totals"]["missing_records"],

            "coverage_summary": dict(coverage),

            "missing_payroll_months":
                coverage.get("Missing Payroll", 0),

            "cutoff_excluded_source_count":
                len(excluded),

            "complete_employee_identity_count":
                master["complete_employee_count"],

            "incomplete_employee_identity_count":
                master["incomplete_employee_count"],

            "master_data_complete": False,

            "verified_annual_total": None,
            "verified_annual_paye": None,
            "verified_annual_prgf": None,
        },

        "employer": {
            "company_setup":
                employer["company_setup"],

            "values": employer_values,

            "identity_complete":
                employer["identity_complete"],

            "soe_identity_complete": False,

            "issues": employer_issues,
        },

        "financial_category_totals":
            report["financial_category_totals"],

        "prgf_totals":
            report["prgf_totals"],

        "reconciliation": {
            "bank_reconciled": False,
            "gl_reconciled": False,
            "mra_remittance_reconciled": False,
        },

        "issue_summary":
            summarise_reporting_issues(rows),

        "rows": rows,

        "issuance_status": "Blocked",
        "issue_ready": False,
        "export_ready": False,
    }

    return normalise_preview(result)
