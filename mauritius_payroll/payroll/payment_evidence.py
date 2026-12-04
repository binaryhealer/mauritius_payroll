import frappe

from frappe.utils import cint

from mauritius_payroll.payroll.payment_evidence_fields import (
    PAYMENT_EVIDENCE_FIELDS,
)


PROTECTED_FIELDS = tuple(
    field["fieldname"]
    for field in PAYMENT_EVIDENCE_FIELDS
    if field["fieldtype"] != "Section Break"
)

VERIFIED_FIELD = "custom_mauritius_payment_verified"


def normalise_evidence_value(fieldname, value):

    if fieldname == VERIFIED_FIELD:
        return cint(value)

    if value is None or value == "":
        return ""

    return str(value)


def protect_payment_evidence(doc, method=None):
    """
    Payment evidence cannot be created or changed through
    ordinary Salary Slip document operations.

    Authorised verification will be implemented separately.
    """

    if not doc.meta.has_field(VERIFIED_FIELD):
        return

    previous = None

    if not doc.is_new():

        previous = frappe.db.get_value(
            "Salary Slip",
            doc.name,
            list(PROTECTED_FIELDS),
            as_dict=True,
            for_update=True,
        )

    for fieldname in PROTECTED_FIELDS:

        old_value = normalise_evidence_value(
            fieldname,
            previous.get(fieldname) if previous else None,
        )

        new_value = normalise_evidence_value(
            fieldname,
            doc.get(fieldname),
        )

        if old_value != new_value:

            frappe.throw(
                "Payment evidence cannot be changed "
                "through ordinary Salary Slip operations. "
                "Use the authorised payment confirmation "
                "workflow."
            )


def protect_verified_payment_cancellation(doc, method=None):
    """
    A verified payment must be formally reconciled
    before its Salary Slip can be cancelled.
    """

    if not doc.meta.has_field(VERIFIED_FIELD):
        return

    verified = frappe.db.get_value(
        "Salary Slip",
        doc.name,
        VERIFIED_FIELD,
        for_update=True,
    )

    if cint(verified):

        frappe.throw(
            "This Salary Slip has verified payment evidence. "
            "Payment reconciliation is required before "
            "cancellation."
        )
