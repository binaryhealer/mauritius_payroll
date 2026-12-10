"""
Correct Mauritius 2026-2027 statutory fringe benefit data.

Independent audit findings H-01 and H-02.

MRA circular dated 6 October 2025:
https://www.mra.mu/download/PayrollTaxes.pdf

Bank of Mauritius Key Rate effective 11 November 2026:
https://www.bom.mu/repo-rate

Historical submitted payroll documents are not modified.
"""

import frappe
from frappe.utils import flt, getdate


RULE_SET = "Mauritius 2026-2027"

CAR_FIELD = "fringe_car_above_2000cc_value"

REFERENCE_RATES = (
    {
        "effective_from": "2026-05-20",
        "reference_rate_percent": 4.75,
        "source_reference": (
            "Bank of Mauritius Key Rate - 20 May 2026"
        ),
        "source_url": "https://www.bom.mu/repo-rate",
    },
    {
        "effective_from": "2026-11-11",
        "reference_rate_percent": 5.00,
        "source_reference": (
            "Bank of Mauritius Key Rate - 11 November 2026"
        ),
        "source_url": "https://www.bom.mu/repo-rate",
    },
)


def execute():

    if not frappe.db.exists(
        "Mauritius Statutory Rule Set",
        RULE_SET,
    ):
        return False

    doc = frappe.get_doc(
        "Mauritius Statutory Rule Set",
        RULE_SET,
    )

    if (
        getdate(doc.effective_from) != getdate("2026-07-01")
        or getdate(doc.effective_to) != getdate("2027-06-30")
    ):
        frappe.throw(
            "Unexpected Mauritius 2026-2027 rule set dates. "
            "Review statutory fringe benefit migration manually."
        )

    changed = False

    current_car = flt(doc.get(CAR_FIELD))

    if current_car == 13500:

        doc.set(CAR_FIELD, 15000)
        changed = True

    elif current_car != 15000:

        frappe.throw(
            "Unexpected existing car benefit value. "
            "Manual statutory review required before migration."
        )

    existing = {}

    for row in doc.get("fringe_loan_reference_rates") or []:

        if not row.effective_from:
            frappe.throw(
                "Existing loan reference rate date is missing."
            )

        date = getdate(row.effective_from)

        if date in existing:
            frappe.throw(
                f"Duplicate existing loan reference rate: {date}."
            )

        existing[date] = row

    for expected in REFERENCE_RATES:

        date = getdate(expected["effective_from"])

        if date in existing:

            current_rate = flt(
                existing[date].reference_rate_percent
            )

            if current_rate != expected["reference_rate_percent"]:

                frappe.throw(
                    f"Conflicting loan reference rate for {date}. "
                    "Manual statutory review required."
                )

            continue

        doc.append(
            "fringe_loan_reference_rates",
            expected,
        )

        changed = True

    if not changed:
        return False

    audit_note = (
        "Statutory correction H-01/H-02: "
        "car above 2000cc corrected to MUR 15000 "
        "(MRA circular 6 October 2025); "
        "BoM Key Rate 5.00% from 11 November 2026. "
        "Submitted historical payroll remains unchanged."
    )

    doc.notes = (
        (doc.notes or "").rstrip()
        + "\\n\\n"
        + audit_note
    ).strip()

    doc.save(ignore_permissions=True)

    frappe.clear_document_cache(
        doc.doctype,
        doc.name,
    )

    return True
