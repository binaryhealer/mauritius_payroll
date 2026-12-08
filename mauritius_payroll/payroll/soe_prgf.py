"""Annual recorded PRGF evidence for SOE reporting."""

from decimal import Decimal

import frappe

from frappe.utils import getdate, get_last_day

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_sources import (
    build_annual_source_evidence,
)

from mauritius_payroll.payroll.statutory_reporting import (
    collect_salary_slip_reporting_data,
)

from mauritius_payroll.payroll.payroll_opening_statutory import (
    validate_stored_opening_snapshot,
)


ZERO = Decimal("0")

PRGF_COMPONENTS = (
    "PRGF Employer",
    "PRGF Employer - Arrear",
)


def collect_recorded_prgf(rows):

    amounts = {
        component: None
        for component in PRGF_COMPONENTS
    }

    issues = []
    seen = set()

    for row in rows:

        component = row.get("salary_component")

        if component not in PRGF_COMPONENTS:
            continue

        if component in seen:

            issues.append(make_issue(
                "SOE_PRGF_DUPLICATE_COMPONENT",
                "Duplicate PRGF contribution component.",
                salary_component=component,
            ))

            continue

        seen.add(component)

        value = amount(row.get("amount"))

        if value is None:

            issues.append(make_issue(
                "SOE_PRGF_INVALID_AMOUNT",
                "Invalid recorded PRGF contribution.",
                salary_component=component,
            ))

            continue

        amounts[component] = value

    known = [
        value for value in amounts.values()
        if value is not None
    ]

    return {
        "regular_prgf": amounts["PRGF Employer"],
        "arrear_prgf": amounts["PRGF Employer - Arrear"],
        "recorded_prgf": (
            sum(known, ZERO)
            if known and not issues
            else None
        ),
        "issues": issues,
    }


def resolve_prgf_source(record):

    source_type = record["source"]

    result = {
        "employee": record["employee"],
        "company": record["company"],
        "source_type": source_type,
        "source_name": record["source_name"],
        "source_detail": record.get("source_detail"),
        "payroll_month": str(record["coverage_month"]),
        "regular_prgf": None,
        "arrear_prgf": None,
        "recorded_prgf": None,
        "reviewed_prgf": None,
        "statutory_evidence_available": False,
        "payment_verified": False,
        "remittance_verified": False,
        "issues": [],
        "issue_ready": False,
    }

    issues = result["issues"]

    def issue(code, message):

        issues.append(make_issue(code, message))

    if source_type == "Salary Slip":

        slip = frappe.get_doc(
            "Salary Slip",
            record["source_name"],
        )

        slip.check_permission("read")

        month = getdate(record["coverage_month"])

        if (
            slip.docstatus != 1
            or slip.employee != record["employee"]
            or slip.company != record["company"]
            or slip.currency != "MUR"
            or slip.payroll_frequency != "Monthly"
            or getdate(slip.start_date).replace(day=1)
                != month
            or getdate(slip.end_date) > get_last_day(month)
            or getdate(slip.end_date)
                < getdate(slip.start_date)
        ):

            frappe.throw(
                "PRGF Salary Slip source identity mismatch."
            )

        values = collect_recorded_prgf(
            slip.get("employer_contributions", [])
        )

        result.update({
            key: values[key]
            for key in (
                "regular_prgf",
                "arrear_prgf",
                "recorded_prgf",
            )
        })

        issues.extend(values["issues"])

        evidence = collect_salary_slip_reporting_data(
            slip
        )

        result["statutory_evidence_available"] = (
            evidence.get(
                "regular_contributions_verified"
            ) is True
        )

        if not result["statutory_evidence_available"]:

            issue(
                "SOE_PRGF_STATUTORY_REVIEW_REQUIRED",
                "PRGF statutory evidence requires review.",
            )

        else:

            eligibility = (
                evidence.get("statutory_eligibility")
                or {}
            ).get("prgf")

            if not isinstance(eligibility, bool):

                issue(
                    "SOE_PRGF_ELIGIBILITY_UNKNOWN",
                    "Historical PRGF eligibility is unknown.",
                )

            if (
                eligibility is False
                and result["regular_prgf"] not in (
                    None, ZERO
                )
            ):

                issue(
                    "SOE_PRGF_ELIGIBILITY_MISMATCH",
                    "Contribution conflicts with PRGF eligibility.",
                )

        if result["regular_prgf"] is None:

            issue(
                "SOE_PRGF_REGULAR_AMOUNT_UNKNOWN",
                "No explicit regular PRGF amount is recorded.",
            )

        if result["arrear_prgf"] not in (
            None, ZERO
        ):

            issue(
                "SOE_PRGF_ARREAR_REVIEW_REQUIRED",
                "PRGF arrear attribution requires review.",
            )

    elif source_type == "Mauritius Payroll Opening":

        opening = frappe.get_doc(
            source_type,
            record["source_name"],
        )

        opening.check_permission("read")

        if (
            opening.docstatus != 1
            or opening.employee != record["employee"]
            or opening.company != record["company"]
            or opening.currency != "MUR"
        ):

            frappe.throw(
                "PRGF Payroll Opening identity mismatch."
            )

        matches = [
            row
            for row in opening.get("monthly_history", [])
            if (
                row.name == record.get("source_detail")
                and getdate(row.payroll_month)
                    == getdate(record["coverage_month"])
            )
        ]

        if len(matches) != 1:

            frappe.throw(
                "PRGF opening month cannot be identified."
            )

        detail = matches[0]

        value = amount(detail.get("prgf_employer"))

        result["regular_prgf"] = value
        result["recorded_prgf"] = value

        if value is None:

            issue(
                "SOE_PRGF_OPENING_AMOUNT_UNKNOWN",
                "Imported PRGF amount is missing or invalid.",
            )

        if (
            opening.history_verified
            and detail.history_confirmed
            and detail.statutory_history_verified
            and detail.statutory_history_snapshot
        ):

            try:

                snapshot = validate_stored_opening_snapshot(
                    opening, detail
                )

                result["statutory_evidence_available"] = (
                    snapshot["reconciliation"][
                        "amounts_match"
                    ] is True
                )

            except (
                frappe.ValidationError,
                KeyError,
                TypeError,
                ValueError,
            ):

                issue(
                    "SOE_PRGF_OPENING_EVIDENCE_INVALID",
                    "Imported PRGF evidence is invalid.",
                )

        if not result["statutory_evidence_available"]:

            issue(
                "SOE_PRGF_OPENING_REVIEW_REQUIRED",
                "Imported PRGF history is not verified.",
            )

    else:

        frappe.throw("Unsupported PRGF payroll source.")

    if (
        result["statutory_evidence_available"]
        and result["recorded_prgf"] is not None
        and not issues
    ):

        result["reviewed_prgf"] = (
            result["recorded_prgf"]
        )

    return result


