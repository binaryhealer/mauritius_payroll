"""
Historical payroll verification for legacy Salary Slips.
"""

import frappe

from frappe import _
from frappe.utils import getdate, get_last_day

from mauritius_payroll.payroll import arrear_history as ah

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)

from mauritius_payroll.payroll.payroll_opening_statutory import (
    CONTRIBUTION_FIELDS,
)

DOCTYPE = "Mauritius Historical Payroll Verification"


def get_legacy_salary_slip(salary_slip):

    ss = frappe.get_doc("Salary Slip", salary_slip)

    ss.check_permission("read")

    if ss.docstatus != 1:
        frappe.throw(
            _("Only submitted Salary Slips can be verified.")
        )

    country = frappe.get_cached_value(
        "Company", ss.company, "country"
    )

    if country != "Mauritius":
        frappe.throw(
            _("Only Mauritius Salary Slips are supported.")
        )

    if ss.payroll_frequency != "Monthly":
        frappe.throw(
            _("Only monthly Salary Slips are supported.")
        )

    month = getdate(ss.start_date).replace(day=1)

    if (
        getdate(ss.start_date) != month
        or getdate(ss.end_date) != get_last_day(month)
    ):
        frappe.throw(
            _("Partial-month payroll requires manual review.")
        )

    if ss.get("custom_mauritius_statutory_snapshot"):
        frappe.throw(
            _("This Salary Slip already has a statutory snapshot.")
        )

    return ss


def check_duplicate_verification(salary_slip, exclude=None):

    filters = {
        "salary_slip": salary_slip,
        "docstatus": ["<", 2],
    }

    if exclude:
        filters["name"] = ["!=", exclude]

    existing = frappe.db.exists(
        DOCTYPE, filters
    )

    if existing:
        frappe.throw(
            _("An active historical verification already exists: {0}")
            .format(existing)
        )


@frappe.whitelist()
def load_historical_salary_information(salary_slip):

    if not frappe.has_permission(DOCTYPE, "create"):
        frappe.throw(
            _("You cannot create historical verifications."),
            frappe.PermissionError,
        )

    ss = get_legacy_salary_slip(salary_slip)

    check_duplicate_verification(ss.name)

    month = getdate(ss.start_date).replace(day=1)

    assignment = ah.get_historical_salary_assignment(
        ss.employee,
        ss.company,
        month,
    )

    rules = get_mauritius_statutory_rule_set(
        month
    )

    bases = ah.reconstruct_historical_contribution_bases(
        ss
    )

    recorded = ah.get_recorded_historical_contributions(
        ss
    )

    result = {
        "salary_slip": ss.name,
        "employee": ss.employee,
        "company": ss.company,
        "currency": ss.currency,
        "payroll_month": str(month),
        "statutory_rule_set": rules.name,
        "contractual_basic": (
            assignment.base if assignment else None
        ),
        "historical_basic_salary_change": "Unknown",
        "history_confirmed": 0,
    }

    for key in ("csg", "nsf", "hrdc", "prgf"):

        result[key + "_contribution_base"] = bases[key]

        result[key + "_eligibility"] = "Unknown"

    for component, fieldname in CONTRIBUTION_FIELDS.items():

        result[fieldname] = recorded.get(component)

    return result


def validate_historical_verification(doc):

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    ss = get_legacy_salary_slip(doc.salary_slip)

    lock_payroll_employee(ss.employee)

    check_duplicate_verification(
        ss.name,
        exclude=doc.name,
    )

    frappe.get_doc("Company", ss.company).check_permission("read")
    frappe.get_doc("Employee", ss.employee).check_permission("read")

    # Always retrieve identity from the original Salary Slip.

    doc.employee = ss.employee
    doc.company = ss.company
    doc.currency = ss.currency
    doc.payroll_month = getdate(ss.start_date).replace(day=1)

    # Original contributions cannot be manually overridden.

    recorded = ah.get_recorded_historical_contributions(ss)

    for component, fieldname in CONTRIBUTION_FIELDS.items():
        doc.set(fieldname, recorded.get(component))

    # Draft documents cannot contain final verification metadata.

    doc.verified_by = None
    doc.verified_on = None
    doc.statutory_history_snapshot = None

    return ss


