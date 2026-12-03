"""
Historical verification of previously processed arrears.
"""

import frappe

from frappe import _

from mauritius_payroll.payroll.arrear_tracking import (
    get_arrear_payroll_usage,
)

DOCTYPE = "Mauritius Historical Arrear Verification"

PREFIX = "custom_mauritius_arrear_"


def get_legacy_arrear(additional_salary):

    doc = frappe.get_doc(
        "Additional Salary",
        additional_salary,
    )

    doc.check_permission("read")

    if doc.docstatus != 1:
        frappe.throw(
            _("Only submitted arrears can be verified.")
        )

    if doc.salary_component != "Arrear":
        frappe.throw(
            _("The selected Additional Salary is not an arrear.")
        )

    if doc.get(PREFIX + "calculation_snapshot"):
        frappe.throw(
            _("This arrear already has a calculation snapshot.")
        )

    if (
        doc.is_recurring
        or doc.overwrite_salary_structure_amount
    ):
        frappe.throw(
            _("Unsupported historical arrear configuration.")
        )

    frappe.get_doc(
        "Employee", doc.employee
    ).check_permission("read")

    frappe.get_doc(
        "Company", doc.company
    ).check_permission("read")

    usage = get_arrear_payroll_usage(doc.name)

    if usage["payroll_status"] != "Processed in Payroll":
        frappe.throw(
            _("Only arrears processed through a submitted "
              "Salary Slip can be historically verified.")
        )

    if len(usage["submitted_salary_slips"]) != 1:
        frappe.throw(
            _("A unique submitted Salary Slip is required.")
        )

    return doc, usage


def check_duplicate_verification(
    additional_salary,
    exclude=None,
    for_update=False,
):

    filters = {
        "additional_salary": additional_salary,
        "docstatus": ["<", 2],
    }

    if exclude:
        filters["name"] = ["!=", exclude]

    existing = frappe.db.get_value(
        DOCTYPE,
        filters,
        "name",
        for_update=for_update,
    )

    if existing:
        frappe.throw(
            _("Historical Arrear Verification already "
              "exists: {0}").format(existing)
        )


@frappe.whitelist()
def load_historical_arrear_information(additional_salary):

    if not frappe.has_permission(DOCTYPE, "create"):
        frappe.throw(
            _("Not permitted to create historical arrear verification."),
            frappe.PermissionError,
        )

    doc, usage = get_legacy_arrear(
        additional_salary
    )

    check_duplicate_verification(doc.name)

    return {
        "additional_salary": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "original_arrear_amount": doc.amount,
        "payroll_status": usage["payroll_status"],
        "processed_salary_slip":
            usage["submitted_salary_slips"][0]["salary_slip"],
        "arrear_type":
            doc.get(PREFIX + "type") or "Unknown",
        "original_period_from":
            doc.get(PREFIX + "from"),
        "original_period_to":
            doc.get(PREFIX + "to"),
        "monthly_breakdown": [
            {
                "payroll_month": row.payroll_month,
                "arrear_amount": row.arrear_amount,
                "remarks": row.remarks,
            }
            for row in doc.get(PREFIX + "details") or []
        ],
        "statutory_treatment": "Unknown",
        "history_confirmed": 0,
    }


def validate_historical_arrear_verification(doc):

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    original, usage = get_legacy_arrear(
        doc.additional_salary
    )

    lock_payroll_employee(original.employee)

    original, usage = get_legacy_arrear(
        doc.additional_salary
    )

    check_duplicate_verification(
        original.name,
        exclude=doc.name,
        for_update=True,
    )

    doc.employee = original.employee
    doc.company = original.company
    doc.currency = original.currency

    doc.original_arrear_amount = original.amount

    doc.payroll_status = usage["payroll_status"]

    doc.processed_salary_slip = (
        usage["submitted_salary_slips"][0]["salary_slip"]
    )

    doc.verified_by = None
    doc.verified_on = None
    doc.verification_snapshot = None

    return original, usage


