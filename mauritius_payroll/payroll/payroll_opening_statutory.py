"""
Historical statutory information for migrated payroll.

Used for retrospective arrear calculations without
changing the existing cumulative payroll opening logic.
"""

import json
import frappe

from frappe import _
from frappe.utils import getdate, get_last_day, now_datetime

from mauritius_payroll.payroll.statutory_snapshot import (
    get_rule_parameters,
    reconcile_snapshot_contributions,
)

from mauritius_payroll.payroll.arrear_calculation import money

SNAPSHOT_VERSION = 1

CONTRIBUTION_FIELDS = {
    "CSG Employee": "csg_employee",
    "CSG Employer": "csg_employer",
    "NSF Employee": "nsf_employee",
    "NSF Employer": "nsf_employer",
    "HRDC Training Levy": "hrdc_levy",
    "PRGF Employer": "prgf_employer",
}


def get_opening_contribution_bases(row):

    bases = {}

    for key in ("csg", "nsf", "hrdc", "prgf"):

        fieldname = key + "_contribution_base"
        value = row.get(fieldname)

        if value is None or value == "":
            frappe.throw(
                _("Row {0}: Missing {1} contribution base.")
                .format(row.idx, key.upper())
            )

        if money(value) < 0:
            frappe.throw(
                _("Row {0}: Negative {1} contribution base.")
                .format(row.idx, key.upper())
            )

        bases[key] = float(money(value))

    return bases


def get_opening_statutory_eligibility(row):

    eligibility = {}

    for key in ("csg", "nsf", "hrdc", "prgf"):

        value = row.get(key + "_eligibility")

        if value not in ("Eligible", "Not Eligible"):
            frappe.throw(
                _("Row {0}: Confirm historical {1} eligibility.")
                .format(row.idx, key.upper())
            )

        eligibility[key] = value == "Eligible"

    return eligibility


def get_opening_statutory_rules(row):

    if not row.statutory_rule_set:
        frappe.throw(
            _("Row {0}: Select the historical Statutory Rule Set.")
            .format(row.idx)
        )

    rules = frappe.get_doc(
        "Mauritius Statutory Rule Set",
        row.statutory_rule_set,
    )

    month = getdate(row.payroll_month)
    month_end = get_last_day(month)

    if not rules.effective_from or not rules.effective_to:
        frappe.throw(
            _("Historical Statutory Rule Set has no effective period.")
        )

    if (
        getdate(rules.effective_from) > month
        or getdate(rules.effective_to) < month_end
    ):
        frappe.throw(
            _("Row {0}: Statutory Rule Set does not cover "
              "the full payroll month.")
            .format(row.idx)
        )

    return rules


def get_opening_recorded_contributions(row):

    recorded = {}

    for component, fieldname in CONTRIBUTION_FIELDS.items():

        value = row.get(fieldname)

        if value is None or value == "":
            frappe.throw(
                _("Row {0}: Missing historical amount for {1}.")
                .format(row.idx, component)
            )

        if money(value) < 0:
            frappe.throw(
                _("Row {0}: Negative historical amount for {1}.")
                .format(row.idx, component)
            )

        recorded[component] = float(money(value))

    return recorded


