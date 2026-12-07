"""Provisional historical annual reporting suggestions."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
)

from mauritius_payroll.payroll.annual_reporting_snapshot import (
    build_annual_reporting_snapshot,
)

from mauritius_payroll.payroll.historical_annual_verification import (
    DOCTYPE,
    collect_historical_source,
)

from mauritius_payroll.payroll.roe_exemptions import (
    collect_exemption_evidence,
)


ZERO = Decimal("0")

ORDINARY_COMPONENTS = {
    "Basic",
    "Overtime",
    "Sales Commission",
    "Statutory EOY Bonus",
}

FRINGE_MAPPING = {
    "Company Car": "car_benefit",
    "Employer-Owned Housing": "house_benefit",
    "Employer-Rented Housing": "house_benefit",
}


@frappe.whitelist()
def get_historical_annual_suggestions(
    source_type,
    salary_slip=None,
    payroll_opening=None,
    payroll_month=None,
):

    if not (
        frappe.has_permission(DOCTYPE, "create")
        or frappe.has_permission(DOCTYPE, "write")
    ):
        frappe.throw(
            "Not permitted.",
            frappe.PermissionError,
        )

    source = collect_historical_source(
        source_type=source_type,
        salary_slip=salary_slip,
        payroll_opening=payroll_opening,
        payroll_month=payroll_month,
    )

    suggestions = {}
    review_messages = []

    result = {
        "source_type": source_type,
        "salary_slip": source["salary_slip"],
        "payroll_opening": source["payroll_opening"],
        "payroll_month": source["payroll_month"],
        "employee": source["employee"],
        "company": source["company"],
        "suggestions": suggestions,
        "review_messages": review_messages,
        "financial_breakdown_confirmed": False,
        "history_confirmed": False,
        "export_ready": False,
    }

    if source["recorded_paye"] is not None:

        suggestions["verified_recorded_paye"] = (
            source["recorded_paye"]
        )

    if source_type == "Payroll Opening":

        review_messages.append(
            "Imported payroll totals do not establish "
            "the detailed earnings or fringe breakdown."
        )

        return result

    slip = frappe.get_doc(
        "Salary Slip", salary_slip
    )

    slip.check_permission("read")

    snapshot = build_annual_reporting_snapshot(slip)

    ordinary = ZERO
    transport = ZERO
    combined_fringe = ZERO

    unresolved = []
    fringe_count = 0

    for row in snapshot["earnings"]:

        if row.get("statistical_component"):
            continue

        name = row.get("salary_component")
        value = amount(row.get("amount"))

        if value is None:
            unresolved.append(name)
            continue

        if value == ZERO:
            continue

        if name == "Fringe Benefit":

            combined_fringe += value
            fringe_count += 1

        elif (
            name in ORDINARY_COMPONENTS
            and not row.get("transport_treatment")
            and row.get("is_tax_applicable") is True
            and not row.get("exempted_from_income_tax")
            and not row.get("do_not_include_in_total")
        ):

            ordinary += value

        elif (
            name == "Bus Fare"
            and row.get("transport_treatment")
                == "Bus / Public Transport Fare"
        ) or (
            name == "Transport Allowance"
            and row.get("transport_treatment")
                == "Private Car Transport Allowance"
        ):

            transport += value

        else:

            unresolved.append(name)

    if unresolved:

        review_messages.append(
            "Unresolved earning classifications: "
            + ", ".join(
                sorted({str(name) for name in unresolved})
            )
        )

        return result

    gross = source["recorded_gross_cash"]

    if gross is not None and ordinary + transport == gross:

        suggestions[
            "salary_wages_allowances_bonus"
        ] = ordinary

        exemptions = collect_exemption_evidence(
            snapshot
        )

        if (
            exemptions["recorded_transport_total"]
            == transport
            and exemptions["reconciled_transport_exemption"]
            is not None
        ):

            suggestions["transport_travelling"] = transport

            # Payroll exemption candidate only.
            # Final ROE treatment remains subject to review.

            if not exemptions["other_exemption_candidates"]:

                suggestions["exempt_emoluments"] = (
                    exemptions["reconciled_transport_exemption"]
                )

    else:

        review_messages.append(
            "Cash earnings do not reconcile with "
            "recorded gross cash."
        )

    benefits = {}
    fringe_total = ZERO
    fringe_valid = True

    for row in snapshot["fringe_benefits"]:

        fieldname = FRINGE_MAPPING.get(
            row.get("benefit_type")
        )

        value = amount(row.get("taxable_value"))

        if fieldname is None or value is None:

            fringe_valid = False
            continue

        benefits[fieldname] = (
            benefits.get(fieldname, ZERO) + value
        )

        fringe_total += value

    if (
        fringe_valid
        and fringe_count <= 1
        and not snapshot["loan_benefits"]
        and fringe_total == combined_fringe
        and combined_fringe
            == source["recorded_fringe_benefits"]
        and combined_fringe
            == amount(snapshot["fringe_benefit_total"])
    ):

        suggestions.update(benefits)

    else:

        review_messages.append(
            "Fringe benefit breakdown requires "
            "independent verification."
        )

    review_messages.append(
        "All suggested amounts require accountant review. "
        "No historical approval or payment verification "
        "has been granted."
    )

    return result