def validate_historical_arrear_allocation(
    doc, original, complete=False
):

    from frappe.utils import getdate, add_months, get_last_day

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    start = (
        getdate(doc.original_period_from)
        if doc.original_period_from else None
    )

    end = (
        getdate(doc.original_period_to)
        if doc.original_period_to else None
    )

    if complete:

        if doc.arrear_type in (None, "", "Unknown"):
            frappe.throw(
                _("Historical arrear type must be confirmed.")
            )

        if doc.statutory_treatment in (None, "", "Unknown"):
            frappe.throw(
                _("Previous statutory treatment must be confirmed.")
            )

        if not start or not end:
            frappe.throw(
                _("The original arrear period is required.")
            )

    if start and end and start > end:
        frappe.throw(
            _("Original Period From cannot be after Original Period To.")
        )

    payroll_date = getdate(original.payroll_date)

    if end and end > get_last_day(payroll_date):
        frappe.throw(
            _("The original arrear period cannot extend "
              "beyond the arrear payroll month.")
        )

    rows = doc.monthly_breakdown or []

    if rows and (not start or not end):
        frappe.throw(
            _("Enter the original period before allocating monthly amounts.")
        )

    if complete and not rows:
        frappe.throw(
            _("Monthly arrear allocation is required.")
        )

    expected_months = set()

    if start and end:

        month = start.replace(day=1)
        last_month = end.replace(day=1)

        while month <= last_month:

            expected_months.add(month)

            month = getdate(add_months(month, 1))

    seen = set()
    total = money(0)

    for row in rows:

        if not row.payroll_month:
            frappe.throw(
                _("Original Payroll Month is required in every row.")
            )

        month = getdate(row.payroll_month)

        if month.day != 1:
            frappe.throw(
                _("Original Payroll Month must be the first day of the month.")
            )

        if month in seen:
            frappe.throw(
                _("Duplicate original payroll month: {0}")
                .format(month)
            )

        if month not in expected_months:
            frappe.throw(
                _("Payroll month {0} is outside the original arrear period.")
                .format(month)
            )

        amount = money(row.arrear_amount)

        if amount < 0:
            frappe.throw(
                _("Monthly arrear allocations cannot be negative.")
            )

        seen.add(month)

        total += amount

    original_amount = money(original.amount)

    if total > original_amount:
        frappe.throw(
            _("Monthly allocations exceed the original arrear amount.")
        )

    if complete:

        if seen != expected_months:
            frappe.throw(
                _("Every original payroll month must be included.")
            )

        if total != original_amount:
            frappe.throw(
                _("Monthly allocations must equal the original arrear amount.")
            )

    return {
        "original_amount": float(original_amount),
        "allocated_amount": float(total),
        "remaining_amount": float(original_amount - total),
        "expected_months": sorted(
            str(month) for month in expected_months
        ),
        "allocated_months": sorted(
            str(month) for month in seen
        ),
        "allocation_complete": (
            bool(expected_months)
            and seen == expected_months
            and total == original_amount
        ),
    }


def calculate_expected_historical_arrear_adjustments(doc):

    from mauritius_payroll.payroll.arrear_preview import (
        preview_basic_salary_arrear_month,
        validate_arrear_historical_readiness,
    )

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    doc.check_permission("write")

    if doc.docstatus != 0:
        frappe.throw(
            _("Only draft historical arrear verifications "
              "can be calculated.")
        )

    original, usage = get_legacy_arrear(
        doc.additional_salary
    )

    validate_historical_arrear_allocation(
        doc,
        original,
        complete=True,
    )

    if doc.arrear_type != "Basic Salary Adjustment":

        frappe.throw(
            _("Automatic historical reconciliation "
              "is not yet supported for this arrear type.")
        )

    # Construct an in-memory calculation document.
    # Never modify the original submitted Additional Salary.

    calculation_doc = frappe._dict({
        "name": original.name,
        "employee": original.employee,
        "company": original.company,
        "currency": original.currency,
        "salary_component": "Arrear",
        "amount": original.amount,
        "payroll_date": original.payroll_date,
        "custom_mauritius_arrear_type": doc.arrear_type,
        "custom_mauritius_arrear_from":
            doc.original_period_from,
        "custom_mauritius_arrear_to":
            doc.original_period_to,
        "custom_mauritius_arrear_details":
            doc.monthly_breakdown,
    })

    validate_arrear_historical_readiness(
        calculation_doc
    )

    months = []

    employee_total = money(0)
    employer_total = money(0)

    for row in doc.monthly_breakdown:

        if money(row.arrear_amount) == 0:
            continue

        result = preview_basic_salary_arrear_month(
            calculation_doc,
            row,
            None,
        )

        if not result["historical_information_verified"]:

            frappe.throw(
                _("Historical payroll information "
                  "is not verified for {0}.")
                .format(row.payroll_month)
            )

        if not result["reconciliation"]["amounts_match"]:

            frappe.throw(
                _("Original statutory contributions "
                  "do not reconcile for {0}.")
                .format(row.payroll_month)
            )

        months.append(result)

        for component, values in result["adjustments"].items():

            amount = money(values["adjustment"])

            if component in (
                "CSG Employee",
                "NSF Employee",
            ):
                employee_total += amount

            else:
                employer_total += amount

    return {
        "verification": doc.name,
        "additional_salary": original.name,
        "employee": original.employee,
        "company": original.company,
        "original_arrear_amount": float(
            money(original.amount)
        ),
        "processed_salary_slip":
            usage["submitted_salary_slips"][0]["salary_slip"],
        "months": months,
        "expected_employee_adjustment":
            float(employee_total),
        "expected_employer_adjustment":
            float(employer_total),
        "expected_total_adjustment":
            float(employee_total + employer_total),
        "previous_adjustments_verified": False,
        "successive_arrears_reconciled": False,
        "ready_for_submission": False,
    }