def build_legacy_verification_snapshot(doc):

    from frappe.utils import now_datetime

    from mauritius_payroll.payroll.statutory_snapshot import (
        get_rule_parameters,
        reconcile_snapshot_contributions,
    )

    from mauritius_payroll.payroll.arrear_calculation import money

    ss = validate_historical_verification(doc)

    if not doc.history_confirmed:
        frappe.throw(
            _("Confirm the historical payroll information.")
        )

    if not doc.supporting_document:
        frappe.throw(
            _("Supporting payroll documentation is required.")
        )

    if not (doc.verification_notes or "").strip():
        frappe.throw(
            _("Historical verification notes are required.")
        )

    if doc.historical_basic_salary_change != "No Change":
        frappe.throw(
            _("Confirm that basic salary did not change during the month. "
              "Other cases require manual review.")
        )

    if doc.contractual_basic is None or money(doc.contractual_basic) <= 0:
        frappe.throw(
            _("A positive historical contractual basic salary is required.")
        )

    if not doc.statutory_rule_set:
        frappe.throw(
            _("Select the historical Statutory Rule Set.")
        )

    rules = frappe.get_doc(
        "Mauritius Statutory Rule Set",
        doc.statutory_rule_set,
    )

    month = getdate(doc.payroll_month)

    if (
        not rules.effective_from
        or not rules.effective_to
        or getdate(rules.effective_from) > month
        or getdate(rules.effective_to) < get_last_day(month)
    ):
        frappe.throw(
            _("Statutory Rule Set must cover the full historical month.")
        )

    bases = {}
    eligibility = {}

    for key in ("csg", "nsf", "hrdc", "prgf"):

        value = doc.get(key + "_contribution_base")

        if value is None or value == "" or money(value) < 0:
            frappe.throw(
                _("Invalid historical contribution base: {0}")
                .format(key.upper())
            )

        bases[key] = float(money(value))

        status = doc.get(key + "_eligibility")

        if status not in ("Eligible", "Not Eligible"):
            frappe.throw(
                _("Confirm historical eligibility: {0}")
                .format(key.upper())
            )

        eligibility[key] = status == "Eligible"

    snapshot = {
        "snapshot_version": 1,
        "source": "Verified Historical Salary Slip",
        "salary_slip": ss.name,
        "employee": ss.employee,
        "company": ss.company,
        "currency": ss.currency,
        "payroll_month": str(month),
        "captured_at": str(now_datetime()),
        "captured_by": frappe.session.user,
        "rule_set": rules.name,
        "rule_effective_from": str(rules.effective_from),
        "rule_effective_to": str(rules.effective_to),
        "rule_parameters": get_rule_parameters(rules),
        "calculation_precision": 2,
        "contractual_salary": {
            "contractual_basic": float(money(doc.contractual_basic)),
            "salary_assignment": None,
            "mid_month_change": False,
        },
        "contribution_bases": bases,
        "eligibility": eligibility,
        "contributions": {
            "regular": ah.get_recorded_historical_contributions(ss),
        },
        "supporting_document": doc.supporting_document,
        "verification_notes": doc.verification_notes,
    }

    reconciliation = reconcile_snapshot_contributions(snapshot)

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
            _("Historical contributions do not reconcile.")
            + "<br>"
            + "<br>".join(issues)
        )

    snapshot["reconciliation"] = reconciliation
    snapshot["capture_status"] = "Regular Contributions Reconciled"

    return snapshot


