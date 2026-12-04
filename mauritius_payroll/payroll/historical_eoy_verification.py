import hashlib
import json

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from mauritius_payroll.payroll.arrear_calculation import money

from mauritius_payroll.payroll.historical_verification import (
    get_legacy_salary_slip,
    validate_supporting_evidence,
    protect_verification_evidence,
)

from mauritius_payroll.payroll.payroll_opening import (
    lock_payroll_employee,
)


DOCTYPE = "Mauritius Historical EOY Verification"

SNAPSHOT_VERSION = 1


def get_original_earnings(salary_slip):

    return [
        {
            "salary_component": row.salary_component,
            "amount": float(money(row.amount)),
        }
        for row in salary_slip.get("earnings", [])
    ]


def get_earnings_fingerprint(salary_slip):

    payload = json.dumps(
        get_original_earnings(salary_slip),
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def validate_eoy_amounts(doc, salary_slip):

    qualifying = doc.get("eoy_qualifying_earnings")

    basic = doc.get("eoy_csg_qualifying_basic")

    if qualifying is None or qualifying == "":
        frappe.throw(
            _("Enter historical EOY qualifying earnings.")
        )

    if basic is None or basic == "":
        frappe.throw(
            _("Enter historical EOY CSG qualifying basic.")
        )

    qualifying = money(qualifying)
    basic = money(basic)

    if qualifying < 0 or basic < 0:
        frappe.throw(
            _("Historical EOY amounts cannot be negative.")
        )

    if basic > qualifying:
        frappe.throw(
            _(
                "EOY CSG qualifying basic cannot exceed "
                "total EOY qualifying earnings."
            )
        )

    maximum = sum(
        (
            max(money(row.amount), money(0))
            for row in salary_slip.get("earnings", [])
            if row.salary_component != "Statutory EOY Bonus"
        ),
        money(0),
    )

    if qualifying > maximum:
        frappe.throw(
            _(
                "Historical EOY qualifying earnings exceed "
                "the recorded earnings excluding statutory "
                "EOY bonus. Review the original payroll."
            )
        )

    return qualifying, basic


def validate_historical_eoy_verification(doc):

    if not doc.salary_slip:
        frappe.throw(
            _("Select the original Salary Slip.")
        )

    salary_slip = get_legacy_salary_slip(
        doc.salary_slip
    )

    lock_payroll_employee(salary_slip.employee)

    salary_slip = get_legacy_salary_slip(
        doc.salary_slip
    )

    frappe.get_doc(
        "Company", salary_slip.company
    ).check_permission("read")

    frappe.get_doc(
        "Employee", salary_slip.employee
    ).check_permission("read")

    filters = {
        "salary_slip": salary_slip.name,
        "docstatus": ["<", 2],
    }

    if doc.name:
        filters["name"] = ["!=", doc.name]

    existing = frappe.db.exists(
        DOCTYPE, filters
    )

    if existing:
        frappe.throw(
            _(
                "An active historical EOY verification "
                "already exists: {0}"
            ).format(existing)
        )

    doc.employee = salary_slip.employee
    doc.company = salary_slip.company
    doc.currency = salary_slip.currency

    doc.payroll_month = (
        getdate(salary_slip.start_date).replace(day=1)
    )

    validate_eoy_amounts(
        doc, salary_slip
    )

    doc.verified_by = None
    doc.verified_on = None
    doc.eoy_history_snapshot = None

    return salary_slip


def submit_historical_eoy_verification(doc):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    salary_slip = (
        validate_historical_eoy_verification(doc)
    )

    if not cint(doc.history_confirmed):
        frappe.throw(
            _("Confirm the historical EOY information.")
        )

    if not (doc.verification_notes or "").strip():
        frappe.throw(
            _("Historical EOY verification notes are required.")
        )

    file_doc = validate_supporting_evidence(doc)

    qualifying, basic = validate_eoy_amounts(
        doc, salary_slip
    )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    doc.verified_by = frappe.session.user
    doc.verified_on = now_datetime()

    snapshot = {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Verified Historical EOY",
        "verification_document": doc.name,
        "salary_slip": salary_slip.name,
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "payroll_month": str(doc.payroll_month),
        "start_date": str(salary_slip.start_date),
        "end_date": str(salary_slip.end_date),
        "eoy_qualifying_earnings": float(qualifying),
        "eoy_csg_qualifying_basic": float(basic),
        "original_earnings": get_original_earnings(
            salary_slip
        ),
        "earnings_sha256": get_earnings_fingerprint(
            salary_slip
        ),
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "verification_notes": doc.verification_notes,
        "supporting_document": doc.supporting_document,
        "supporting_file": {
            "file": file_doc.name,
            "file_url": file_doc.file_url,
            "sha256": hashlib.sha256(
                content
            ).hexdigest(),
        },
    }

    doc.eoy_history_snapshot = json.dumps(
        snapshot,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )

    protect_verification_evidence(file_doc)


def get_submitted_historical_eoy_verification(
    salary_slip,
):

    salary_slip.check_permission("read")

    if cint(salary_slip.docstatus) != 1:
        frappe.throw(
            _("Original Salary Slip must remain submitted.")
        )

    names = frappe.get_all(
        DOCTYPE,
        filters={
            "salary_slip": salary_slip.name,
            "docstatus": 1,
        },
        pluck="name",
        limit_page_length=2,
    )

    if not names:
        return None

    if len(names) != 1:
        frappe.throw(
            _("Multiple historical EOY verifications found.")
        )

    doc = frappe.get_doc(
        DOCTYPE, names[0]
    )

    doc.check_permission("read")

    if (
        not cint(doc.history_confirmed)
        or not doc.verified_by
        or not doc.verified_on
        or not doc.eoy_history_snapshot
    ):
        frappe.throw(
            _("Historical EOY verification is incomplete.")
        )

    try:
        snapshot = json.loads(
            doc.eoy_history_snapshot
        )
    except (ValueError, TypeError):
        frappe.throw(
            _("Invalid historical EOY snapshot.")
        )

    if not isinstance(snapshot, dict):
        frappe.throw(
            _("Invalid historical EOY snapshot structure.")
        )

    month = str(
        getdate(salary_slip.start_date).replace(day=1)
    )

    identity = {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Verified Historical EOY",
        "verification_document": doc.name,
        "salary_slip": salary_slip.name,
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "payroll_month": month,
        "start_date": str(salary_slip.start_date),
        "end_date": str(salary_slip.end_date),
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "verification_notes": doc.verification_notes,
        "supporting_document": doc.supporting_document,
    }

    for key, value in identity.items():

        if snapshot.get(key) != value:
            frappe.throw(
                _(
                    "Historical EOY verification mismatch: {0}"
                ).format(key)
            )

    if (
        doc.employee != salary_slip.employee
        or doc.company != salary_slip.company
        or doc.currency != salary_slip.currency
        or str(doc.payroll_month) != month
    ):
        frappe.throw(
            _("Historical EOY document identity mismatch.")
        )

    if snapshot.get(
        "earnings_sha256"
    ) != get_earnings_fingerprint(salary_slip):

        frappe.throw(
            _("Original Salary Slip earnings have changed.")
        )

    if snapshot.get(
        "original_earnings"
    ) != get_original_earnings(salary_slip):

        frappe.throw(
            _("Historical EOY earning details mismatch.")
        )

    qualifying, basic = validate_eoy_amounts(
        doc, salary_slip
    )

    for key, value in (
        ("eoy_qualifying_earnings", qualifying),
        ("eoy_csg_qualifying_basic", basic),
    ):

        if (
            key not in snapshot
            or snapshot[key] is None
            or money(snapshot[key]) != value
        ):

            frappe.throw(
                _("Historical EOY amount mismatch: {0}")
                .format(key)
            )

    file_doc = validate_supporting_evidence(doc)

    if not cint(
        file_doc.custom_mauritius_payroll_import_file
    ):
        frappe.throw(
            _("Historical EOY supporting file is not protected.")
        )

    evidence = snapshot.get("supporting_file")

    if not isinstance(evidence, dict):
        frappe.throw(
            _("Historical EOY evidence is missing.")
        )

    if (
        evidence.get("file") != file_doc.name
        or evidence.get("file_url") != file_doc.file_url
    ):
        frappe.throw(
            _("Historical EOY supporting file reference changed.")
        )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if hashlib.sha256(
        content
    ).hexdigest() != evidence.get("sha256"):

        frappe.throw(
            _("Historical EOY supporting file content changed.")
        )

    return snapshot


@frappe.whitelist()
def load_historical_eoy_information(salary_slip):

    if not frappe.has_permission(DOCTYPE, "create"):

        frappe.throw(
            _("You cannot create historical EOY verifications."),
            frappe.PermissionError,
        )

    slip = get_legacy_salary_slip(salary_slip)

    frappe.get_doc(
        "Company", slip.company
    ).check_permission("read")

    frappe.get_doc(
        "Employee", slip.employee
    ).check_permission("read")

    return {
        "salary_slip": slip.name,
        "employee": slip.employee,
        "company": slip.company,
        "currency": slip.currency,
        "payroll_month": str(
            getdate(slip.start_date).replace(day=1)
        ),
        "earnings": get_original_earnings(slip),
    }