def build_opening_statutory_snapshot(doc, row):

    if not row.history_confirmed:
        frappe.throw(
            _("Row {0}: Monthly payroll history is not confirmed.")
            .format(row.idx)
        )

    if not row.statutory_history_verified:
        frappe.throw(
            _("Row {0}: Statutory history is not confirmed.")
            .format(row.idx)
        )

    if not doc.supporting_document:
        frappe.throw(
            _("Supporting payroll documentation is required "
              "for statutory history verification.")
        )

    if not row.statutory_history_notes:
        frappe.throw(
            _("Row {0}: Provide statutory verification notes.")
            .format(row.idx)
        )

    if row.basic_salary is None or money(row.basic_salary) < 0:
        frappe.throw(
            _("Row {0}: Invalid historical basic salary.")
            .format(row.idx)
        )

    rules = get_opening_statutory_rules(row)

    snapshot = {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Payroll Opening",
        "captured_at": str(now_datetime()),
        "captured_by": frappe.session.user,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "payroll_month": str(getdate(row.payroll_month)),
        "rule_set": rules.name,
        "rule_effective_from": str(rules.effective_from),
        "rule_effective_to": str(rules.effective_to),
        "rule_parameters": get_rule_parameters(rules),
        "calculation_precision": 2,
        "contractual_salary": {
            "contractual_basic": float(money(row.basic_salary)),
            "salary_assignment": None,
            "mid_month_change": (
                False
                if row.historical_basic_salary_change == "No Change"
                else True
                if row.historical_basic_salary_change == "Changed During Month"
                else None
            ),
        },
        "contribution_bases": get_opening_contribution_bases(row),
        "eligibility": get_opening_statutory_eligibility(row),
        "contributions": {
            "regular": get_opening_recorded_contributions(row),
        },
        "supporting_document": doc.supporting_document,
        "verification_notes": row.statutory_history_notes,
    }

    reconciliation = reconcile_snapshot_contributions(
        snapshot
    )

    if not reconciliation["amounts_match"]:

        issues = [
            "{0}: recorded {1}, expected {2}".format(
                issue["component"],
                issue["recorded"],
                issue["expected"],
            )
            for issue in reconciliation["issues"]
        ]

        frappe.throw(
            _("Row {0}: Historical statutory contributions "
              "do not reconcile.").format(row.idx)
            + "<br>"
            + "<br>".join(issues)
        )

    snapshot["reconciliation"] = reconciliation
    snapshot["capture_status"] = (
        "Regular Contributions Reconciled"
    )

    return snapshot


def prepare_opening_statutory_snapshots(doc, method=None):

    for row in doc.get("monthly_history", []):

        if not row.statutory_history_verified:

            row.statutory_history_snapshot = None
            continue

        snapshot = build_opening_statutory_snapshot(
            doc, row
        )

        row.statutory_history_snapshot = json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )


def validate_opening_statutory_verification(doc):

    previous = doc.get_doc_before_save()

    old_rows = {
        str(getdate(row.payroll_month)): row
        for row in previous.monthly_history
    } if previous else {}

    identity_changed = bool(previous and any(
        str(doc.get(field) or "")
        != str(previous.get(field) or "")
        for field in (
            "employee",
            "company",
            "payroll_go_live_date",
            "payroll_period",
            "supporting_document",
            "import_source_sha256",
        )
    ))

    numeric_fields = (
        "basic_salary",
        "csg_contribution_base",
        "nsf_contribution_base",
        "hrdc_contribution_base",
        "prgf_contribution_base",
    ) + tuple(CONTRIBUTION_FIELDS.values())

    text_fields = (
        "historical_basic_salary_change",
        "statutory_rule_set",
        "csg_eligibility",
        "nsf_eligibility",
        "hrdc_eligibility",
        "prgf_eligibility",
        "statutory_history_notes",
    )

    for row in doc.monthly_history:

        old_row = old_rows.get(
            str(getdate(row.payroll_month))
        )

        previously_verified = bool(
            old_row and old_row.statutory_history_verified
        )

        changed = identity_changed or bool(
            old_row and (
                any(
                    money(row.get(field))
                    != money(old_row.get(field))
                    for field in numeric_fields
                )
                or any(
                    str(row.get(field) or "")
                    != str(old_row.get(field) or "")
                    for field in text_fields
                )
            )
        )

        if previously_verified and changed:
            row.statutory_history_verified = 0

        if not row.history_confirmed:
            row.statutory_history_verified = 0

        if (
            row.statutory_history_verified
            and not previously_verified
        ):
            frappe.only_for([
                "HR Manager",
                "System Manager",
            ])

        # Draft snapshots are never accepted as final evidence.
        row.statutory_history_snapshot = None


