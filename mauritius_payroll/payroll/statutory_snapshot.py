"""
Historical Mauritius statutory payroll snapshots.

Preserve calculation parameters, contribution bases,
eligibility and calculated statutory amounts.
"""

import json
import frappe

from frappe import _
from frappe.utils import flt, getdate, now_datetime

from mauritius_payroll.payroll import salary_slip as mss

SNAPSHOT_FIELD = "custom_mauritius_statutory_snapshot"
SNAPSHOT_VERSION = 1


def get_rule_parameters(rules):

    parameters = {}

    prefixes = (
        "paye_",
        "csg_",
        "nsf_",
        "hrdc_",
        "prgf_",
        "fsc_",
        "eoy_",
        "transport_",
        "overtime_",
        "fringe_",
    )

    for field in rules.meta.fields:

        if not field.fieldname.startswith(prefixes):
            continue

        if field.fieldtype in (
            "Currency", "Float", "Int",
            "Percent", "Check", "Select",
        ):
            parameters[field.fieldname] = rules.get(
                field.fieldname
            )

    return parameters


def get_earning_classifications(salary_slip):

    fields = (
        "custom_mauritius_csg_treatment",
        "custom_mauritius_nsf_base",
        "custom_mauritius_hrdc_levy_base",
        "custom_mauritius_prgf_base",
        "custom_mauritius_eoy_bonus_qualifying_earning",
        "is_tax_applicable",
    )

    result = []

    for row in salary_slip.get("earnings", []):

        component = frappe.get_cached_doc(
            "Salary Component",
            row.salary_component,
        )

        result.append({
            "salary_component": row.salary_component,
            "amount": flt(row.amount),
            "classification": {
                field: component.get(field)
                for field in fields
            },
        })

    return result


def get_contribution_bases(salary_slip, rules):

    nsf_raw = mss.get_mauritius_nsf_base(
        salary_slip
    )

    nsf_insured = 0

    if nsf_raw > 0:
        nsf_insured = min(
            max(
                nsf_raw,
                flt(rules.nsf_minimum_base),
            ),
            flt(rules.nsf_maximum_base),
        )

    return {
        "csg": mss.get_mauritius_csg_base(
            salary_slip, "Regular Remuneration"
        ),
        "nsf": nsf_raw,
        "nsf_insured_before_eligibility": nsf_insured,
        "hrdc": mss.get_mauritius_hrdc_base(
            salary_slip
        ),
        "prgf": mss.get_mauritius_prgf_base(
            salary_slip
        ),
    }


def get_statutory_amounts(salary_slip):

    from mauritius_payroll.payroll.arrear_history import (
        get_recorded_historical_contributions,
    )

    regular = get_recorded_historical_contributions(
        salary_slip
    )

    eoy = {}

    components = (
        ("CSG Employee - EOY Bonus", "deductions"),
        ("CSG Employer - EOY Bonus", "employer_contributions"),
    )

    for component, table in components:

        matches = [
            row for row in salary_slip.get(table, [])
            if row.salary_component == component
        ]

        if len(matches) > 1:
            frappe.throw(
                _("Duplicate contribution: {0}")
                .format(component)
            )

        eoy[component] = (
            flt(matches[0].amount)
            if matches else None
        )

    return {
        "regular": regular,
        "eoy_bonus": eoy,
    }


def get_statutory_eligibility(salary_slip, bases):

    from mauritius_payroll.payroll.director_remuneration import (
        is_director_csg_eligible,
        is_employment_contribution_eligible,
    )

    employment_eligible = (
        is_employment_contribution_eligible(salary_slip)
    )

    if not employment_eligible:

        return {
            "csg": is_director_csg_eligible(salary_slip),
            "nsf": False,
            "hrdc": False,
            "prgf": False,
        }

    return {
        "csg": is_director_csg_eligible(salary_slip),
        "nsf": (
            bool(mss.is_mauritius_nsf_age_eligible(salary_slip))
            if bases["nsf"] > 0 else None
        ),
        "hrdc": (
            bool(mss.is_mauritius_hrdc_age_eligible(salary_slip))
            if bases["hrdc"] > 0 else None
        ),
        "prgf": (
            bool(mss.is_mauritius_prgf_eligible(salary_slip))
            if bases["prgf"] > 0 else None
        ),
    }


def get_contractual_salary_information(salary_slip):

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "from_date": ["<=", salary_slip.end_date],
        },
        fields=["name", "from_date", "base", "salary_structure"],
        order_by="from_date desc",
        limit_page_length=2,
    )

    if not assignments:
        frappe.throw(
            _("Salary Structure Assignment is required.")
        )

    assignment = assignments[0]

    if (
        len(assignments) > 1
        and assignment.from_date == assignments[1].from_date
    ):
        frappe.throw(
            _("Conflicting Salary Structure Assignments.")
        )

    from mauritius_payroll.payroll.director_salary_structure import (
        get_structure_type,
        DIRECTOR_STRUCTURE,
    )

    structure = frappe.get_doc(
        "Salary Structure",
        assignment.salary_structure,
    )

    structure_type = get_structure_type(structure)

    fees_only = structure_type == DIRECTOR_STRUCTURE

    result = {
        "salary_assignment": assignment.name,
        "salary_structure": assignment.salary_structure,
        "effective_from": str(assignment.from_date),
        "contractual_basic": (
            0.0 if fees_only else flt(assignment.base)
        ),
        "mid_month_change": (
            getdate(assignment.from_date)
            > getdate(salary_slip.start_date)
        ),
    }

    if fees_only:

        result.update({
            "structure_type": structure_type,
            "assignment_base": flt(assignment.base),
            "assigned_recurring_director_fees": (
                flt(assignment.base)
            ),
        })

    return result


