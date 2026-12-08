"""Resolve authoritative annual payroll reporting evidence."""

import frappe

from frappe.utils import getdate, get_last_day

from mauritius_payroll.payroll.annual_reporting_financials import (
    make_issue,
    build_annual_financials,
)

from mauritius_payroll.payroll.annual_reporting_snapshot import (
    get_submitted_annual_reporting_snapshot,
)

from mauritius_payroll.payroll.historical_annual_reader import (
    get_approved_historical_annual_source,
)

from mauritius_payroll.payroll.historical_annual_duplicates import (
    find_verification_conflicts,
)


def resolve_annual_source(record, company, employee):

    source_type = record["source"]
    source_name = record["source_name"]
    month = str(getdate(record["coverage_month"]))

    result = {
        "company": company,
        "employee": employee,
        "payroll_month": month,
        "source_type": source_type,
        "source_name": source_name,
        "source_detail": record.get("source_detail"),
        "evidence_type": "Unverified",
        "verification_document": None,
        "snapshot": None,
        "issues": [],
        "evidence_available": False,
        "export_ready": False,
    }

    if (
        record.get("employee") != employee
        or record.get("company") != company
        or record.get("currency") != "MUR"
    ):

        frappe.throw(
            "Annual reporting source identity mismatch."
        )

    if source_type == "Salary Slip":

        slip = frappe.get_doc(
            "Salary Slip",
            source_name,
        )

        slip.check_permission("read")

        if (
            slip.docstatus != 1
            or slip.employee != employee
            or slip.company != company
            or slip.currency != "MUR"
        ):

            frappe.throw(
                "Invalid annual Salary Slip source."
            )

        if (
            getdate(slip.start_date) < getdate(month)
            or getdate(slip.end_date) > getdate(
                get_last_day(month)
            )
            or slip.payroll_frequency != "Monthly"
        ):

            result["issues"].append(make_issue(
                "ROE_SOURCE_PERIOD_REVIEW",
                "Salary Slip reporting period requires review.",
            ))

            return result

        snapshot = get_submitted_annual_reporting_snapshot(
            slip
        )

        if snapshot is not None:

            conflicts = find_verification_conflicts(
                {
                    "source_type": "Salary Slip",
                    "salary_slip": slip.name,
                    "payroll_opening": None,
                    "employee": employee,
                    "company": company,
                    "payroll_month": month,
                },
                docstatus=1,
            )

            if conflicts["has_conflict"]:

                frappe.throw(
                    "Conflicting annual payroll evidence exists."
                )

            result.update({
                "evidence_type":
                    "Frozen Salary Slip Snapshot",
                "snapshot": snapshot,
                "evidence_available": True,
            })

            return result

        approved = get_approved_historical_annual_source(
            source_type="Salary Slip",
            salary_slip=source_name,
            payroll_month=month,
        )

    elif source_type == "Mauritius Payroll Opening":

        approved = get_approved_historical_annual_source(
            source_type="Payroll Opening",
            payroll_opening=source_name,
            payroll_month=month,
        )

    else:

        result["issues"].append(make_issue(
            "ROE_UNKNOWN_SOURCE",
            "Unsupported annual payroll source.",
        ))

        return result

    if approved is None:

        result["issues"].append(make_issue(
            "ROE_HISTORICAL_APPROVAL_REQUIRED",
            "Historical annual reporting verification is required.",
        ))

        return result

    if (
        approved["employee"] != employee
        or approved["company"] != company
        or approved["payroll_month"] != month
        or not approved["integrity_verified"]
        or not approved["financials_verified"]
        or not approved["supporting_files_verified"]
    ):

        frappe.throw(
            "Approved historical evidence identity mismatch."
        )

    original = approved["snapshot"]["original_source"]

    if source_type == "Mauritius Payroll Opening":

        if (
            original["payroll_opening"] != source_name
            or original["opening_detail"]
                != record.get("source_detail")
        ):

            frappe.throw(
                "Approved Payroll Opening row mismatch."
            )

    elif original["salary_slip"] != source_name:

        frappe.throw(
            "Approved Salary Slip reference mismatch."
        )

    result.update({
        "evidence_type":
            "Approved Historical Verification",
        "verification_document":
            approved["verification_document"],
        "snapshot": approved["snapshot"],
        "evidence_available": True,
    })

    return result


def build_annual_source_evidence(
    company,
    income_year,
    as_of_date=None,
):

    report = build_annual_financials(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    rows = []

    for employee_row in report["rows"]:

        sources = []
        issues = list(employee_row["issues"])

        for record in employee_row["source_records"]:

            resolved = resolve_annual_source(
                record,
                company,
                employee_row["employee"],
            )

            sources.append(resolved)

            for issue in resolved["issues"]:

                issues.append({
                    **issue,
                    "source_name": resolved["source_name"],
                    "month": resolved["payroll_month"],
                })

        available = sum(
            bool(source["evidence_available"])
            for source in sources
        )

        rows.append({
            **employee_row,
            "resolved_sources": sources,
            "evidence_available_count": available,
            "unverified_source_count":
                len(sources) - available,
            "issues": issues,
            "export_ready": False,
        })

    return {
        **report,
        "rows": rows,
        "evidence_available_count": sum(
            row["evidence_available_count"]
            for row in rows
        ),
        "unverified_source_count": sum(
            row["unverified_source_count"]
            for row in rows
        ),
        "export_ready": False,
    }
