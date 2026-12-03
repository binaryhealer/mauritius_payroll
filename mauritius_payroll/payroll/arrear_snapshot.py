"""
Mauritius arrear calculation snapshots.

Preserve calculation inputs, historical references,
statutory adjustments and outstanding review issues.
"""

import hashlib
import json

import frappe

from frappe import _
from frappe.utils import getdate, now_datetime

from mauritius_payroll.payroll.arrear_calculation import money

from mauritius_payroll.payroll.arrear_preview import (
    preview_basic_salary_arrear,
)

from mauritius_payroll.payroll.arrears import (
    is_mauritius_arrear,
)


PREFIX = "custom_mauritius_arrear_"

SNAPSHOT_FIELD = PREFIX + "calculation_snapshot"

SNAPSHOT_VERSION = 1


def get_arrear_calculation_inputs(doc):

    months = []

    for row in doc.get(PREFIX + "details") or []:

        months.append({
            "payroll_month": (
                str(getdate(row.payroll_month))
                if row.payroll_month else None
            ),
            "arrear_amount": str(money(row.arrear_amount)),
        })

    months.sort(
        key=lambda row: row["payroll_month"] or ""
    )

    return {
        "document": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "salary_component": doc.salary_component,
        "amount": str(money(doc.amount)),
        "payroll_date": str(doc.payroll_date or ""),
        "arrear_type": doc.get(PREFIX + "type"),
        "original_period_from": str(
            doc.get(PREFIX + "from") or ""
        ),
        "original_period_to": str(
            doc.get(PREFIX + "to") or ""
        ),
        "reason": doc.get(PREFIX + "reason") or "",
        "is_recurring": int(doc.is_recurring or 0),
        "overwrite_salary_structure_amount": int(
            doc.overwrite_salary_structure_amount or 0
        ),
        "months": months,
    }


def get_arrear_input_fingerprint(doc):

    inputs = get_arrear_calculation_inputs(doc)

    payload = json.dumps(
        inputs,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def build_arrear_calculation_snapshot(doc):

    doc.check_permission("write")

    if doc.docstatus != 0:
        frappe.throw(
            _("Only draft arrears can be calculated.")
        )

    if not is_mauritius_arrear(doc):
        frappe.throw(
            _("Invalid Mauritius arrear transaction.")
        )

    if doc.get(PREFIX + "type") != "Basic Salary Adjustment":
        frappe.throw(
            _("Automatic calculation is not yet "
              "supported for this arrear type.")
        )

    if (
        doc.is_recurring
        or doc.overwrite_salary_structure_amount
    ):
        frappe.throw(
            _("Unsupported arrear payment configuration.")
        )

    from mauritius_payroll.payroll.arrears import (
        validate_arrear_details,
        validate_monthly_arrear_breakdown,
    )

    from mauritius_payroll.payroll.arrear_preview import (
        validate_arrear_historical_readiness,
    )

    validate_arrear_details(doc, complete=True)

    validate_monthly_arrear_breakdown(
        doc, complete=True
    )

    validate_arrear_historical_readiness(doc)

    preview = preview_basic_salary_arrear(doc)

    issues = []

    for issue in preview["previous_arrear_issues"]:

        issues.append({
            "category": "Previous Arrear",
            **issue,
        })

    for month in preview["months"]:

        if not month["historical_information_verified"]:

            issues.append({
                "category": "Historical Verification",
                "payroll_month": month["payroll_month"],
                "reason": "Historical information is not verified",
            })

        if not month["reconciliation"]["amounts_match"]:

            issues.append({
                "category": "Contribution Reconciliation",
                "payroll_month": month["payroll_month"],
                "reason": "Original contributions do not reconcile",
            })

    calculation_ready = not issues

    # Automatic submission remains deliberately disabled.

    issues.append({
        "category": "Implementation Control",
        "reason": "Automatic arrear submission is not yet enabled",
    })

    snapshot = {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Mauritius Arrear Calculation",
        "inputs": get_arrear_calculation_inputs(doc),
        "input_fingerprint": get_arrear_input_fingerprint(doc),
        "calculated_by": frappe.session.user,
        "calculated_on": str(now_datetime()),
        "months": preview["months"],
        "arrear_amount": preview["arrear_amount"],
        "employee_adjustment": preview["employee_adjustment"],
        "employer_adjustment": preview["employer_adjustment"],
        "all_amounts_match": preview["all_amounts_match"],
        "issues": issues,
        "warnings": preview["previous_arrear_warnings"],
        "verified_previous_arrears":
            preview["verified_previous_arrears"],
        "successive_arrears_reconciled":
            preview["successive_arrears_reconciled"],
        "calculation_status": "Blocked" if issues else "Calculated",
        "calculation_ready": calculation_ready,
        "ready_for_submission": False,
    }

    snapshot["source_fingerprint"] = (
        get_arrear_source_fingerprint(snapshot)
    )

    return snapshot


CALCULATION_FIELDS = (
    PREFIX + "calculation_status",
    PREFIX + "employee_adjustment",
    PREFIX + "employer_adjustment",
    PREFIX + "calculated_by",
    PREFIX + "calculated_on",
    SNAPSHOT_FIELD,
)


def clear_arrear_calculation(doc):

    doc.set(PREFIX + "calculation_status", "Not Calculated")
    doc.set(PREFIX + "employee_adjustment", 0)
    doc.set(PREFIX + "employer_adjustment", 0)
    doc.set(PREFIX + "calculated_by", None)
    doc.set(PREFIX + "calculated_on", None)
    doc.set(SNAPSHOT_FIELD, None)


def apply_arrear_calculation_snapshot(doc, snapshot):

    doc.set(
        PREFIX + "calculation_status",
        snapshot["calculation_status"],
    )

    doc.set(
        PREFIX + "employee_adjustment",
        snapshot["employee_adjustment"],
    )

    doc.set(
        PREFIX + "employer_adjustment",
        snapshot["employer_adjustment"],
    )

    doc.set(
        PREFIX + "calculated_by",
        snapshot["calculated_by"],
    )

    doc.set(
        PREFIX + "calculated_on",
        snapshot["calculated_on"],
    )

    doc.set(
        SNAPSHOT_FIELD,
        json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        ),
    )