def get_eoy_information(salary_slip, earnings):

    qualifying = sum(
        row["amount"]
        for row in earnings
        if row["classification"].get(
            "custom_mauritius_eoy_bonus_qualifying_earning"
        )
    )

    return {
        "classified_qualifying_earnings": flt(qualifying, 2),
        "prescribed_bonus_earnings": (
            mss.get_mauritius_csg_base(
                salary_slip,
                "Prescribed EOY Bonus",
            )
        ),
        "prescribed_bonus_csg_base": flt(
            salary_slip.get("custom_mauritius_eoy_csg_base")
        ),
        "prescribed_bonus_csg_base_verified": bool(
            salary_slip.get(
                "custom_mauritius_eoy_csg_base_verified"
            )
        ),
    }


def build_statutory_snapshot(salary_slip):

    rules = mss.get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    bases = get_contribution_bases(
        salary_slip, rules
    )

    earnings = get_earning_classifications(
        salary_slip
    )

    eligibility = get_statutory_eligibility(
        salary_slip, bases
    )

    amounts = get_statutory_amounts(
        salary_slip
    )

    return {
        "snapshot_version": SNAPSHOT_VERSION,
        "captured_at": str(now_datetime()),
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "start_date": str(salary_slip.start_date),
        "end_date": str(salary_slip.end_date),
        "rule_set": rules.name,
        "rule_effective_from": str(rules.effective_from),
        "rule_effective_to": str(rules.effective_to),
        "rule_parameters": get_rule_parameters(rules),
        "contractual_salary": (
            get_contractual_salary_information(salary_slip)
        ),
        "contribution_bases": bases,
        "eligibility": eligibility,
        "contributions": amounts,
        "earnings": earnings,
        "eoy_information": get_eoy_information(
            salary_slip, earnings
        ),
        "capture_status": "Unverified",
    }


def reconcile_snapshot_contributions(snapshot):

    from mauritius_payroll.payroll.arrear_calculation import (
        calculate_monthly_contributions,
        CONTRIBUTION_COMPONENTS,
        money,
    )

    bases = snapshot["contribution_bases"]
    eligibility = snapshot["eligibility"].copy()
    rules = frappe._dict(snapshot["rule_parameters"])

    for key in ("csg", "nsf", "hrdc", "prgf"):

        if eligibility[key] is None:

            if money(bases[key]) == 0:
                eligibility[key] = False
            else:
                frappe.throw(
                    _("Missing eligibility for {0}.")
                    .format(key)
                )

    calculated = calculate_monthly_contributions(
        bases,
        rules,
        eligibility,
        precision=snapshot.get(
            "calculation_precision",
            frappe.get_precision("Salary Detail", "amount") or 2,
        ),
    )

    recorded = snapshot["contributions"]["regular"]
    normalized = {}
    issues = []

    for component in CONTRIBUTION_COMPONENTS:

        actual = recorded.get(component)
        expected = calculated[component]

        if actual is None and money(expected) == 0:
            normalized[component] = 0.0
            continue

        normalized[component] = actual

        if actual is None:
            issues.append({
                "component": component,
                "expected": expected,
                "recorded": None,
                "reason": "Missing contribution",
            })
            continue

        if money(actual) != money(expected):
            issues.append({
                "component": component,
                "expected": expected,
                "recorded": actual,
                "reason": "Contribution mismatch",
            })

    return {
        "amounts_match": not issues,
        "calculated": calculated,
        "normalized_recorded": normalized,
        "issues": issues,
    }


def capture_statutory_snapshot(salary_slip):

    if salary_slip.docstatus == 2:
        return

    if salary_slip.name:
        stored_status = frappe.db.get_value(
            "Salary Slip",
            salary_slip.name,
            "docstatus",
        )

        if stored_status in (1, 2):
            return

    country = frappe.get_cached_value(
        "Company",
        salary_slip.company,
        "country",
    )

    if country != "Mauritius":
        return

    from mauritius_payroll.payroll.payroll_frequency import (
        validate_salary_slip_frequency,
    )

    validate_salary_slip_frequency(salary_slip)

    snapshot = build_statutory_snapshot(salary_slip)

    snapshot["calculation_precision"] = (
        frappe.get_precision("Salary Detail", "amount") or 2
    )

    reconciliation = reconcile_snapshot_contributions(
        snapshot
    )

    snapshot["reconciliation"] = reconciliation

    snapshot["capture_status"] = (
        "Regular Contributions Reconciled"
        if reconciliation["amounts_match"]
        else "Review Required"
    )

    salary_slip.set(
        SNAPSHOT_FIELD,
        json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ),
    )

    return snapshot


