"""Duplicate controls for historical annual reporting."""

import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.payroll_opening import (
    lock_payroll_employee,
)

from mauritius_payroll.payroll.historical_annual_verification import (
    collect_historical_source,
)


DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)


def find_verification_conflicts(
    source,
    exclude=None,
    docstatus=1,
    for_update=False,
):

    source_type = source.get("source_type")

    if source_type not in (
        "Salary Slip",
        "Payroll Opening",
    ):

        frappe.throw("Invalid historical payroll source.")

    if docstatus not in (0, 1):

        frappe.throw("Invalid verification document status.")

    filters = {
        "docstatus": docstatus,
    }

    if exclude:

        filters["name"] = ["!=", exclude]

    if source_type == "Salary Slip":

        filters["salary_slip"] = source["salary_slip"]

    else:

        filters["payroll_opening"] = (
            source["payroll_opening"]
        )

        filters["payroll_month"] = getdate(
            source["payroll_month"]
        )

    exact = frappe.db.get_values(
        DOCTYPE,
        filters=filters,
        fieldname=["name"],
        as_dict=True,
        for_update=for_update,
    )

    monthly_filters = {
        "employee": source["employee"],
        "company": source["company"],
        "payroll_month": getdate(
            source["payroll_month"]
        ),
        "docstatus": docstatus,
    }

    if exclude:

        monthly_filters["name"] = ["!=", exclude]

    monthly = frappe.db.get_values(
        DOCTYPE,
        filters=monthly_filters,
        fieldname=["name"],
        as_dict=True,
        for_update=for_update,
    )

    exact_names = sorted({
        row.name for row in exact
    })

    monthly_names = sorted({
        row.name for row in monthly
    } - set(exact_names))

    return {
        "exact_source_conflicts": exact_names,
        "monthly_source_conflicts": monthly_names,
        "has_conflict": bool(
            exact_names or monthly_names
        ),
    }


def assert_no_duplicate_annual_verification(
    source,
    exclude=None,
    for_update=False,
):

    result = find_verification_conflicts(
        source,
        exclude=exclude,
        docstatus=1,
        for_update=for_update,
    )

    if result["exact_source_conflicts"]:

        frappe.throw(
            "This payroll source has already been "
            "verified for annual reporting."
        )

    if result["monthly_source_conflicts"]:

        frappe.throw(
            "Another submitted annual verification "
            "exists for this employee, company and month. "
            "Review the overlapping payroll sources."
        )

    return result


def lock_and_validate_annual_source(doc):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid historical annual verification."
        )

    doc.check_permission("submit")

    arguments = {
        "source_type": doc.source_type,
        "salary_slip": doc.salary_slip,
        "payroll_opening": doc.payroll_opening,
        "payroll_month": doc.payroll_month,
    }

    initial = collect_historical_source(
        **arguments
    )

    lock_payroll_employee(
        initial["employee"]
    )

    if initial["source_type"] == "Salary Slip":

        source_doctype = "Salary Slip"

        source_name = initial["salary_slip"]

        fields = [
            "employee",
            "company",
            "docstatus",
            "custom_mauritius_annual_reporting_snapshot",
        ]

    else:

        source_doctype = "Mauritius Payroll Opening"

        source_name = initial["payroll_opening"]

        fields = [
            "employee",
            "company",
            "docstatus",
        ]

    locked = frappe.db.get_value(
        source_doctype,
        source_name,
        fields,
        as_dict=True,
        for_update=True,
    )

    if (
        not locked
        or locked.docstatus != 1
        or locked.employee != initial["employee"]
        or locked.company != initial["company"]
    ):

        frappe.throw(
            "Original payroll source changed "
            "during verification."
        )

    if locked.get(
        "custom_mauritius_annual_reporting_snapshot"
    ):

        frappe.throw(
            "Original Salary Slip already has "
            "an annual reporting snapshot."
        )

    source = collect_historical_source(
        **arguments
    )

    if source != initial:

        frappe.throw(
            "Payroll evidence changed during verification. "
            "Reload the document and review again."
        )

    assert_no_duplicate_annual_verification(
        source,
        exclude=doc.name,
        for_update=True,
    )

    return source
