"""Consolidated EDF, exemption and PAYE annual evidence."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_allocation import (
    build_annual_financial_allocation,
)

from mauritius_payroll.payroll.roe_edf import (
    get_annual_edf_evidence,
)

from mauritius_payroll.payroll.roe_exemptions import (
    collect_exemption_evidence,
)

from mauritius_payroll.payroll.roe_paye import (
    collect_salary_slip_paye_evidence,
    collect_opening_paye_evidence,
    summarise_paye_records,
)


ZERO = Decimal("0")


def resolve_source_exemptions(source, allocation):

    result = {
        "source_name": source["source_name"],
        "payroll_month": source["payroll_month"],
        "evidence_type": source["evidence_type"],
        "recorded_exempt_amount": None,
        "reviewed_exempt_amount": None,
        "verified_roe_exempt_emoluments": None,
        "evidence_complete": False,
        "issues": [],
        "export_ready": False,
    }

    if not source["evidence_available"]:

        result["issues"].append(make_issue(
            "ROE_EXEMPTION_EVIDENCE_REQUIRED",
            "Annual exemption evidence requires verification.",
        ))

        return result

    snapshot = source["snapshot"]

    if source["evidence_type"] == "Frozen Salary Slip Snapshot":

        evidence = collect_exemption_evidence(snapshot)

        result["recorded_exempt_amount"] = amount(
            evidence["recorded_transport_exempt"]
        )

        result["issues"].extend(evidence["issues"])

        if evidence["evidence_complete"]:

            result["reviewed_exempt_amount"] = amount(
                evidence["recorded_exempt_subtotal"]
            )

    elif source["evidence_type"] == (
        "Approved Historical Verification"
    ):

        if (
            snapshot.get("approved") is not True
            or snapshot.get("supporting_files_protected")
                is not True
            or snapshot.get(
                "financial_reconciliation", {}
            ).get("financials_reconciled") is not True
        ):

            frappe.throw(
                "Invalid historical exemption approval."
            )

        result["reviewed_exempt_amount"] = amount(
            snapshot["financial_breakdown"].get(
                "exempt_emoluments"
            )
        )

    else:

        frappe.throw(
            "Unsupported annual exemption evidence."
        )

    reviewed = result["reviewed_exempt_amount"]

    if (
        not allocation["allocation_complete"]
        or reviewed is None
        or allocation["classified_total"] is None
        or reviewed > allocation["classified_total"]
    ):

        result["reviewed_exempt_amount"] = None

        result["issues"].append(make_issue(
            "ROE_EXEMPTION_RECONCILIATION_REQUIRED",
            "Exempt emoluments require financial reconciliation.",
        ))

    result["evidence_complete"] = (
        result["reviewed_exempt_amount"] is not None
        and not result["issues"]
    )

    return result


def integrate_approved_paye(source, evidence):

    result = dict(evidence)

    result["issues"] = list(
        evidence.get("issues", [])
    )

    result["historically_reviewed_paye"] = None
    result["historical_payment_date"] = None
    result["historical_approval"] = None

    if source["evidence_type"] != (
        "Approved Historical Verification"
    ):

        return result

    snapshot = source["snapshot"]

    if (
        snapshot.get("approved") is not True
        or snapshot.get("supporting_files_protected")
            is not True
        or snapshot.get(
            "financial_reconciliation", {}
        ).get("financials_reconciled") is not True
    ):

        frappe.throw(
            "Invalid historical PAYE approval."
        )

    approved = amount(
        snapshot["financial_breakdown"].get(
            "verified_recorded_paye"
        )
    )

    recorded = amount(
        evidence.get("recorded_paye")
    )

    if (
        approved is None
        or recorded is None
        or approved != recorded
    ):

        result["issues"].append(make_issue(
            "ROE_APPROVED_PAYE_MISMATCH",
            "Approved PAYE does not reconcile "
            "with the recorded deduction.",
        ))

        return result

    result["historically_reviewed_paye"] = approved

    result["historical_approval"] = (
        source["verification_document"]
    )

    result["historical_payment_date"] = (
        snapshot["payment_evidence"][
            "actual_payment_date"
        ]
    )

    # Historical approval does not prove independent
    # bank payment or MRA remittance.

    result["verified_roe_paye"] = None
    result["export_ready"] = False

    return result


def resolve_source_paye(record, source):

    if record["source"] == "Salary Slip":

        slip = frappe.get_doc(
            "Salary Slip",
            record["source_name"],
        )

        if (
            slip.employee != source["employee"]
            or slip.company != source["company"]
        ):

            frappe.throw(
                "Annual PAYE source identity mismatch."
            )

        evidence = collect_salary_slip_paye_evidence(
            slip
        )

    elif record["source"] == "Mauritius Payroll Opening":

        evidence = collect_opening_paye_evidence(
            record
        )

    else:

        frappe.throw(
            "Unsupported annual PAYE source."
        )

    result = integrate_approved_paye(
        source,
        evidence,
    )

    result["payroll_month"] = source["payroll_month"]

    return result


def summarise_amounts(records, fieldname):

    known = [
        amount(row.get(fieldname))
        for row in records
    ]

    known = [
        value for value in known
        if value is not None
    ]

    subtotal = sum(known, ZERO)

    return {
        "known_subtotal": subtotal,
        "known_records": len(known),
        "missing_records": len(records) - len(known),
        "complete_source_total": (
            subtotal
            if records and len(known) == len(records)
            else None
        ),
        "verified_annual_total": None,
    }


def build_annual_tax_evidence(
    company,
    income_year,
    as_of_date=None,
):

    report = build_annual_financial_allocation(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    rows = []

    for employee_row in report["rows"]:

        employee = employee_row["employee"]

        records = employee_row["source_records"]
        sources = employee_row["resolved_sources"]
        allocations = employee_row["financial_allocations"]

        if not (
            len(records)
            == len(sources)
            == len(allocations)
        ):

            frappe.throw(
                "Annual source evidence count mismatch."
            )

        issues = list(employee_row["issues"])

        exemptions = []
        paye_records = []

        for record, source, allocation in zip(
            records,
            sources,
            allocations,
        ):

            for fieldname in (
                "employee",
                "company",
                "source_name",
                "source_detail",
            ):

                if (
                    record.get(fieldname)
                    != source.get(fieldname)
                    or source.get(fieldname)
                    != allocation.get(fieldname)
                ):

                    frappe.throw(
                        "Annual evidence identity mismatch: "
                        + fieldname
                    )

            if (
                record["source"] != source["source_type"]
                or source["source_type"]
                    != allocation["source_type"]
                or str(record["coverage_month"])
                    != source["payroll_month"]
                or source["payroll_month"]
                    != allocation["payroll_month"]
            ):

                frappe.throw(
                    "Annual evidence period or type mismatch."
                )

            exemption = resolve_source_exemptions(
                source,
                allocation,
            )

            paye = resolve_source_paye(
                record,
                source,
            )

            exemptions.append(exemption)
            paye_records.append(paye)

            for evidence in (exemption, paye):

                for issue in evidence["issues"]:

                    issues.append({
                        **issue,
                        "source_name": source["source_name"],
                        "month": source["payroll_month"],
                    })

        # EDF is retrieved once per employee and income year.

        edf = get_annual_edf_evidence(
            company,
            employee,
            income_year,
            as_of_date=report["as_of_date"],
        )

        issues.extend(edf["issues"])

        rows.append({
            **employee_row,
            "exemption_records": exemptions,
            "exemption_totals": summarise_amounts(
                exemptions,
                "reviewed_exempt_amount",
            ),
            "edf_evidence": edf,
            "recorded_edf_amount":
                edf["recorded_declared_amount"],
            "verified_annual_edf": None,
            "paye_records": paye_records,
            "paye_totals": summarise_paye_records(
                paye_records
            ),
            "historical_paye_totals": summarise_amounts(
                paye_records,
                "historically_reviewed_paye",
            ),
            "verified_annual_exempt_emoluments": None,
            "verified_annual_paye": None,
            "issues": issues,
            "export_ready": False,
        })

    all_paye = [
        record
        for row in rows
        for record in row["paye_records"]
    ]

    all_exemptions = [
        record
        for row in rows
        for record in row["exemption_records"]
    ]

    return {
        **report,
        "rows": rows,
        "paye_totals": summarise_paye_records(
            all_paye
        ),
        "historical_paye_totals": summarise_amounts(
            all_paye,
            "historically_reviewed_paye",
        ),
        "exemption_totals": summarise_amounts(
            all_exemptions,
            "reviewed_exempt_amount",
        ),
        "edf_totals": summarise_amounts(
            rows,
            "recorded_edf_amount",
        ),
        "verified_annual_edf": None,
        "verified_annual_exempt_emoluments": None,
        "verified_annual_paye": None,
        "export_ready": False,
    }