def reconcile_previous_arrear_contributions(
    doc, complete=False
):

    from frappe.utils import getdate

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    calculation = (
        calculate_expected_historical_arrear_adjustments(doc)
    )

    expected = {}

    for month in calculation["months"]:

        for component, values in month["adjustments"].items():

            key = (
                str(getdate(month["payroll_month"])),
                component,
            )

            expected[key] = money(
                values["adjustment"]
            )

    actual_rows = {}

    for row in doc.contribution_details or []:

        if not row.payroll_month:
            frappe.throw(
                _("Contribution payroll month is required.")
            )

        key = (
            str(getdate(row.payroll_month)),
            row.contribution,
        )

        if key not in expected:
            frappe.throw(
                _("Unexpected contribution reconciliation row.")
            )

        if key in actual_rows:
            frappe.throw(
                _("Duplicate contribution reconciliation row.")
            )

        actual_rows[key] = row

    employee_outstanding = money(0)
    employer_outstanding = money(0)

    details = []
    unconfirmed = []
    missing = []

    for key, expected_amount in expected.items():

        month, component = key

        row = actual_rows.get(key)

        if row is None:

            missing.append({
                "payroll_month": month,
                "contribution": component,
            })

        confirmed = bool(
            row and row.amount_confirmed
        )

        previous = None
        outstanding = None

        if confirmed:

            previous = money(
                row.previously_processed
            )

            if not row.remarks or not row.remarks.strip():
                frappe.throw(
                    _("Provide an evidence reference for {0}, {1}.")
                    .format(month, component)
                )

            outstanding = expected_amount - previous

            if component in (
                "CSG Employee",
                "NSF Employee",
            ):

                employee_outstanding += outstanding

            else:

                employer_outstanding += outstanding

        else:

            unconfirmed.append({
                "payroll_month": month,
                "contribution": component,
            })

        details.append({
            "payroll_month": month,
            "contribution": component,
            "expected_adjustment": float(expected_amount),
            "previously_processed": (
                float(previous)
                if previous is not None else None
            ),
            "amount_confirmed": confirmed,
            "outstanding_adjustment": (
                float(outstanding)
                if outstanding is not None else None
            ),
            "remarks": row.remarks if row else None,
        })

    all_confirmed = not unconfirmed and not missing

    if complete and not all_confirmed:

        frappe.throw(
            _("All previous statutory adjustments "
              "must be confirmed.")
        )

    treatment = doc.statutory_treatment

    if all_confirmed:

        if treatment == "Statutory Contributions Not Adjusted":

            if any(
                money(row["previously_processed"]) != 0
                for row in details
            ):

                frappe.throw(
                    _("Previous amounts conflict with "
                      "the selected statutory treatment.")
                )

        elif treatment == "Statutory Contributions Fully Adjusted":

            if any(
                money(row["outstanding_adjustment"]) != 0
                for row in details
            ):

                frappe.throw(
                    _("Previous amounts are not fully reconciled.")
                )

        elif treatment == "Statutory Contributions Partially Adjusted":

            has_previous = any(
                money(row["previously_processed"]) != 0
                for row in details
            )

            has_difference = any(
                money(row["outstanding_adjustment"]) != 0
                for row in details
            )

            if not has_previous or not has_difference:

                frappe.throw(
                    _("Amounts conflict with the partially "
                      "adjusted statutory treatment.")
                )

        else:

            frappe.throw(
                _("Selected statutory treatment requires "
                  "separate manual review.")
            )

    if not all_confirmed:

        status = "Awaiting Confirmation"

    elif any(
        money(row["outstanding_adjustment"]) != 0
        for row in details
    ):

        status = "Outstanding Adjustments"

    else:

        status = "Reconciled"

    return {
        "calculation": calculation,
        "details": details,
        "missing_rows": missing,
        "unconfirmed_rows": unconfirmed,
        "all_amounts_confirmed": all_confirmed,
        "reconciliation_status": status,
        "outstanding_employee_adjustment": (
            float(employee_outstanding)
            if all_confirmed else None
        ),
        "outstanding_employer_adjustment": (
            float(employer_outstanding)
            if all_confirmed else None
        ),
        "ready_for_submission": False,
    }


