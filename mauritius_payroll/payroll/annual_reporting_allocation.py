"""Consolidated annual ROE financial allocation."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_sources import (
    build_annual_source_evidence,
)

from mauritius_payroll.payroll.roe_financials import (
    COLUMN_FIELDS,
    allocate_roe_financials,
)


ZERO = Decimal("0")

FINANCIAL_FIELDS = tuple(COLUMN_FIELDS.values())


def resolve_source_financials(source):

    result = {
        "employee": source["employee"],
        "company": source["company"],
        "payroll_month": source["payroll_month"],
        "source_type": source["source_type"],
        "source_name": source["source_name"],
        "source_detail": source.get("source_detail"),
        "evidence_type": source["evidence_type"],
        "verification_document":
            source.get("verification_document"),
        "financial_breakdown": {
            fieldname: None
            for fieldname in FINANCIAL_FIELDS
        },
        "known_subtotals": {
            fieldname: None
            for fieldname in FINANCIAL_FIELDS
        },
        "classified_total": None,
        "allocation_complete": False,
        "issues": [],
        "export_ready": False,
    }

    if not source["evidence_available"]:

        result["issues"].append(make_issue(
            "ROE_FINANCIAL_EVIDENCE_REQUIRED",
            "Verified annual financial evidence is required.",
        ))

        return result

    snapshot = source.get("snapshot")

    if not isinstance(snapshot, dict):

        frappe.throw(
            "Annual financial evidence snapshot is invalid."
        )

    evidence_type = source["evidence_type"]

    if evidence_type == "Frozen Salary Slip Snapshot":

        allocated = allocate_roe_financials(snapshot)

        result["issues"].extend(
            allocated.get("issues", [])
        )

        known = allocated.get("known_subtotals", {})

        for fieldname in FINANCIAL_FIELDS:

            result["known_subtotals"][fieldname] = amount(
                known.get(fieldname)
            )

        if not allocated.get("classification_complete"):

            return result

        breakdown = allocated["values"]

    elif evidence_type == "Approved Historical Verification":

        if (
            snapshot.get("approved") is not True
            or snapshot.get("supporting_files_protected")
                is not True
            or snapshot.get(
                "financial_reconciliation", {}
            ).get("financials_reconciled") is not True
        ):

            frappe.throw(
                "Historical annual financial approval is invalid."
            )

        breakdown = snapshot["financial_breakdown"]

    else:

        frappe.throw(
            "Unsupported annual financial evidence type."
        )

    values = {
        fieldname: amount(breakdown.get(fieldname))
        for fieldname in FINANCIAL_FIELDS
    }

    invalid = [
        fieldname
        for fieldname, value in values.items()
        if value is None
    ]

    if invalid:

        result["issues"].append(make_issue(
            "ROE_INVALID_FINANCIAL_BREAKDOWN",
            "Annual financial allocation contains missing "
            "or invalid amounts.",
            fields=invalid,
        ))

        return result

    total = sum(values.values(), ZERO)

    if evidence_type == "Approved Historical Verification":

        expected = amount(
            snapshot["financial_reconciliation"][
                "classified_total"
            ]
        )

        if expected is None or total != expected:

            frappe.throw(
                "Approved annual financial total mismatch."
            )

    result.update({
        "financial_breakdown": values,
        "known_subtotals": dict(values),
        "classified_total": total,
        "allocation_complete": True,
    })

    return result


def summarise_annual_allocations(allocations):

    totals = {}

    complete_count = sum(
        bool(row["allocation_complete"])
        for row in allocations
    )

    for fieldname in FINANCIAL_FIELDS:

        known = [
            row["financial_breakdown"][fieldname]
            for row in allocations
            if (
                row["allocation_complete"]
                and row["financial_breakdown"][fieldname]
                    is not None
            )
        ]

        subtotal = sum(known, ZERO)

        totals[fieldname] = {
            "classified_subtotal": subtotal,
            "known_records": len(known),
            "missing_records":
                len(allocations) - len(known),
            "complete_source_total": (
                subtotal
                if allocations
                and len(known) == len(allocations)
                else None
            ),
            "verified_annual_total": None,
        }

    return {
        "financial_category_totals": totals,
        "allocated_source_count": complete_count,
        "unallocated_source_count":
            len(allocations) - complete_count,
        "classified_subtotal": sum(
            (
                row["classified_total"]
                for row in allocations
                if row["allocation_complete"]
            ),
            ZERO,
        ),
        "all_sources_allocated": (
            bool(allocations)
            and complete_count == len(allocations)
        ),
        "verified_annual_total": None,
        "export_ready": False,
    }


def build_annual_financial_allocation(
    company,
    income_year,
    as_of_date=None,
):

    report = build_annual_source_evidence(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    rows = []

    for employee_row in report["rows"]:

        allocations = []
        issues = list(employee_row["issues"])

        for source in employee_row["resolved_sources"]:

            allocation = resolve_source_financials(
                source
            )

            allocations.append(allocation)

            for issue in allocation["issues"]:

                issues.append({
                    **issue,
                    "source_name": source["source_name"],
                    "month": source["payroll_month"],
                })

        rows.append({
            **employee_row,
            "financial_allocations": allocations,
            **summarise_annual_allocations(allocations),
            "issues": issues,
            "export_ready": False,
        })

    all_allocations = [
        allocation
        for row in rows
        for allocation in row["financial_allocations"]
    ]

    return {
        **report,
        **summarise_annual_allocations(all_allocations),
        "rows": rows,
        "export_ready": False,
    }