def validate_supporting_evidence(doc, attachment_field="supporting_document"):

    import hashlib

    allowed_doctypes = (
        "Mauritius Historical Payroll Verification",
        "Mauritius Historical EOY Verification",
        "Mauritius Historical Arrear Verification",
        "Mauritius PAYE Authorisation",
        "Mauritius Historical Annual Reporting Verification",
        "Mauritius Historical SOE Verification",
    )

    if doc.doctype not in allowed_doctypes:
        frappe.throw(
            _("Unsupported payroll verification document.")
        )

    allowed_fields = {"supporting_document"}

    if doc.doctype == (
        "Mauritius Historical Annual Reporting Verification"
    ):

        allowed_fields.update({
            "historical_evidence_document",
            "payment_supporting_document",
        })

    if attachment_field not in allowed_fields:

        frappe.throw(
            _("Unsupported payroll evidence attachment field.")
        )

    attachment_url = doc.get(attachment_field)

    if not attachment_url:
        frappe.throw(
            _("Supporting payroll documentation is required.")
        )

    files = frappe.get_all(
        "File",
        filters={
            "file_url": attachment_url,
            "attached_to_doctype": doc.doctype,
            "attached_to_name": doc.name,
            "is_folder": 0,
        },
        pluck="name",
        order_by="creation asc, name asc",
    )

    if not files:
        frappe.throw(
            _("Supporting documentation must be uploaded "
              "and attached to this verification.")
        )

    references = []
    field_references = []
    generic_references = []
    hashes = set()

    for name in files:

        file_doc = frappe.get_doc("File", name)

        file_doc.check_permission("read")

        if (
            not file_doc.is_private
            or not file_doc.file_url.startswith(
                "/private/files/"
            )
        ):

            frappe.throw(
                _("Historical payroll documentation "
                  "must be private.")
            )

        fieldname = file_doc.attached_to_field

        if fieldname == attachment_field:
            field_references.append(file_doc)

        elif not fieldname:
            generic_references.append(file_doc)

        else:
            frappe.throw(
                _("Supporting file is attached to "
                  "an unexpected document field.")
            )

        content = file_doc.get_content()

        if not content:
            frappe.throw(
                _("Supporting payroll documentation "
                  "is empty.")
            )

        if isinstance(content, str):
            content = content.encode("utf-8")

        hashes.add(
            hashlib.sha256(content).hexdigest()
        )

        references.append(file_doc)

    if len(hashes) != 1:

        frappe.throw(
            _("Supporting file references contain "
              "different content.")
        )

    if len(field_references) > 1:

        frappe.throw(
            _("Ambiguous field-specific supporting "
              "file references.")
        )

    if field_references:

        selected = field_references[0]

    elif len(generic_references) == 1:

        selected = generic_references[0]

    else:

        frappe.throw(
            _("Ambiguous supporting file reference.")
        )

    selected.flags.payroll_evidence_references = [
        row.name for row in references
    ]

    return selected


def protect_verification_evidence(file_doc):

    if not frappe.db.has_column(
        "File",
        "custom_mauritius_payroll_import_file",
    ):

        frappe.throw(
            _("Payroll file security is not installed.")
        )

    from mauritius_payroll.payroll.payroll_file_security import (
        protect_payroll_file_privacy,
    )

    references = (
        file_doc.flags.get("payroll_evidence_references")
        or [file_doc.name]
    )

    for name in references:

        reference = frappe.get_doc("File", name)

        if (
            reference.file_url != file_doc.file_url
            or reference.attached_to_doctype
            != file_doc.attached_to_doctype
            or reference.attached_to_name
            != file_doc.attached_to_name
            or not reference.is_private
        ):

            frappe.throw(
                _("Supporting file reference changed "
                  "during verification.")
            )

        reference.custom_mauritius_payroll_import_file = 1

        protect_payroll_file_privacy(reference)

        reference.db_set(
            "custom_mauritius_payroll_import_file",
            1,
            update_modified=False,
            commit=False,
        )