def get_reconciliation_inputs(doc):

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    from frappe.utils import getdate

    months = sorted(
        (
            str(getdate(row.payroll_month)),
            str(money(row.arrear_amount)),
        )
        for row in doc.monthly_breakdown or []
        if row.payroll_month
    )

    return {
        "additional_salary": doc.additional_salary,
        "arrear_type": doc.arrear_type,
        "original_period_from": str(
            doc.original_period_from or ""
        ),
        "original_period_to": str(
            doc.original_period_to or ""
        ),
        "statutory_treatment": doc.statutory_treatment,
        "months": months,
    }


def clear_historical_arrear_reconciliation(doc):

    doc.set("contribution_details", [])

    doc.reconciliation_status = "Not Calculated"

    doc.calculation_fingerprint = None

    doc.expected_employee_adjustment = 0
    doc.expected_employer_adjustment = 0

    doc.outstanding_employee_adjustment = 0
    doc.outstanding_employer_adjustment = 0

    doc.history_confirmed = 0


def apply_historical_arrear_reconciliation(doc, result):

    calculation = result["calculation"]

    doc.reconciliation_status = (
        result["reconciliation_status"]
    )

    doc.expected_employee_adjustment = (
        calculation["expected_employee_adjustment"]
    )

    doc.expected_employer_adjustment = (
        calculation["expected_employer_adjustment"]
    )

    doc.outstanding_employee_adjustment = (
        result["outstanding_employee_adjustment"]
    )

    doc.outstanding_employer_adjustment = (
        result["outstanding_employer_adjustment"]
    )

    calculated = {
        (
            row["payroll_month"],
            row["contribution"],
        ): row
        for row in result["details"]
    }

    from frappe.utils import getdate

    for row in doc.contribution_details:

        key = (
            str(getdate(row.payroll_month)),
            row.contribution,
        )

        values = calculated[key]

        row.expected_adjustment = (
            values["expected_adjustment"]
        )

        row.outstanding_adjustment = (
            values["outstanding_adjustment"]
        )


def validate_historical_arrear_reconciliation(
    doc, method=None
):

    if doc.docstatus != 0:
        return

    previous = doc.get_doc_before_save()

    if previous:

        if (
            get_reconciliation_inputs(previous)
            != get_reconciliation_inputs(doc)
        ):

            clear_historical_arrear_reconciliation(doc)

            return

        old_confirmations = [
            (
                str(row.payroll_month),
                row.contribution,
                str(row.previously_processed),
                int(row.amount_confirmed or 0),
                row.remarks or "",
            )
            for row in previous.contribution_details or []
        ]

        new_confirmations = [
            (
                str(row.payroll_month),
                row.contribution,
                str(row.previously_processed),
                int(row.amount_confirmed or 0),
                row.remarks or "",
            )
            for row in doc.contribution_details or []
        ]

        if (
            old_confirmations != new_confirmations
            or previous.supporting_document
            != doc.supporting_document
            or previous.verification_notes
            != doc.verification_notes
            or previous.statutory_treatment_notes
            != doc.statutory_treatment_notes
        ):
            doc.history_confirmed = 0

    if not doc.contribution_details:

        clear_historical_arrear_reconciliation(doc)

        return

    protect_previous_contribution_confirmations(
        doc, previous
    )

    result = reconcile_previous_arrear_contributions(
        doc,
        complete=False,
    )

    fingerprint = get_historical_calculation_fingerprint(
        doc,
        result["calculation"],
    )

    previous_fingerprint = (
        previous.calculation_fingerprint
        if previous else None
    )

    if previous_fingerprint != fingerprint:

        for row in doc.contribution_details:

            row.amount_confirmed = 0

        doc.history_confirmed = 0

        result = reconcile_previous_arrear_contributions(
            doc,
            complete=False,
        )

    doc.calculation_fingerprint = fingerprint

    apply_historical_arrear_reconciliation(
        doc, result
    )

    if not result["all_amounts_confirmed"]:

        doc.history_confirmed = 0


