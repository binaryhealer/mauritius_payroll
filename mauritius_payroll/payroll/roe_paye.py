"""Annual PAYE reporting evidence for Mauritius ROE and SOE."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
    build_annual_financials,
)

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
    read_reporting_paye_snapshot,
    collect_salary_slip_reporting_data,
)


ZERO = Decimal("0")

SNAPSHOT_FIELD = "custom_mauritius_paye_snapshot"


def collect_salary_slip_paye_evidence(slip):

    validate_reporting_access(slip.company)

    slip.check_permission("read")

    if slip.docstatus != 1:

        frappe.throw(
            "PAYE reporting requires a submitted Salary Slip."
        )

    # Reload persisted evidence rather than trusting
    # values supplied through an in-memory document.

    slip = frappe.get_doc("Salary Slip", slip.name)

    slip.check_permission("read")

    if slip.docstatus != 1:

        frappe.throw(
            "Stored Salary Slip is not submitted."
        )

    validate_reporting_access(slip.company)

    result = {
        "source": "Salary Slip",
        "source_name": slip.name,
        "employee": slip.employee,
        "company": slip.company,
        "recorded_paye": None,
        "calculation_reconciled_paye": None,
        "recorded_taxable_emoluments": None,
        "paye_snapshot_version": None,
        "payment_verified": False,
        "remittance_verified": False,
        "verified_roe_paye": None,
        "issues": [],
        "export_ready": False,
    }

    issues = result["issues"]

    rows = [
        row
        for row in slip.get("deductions", [])
        if row.salary_component == "PAYE"
    ]

    if len(rows) != 1:

        issues.append(make_issue(
            "ROE_PAYE_COMPONENT_REVIEW",
            "Exactly one recorded PAYE deduction "
            "is required.",
        ))

        return result

    recorded = amount(rows[0].amount)

    result["recorded_paye"] = recorded

    if recorded is None:

        issues.append(make_issue(
            "ROE_PAYE_AMOUNT_INVALID",
            "Recorded PAYE amount is invalid.",
        ))

        return result

    if not slip.get(SNAPSHOT_FIELD):

        issues.append(make_issue(
            "ROE_HISTORICAL_PAYE_REVIEW",
            "Historical PAYE calculation evidence "
            "requires independent verification.",
        ))

    else:

        try:

            evidence = read_reporting_paye_snapshot(
                slip,
                recorded,
            )

            if evidence is None:
                raise ValueError("Missing PAYE evidence")

            result["calculation_reconciled_paye"] = (
                amount(evidence["paye"])
            )

            result["recorded_taxable_emoluments"] = (
                amount(evidence["taxable_emoluments"])
            )

            result["paye_snapshot_version"] = (
                evidence["snapshot_version"]
            )

        except (
            frappe.ValidationError,
            ValueError,
            TypeError,
            KeyError,
            ArithmeticError,
        ):

            issues.append(make_issue(
                "ROE_PAYE_SNAPSHOT_INVALID",
                "PAYE calculation evidence failed "
                "reconciliation.",
            ))

    reporting = collect_salary_slip_reporting_data(slip)

    result["payment_verified"] = (
        reporting.get("production_payment_verified")
        is True
    )

    if not result["payment_verified"]:

        issues.append(make_issue(
            "ROE_PAYE_PAYMENT_UNVERIFIED",
            "Actual salary payment requires verification.",
        ))

    issues.append(make_issue(
        "ROE_PAYE_REMITTANCE_UNVERIFIED",
        "PAYE remittance and employee allocation "
        "require independent reconciliation.",
    ))

    return result


def collect_opening_paye_evidence(record):

    recorded = amount(record.get("paye"))

    issues = [
        make_issue(
            "ROE_OPENING_PAYE_REVIEW",
            "Imported PAYE requires annual "
            "reporting verification.",
        )
    ]

    if recorded is None:

        issues.append(make_issue(
            "ROE_OPENING_PAYE_MISSING",
            "Imported PAYE amount is missing or invalid.",
        ))

    return {
        "source": "Mauritius Payroll Opening",
        "source_name": record.get("source_name"),
        "source_detail": record.get("source_detail"),
        "employee": record.get("employee"),
        "company": record.get("company"),
        "recorded_paye": recorded,
        "calculation_reconciled_paye": None,
        "recorded_taxable_emoluments": amount(
            record.get("taxable_emoluments")
        ),
        "paye_snapshot_version": None,
        "payment_verified": False,
        "remittance_verified": False,
        "verified_roe_paye": None,
        "issues": issues,
        "export_ready": False,
    }


def summarise_paye_records(records):

    recorded = [
        row["recorded_paye"]
        for row in records
        if row["recorded_paye"] is not None
    ]

    reconciled = [
        row["calculation_reconciled_paye"]
        for row in records
        if row["calculation_reconciled_paye"] is not None
    ]

    historical = [
        row["recorded_paye"]
        for row in records
        if (
            row["source"] == "Mauritius Payroll Opening"
            and row["recorded_paye"] is not None
        )
    ]

    return {
        "source_count": len(records),
        "recorded_paye_subtotal": sum(recorded, ZERO),
        "recorded_paye_known_count": len(recorded),
        "recorded_paye_missing_count": (
            len(records) - len(recorded)
        ),
        "calculation_reconciled_subtotal": sum(
            reconciled, ZERO
        ),
        "calculation_reconciled_count": len(reconciled),
        "opening_paye_subtotal": sum(historical, ZERO),
        "payment_verified_count": sum(
            row["payment_verified"]
            for row in records
        ),
        "remittance_verified_count": sum(
            row["remittance_verified"]
            for row in records
        ),
        "verified_annual_paye": None,
        "export_ready": False,
    }


def build_annual_paye_evidence(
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

        records = []

        issues = list(employee_row["issues"])

        for source in employee_row["source_records"]:

            if source["source"] == "Salary Slip":

                slip = frappe.get_doc(
                    "Salary Slip",
                    source["source_name"],
                )

                if (
                    slip.employee != employee_row["employee"]
                    or slip.company != company
                ):

                    frappe.throw(
                        "Annual PAYE source identity mismatch."
                    )

                evidence = collect_salary_slip_paye_evidence(
                    slip
                )

            elif source["source"] == "Mauritius Payroll Opening":

                evidence = collect_opening_paye_evidence(
                    source
                )

            else:

                issues.append(make_issue(
                    "ROE_PAYE_UNKNOWN_SOURCE",
                    "Unsupported PAYE evidence source.",
                ))

                continue

            records.append(evidence)

            for issue in evidence["issues"]:

                issues.append({
                    **issue,
                    "source_name": evidence["source_name"],
                })

        rows.append({
            "employee": employee_row["employee"],
            "records": records,
            **summarise_paye_records(records),
            "issues": issues,
        })

    return {
        "company": company,
        "income_year": report["income_year"],
        "as_of_date": report["as_of_date"],
        "employee_count": len(rows),
        "source_record_count": sum(
            row["source_count"]
            for row in rows
        ),
        "recorded_paye_subtotal": sum(
            (
                row["recorded_paye_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        "opening_paye_subtotal": sum(
            (
                row["opening_paye_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        "verified_annual_paye": None,
        "rows": rows,
        "export_ready": False,
    }