def summarise_prgf(records):

    recorded = [
        row["recorded_prgf"]
        for row in records
        if row["recorded_prgf"] is not None
    ]

    reviewed = [
        row["reviewed_prgf"]
        for row in records
        if row["reviewed_prgf"] is not None
    ]

    return {
        "source_count": len(records),
        "recorded_source_count": len(recorded),
        "missing_source_count":
            len(records) - len(recorded),
        "reviewed_source_count": len(reviewed),
        "unreviewed_source_count":
            len(records) - len(reviewed),
        "recorded_subtotal": sum(recorded, ZERO),
        "reviewed_subtotal": sum(reviewed, ZERO),
        "complete_recorded_source_total": (
            sum(recorded, ZERO)
            if records and len(recorded) == len(records)
            else None
        ),
        "complete_reviewed_source_total": (
            sum(reviewed, ZERO)
            if records and len(reviewed) == len(records)
            else None
        ),
        "verified_annual_prgf": None,
        "payment_verified": False,
        "remittance_verified": False,
        "issue_ready": False,
    }


def build_annual_prgf_evidence(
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
    all_records = []

    for employee_row in report["rows"]:

        records = []

        seen = set()

        for record in employee_row["source_records"]:

            identity = (
                record["source"],
                record["source_name"],
                record.get("source_detail"),
            )

            if identity in seen:

                frappe.throw(
                    "Duplicate annual PRGF source."
                )

            seen.add(identity)

            if (
                record["company"] != company
                or record["employee"]
                    != employee_row["employee"]
            ):

                frappe.throw(
                    "Annual PRGF ownership mismatch."
                )

            records.append(
                resolve_prgf_source(record)
            )

        rows.append({
            "employee": employee_row["employee"],
            "company": company,
            "prgf_records": records,
            "prgf_totals": summarise_prgf(records),
            "issue_ready": False,
        })

        all_records.extend(records)

    return {
        "company": company,
        "income_year": income_year,
        "as_of_date": report["as_of_date"],
        "rows": rows,
        "prgf_totals": summarise_prgf(all_records),
        "verified_annual_prgf": None,
        "issue_ready": False,
        "export_ready": False,
    }