def submit_historical_verification(doc):

    import json
    import hashlib

    from frappe.utils import now_datetime

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    ss = get_legacy_salary_slip(doc.salary_slip)

    lock_payroll_employee(ss.employee)

    # Reload original information after acquiring the lock.

    ss = validate_historical_verification(doc)

    file_doc = validate_supporting_evidence(doc)

    snapshot = build_legacy_verification_snapshot(doc)

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    snapshot["supporting_file"] = {
        "file": file_doc.name,
        "file_url": file_doc.file_url,
        "sha256": hashlib.sha256(content).hexdigest(),
    }

    snapshot["verification_document"] = doc.name

    doc.verified_by = frappe.session.user
    doc.verified_on = now_datetime()

    snapshot["verified_by"] = doc.verified_by
    snapshot["verified_on"] = str(doc.verified_on)

    doc.statutory_history_snapshot = json.dumps(
        snapshot,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

    protect_verification_evidence(file_doc)


def get_submitted_historical_verification(salary_slip):

    import json
    import hashlib

    from mauritius_payroll.payroll.statutory_snapshot import (
        reconcile_snapshot_contributions,
    )

    from mauritius_payroll.payroll.arrear_calculation import money

    salary_slip.check_permission("read")

    records = frappe.get_all(
        DOCTYPE,
        filters={
            "salary_slip": salary_slip.name,
            "docstatus": 1,
        },
        pluck="name",
        limit_page_length=2,
    )

    if not records:
        return None

    if len(records) > 1:
        frappe.throw(
            _("Multiple submitted historical verifications found.")
        )

    doc = frappe.get_doc(DOCTYPE, records[0])
    doc.check_permission("read")

    if (
        not doc.history_confirmed
        or not doc.verified_by
        or not doc.verified_on
        or not doc.statutory_history_snapshot
    ):
        frappe.throw(
            _("Historical verification is incomplete.")
        )

    try:
        snapshot = json.loads(
            doc.statutory_history_snapshot
        )

    except (TypeError, ValueError):
        frappe.throw(
            _("Invalid historical verification snapshot.")
        )

    if not isinstance(snapshot, dict):
        frappe.throw(_("Invalid snapshot structure."))

    identity = {
        "snapshot_version": 1,
        "source": "Verified Historical Salary Slip",
        "verification_document": doc.name,
        "salary_slip": salary_slip.name,
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "payroll_month": str(
            getdate(salary_slip.start_date).replace(day=1)
        ),
        "rule_set": doc.statutory_rule_set,
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "supporting_document": doc.supporting_document,
        "verification_notes": doc.verification_notes,
    }

    for key, expected in identity.items():

        if snapshot.get(key) != expected:
            frappe.throw(
                _("Historical verification mismatch: {0}")
                .format(key)
            )

    if salary_slip.docstatus != 1:
        frappe.throw(
            _("Original Salary Slip is no longer submitted.")
        )

    if (
        doc.employee != salary_slip.employee
        or doc.company != salary_slip.company
        or doc.currency != salary_slip.currency
        or getdate(doc.payroll_month)
        != getdate(salary_slip.start_date).replace(day=1)
    ):
        frappe.throw(
            _("Historical verification identity changed.")
        )

    if doc.historical_basic_salary_change != "No Change":
        frappe.throw(
            _("Historical salary change requires review.")
        )

    contractual = snapshot["contractual_salary"]

    if (
        contractual.get("mid_month_change") is not False
        or money(contractual["contractual_basic"])
        != money(doc.contractual_basic)
    ):
        frappe.throw(
            _("Historical contractual salary mismatch.")
        )

    for key in ("csg", "nsf", "hrdc", "prgf"):

        if money(snapshot["contribution_bases"][key]) != money(
            doc.get(key + "_contribution_base")
        ):
            frappe.throw(
                _("Historical contribution base mismatch.")
            )

        status = doc.get(key + "_eligibility")

        if (
            status not in ("Eligible", "Not Eligible")
            or snapshot["eligibility"][key]
            is not (status == "Eligible")
        ):
            frappe.throw(
                _("Historical eligibility mismatch.")
            )

    recorded = ah.get_recorded_historical_contributions(
        salary_slip
    )

    if snapshot["contributions"]["regular"] != recorded:
        frappe.throw(
            _("Original Salary Slip contributions have changed.")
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
            _("Historical verification no longer reconciles.")
        )

    file_doc = validate_supporting_evidence(doc)

    if not file_doc.custom_mauritius_payroll_import_file:
        frappe.throw(
            _("Historical supporting file is not protected.")
        )

    evidence = snapshot["supporting_file"]

    if (
        evidence["file"] != file_doc.name
        or evidence["file_url"] != file_doc.file_url
    ):
        frappe.throw(
            _("Historical supporting file reference changed.")
        )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if hashlib.sha256(content).hexdigest() != evidence["sha256"]:
        frappe.throw(
            _("Historical supporting file content changed.")
        )

    snapshot["reconciliation"] = reconciliation

    return snapshot