def protect_arrear_calculation(doc, method=None):

    if doc.docstatus != 0:
        return

    if not is_mauritius_arrear(doc):
        clear_arrear_calculation(doc)
        return

    previous = doc.get_doc_before_save()

    if not previous:
        clear_arrear_calculation(doc)
        return

    stored = previous.get(SNAPSHOT_FIELD)

    if not stored:
        clear_arrear_calculation(doc)
        return

    try:

        snapshot = json.loads(stored)

        valid = (
            isinstance(snapshot, dict)
            and snapshot.get("snapshot_version")
            == SNAPSHOT_VERSION
            and snapshot.get("source")
            == "Mauritius Arrear Calculation"
            and snapshot.get("input_fingerprint")
            == get_arrear_input_fingerprint(previous)
            and snapshot.get("input_fingerprint")
            == get_arrear_input_fingerprint(doc)
            and snapshot.get("calculation_status")
            == "Blocked"
            and snapshot.get("ready_for_submission") is False
            and all(
                key in snapshot
                for key in (
                    "employee_adjustment",
                    "employer_adjustment",
                    "calculated_by",
                    "calculated_on",
                    "months",
                    "issues",
                )
            )
        )

    except (TypeError, ValueError, KeyError):

        valid = False

    if not valid:
        clear_arrear_calculation(doc)
        return

    # Restore only the previously stored server calculation.
    # Never trust calculation fields supplied by the client.

    apply_arrear_calculation_snapshot(doc, snapshot)


