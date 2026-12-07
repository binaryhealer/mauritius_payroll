"""Protect payroll sources used in approved annual reporting."""

import frappe

from mauritius_payroll.payroll.payroll_opening import (
    lock_payroll_employee,
)


DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)


SOURCE_LINK_FIELDS = {
    "Salary Slip": "salary_slip",
    "Mauritius Payroll Opening": "payroll_opening",
}


def protect_verified_annual_source(doc, method=None):

    if doc.doctype not in SOURCE_LINK_FIELDS:
        return

    if doc.is_new():
        return

    original = frappe.db.get_value(
        doc.doctype,
        doc.name,
        ["employee", "company"],
        as_dict=True,
    )

    if not original:
        return

    if frappe.db.get_value(
        "Company",
        original.company,
        "country",
    ) != "Mauritius":

        return

    lock_payroll_employee(
        original.employee
    )

    locked = frappe.db.get_value(
        doc.doctype,
        doc.name,
        ["employee", "company", "docstatus"],
        as_dict=True,
        for_update=True,
    )

    if (
        not locked
        or locked.employee != original.employee
        or locked.company != original.company
    ):

        frappe.throw(
            "Payroll source changed during validation."
        )

    if locked.docstatus != 1:
        return

    link_field = SOURCE_LINK_FIELDS[
        doc.doctype
    ]

    dependency = frappe.db.get_value(
        DOCTYPE,
        {
            link_field: doc.name,
            "docstatus": 1,
        },
        "name",
        for_update=True,
    )

    if dependency:

        frappe.throw(
            "This payroll source is protected by an "
            "approved historical annual reporting "
            "verification. A formal reporting correction "
            "is required before cancellation or modification."
        )
