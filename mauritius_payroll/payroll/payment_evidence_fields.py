from frappe.custom.doctype.custom_field.custom_field import (
    create_custom_fields,
)


PAYMENT_EVIDENCE_FIELDS = [
    {
        "fieldname": "custom_mauritius_payment_evidence_section",
        "label": "Mauritius Payment Confirmation",
        "fieldtype": "Section Break",
        "insert_after": "mode_of_payment",
        "collapsible": 1,
    },
    {
        "fieldname": "custom_mauritius_actual_payment_date",
        "label": "Actual Payment Date",
        "fieldtype": "Date",
        "insert_after": "custom_mauritius_payment_evidence_section",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_evidence_type",
        "label": "Payment Evidence Type",
        "fieldtype": "Select",
        "options": "\\nAccounting Settlement\\nExternal Bank Payment\\nCash Payment",
        "insert_after": "custom_mauritius_actual_payment_date",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_reference",
        "label": "Payment Reference",
        "fieldtype": "Data",
        "insert_after": "custom_mauritius_payment_evidence_type",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_evidence",
        "label": "Payment Evidence",
        "fieldtype": "Attach",
        "insert_after": "custom_mauritius_payment_reference",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_verified",
        "label": "Payment Verified",
        "fieldtype": "Check",
        "default": "0",
        "insert_after": "custom_mauritius_payment_evidence",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_verified_by",
        "label": "Payment Verified By",
        "fieldtype": "Link",
        "options": "User",
        "insert_after": "custom_mauritius_payment_verified",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_verified_on",
        "label": "Payment Verified On",
        "fieldtype": "Datetime",
        "insert_after": "custom_mauritius_payment_verified_by",
        "read_only": 1,
        "no_copy": 1,
    },
    {
        "fieldname": "custom_mauritius_payment_verification_snapshot",
        "label": "Payment Verification Snapshot",
        "fieldtype": "Long Text",
        "insert_after": "custom_mauritius_payment_verified_on",
        "read_only": 1,
        "hidden": 1,
        "no_copy": 1,
    },
]


def ensure_payment_evidence_fields():

    create_custom_fields(
        {
            "Salary Slip": PAYMENT_EVIDENCE_FIELDS,
        },
        update=True,
    )
