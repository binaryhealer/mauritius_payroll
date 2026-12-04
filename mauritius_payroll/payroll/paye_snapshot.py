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

    from mauritius_payroll.payroll.edf_carry_forward import (
        get_edf_source_evidence,
    )

    edf_evidence = get_edf_source_evidence(
        salary_slip
    )

    edf_present = projection["edf_present"]

    if edf_present and frappe.conf.get(
        "mauritius_edf_transition_enabled", 0
    ):

        from mauritius_payroll.payroll.edf_transition_history import (
            resolve_edf_transition,
        )

        for declaration in mss.get_edf_declaration_history(
            salary_slip
        ):

            if getdate(
                declaration.custom_mauritius_edf_effective_from
            ) <= getdate(salary_slip.end_date):

                transition = resolve_edf_transition(
                    salary_slip,
                    declaration,
                    period_number,
                    total_periods=periods,
                )

                if transition is not None:

                    edf_evidence = dict(edf_evidence)

                    edf_evidence["transition"] = transition

                break

    context = None
    annual_relief = 0.0
    cumulative_relief = 0.0
    cumulative_chargeable = None
    cumulative_tax = None
    withholding_details = None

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
                    calculation_date=(
                        salary_slip.posting_date
                        or salary_slip.end_date
                    ),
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

        withholding_details = (
            mss.calculate_mauritius_no_edf_paye(
                salary_slip,
                projection["current_taxable"],
                rules,
                return_details=True,
            )
        )

        expected_paye = withholding_details["current_paye"]

        calculation_method = "No EDF Flat Withholding"

    actual_paye = flt(projection["current_paye"])

    if abs(expected_paye - actual_paye) > 0.005:

        frappe.throw(
            "Mauritius PAYE snapshot does not reconcile "
            "with the actual PAYE deduction."
        )

    return {
        "snapshot_version": 2,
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
        "edf_source_evidence": edf_evidence,
        "employment_context": context,
        "withholding_details": withholding_details,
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
            "Temporary EDF carry-forward expires in August. "
            "Without a new EDF, later months are estimated "
            "using no-EDF withholding. "
            "Estimated employer withholding assuming unchanged "
            "recurring earnings and current EDF. Future bonuses, "
            "salary changes, termination, future EDF revisions, "
            "PAYE authorisations, revocations and incomplete "
            "payroll history may affect results."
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



def get_actual_paye_snapshot_comparison(snapshot):
    """
    Compare actual payroll calculation evidence independently
    of estimated future withholding.
    """

    if not isinstance(snapshot, dict):
        raise ValueError("Invalid PAYE snapshot structure.")

    if snapshot.get("snapshot_version") != 2:
        raise ValueError(
            "PAYE snapshot must be recalculated to version 2."
        )

    required_fields = (
        "snapshot_version",
        "source",
        "employee",
        "company",
        "currency",
        "start_date",
        "end_date",
        "rule_set",
        "calculation_method",
        "income_year_period",
        "paye_periods",
        "edf_present",
        "employment_context",
        "withholding_details",
        "actual_calculation",
    )

    for fieldname in required_fields:

        if fieldname not in snapshot:

            raise ValueError(
                "Missing PAYE snapshot field: " + fieldname
            )

    result = {
        fieldname: snapshot[fieldname]
        for fieldname in required_fields
    }

    if result["withholding_details"] is not None:

        details = dict(result["withholding_details"])

        authorisation = details.get("authorisation")

        if not isinstance(authorisation, dict):

            raise ValueError(
                "Invalid PAYE authorisation evidence."
            )

        details["authorisation"] = {
            key: authorisation.get(key)
            for key in (
                "employee",
                "company",
                "remuneration_type",
                "fees_only",
                "rate",
            )
        }

        if authorisation.get("rate"):

            details["authorisation"].update({
                "section": authorisation.get("section"),
                "status": authorisation.get("status"),
                "evidence_verified": (
                    authorisation.get("evidence_verified")
                ),
                "authorisation_effective_date": (
                    authorisation.get(
                        "authorisation_effective_date"
                    )
                ),
            })

        # Retain the applicable historical instruction identity.
        # Future instructions that are not yet effective must
        # not invalidate the current actual calculation.

        if authorisation.get("instruction"):

            details["authorisation"].update({
                "instruction_source": (
                    authorisation.get("instruction_source")
                ),
                "instruction": (
                    authorisation.get("instruction")
                ),
                "instruction_type": (
                    authorisation.get("instruction_type")
                ),
                "effective_date": (
                    authorisation.get("effective_date")
                ),
                "evidence_sha256": (
                    authorisation.get("evidence_sha256")
                ),
                "verified_by": (
                    authorisation.get("verified_by")
                ),
                "verified_on": (
                    authorisation.get("verified_on")
                ),
                "evidence_verified": (
                    authorisation.get("evidence_verified")
                ),
            })

        result["withholding_details"] = details

    if "edf_source_evidence" in snapshot:

        evidence = snapshot["edf_source_evidence"]

        if not isinstance(evidence, dict):

            raise ValueError(
                "Invalid EDF source evidence."
            )

        result["edf_source_evidence"] = evidence

    return result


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

        frappe.throw(
            "A Payroll Period is required for Mauritius "
            "monthly payroll PAYE validation."
        )

    tax_row = mss.get_income_tax_row(doc)

    if not tax_row:

        frappe.throw(
            "Mauritius PAYE deduction row is missing. "
            "Please recalculate the Salary Slip and check "
            "the Salary Structure PAYE configuration."
        )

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

    try:

        stored_actual = (
            get_actual_paye_snapshot_comparison(stored)
        )

        expected_actual = (
            get_actual_paye_snapshot_comparison(expected)
        )

    except ValueError as error:

        frappe.throw(str(error))

    if stored_actual != expected_actual:

        frappe.throw(
            "Mauritius actual PAYE snapshot no longer matches "
            "the current payroll calculation. "
            "Please recalculate the Salary Slip."
        )

    # Refresh estimated withholding before submission.
    # Actual calculation evidence must reconcile first.

    doc.set(
        SNAPSHOT_FIELD,
        json.dumps(
            expected,
            default=str,
            sort_keys=True,
        ),
    )

    if abs(
        flt(tax_row.amount)
        - flt(stored["actual_calculation"]["current_paye"])
    ) > 0.005:

        frappe.throw(
            "PAYE deduction does not match its calculation snapshot."
        )
