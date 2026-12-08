"""Consolidated annual SOE financial evidence."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_sources import (
    build_annual_source_evidence,
)

from mauritius_payroll.payroll.soe_classification import (
    SOE_FIELDS,
    SOE_DETAIL_REQUIRED,
)

from mauritius_payroll.payroll.soe_financials import (
    allocate_soe_financials,
)

from mauritius_payroll.payroll.soe_historical_approval import (
    get_approved_historical_soe,
)


ZERO = Decimal("0")


def reconcile_soe_source_amounts(
    financials,
    expected_cash,
    expected_fringe,
):

    issues = []

    cash = amount(expected_cash)
    fringe = amount(expected_fringe)

    values = {
        field: amount(financials.get(field))
        for field in SOE_FIELDS
    }

    if any(
        value is None for value in values.values()
    ):

        issues.append(make_issue(
            "SOE_SOURCE_BREAKDOWN_INCOMPLETE",
            "SOE financial categories are incomplete.",
        ))

        return {
            "financials_reconciled": False,
            "classified_total": None,
            "expected_total": None,
            "difference": None,
            "issues": issues,
        }

    total = sum(values.values(), ZERO)

    expected = None
    difference = None

    if cash is None or fringe is None:

        issues.append(make_issue(
            "SOE_ORIGINAL_FINANCIAL_EVIDENCE_MISSING",
            "Original cash or fringe evidence is unavailable.",
        ))

    else:

        expected = cash + fringe
        difference = total - expected

        if difference != ZERO:

            issues.append(make_issue(
                "SOE_ORIGINAL_TOTAL_MISMATCH",
                "SOE total differs from original payroll evidence.",
                difference=str(difference),
            ))

    # Overseas passage may represent a cash reimbursement
    # or a non-cash benefit. Do not infer its nature from
    # the SOE category alone.

    passage = values["overseas_passage_benefit"]

    if fringe is not None:

        classified_fringe = values["fringe_benefits"]

        if not (
            classified_fringe
            <= fringe
            <= classified_fringe + passage
        ):

            issues.append(make_issue(
                "SOE_ORIGINAL_FRINGE_MISMATCH",
                "SOE benefit amounts do not reconcile "
                "with original fringe evidence.",
            ))

    return {
        "financials_reconciled": not issues,
        "classified_total": total,
        "expected_total": expected,
        "difference": difference,
        "issues": issues,
    }


def resolve_soe_financials(record, source):

    result = {
        "employee": source["employee"],
        "company": source["company"],
        "payroll_month": source["payroll_month"],
        "source_type": source["source_type"],
        "source_name": source["source_name"],
        "source_detail": source.get("source_detail"),
        "evidence_type": source["evidence_type"],
        "soe_verification_document": None,
        "financial_breakdown": {
            field: None for field in SOE_FIELDS
        },
        "known_subtotals": {
            field: None for field in SOE_FIELDS
        },
        "details": {
            field: [] for field in SOE_DETAIL_REQUIRED
        },
        "classified_total": None,
        "source_reconciliation": None,
        "allocation_complete": False,
        "issues": [],
        "issue_ready": False,
        "export_ready": False,
    }

    issues = result["issues"]

    for key in (
        "employee",
        "company",
        "source_name",
        "source_detail",
    ):

        if record.get(key) != source.get(key):

            frappe.throw(
                "SOE source identity mismatch: " + key
            )

    if (
        record["source"] != source["source_type"]
        or str(record["coverage_month"])
            != source["payroll_month"]
    ):

        frappe.throw(
            "SOE source period or type mismatch."
        )

    if not source["evidence_available"]:

        issues.append(make_issue(
            "SOE_ANNUAL_EVIDENCE_REQUIRED",
            "Verified annual payroll evidence is required.",
        ))

        return result

    snapshot = source.get("snapshot")

    if not isinstance(snapshot, dict):

        frappe.throw("Invalid annual SOE source evidence.")

    evidence_type = source["evidence_type"]

    if evidence_type == "Frozen Salary Slip Snapshot":

        allocated = allocate_soe_financials(snapshot)

        issues.extend(allocated["issues"])

        result["known_subtotals"] = (
            allocated["known_subtotals"]
        )

        result["details"] = allocated["details"]

        if not allocated["classification_complete"]:

            return result

        breakdown = allocated["values"]

        # The annual snapshot reader independently validates
        # these frozen amounts against the submitted Salary Slip.
        # Monthly reporting evidence may not contain gross cash.
        expected_cash = snapshot.get(
            "gross_cash_earnings"
        )

        expected_fringe = snapshot.get(
            "fringe_benefit_total"
        )

        # Compare independently recorded cash when available.
        # Missing collector evidence must not replace valid
        # frozen evidence with zero or an inferred amount.
        recorded_cash = record.get(
            "gross_cash_earnings"
        )

        if (
            recorded_cash is not None
            and (
                amount(recorded_cash) is None
                or amount(recorded_cash)
                    != amount(expected_cash)
            )
        ):

            issues.append(make_issue(
                "SOE_RECORDED_CASH_MISMATCH",
                "Frozen and recorded cash amounts differ.",
            ))

        recorded_gross = amount(
            record.get("gross_pay")
        )

        frozen_gross = amount(
            snapshot.get("gross_pay")
        )

        if (
            recorded_gross is None
            or frozen_gross is None
            or recorded_gross != frozen_gross
        ):

            issues.append(make_issue(
                "SOE_RECORDED_GROSS_MISMATCH",
                "Frozen and recorded gross pay differ.",
            ))

        # A separate direct fringe earning must not be
        # silently added to an already reconciled benefit.

        recorded_fringe = amount(
            record.get("recorded_fringe_benefit")
        )

        if (
            recorded_fringe is not None
            and recorded_fringe != amount(expected_fringe)
        ):

            issues.append(make_issue(
                "SOE_RECORDED_FRINGE_MISMATCH",
                "Frozen and recorded fringe amounts differ.",
            ))

    elif evidence_type == "Approved Historical Verification":

        if (
            snapshot.get("approved") is not True
            or snapshot.get(
                "supporting_files_protected"
            ) is not True
            or snapshot.get(
                "financial_reconciliation", {}
            ).get("financials_reconciled") is not True
        ):

            frappe.throw(
                "Invalid historical annual approval."
            )

        approved = get_approved_historical_soe(
            source["verification_document"]
        )

        if approved is None:

            issues.append(make_issue(
                "SOE_HISTORICAL_BREAKDOWN_REQUIRED",
                "Supplementary historical SOE approval "
                "is required.",
            ))

            return result

        for key in (
            "employee", "company", "payroll_month"
        ):

            if approved.get(key) != source.get(key):

                frappe.throw(
                    "Historical SOE ownership mismatch: "
                    + key
                )

        if approved["annual_verification"] != (
            source["verification_document"]
        ):

            frappe.throw(
                "Historical SOE approval reference mismatch."
            )

        evidence = approved["snapshot"]

        allocated = evidence["financial_reconciliation"]

        if allocated["financials_reconciled"] is not True:

            frappe.throw(
                "Historical SOE allocation is not reconciled."
            )

        breakdown = allocated["values"]

        result["known_subtotals"] = dict(breakdown)
        result["details"] = allocated["details"]

        result["soe_verification_document"] = (
            approved["verification_document"]
        )

        effective = snapshot["historical_evidence"][
            "effective_source"
        ]

        expected_cash = effective.get(
            "recorded_gross_cash"
        )

        expected_fringe = effective.get(
            "recorded_fringe_benefits"
        )

    else:

        frappe.throw(
            "Unsupported SOE evidence type."
        )

    reconciliation = reconcile_soe_source_amounts(
        breakdown,
        expected_cash,
        expected_fringe,
    )

    result["source_reconciliation"] = reconciliation

    issues.extend(reconciliation["issues"])

    if issues:

        return result

    values = {
        field: amount(breakdown.get(field))
        for field in SOE_FIELDS
    }

    normalised_details = {
        field: []
        for field in SOE_DETAIL_REQUIRED
    }

    for field in SOE_DETAIL_REQUIRED:

        for detail in result["details"].get(field, []):

            value = amount(detail.get("amount"))

            if value is None:

                frappe.throw(
                    "Invalid SOE disclosure amount."
                )

            normalised_details[field].append({
                **detail,
                "amount": value,
            })

        if sum(
            (
                detail["amount"]
                for detail in normalised_details[field]
            ),
            ZERO,
        ) != values[field]:

            issues.append(make_issue(
                "SOE_SOURCE_DETAIL_MISMATCH",
                "SOE disclosure does not reconcile.",
                fieldname=field,
            ))

    if issues:

        return result

    result.update({
        "financial_breakdown": values,
        "known_subtotals": dict(values),
        "details": normalised_details,
        "classified_total": sum(values.values(), ZERO),
        "allocation_complete": True,
    })

    return result


def summarise_soe_allocations(allocations):

    complete = [
        row for row in allocations
        if row["allocation_complete"]
    ]

    source_count = len(allocations)

    all_complete = (
        bool(allocations)
        and len(complete) == source_count
    )

    categories = {}

    for field in SOE_FIELDS:

        subtotal = sum(
            (
                row["financial_breakdown"][field]
                for row in complete
            ),
            ZERO,
        )

        categories[field] = {
            "classified_subtotal": subtotal,
            "known_records": len(complete),
            "missing_records":
                source_count - len(complete),
            "complete_source_total": (
                subtotal if all_complete else None
            ),
            "verified_annual_total": None,
        }

    subtotal = sum(
        (
            row["classified_total"]
            for row in complete
        ),
        ZERO,
    )

    return {
        "financial_category_totals": categories,
        "classified_subtotal": subtotal,
        "allocated_source_count": len(complete),
        "unallocated_source_count":
            source_count - len(complete),
        "all_sources_allocated": all_complete,
        "complete_source_total": (
            subtotal if all_complete else None
        ),
        "verified_annual_total": None,
        "issue_ready": False,
        "export_ready": False,
    }


def build_annual_soe_financials(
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
    all_allocations = []
    seen = set()

    for employee_row in report["rows"]:

        records = employee_row["source_records"]
        sources = employee_row["resolved_sources"]

        if len(records) != len(sources):

            frappe.throw(
                "SOE annual source count mismatch."
            )

        allocations = []
        issues = list(employee_row["issues"])

        for record, source in zip(records, sources):

            identity = (
                source["source_type"],
                source["source_name"],
                source.get("source_detail"),
            )

            if identity in seen:

                frappe.throw(
                    "Duplicate consolidated SOE source."
                )

            seen.add(identity)

            if (
                source["company"] != company
                or source["employee"]
                    != employee_row["employee"]
            ):

                frappe.throw(
                    "Consolidated SOE ownership mismatch."
                )

            allocation = resolve_soe_financials(
                record, source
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
            "soe_allocations": allocations,
            **summarise_soe_allocations(allocations),
            "issues": issues,
            "issue_ready": False,
            "export_ready": False,
        })

        all_allocations.extend(allocations)

    return {
        **report,
        **summarise_soe_allocations(all_allocations),
        "rows": rows,
        "issue_ready": False,
        "export_ready": False,
    }