@frappe.whitelist(methods=["POST"])
def generate_historical_arrear_reconciliation(
    verification
):

    frappe.only_for([
        "HR User",
        "HR Manager",
        "System Manager",
    ])

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    doc = frappe.get_doc(
        DOCTYPE,
        verification,
    )

    doc.check_permission("write")

    original, usage = get_legacy_arrear(
        doc.additional_salary
    )

    lock_payroll_employee(original.employee)

    doc = frappe.get_doc(
        DOCTYPE,
        verification,
        for_update=True,
    )

    doc.check_permission("write")

    if doc.additional_salary != original.name:

        frappe.throw(
            _("Original arrear changed. Please reload.")
        )

    if doc.docstatus != 0:

        frappe.throw(
            _("Only draft verifications can be calculated.")
        )

    if doc.contribution_details:

        frappe.throw(
            _("Reconciliation rows already exist. "
              "Review the existing rows before regenerating.")
        )

    validate_historical_arrear_verification(doc)

    result = reconcile_previous_arrear_contributions(
        doc
    )

    for row in result["details"]:

        doc.append("contribution_details", {
            "payroll_month": row["payroll_month"],
            "contribution": row["contribution"],
            "expected_adjustment":
                row["expected_adjustment"],
            "previously_processed": 0,
            "amount_confirmed": 0,
            "remarks": "",
        })

    doc.history_confirmed = 0

    doc.save()

    return {
        "verification": doc.name,
        "rows_generated": len(
            doc.contribution_details
        ),
        "reconciliation_status":
            doc.reconciliation_status,
    }



def protect_previous_contribution_confirmations(
    doc, previous
):

    from frappe.utils import getdate

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    if not previous:

        for row in doc.contribution_details or []:

            row.amount_confirmed = 0

        doc.history_confirmed = 0

        return

    old_rows = {
        (
            str(getdate(row.payroll_month)),
            row.contribution,
        ): row
        for row in previous.contribution_details or []
        if row.payroll_month
    }

    for row in doc.contribution_details or []:

        if not row.payroll_month:
            continue

        key = (
            str(getdate(row.payroll_month)),
            row.contribution,
        )

        old_row = old_rows.get(key)

        if old_row is None:

            row.amount_confirmed = 0
            doc.history_confirmed = 0

            continue

        if not old_row.amount_confirmed:
            continue

        amount_changed = (
            money(old_row.previously_processed)
            != money(row.previously_processed)
        )

        evidence_changed = (
            (old_row.remarks or "").strip()
            != (row.remarks or "").strip()
        )

        if amount_changed or evidence_changed:

            row.amount_confirmed = 0
            doc.history_confirmed = 0



def prepare_historical_arrear_evidence(doc):

    import hashlib

    from mauritius_payroll.payroll.historical_verification import (
        validate_supporting_evidence,
    )

    doc.check_permission("write")

    if doc.doctype != DOCTYPE:

        frappe.throw(
            _("Invalid historical arrear verification.")
        )

    if doc.docstatus != 0:

        frappe.throw(
            _("Only draft verifications can prepare evidence.")
        )

    file_doc = validate_supporting_evidence(doc)

    if not frappe.db.has_column(
        "File",
        "custom_mauritius_payroll_import_file",
    ):

        frappe.throw(
            _("Payroll file security is not installed.")
        )

    for fieldname in ("content_hash", "file_url"):

        value = file_doc.get(fieldname)

        if not value:
            continue

        public_alias = frappe.db.exists(
            "File",
            {
                fieldname: value,
                "is_private": 0,
                "is_folder": 0,
            },
        )

        if public_alias:

            frappe.throw(
                _("Supporting payroll evidence has "
                  "an existing public file reference. "
                  "Resolve the file privacy issue first.")
            )

    content = file_doc.get_content()

    if isinstance(content, str):

        content = content.encode("utf-8")

    if not content:

        frappe.throw(
            _("Supporting payroll documentation is empty.")
        )

    evidence = {
        "file": file_doc.name,
        "file_url": file_doc.file_url,
        "sha256": hashlib.sha256(content).hexdigest(),
        "attached_to_doctype":
            file_doc.attached_to_doctype,
        "attached_to_name":
            file_doc.attached_to_name,
        "content_size": len(content),
        "is_private": bool(file_doc.is_private),
    }

    return file_doc, evidence