@frappe.whitelist(methods=["POST"])
def calculate_arrear(additional_salary):

    frappe.only_for([
        "HR Manager",
        "System Manager",
        "HR User",
    ])

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    doc = frappe.get_doc(
        "Additional Salary",
        additional_salary,
    )

    doc.check_permission("write")

    if doc.docstatus != 0:
        frappe.throw(
            _("Only draft arrears can be calculated.")
        )

    employee = doc.employee

    lock_payroll_employee(employee)

    # Lock the Additional Salary record before calculation.

    locked_name = frappe.db.get_value(
        "Additional Salary",
        doc.name,
        "name",
        for_update=True,
    )

    if not locked_name:
        frappe.throw(
            _("Arrear document no longer exists.")
        )

    doc = frappe.get_doc(
        "Additional Salary",
        additional_salary,
        for_update=True,
    )

    doc.check_permission("write")

    if doc.employee != employee:
        frappe.throw(
            _("Employee changed. Please reload and try again.")
        )

    if doc.docstatus != 0:
        frappe.throw(
            _("Only draft arrears can be calculated.")
        )

    if not is_mauritius_arrear(doc):
        frappe.throw(
            _("Invalid Mauritius arrear transaction.")
        )

    snapshot = build_arrear_calculation_snapshot(doc)

    apply_arrear_calculation_snapshot(
        doc,
        snapshot,
    )

    values = {
        fieldname: doc.get(fieldname)
        for fieldname in CALCULATION_FIELDS
    }

    # Only server-generated calculation fields are written.
    # Do not bypass validation for any payroll input fields.

    frappe.db.set_value(
        "Additional Salary",
        doc.name,
        values,
        update_modified=True,
    )

    return {
        "document": doc.name,
        "calculation_status":
            snapshot["calculation_status"],
        "employee_adjustment":
            snapshot["employee_adjustment"],
        "employer_adjustment":
            snapshot["employer_adjustment"],
        "arrear_amount":
            snapshot["arrear_amount"],
        "months":
            snapshot["months"],
        "issues":
            snapshot["issues"],
        "warnings":
            snapshot["warnings"],
        "verified_previous_arrears":
            snapshot["verified_previous_arrears"],
        "successive_arrears_reconciled":
            snapshot["successive_arrears_reconciled"],
        "calculation_ready":
            snapshot["calculation_ready"],
        "ready_for_submission":
            snapshot["ready_for_submission"],
        "calculated_by":
            snapshot["calculated_by"],
        "calculated_on":
            snapshot["calculated_on"],
    }



def get_arrear_source_fingerprint(snapshot):

    import hashlib

    # Exclude calculation timestamps and usernames.
    # Recalculating identical payroll information must
    # generate the same fingerprint.

    payload = {
        key: snapshot[key]
        for key in (
            "snapshot_version",
            "source",
            "inputs",
            "input_fingerprint",
            "months",
            "arrear_amount",
            "employee_adjustment",
            "employer_adjustment",
            "all_amounts_match",
            "issues",
            "warnings",
            "verified_previous_arrears",
            "successive_arrears_reconciled",
            "calculation_ready",
        )
    }

    serialised = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
        default=str,
    )

    return hashlib.sha256(
        serialised.encode("utf-8")
    ).hexdigest()


def validate_arrear_calculation_readiness(doc):

    doc.check_permission("write")

    if doc.docstatus != 0:

        frappe.throw(
            _("Only draft arrears can be checked.")
        )

    if not is_mauritius_arrear(doc):

        frappe.throw(
            _("Invalid Mauritius arrear transaction.")
        )

    # Read the calculation from the database.
    # Never accept an incoming client-generated snapshot.

    saved = frappe.get_doc(
        "Additional Salary",
        doc.name,
    )

    saved.check_permission("write")

    if saved.docstatus != 0:

        frappe.throw(
            _("The saved arrear is no longer a draft.")
        )

    if (
        get_arrear_input_fingerprint(saved)
        != get_arrear_input_fingerprint(doc)
    ):

        frappe.throw(
            _("Arrear inputs changed. Save and recalculate.")
        )

    stored = saved.get(SNAPSHOT_FIELD)

    if not stored:

        frappe.throw(
            _("Calculate the arrear before submission review.")
        )

    try:

        snapshot = json.loads(stored)

        valid = (
            isinstance(snapshot, dict)
            and snapshot.get("snapshot_version")
            == SNAPSHOT_VERSION
            and snapshot.get("source")
            == "Mauritius Arrear Calculation"
            and snapshot.get("input_fingerprint")
            == get_arrear_input_fingerprint(saved)
            and snapshot.get("calculation_ready") is True
            and snapshot.get("source_fingerprint")
            == get_arrear_source_fingerprint(snapshot)
        )

    except (TypeError, ValueError, KeyError):

        valid = False

    if not valid:

        frappe.throw(
            _("Arrear calculation is incomplete, invalid "
              "or requires recalculation.")
        )

    fresh = build_arrear_calculation_snapshot(saved)

    if not fresh["calculation_ready"]:

        frappe.throw(
            _("Arrear calculation has unresolved blockers.")
        )

    if (
        snapshot["source_fingerprint"]
        != fresh["source_fingerprint"]
    ):

        frappe.throw(
            _("Historical payroll information changed. "
              "Recalculate the arrear before proceeding.")
        )

    return fresh
