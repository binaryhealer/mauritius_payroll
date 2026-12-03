import json
import math

import frappe

from frappe.utils import flt, getdate

from mauritius_payroll.payroll.paye_employment import (
    get_paye_employment_context,
)


SNAPSHOT_FIELD = "custom_mauritius_paye_snapshot"


def build_paye_snapshot(salary_slip, projection):

    from mauritius_payroll.payroll import salary_slip as mss

    rules = mss.get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    periods = int(rules.paye_periods)

    period_number = mss.get_mauritius_period_number(
        salary_slip.start_date
    )

    if (
        getdate(salary_slip.start_date).month == 12
        and mss.get_mauritius_csg_base(
            salary_slip,
            "Prescribed EOY Bonus",
        ) > 0
    ):
        period_number = 7

    edf_present = projection["edf_present"]

    context = None
    annual_relief = 0.0
    cumulative_relief = 0.0
    cumulative_chargeable = None
    cumulative_tax = None

    if edf_present:

        context = get_paye_employment_context(
            salary_slip,
            period_number,
            periods,
        )

        annual_relief = mss.get_annual_edf_relief(
            salary_slip
        )

        cumulative_relief = (
            mss.get_cumulative_edf_relief(
                salary_slip,
                period_number,
                employment_context=context,
            )
        )

        cumulative_chargeable = max(
            0,
            projection["cumulative_taxable"]
            - cumulative_relief,
        )

        cumulative_tax = math.floor(
            max(
                0,
                mss.calculate_mauritius_cumulative_tax(
                    cumulative_chargeable,
                    salary_slip.tax_slab,
                    context["tax_band_period"],
                    periods,
                ),
            )
        )

        expected_paye = max(
            0,
            cumulative_tax
            - math.floor(projection["previous_paye"]),
        )

        calculation_method = "Cumulative EDF PAYE"

    else:

        expected_paye = (
            mss.calculate_mauritius_no_edf_paye(
                salary_slip,
                projection["current_taxable"],
                rules,
            )
        )

        calculation_method = "No EDF Flat Withholding"

    actual_paye = flt(projection["current_paye"])

    if abs(expected_paye - actual_paye) > 0.005:

        frappe.throw(
            "Mauritius PAYE snapshot does not reconcile "
            "with the actual PAYE deduction."
        )

    return {
        "snapshot_version": 1,
        "source": "Mauritius PAYE Calculation",
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "start_date": str(getdate(salary_slip.start_date)),
        "end_date": str(getdate(salary_slip.end_date)),
        "rule_set": rules.name,
        "calculation_method": calculation_method,
        "income_year_period": period_number,
        "paye_periods": periods,
        "edf_present": edf_present,
        "employment_context": context,
        "actual_calculation": {
            "previous_taxable": projection["previous_taxable"],
            "current_taxable": projection["current_taxable"],
            "cumulative_taxable": projection["cumulative_taxable"],
            "annual_edf_relief": annual_relief,
            "cumulative_edf_relief": cumulative_relief,
            "cumulative_chargeable": cumulative_chargeable,
            "cumulative_tax": cumulative_tax,
            "previous_paye": projection["previous_paye"],
            "current_paye": actual_paye,
            "deducted_to_date": projection["deducted_to_date"],
            "reconciled": True,
        },
        "projection": projection,
        "projection_note": (
            "Estimated employer withholding assuming unchanged "
            "recurring earnings and current EDF. Future bonuses, "
            "salary changes, termination, future EDF revisions "
            "and incomplete payroll history may affect results."
        ),
    }


def capture_paye_snapshot(salary_slip, projection):

    snapshot = build_paye_snapshot(
        salary_slip,
        projection,
    )

    salary_slip.set(
        SNAPSHOT_FIELD,
        json.dumps(snapshot, default=str, sort_keys=True),
    )

    return snapshot


def protect_submitted_paye_snapshot(doc, method=None):

    previous = doc.get_doc_before_save()

    if not previous or previous.docstatus != 1:
        return

    original = previous.get(SNAPSHOT_FIELD)

    # Preserve older Salary Slips without creating
    # retrospective PAYE snapshots.
    if not original:
        if doc.get(SNAPSHOT_FIELD):
            frappe.throw(
                "A PAYE snapshot cannot be added retrospectively "
                "to a submitted Salary Slip."
            )
        return

    if doc.get(SNAPSHOT_FIELD) != original:

        frappe.throw(
            "Submitted Mauritius PAYE snapshot cannot be modified."
        )



def validate_paye_snapshot_submission(doc, method=None):

    from mauritius_payroll.payroll import salary_slip as mss

    from mauritius_payroll.payroll.paye_projection import (
        calculate_mauritius_paye_projection,
    )

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    if doc.payroll_frequency != "Monthly":
        return

    if not doc.payroll_period:
        return

    tax_row = mss.get_income_tax_row(doc)

    if not tax_row:
        if doc.get(SNAPSHOT_FIELD):
            frappe.throw(
                "PAYE snapshot exists but PAYE deduction is missing."
            )
        return

    raw = doc.get(SNAPSHOT_FIELD)

    if not raw:
        frappe.throw(
            "Mauritius PAYE snapshot is missing. "
            "Please recalculate the Salary Slip."
        )

    try:
        stored = json.loads(raw)
    except (ValueError, TypeError):
        frappe.throw("Invalid Mauritius PAYE snapshot.")

    projection = calculate_mauritius_paye_projection(doc)

    expected = build_paye_snapshot(doc, projection)

    if stored != expected:
        frappe.throw(
            "Mauritius PAYE snapshot no longer matches "
            "the current payroll calculation. "
            "Please recalculate the Salary Slip."
        )

    if abs(
        flt(tax_row.amount)
        - flt(stored["actual_calculation"]["current_paye"])
    ) > 0.005:

        frappe.throw(
            "PAYE deduction does not match its calculation snapshot."
        )