def validate_statutory_snapshot_submission(doc, method=None):

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    from mauritius_payroll.payroll.payroll_frequency import (
        validate_salary_slip_frequency,
    )

    validate_salary_slip_frequency(doc)

    raw = doc.get(SNAPSHOT_FIELD)

    if not raw:
        frappe.throw(
            _("Mauritius statutory snapshot is missing.")
        )

    try:
        snapshot = json.loads(raw)
    except (TypeError, ValueError):
        frappe.throw(
            _("Invalid Mauritius statutory snapshot.")
        )

    if snapshot.get("snapshot_version") != SNAPSHOT_VERSION:
        frappe.throw(
            _("Unsupported statutory snapshot version.")
        )

    identity = {
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "start_date": str(doc.start_date),
        "end_date": str(doc.end_date),
    }

    for key, value in identity.items():
        if snapshot.get(key) != value:
            frappe.throw(
                _("Statutory snapshot mismatch: {0}")
                .format(key)
            )

    rules = mss.get_mauritius_statutory_rule_set(
        doc.start_date
    )

    comparisons = {
        "rule_set": rules.name,
        "rule_parameters": get_rule_parameters(rules),
        "contractual_salary": get_contractual_salary_information(doc),
        "contribution_bases": get_contribution_bases(doc, rules),
        "contributions": get_statutory_amounts(doc),
        "earnings": get_earning_classifications(doc),
    }

    comparisons["eligibility"] = get_statutory_eligibility(
        doc, comparisons["contribution_bases"]
    )

    comparisons["eoy_information"] = get_eoy_information(
        doc, comparisons["earnings"]
    )

    for key, value in comparisons.items():
        if snapshot.get(key) != value:
            frappe.throw(
                _("Statutory snapshot mismatch: {0}. Recalculate payroll.")
                .format(key)
            )

    reconciliation = reconcile_snapshot_contributions(
        snapshot
    )

    if not reconciliation["amounts_match"]:
        frappe.throw(
            _("Statutory contributions do not reconcile. "
              "Review payroll before submission.")
        )

    snapshot["reconciliation"] = reconciliation
    snapshot["capture_status"] = (
        "Regular Contributions Reconciled"
    )
    snapshot["validated_for_submission_at"] = str(
        now_datetime()
    )

    doc.set(
        SNAPSHOT_FIELD,
        json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ),
    )


def protect_submitted_statutory_snapshot(doc, method=None):

    if not doc.name:
        return

    previous = frappe.db.get_value(
        "Salary Slip",
        doc.name,
        ["docstatus", SNAPSHOT_FIELD],
        as_dict=True,
    )

    if not previous:
        return

    if previous.docstatus != 1:
        return

    old_snapshot = previous.get(SNAPSHOT_FIELD) or ""
    new_snapshot = doc.get(SNAPSHOT_FIELD) or ""

    if old_snapshot != new_snapshot:
        frappe.throw(
            _("The statutory snapshot of a submitted "
              "Salary Slip cannot be modified.")
        )


def get_submitted_statutory_snapshot(salary_slip):

    if salary_slip.docstatus != 1:
        frappe.throw(
            _("Historical Salary Slip must be submitted.")
        )

    raw = salary_slip.get(SNAPSHOT_FIELD)

    if not raw:
        return None

    try:
        snapshot = json.loads(raw)
    except (TypeError, ValueError):
        frappe.throw(
            _("Invalid historical statutory snapshot.")
        )

    if not isinstance(snapshot, dict):
        frappe.throw(
            _("Invalid historical snapshot structure.")
        )

    if snapshot.get("snapshot_version") != SNAPSHOT_VERSION:
        frappe.throw(
            _("Unsupported historical snapshot version.")
        )

    identity = {
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "start_date": str(salary_slip.start_date),
        "end_date": str(salary_slip.end_date),
    }

    for key, value in identity.items():

        if snapshot.get(key) != value:
            frappe.throw(
                _("Historical snapshot mismatch: {0}")
                .format(key)
            )

    if not snapshot.get("validated_for_submission_at"):
        frappe.throw(
            _("Historical snapshot was not validated "
              "during submission.")
        )

    if not snapshot.get("calculation_precision"):
        frappe.throw(
            _("Historical calculation precision is missing.")
        )

    reconciliation = reconcile_snapshot_contributions(
        snapshot
    )

    if not reconciliation["amounts_match"]:
        frappe.throw(
            _("Historical statutory contributions "
              "do not reconcile.")
        )

    if snapshot["contributions"] != get_statutory_amounts(
        salary_slip
    ):
        frappe.throw(
            _("Historical snapshot contributions do not "
              "match the submitted Salary Slip.")
        )

    return snapshot
