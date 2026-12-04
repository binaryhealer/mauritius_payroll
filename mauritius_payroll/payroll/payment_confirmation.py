import hashlib
import json

import frappe

from frappe.utils import cint, getdate, nowdate, now_datetime

from mauritius_payroll.payroll.payment_evidence import (
    PROTECTED_FIELDS,
    normalise_evidence_value,
)


def confirm_salary_payment(
    salary_slip,
    actual_payment_date,
    evidence_type,
    payment_reference,
    evidence_file,
):
    """
    Controlled development service for authorised
    manual payment confirmation.

    Does not create accounting entries or execute payments.
    """

    if (
        frappe.local.site != "payroll-final-test.local"
        or not cint(
            frappe.conf.get(
                "mauritius_payment_confirmation_enabled", 0
            )
        )
    ):
        frappe.throw(
            "Payment confirmation is restricted to "
            "controlled development testing."
        )

    roles = set(frappe.get_roles())

    if not roles.intersection({
        "HR Manager",
        "System Manager",
    }):
        frappe.throw(
            "You are not authorised to confirm payroll payments.",
            frappe.PermissionError,
        )

    slip = frappe.get_doc("Salary Slip", salary_slip)

    slip.check_permission("write")

    # Lock Employee before Salary Slip to maintain
    # consistent payroll locking order.

    frappe.db.get_value(
        "Employee",
        slip.employee,
        "name",
        for_update=True,
    )

    frappe.db.get_value(
        "Salary Slip",
        slip.name,
        "name",
        for_update=True,
    )

    slip.reload()

    if slip.docstatus != 1:
        frappe.throw(
            "Only submitted Salary Slips can be confirmed."
        )

    company = frappe.db.get_value(
        "Company",
        slip.company,
        ["country", "default_currency"],
        as_dict=True,
    )

    if (
        not company
        or company.country != "Mauritius"
        or company.default_currency != "MUR"
        or slip.currency != "MUR"
    ):
        frappe.throw(
            "Payment confirmation requires Mauritius payroll in MUR."
        )

    if any(
        normalise_evidence_value(
            fieldname,
            slip.get(fieldname),
        )
        for fieldname in PROTECTED_FIELDS
    ):
        frappe.throw(
            "Existing payment evidence requires reconciliation."
        )

    if evidence_type not in (
        "External Bank Payment",
        "Cash Payment",
    ):
        frappe.throw(
            "Unsupported payment evidence type."
        )

    if not actual_payment_date:
        frappe.throw("Actual Payment Date is required.")

    payment_date = getdate(actual_payment_date)

    if payment_date > getdate(nowdate()):
        frappe.throw(
            "Actual Payment Date cannot be in the future."
        )

    if payment_date < getdate(slip.start_date):
        frappe.throw(
            "Actual Payment Date cannot precede "
            "the payroll period."
        )

    reference = str(
        payment_reference or ""
    ).strip()

    if not reference:
        frappe.throw("Payment Reference is required.")

    if not evidence_file:
        frappe.throw(
            "Supporting payment evidence is required."
        )

    file_doc = frappe.get_doc(
        "File",
        evidence_file,
    )

    file_doc.check_permission("read")

    if not file_doc.is_private:
        frappe.throw(
            "Payment evidence must be a private attachment."
        )

    if (
        file_doc.attached_to_doctype != "Salary Slip"
        or file_doc.attached_to_name != slip.name
    ):
        frappe.throw(
            "Payment evidence must be attached "
            "to this Salary Slip."
        )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if not content:
        frappe.throw(
            "Payment evidence file is empty."
        )

    evidence_hash = hashlib.sha256(
        content
    ).hexdigest()

    verified_on = now_datetime()

    snapshot = {
        "snapshot_version": 1,
        "source": "Authorised Manual Payment Confirmation",
        "salary_slip": slip.name,
        "employee": slip.employee,
        "company": slip.company,
        "currency": slip.currency,
        "payroll_start": str(slip.start_date),
        "payroll_end": str(slip.end_date),
        "gross_pay": slip.gross_pay,
        "net_pay": slip.net_pay,
        "actual_payment_date": str(payment_date),
        "evidence_type": evidence_type,
        "payment_reference": reference,
        "evidence_file": file_doc.name,
        "evidence_url": file_doc.file_url,
        "evidence_sha256": evidence_hash,
        "verified_by": frappe.session.user,
        "verified_on": str(verified_on),
        "manual_confirmation": True,
        "bank_settlement_independently_verified": False,
        "development_only": True,
    }

    values = {
        "custom_mauritius_actual_payment_date":
            payment_date,

        "custom_mauritius_payment_evidence_type":
            evidence_type,

        "custom_mauritius_payment_reference":
            reference,

        "custom_mauritius_payment_evidence":
            file_doc.file_url,

        "custom_mauritius_payment_verified":
            1,

        "custom_mauritius_payment_verified_by":
            frappe.session.user,

        "custom_mauritius_payment_verified_on":
            verified_on,

        "custom_mauritius_payment_verification_snapshot":
            json.dumps(
                snapshot,
                default=str,
                sort_keys=True,
            ),
    }

    # Deliberately controlled database update.
    # Ordinary document changes remain prohibited.

    frappe.db.set_value(
        "Salary Slip",
        slip.name,
        values,
    )

    return snapshot