def get_opening_statutory_history(employee, company, month):

    from mauritius_payroll.payroll.payroll_opening import (
        get_submitted_payroll_opening,
    )

    month = getdate(month).replace(day=1)

    opening = get_submitted_payroll_opening(
        employee, company
    )

    if not opening:
        return None

    opening = frappe.get_doc(
        "Mauritius Payroll Opening",
        opening.name,
    )

    if opening.docstatus != 1:
        frappe.throw(
            _("Payroll Opening must be submitted.")
        )

    matches = [
        row for row in opening.monthly_history
        if getdate(row.payroll_month) == month
    ]

    if not matches:
        return None

    if len(matches) > 1:
        frappe.throw(
            _("Duplicate Payroll Opening month: {0}")
            .format(month)
        )

    row = matches[0]

    if not opening.history_verified or not row.history_confirmed:
        frappe.throw(
            _("Historical payroll information is not confirmed.")
        )

    result = {
        "source": "Payroll Opening",
        "payroll_opening": opening.name,
        "payroll_opening_detail": row.name,
        "payroll_month": str(month),
        "employee": employee,
        "company": company,
        "original_basic": row.basic_salary,
        "recorded_contributions": (
            get_opening_recorded_contributions(row)
        ),
        "manual_historical_verification_required": True,
        "regular_contributions_reconciled": False,
        "snapshot": None,
    }

    if not row.statutory_history_verified:
        return result

    if not row.statutory_history_snapshot:
        frappe.throw(
            _("Verified statutory history has no snapshot.")
        )

    snapshot = validate_stored_opening_snapshot(
        opening, row
    )

    result.update({
        "bases": snapshot["contribution_bases"],
        "eligibility": snapshot["eligibility"],
        "contractual_salary": snapshot["contractual_salary"],
        "rule_set": snapshot["rule_set"],
        "rule_parameters": snapshot["rule_parameters"],
        "calculation_precision": snapshot["calculation_precision"],
        "regular_contributions_reconciled": True,
        "manual_historical_verification_required": False,
        "snapshot": snapshot,
    })

    return result


def validate_stored_opening_snapshot(opening, row):

    try:
        snapshot = json.loads(
            row.statutory_history_snapshot
        )

    except (TypeError, ValueError):
        frappe.throw(
            _("Invalid Payroll Opening statutory snapshot.")
        )

    if not isinstance(snapshot, dict):
        frappe.throw(
            _("Invalid Payroll Opening snapshot structure.")
        )

    if snapshot.get("snapshot_version") != SNAPSHOT_VERSION:
        frappe.throw(
            _("Unsupported Payroll Opening snapshot version.")
        )

    identity = {
        "source": "Payroll Opening",
        "employee": opening.employee,
        "company": opening.company,
        "currency": opening.currency,
        "payroll_month": str(getdate(row.payroll_month)),
        "rule_set": row.statutory_rule_set,
        "supporting_document": opening.supporting_document,
        "verification_notes": row.statutory_history_notes,
    }

    for key, value in identity.items():

        if snapshot.get(key) != value:
            frappe.throw(
                _("Payroll Opening snapshot mismatch: {0}")
                .format(key)
            )

    comparisons = {
        "contribution_bases": get_opening_contribution_bases(row),
        "eligibility": get_opening_statutory_eligibility(row),
    }

    for key, value in comparisons.items():

        if snapshot.get(key) != value:
            frappe.throw(
                _("Historical statutory information changed: {0}")
                .format(key)
            )

    if money(
        snapshot["contractual_salary"]["contractual_basic"]
    ) != money(row.basic_salary):

        frappe.throw(
            _("Historical basic salary does not match snapshot.")
        )

    if snapshot["contributions"]["regular"] != (
        get_opening_recorded_contributions(row)
    ):
        frappe.throw(
            _("Historical contribution amounts do not match snapshot.")
        )

    salary_change = row.historical_basic_salary_change

    expected_change = {
        "No Change": False,
        "Changed During Month": True,
        "Unknown": None,
        None: None,
        "": None,
    }

    if salary_change not in expected_change:
        frappe.throw(
            _("Invalid historical salary change information.")
        )

    if snapshot["contractual_salary"].get(
        "mid_month_change"
    ) is not expected_change[salary_change]:

        frappe.throw(
            _("Historical salary change does not match snapshot.")
        )

    if snapshot.get("calculation_precision") != 2:
        frappe.throw(
            _("Unsupported historical calculation precision.")
        )

    reconciliation = reconcile_snapshot_contributions(
        snapshot
    )

    if not reconciliation["amounts_match"]:
        frappe.throw(
            _("Historical Payroll Opening contributions "
              "do not reconcile.")
        )

    snapshot["reconciliation"] = reconciliation

    return snapshot
