import frappe
from frappe import _

from mauritius_payroll.payroll.arrear_calculation import (
    money,
    CONTRIBUTION_COMPONENTS,
    calculate_monthly_contributions,
    calculate_contribution_adjustments,
)


def calculate_successive_arrear_month(
    current, previous_history
):

    if not current["historical_information_verified"]:

        frappe.throw(
            _("Historical payroll is not verified.")
        )

    if not current["reconciliation"]["amounts_match"]:

        frappe.throw(
            _("Original historical contributions do not reconcile.")
        )

    month = current["payroll_month"]

    rules = frappe._dict(
        current["rule_parameters"]
    )

    precision = current["calculation_precision"]

    original_basic = money(
        current["original_basic"]
    )

    original_bases = current["original_bases"].copy()

    original_eligibility = (
        current["original_eligibility"].copy()
    )

    original_contributions = calculate_monthly_contributions(
        original_bases,
        rules,
        original_eligibility,
        precision,
    )

    previous_amount = money(0)

    previous_adjustments = {
        component: money(0)
        for component in CONTRIBUTION_COMPONENTS
    }

    references = []
    seen = set()

    for history in previous_history:

        reference = history["additional_salary"]

        if reference in seen:

            frappe.throw(
                _("Duplicate previous arrear reference.")
            )

        seen.add(reference)

        if not history["historical_information_verified"]:

            frappe.throw(
                _("Previous arrear history is not verified.")
            )

        if not history["all_amounts_confirmed"]:

            frappe.throw(
                _("Previous contribution amounts are not confirmed.")
            )

        historical_months = [
            row
            for row in history["calculation"]["months"]
            if row["payroll_month"] == month
        ]

        if not historical_months:
            continue

        if len(historical_months) != 1:

            frappe.throw(
                _("Duplicate historical arrear month.")
            )

        old_month = historical_months[0]

        if history["inputs"]["arrear_type"] != "Basic Salary Adjustment":

            frappe.throw(
                _("Unsupported previous arrear type.")
            )

        if not old_month["historical_information_verified"]:

            frappe.throw(
                _("Previous monthly payroll is not verified.")
            )

        if not old_month["reconciliation"]["amounts_match"]:

            frappe.throw(
                _("Previous original contributions do not reconcile.")
            )

        # Both calculations must refer to the same
        # original historical payroll information.

        for fieldname in (
            "salary_slip",
            "payroll_opening",
            "payroll_opening_detail",
            "historical_source",
            "historical_verification",
            "salary_assignment",
            "rule_set",
            "rule_parameters",
            "calculation_precision",
            "original_basic",
            "original_bases",
            "original_eligibility",
            "recorded_contributions",
        ):

            if old_month.get(fieldname) != current.get(fieldname):

                frappe.throw(
                    _("Previous historical payroll source differs: {0}")
                    .format(fieldname)
                )

        details = [
            row
            for row in history["contribution_details"]
            if row["payroll_month"] == month
        ]

        components = [
            row["contribution"]
            for row in details
        ]

        if (
            len(components) != len(CONTRIBUTION_COMPONENTS)
            or set(components) != set(CONTRIBUTION_COMPONENTS)
        ):

            frappe.throw(
                _("Previous contribution details are incomplete.")
            )

        for detail in details:

            component = detail["contribution"]

            if detail.get("amount_confirmed") is not True:

                frappe.throw(
                    _("Previous contribution is unconfirmed.")
                )

            if (
                detail.get("previously_processed") is None
                or detail.get("outstanding_adjustment") is None
            ):

                frappe.throw(
                    _("Previous contribution amount is missing.")
                )

            if money(detail["outstanding_adjustment"]) != 0:

                frappe.throw(
                    _("Overlapping arrear has outstanding "
                      "statutory adjustments.")
                )

            expected = money(
                old_month["adjustments"][component]["adjustment"]
            )

            processed = money(
                detail["previously_processed"]
            )

            if (
                money(detail["expected_adjustment"]) != expected
                or processed != expected
            ):

                frappe.throw(
                    _("Previous contribution does not reconcile.")
                )

            previous_adjustments[component] += processed

        amount = money(old_month["arrear_amount"])

        if amount <= 0:

            frappe.throw(
                _("Invalid previous arrear allocation.")
            )

        previous_amount += amount

        references.append({
            "additional_salary": reference,
            "verification":
                history["verification_document"],
            "arrear_amount": float(amount),
            "calculation_fingerprint":
                history["calculation_fingerprint"],
        })

    # Establish the cumulative bases before the new arrear.

    cumulative_basic = original_basic + previous_amount

    cumulative_bases = {
        key: float(money(value) + previous_amount)
        for key, value in original_bases.items()
    }

    cumulative_eligibility = original_eligibility.copy()

    if cumulative_basic > money(
        rules.prgf_monthly_basic_ceiling
    ):

        cumulative_eligibility["prgf"] = False

    cumulative_contributions = calculate_monthly_contributions(
        cumulative_bases,
        rules,
        cumulative_eligibility,
        precision,
    )

    # Confirm that all previous adjustments collectively
    # reconcile against the cumulative statutory liability.

    for component in CONTRIBUTION_COMPONENTS:

        expected_previous = (
            money(cumulative_contributions[component])
            - money(original_contributions[component])
        )

        if previous_adjustments[component] != expected_previous:

            frappe.throw(
                _("Cumulative previous contributions do not "
                  "reconcile for {0}, {1}.")
                .format(month, component)
            )

    new_amount = money(current["arrear_amount"])

    if new_amount <= 0:

        frappe.throw(_("Invalid new arrear allocation."))

    final_basic = cumulative_basic + new_amount

    final_bases = {
        key: float(money(value) + new_amount)
        for key, value in cumulative_bases.items()
    }

    final_eligibility = cumulative_eligibility.copy()

    if final_basic > money(
        rules.prgf_monthly_basic_ceiling
    ):

        final_eligibility["prgf"] = False

    adjustments = calculate_contribution_adjustments(
        cumulative_bases,
        final_bases,
        rules,
        cumulative_eligibility,
        final_eligibility,
        precision=precision,
    )

    return {
        "payroll_month": month,
        "original_basic": float(original_basic),
        "previous_arrear_amount": float(previous_amount),
        "cumulative_basic": float(cumulative_basic),
        "new_arrear_amount": float(new_amount),
        "final_basic": float(final_basic),
        "original_bases": original_bases,
        "cumulative_bases": cumulative_bases,
        "final_bases": final_bases,
        "cumulative_eligibility": cumulative_eligibility,
        "final_eligibility": final_eligibility,
        "original_contributions": original_contributions,
        "cumulative_contributions": cumulative_contributions,
        "previous_adjustments": {
            key: float(value)
            for key, value in previous_adjustments.items()
        },
        "previous_arrear_references": references,
        "adjustments": adjustments,
        "successive_arrears_reconciled": True,
    }