def get_historical_calculation_fingerprint(
    doc, calculation
):

    import json
    import hashlib

    payload = {
        "version": 1,
        "inputs": get_reconciliation_inputs(doc),
        "calculation": calculation,
    }

    serialised = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        serialised.encode("utf-8")
    ).hexdigest()



def submit_historical_arrear_verification(doc):

    import json

    from frappe.utils import now_datetime

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    from mauritius_payroll.payroll.historical_verification import (
        protect_verification_evidence,
    )

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    doc.check_permission("submit")

    if doc.doctype != DOCTYPE:
        frappe.throw(_("Invalid verification document."))

    original, usage = get_legacy_arrear(
        doc.additional_salary
    )

    lock_payroll_employee(original.employee)

    # Use the saved draft for calculation because the
    # document being submitted now has docstatus = 1.

    saved = frappe.get_doc(
        DOCTYPE,
        doc.name,
        for_update=True,
    )

    if saved.docstatus != 0:

        frappe.throw(
            _("Only a saved draft can be submitted.")
        )

    if saved.modified != doc.modified:

        # Frappe performs its own timestamp validation.
        # The saved draft is independently checked below.
        pass

    if not saved.history_confirmed:

        frappe.throw(
            _("Save the historical information confirmation "
              "before submitting.")
        )

    if not doc.history_confirmed:

        frappe.throw(
            _("Historical information must be confirmed.")
        )

    if not saved.verification_notes or not saved.verification_notes.strip():

        frappe.throw(
            _("Verification notes are required.")
        )

    if (
        not saved.statutory_treatment_notes
        or not saved.statutory_treatment_notes.strip()
    ):

        frappe.throw(
            _("Explain the previous statutory treatment.")
        )

    if (
        get_reconciliation_inputs(saved)
        != get_reconciliation_inputs(doc)
    ):

        frappe.throw(
            _("Calculation inputs changed. Save before submitting.")
        )

    for fieldname in (
        "supporting_document",
        "verification_notes",
        "statutory_treatment_notes",
    ):

        if saved.get(fieldname) != doc.get(fieldname):

            frappe.throw(
                _("Verification information changed. "
                  "Save before submitting.")
            )

    def confirmation_inputs(document):

        from frappe.utils import getdate

        from mauritius_payroll.payroll.arrear_calculation import (
            money,
        )

        return sorted(
            (
                str(getdate(row.payroll_month)),
                row.contribution,
                str(money(row.previously_processed)),
                int(row.amount_confirmed or 0),
                row.remarks or "",
            )
            for row in document.contribution_details or []
        )

    if confirmation_inputs(saved) != confirmation_inputs(doc):

        frappe.throw(
            _("Contribution confirmations changed. "
              "Save before submitting.")
        )

    original, usage = (
        validate_historical_arrear_verification(saved)
    )

    allocation = validate_historical_arrear_allocation(
        saved,
        original,
        complete=True,
    )

    result = reconcile_previous_arrear_contributions(
        saved,
        complete=True,
    )

    calculation = result["calculation"]

    fingerprint = get_historical_calculation_fingerprint(
        saved,
        calculation,
    )

    if saved.calculation_fingerprint != fingerprint:

        frappe.throw(
            _("Historical calculation sources changed. "
              "Save and reconfirm the reconciliation.")
        )

    file_doc, evidence = (
        prepare_historical_arrear_evidence(saved)
    )

    # Lock and recheck the supporting File record.

    frappe.db.get_value(
        "File",
        file_doc.name,
        "name",
        for_update=True,
    )

    checked_file, checked_evidence = (
        prepare_historical_arrear_evidence(saved)
    )

    if evidence != checked_evidence:

        frappe.throw(
            _("Supporting evidence changed during verification.")
        )

    # Restore calculated and identity fields from the
    # validated server-side information.

    for fieldname in (
        "employee",
        "company",
        "currency",
        "original_arrear_amount",
        "payroll_status",
        "processed_salary_slip",
    ):

        doc.set(fieldname, saved.get(fieldname))

    doc.calculation_fingerprint = fingerprint

    apply_historical_arrear_reconciliation(
        doc,
        result,
    )

    doc.verified_by = frappe.session.user
    doc.verified_on = now_datetime()

    snapshot = {
        "version": 1,
        "source": "Verified Historical Arrear",
        "verification_document": doc.name,
        "additional_salary": original.name,
        "employee": original.employee,
        "company": original.company,
        "currency": original.currency,
        "original_arrear_amount":
            calculation["original_arrear_amount"],
        "processed_salary_slip":
            calculation["processed_salary_slip"],
        "gross_arrear_to_reprocess": 0,
        "inputs": get_reconciliation_inputs(saved),
        "allocation": allocation,
        "calculation_fingerprint": fingerprint,
        "calculation": calculation,
        "contribution_details": result["details"],
        "all_amounts_confirmed":
            result["all_amounts_confirmed"],
        "reconciliation_status":
            result["reconciliation_status"],
        "outstanding_employee_adjustment":
            result["outstanding_employee_adjustment"],
        "outstanding_employer_adjustment":
            result["outstanding_employer_adjustment"],
        "supporting_file": checked_evidence,
        "verification_notes": doc.verification_notes,
        "statutory_treatment_notes":
            doc.statutory_treatment_notes,
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "historical_information_verified": True,
        "corrective_payroll_authorised": False,
        "statutory_remittance_confirmed": False,
        "successive_arrears_reconciled": False,
    }

    doc.verification_snapshot = json.dumps(
        snapshot,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

    protect_verification_evidence(checked_file)



def get_submitted_historical_arrear_verification(
    additional_salary
):

    import json
    import hashlib

    from frappe.utils import getdate

    from mauritius_payroll.payroll.arrear_calculation import (
        money,
    )

    from mauritius_payroll.payroll.historical_verification import (
        validate_supporting_evidence,
    )

    from mauritius_payroll.payroll.payroll_file_security import (
        is_protected_payroll_file,
    )

    original, usage = get_legacy_arrear(
        additional_salary
    )

    records = frappe.get_all(
        DOCTYPE,
        filters={
            "additional_salary": original.name,
            "docstatus": 1,
        },
        pluck="name",
    )

    if not records:
        return None

    if len(records) != 1:

        frappe.throw(
            _("Multiple submitted historical arrear "
              "verifications found.")
        )

    doc = frappe.get_doc(
        DOCTYPE,
        records[0],
    )

    doc.check_permission("read")

    if not doc.verification_snapshot:

        frappe.throw(
            _("Historical arrear verification snapshot is missing.")
        )

    try:

        snapshot = json.loads(
            doc.verification_snapshot
        )

    except (ValueError, TypeError):

        frappe.throw(
            _("Historical arrear verification snapshot is invalid.")
        )

    if not isinstance(snapshot, dict):

        frappe.throw(
            _("Invalid historical arrear snapshot structure.")
        )

    def require(condition, message):

        if not condition:
            frappe.throw(_(message))

    require(
        snapshot.get("version") == 1,
        "Unsupported historical arrear snapshot version."
    )

    require(
        snapshot.get("source")
        == "Verified Historical Arrear",
        "Invalid historical arrear snapshot source."
    )

    require(
        snapshot.get("verification_document") == doc.name,
        "Historical arrear verification reference mismatch."
    )

    require(
        snapshot.get("additional_salary") == original.name,
        "Original arrear reference mismatch."
    )

    require(
        snapshot.get("employee") == original.employee
        and snapshot.get("company") == original.company
        and snapshot.get("currency") == original.currency,
        "Historical arrear identity mismatch."
    )

    require(
        money(snapshot.get("original_arrear_amount"))
        == money(original.amount),
        "Original arrear amount mismatch."
    )

    require(
        snapshot.get("processed_salary_slip")
        == usage["submitted_salary_slips"][0]["salary_slip"],
        "Original processed Salary Slip mismatch."
    )

    require(
        snapshot.get("gross_arrear_to_reprocess") == 0,
        "Historical arrear contains an invalid gross repayment."
    )

    require(
        snapshot.get("historical_information_verified") is True,
        "Historical information is not verified."
    )

    require(
        snapshot.get("all_amounts_confirmed") is True,
        "Previous contribution adjustments are not confirmed."
    )

    require(
        bool(doc.history_confirmed)
        and snapshot.get("verified_by") == doc.verified_by
        and snapshot.get("verified_on") == str(doc.verified_on),
        "Historical verification audit trail mismatch."
    )

    allocation = validate_historical_arrear_allocation(
        doc,
        original,
        complete=True,
    )

    require(
        snapshot.get("allocation") == allocation,
        "Historical arrear monthly allocation mismatch."
    )

    saved_inputs = json.loads(
        json.dumps(get_reconciliation_inputs(doc))
    )

    require(
        snapshot.get("inputs") == saved_inputs,
        "Historical arrear calculation inputs mismatch."
    )

    calculation = snapshot.get("calculation")

    require(
        isinstance(calculation, dict),
        "Historical calculation is missing."
    )

    fingerprint = get_historical_calculation_fingerprint(
        doc,
        calculation,
    )

    require(
        fingerprint == snapshot.get("calculation_fingerprint")
        and fingerprint == doc.calculation_fingerprint,
        "Historical calculation fingerprint mismatch."
    )

    details = snapshot.get("contribution_details")

    require(
        isinstance(details, list) and bool(details),
        "Historical contribution details are missing."
    )

    expected = {}

    for month in calculation["months"]:

        for component, values in month["adjustments"].items():

            key = (
                str(getdate(month["payroll_month"])),
                component,
            )

            require(
                key not in expected,
                "Duplicate historical calculation component."
            )

            expected[key] = money(values["adjustment"])

    stored_rows = {}

    for row in doc.contribution_details:

        key = (
            str(getdate(row.payroll_month)),
            row.contribution,
        )

        require(
            key not in stored_rows,
            "Duplicate stored contribution row."
        )

        stored_rows[key] = row

    seen = set()

    employee_outstanding = money(0)
    employer_outstanding = money(0)

    for detail in details:

        key = (
            str(getdate(detail["payroll_month"])),
            detail["contribution"],
        )

        require(
            key in expected
            and key in stored_rows
            and key not in seen,
            "Invalid historical contribution detail."
        )

        seen.add(key)

        row = stored_rows[key]

        require(
            detail.get("amount_confirmed") is True
            and bool(row.amount_confirmed),
            "Unconfirmed historical contribution detail."
        )

        require(
            detail.get("previously_processed") is not None
            and detail.get("outstanding_adjustment") is not None,
            "Historical contribution amounts are missing."
        )

        expected_amount = expected[key]

        previous_amount = money(
            detail["previously_processed"]
        )

        outstanding = expected_amount - previous_amount

        require(
            money(detail["expected_adjustment"])
            == expected_amount
            and money(row.expected_adjustment)
            == expected_amount,
            "Expected statutory adjustment mismatch."
        )

        require(
            money(row.previously_processed)
            == previous_amount,
            "Previously processed adjustment mismatch."
        )

        require(
            money(detail["outstanding_adjustment"])
            == outstanding
            and money(row.outstanding_adjustment)
            == outstanding,
            "Outstanding statutory adjustment mismatch."
        )

        require(
            bool((detail.get("remarks") or "").strip())
            and detail.get("remarks") == row.remarks,
            "Contribution evidence reference mismatch."
        )

        if key[1] in ("CSG Employee", "NSF Employee"):

            employee_outstanding += outstanding

        else:

            employer_outstanding += outstanding

    require(
        seen == set(expected) == set(stored_rows),
        "Historical contribution reconciliation is incomplete."
    )

    require(
        money(snapshot.get("outstanding_employee_adjustment"))
        == employee_outstanding
        and money(doc.outstanding_employee_adjustment)
        == employee_outstanding,
        "Outstanding employee adjustment mismatch."
    )

    require(
        money(snapshot.get("outstanding_employer_adjustment"))
        == employer_outstanding
        and money(doc.outstanding_employer_adjustment)
        == employer_outstanding,
        "Outstanding employer adjustment mismatch."
    )

    status = (
        "Outstanding Adjustments"
        if any(
            money(row["outstanding_adjustment"]) != 0
            for row in details
        )
        else "Reconciled"
    )

    require(
        snapshot.get("reconciliation_status") == status
        and doc.reconciliation_status == status,
        "Historical arrear reconciliation status mismatch."
    )

    file_doc = validate_supporting_evidence(doc)

    evidence = snapshot.get("supporting_file") or {}

    require(
        evidence.get("file") == file_doc.name
        and evidence.get("file_url") == file_doc.file_url
        and evidence.get("attached_to_name") == doc.name
        and evidence.get("attached_to_doctype") == DOCTYPE
        and evidence.get("is_private") is True,
        "Supporting evidence reference mismatch."
    )

    require(
        is_protected_payroll_file(file_doc),
        "Historical arrear supporting evidence is not protected."
    )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    require(
        evidence.get("sha256")
        == hashlib.sha256(content).hexdigest()
        and evidence.get("content_size") == len(content),
        "Historical arrear supporting evidence has changed."
    )

    return snapshot
