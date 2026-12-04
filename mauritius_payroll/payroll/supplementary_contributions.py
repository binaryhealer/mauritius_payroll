import frappe

from decimal import Decimal

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)

from mauritius_payroll.payroll.arrear_calculation import (
    calculate_monthly_contributions,
    calculate_contribution_adjustments,
)

from mauritius_payroll.payroll.arrear_history import (
    get_recorded_historical_contributions,
    reconcile_historical_contributions,
)

from mauritius_payroll.payroll.statutory_snapshot import (
    get_contribution_bases,
    get_statutory_eligibility,
)

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)


def preview_supplementary_contributions(
    salary_slip_name,
    classification,
):
    """
    Reconcile supplementary statutory contribution estimates.

    Initial scope: standard overtime and commission,
    without changes to basic salary or prescribed bonus.

    No contribution posting or payment authorisation.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Contribution preview is restricted "
            "to development testing."
        )

    result = {
        "reference_salary_slip": salary_slip_name,
        "estimated_contributions_available": False,
        "review_reasons": [],
        "verified": False,
        "preview_only": True,
        "authorised_for_payment": False,
    }

    reasons = result["review_reasons"]

    if not classification["standard_preview_supported"]:
        reasons.append(
            "Special earning requires separate processing."
        )
        return result

    slip = frappe.get_doc("Salary Slip", salary_slip_name)
    slip.check_permission("read")

    if slip.docstatus != 1:
        frappe.throw(
            "A submitted reference Salary Slip is required."
        )

    rules = get_mauritius_statutory_rule_set(
        slip.start_date
    )

    additional = classification["calculation_bases"]

    # Initial scope preserves monthly basic salary,
    # regular CSG, NSF and HRDC bases.
    if any(
        as_amount(additional[key]) != 0
        for key in (
            "csg_regular_base",
            "csg_prescribed_bonus_base",
            "nsf_base",
            "hrdc_base",
        )
    ):
        reasons.append(
            "Changed statutory bases require separate review."
        )
        return result

    original_raw = get_contribution_bases(
        slip,
        rules,
    )

    keys = ("csg", "nsf", "hrdc", "prgf")

    original = {
        key: as_amount(original_raw[key])
        for key in keys
    }

    revised = dict(original)

    revised["prgf"] += as_amount(
        additional["prgf_base"]
    )

    original_eligibility = get_statutory_eligibility(
        slip,
        original,
    )

    revised_eligibility = get_statutory_eligibility(
        slip,
        revised,
    )

    for key in keys:

        if original[key] == 0:
            original_eligibility[key] = False

        if revised[key] == 0:
            revised_eligibility[key] = False

        if (
            not isinstance(original_eligibility[key], bool)
            or not isinstance(revised_eligibility[key], bool)
        ):
            reasons.append(
                "Contribution eligibility unresolved: " + key
            )
            return result

    recorded = get_recorded_historical_contributions(
        slip
    )

    calculated = calculate_monthly_contributions(
        original,
        rules,
        original_eligibility,
    )

    reconciliation = reconcile_historical_contributions(
        recorded,
        calculated,
    )

    result.update({
        "rule_set": rules.name,
        "original_bases": original,
        "revised_bases": revised,
        "original_eligibility": original_eligibility,
        "revised_eligibility": revised_eligibility,
        "recorded_contributions": recorded,
        "calculated_original_contributions": calculated,
        "historical_reconciliation": reconciliation,
        "historical_snapshot_present": bool(
            slip.get("custom_mauritius_statutory_snapshot")
        ),
    })

    if not reconciliation["amounts_match"]:
        reasons.append(
            "Historical statutory contributions do not reconcile."
        )
        return result

    adjustments = calculate_contribution_adjustments(
        original,
        revised,
        rules,
        original_eligibility,
        revised_eligibility,
    )

    amounts = {
        key: as_amount(value["adjustment"])
        for key, value in adjustments.items()
    }

    if any(amount < 0 for amount in amounts.values()):
        reasons.append(
            "Negative contribution adjustments require review."
        )
        return result

    employee_total = sum(
        amounts[key]
        for key in (
            "CSG Employee",
            "NSF Employee",
        )
    )

    employer_total = sum(
        amounts[key]
        for key in (
            "CSG Employer",
            "NSF Employer",
            "HRDC Training Levy",
            "PRGF Employer",
        )
    )

    result.update({
        "adjustments": adjustments,
        "estimated_contributions": amounts,
        "estimated_employee_contributions": employee_total,
        "estimated_employer_contributions": employer_total,
        "estimated_contributions_available": True,
    })

    if not result["historical_snapshot_present"]:
        reasons.append(
            "Historical statutory snapshot is missing."
        )

    reasons.extend([
        "Contribution bases reconstructed using current configuration.",
        "Previously accounted adjustments require final reconciliation.",
        "Statutory compliance and payment history remain unverified.",
    ])

    return result
