import frappe

from types import SimpleNamespace
from frappe.utils import getdate, get_first_day, get_last_day

from mauritius_payroll.payroll.paye_payment_adapter import (
    preview_combined_paye_history,
)


def preview_supplementary_payment_history(doc):
    """
    Retrieve payroll history for a proposed supplementary
    payment without recognising or posting remuneration.

    Salary Slip posting dates are not verified payment dates.
    """

    if doc.doctype != "Mauritius Supplementary Payroll":
        frappe.throw("Invalid supplementary payroll document.")

    doc.check_permission("read")

    if not doc.employee or not doc.company or not doc.payment_date:

        frappe.throw(
            "Employee, Company and Payment Date are required."
        )

    employee_company = frappe.db.get_value(
        "Employee",
        doc.employee,
        "company",
    )

    if employee_company != doc.company:

        frappe.throw(
            "Employee and Company do not match."
        )

    payment_date = getdate(doc.payment_date)

    context = SimpleNamespace(
        employee=doc.employee,
        company=doc.company,
        start_date=get_first_day(payment_date),
        end_date=get_last_day(payment_date),
        posting_date=payment_date,
        name=None,
        flags=None,
    )

    history = preview_combined_paye_history(context)

    reasons = [
        "Actual payment dates have not been independently verified.",
        "Supplementary payment recognition is not yet active.",
    ]

    if history.get("repeated_additional_salary_sources"):

        reasons.append(
            "Repeated Additional Salary references require review."
        )

    if history.get("same_day_references"):

        reasons.append(
            "Same-day payment sequencing requires review."
        )

    if history.get("opening_months"):

        reasons.append(
            "Imported payroll history requires payment-history reconciliation."
        )

    later_slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": doc.employee,
            "company": doc.company,
            "docstatus": 1,
            "posting_date": [
                "between",
                [
                    payment_date,
                    get_last_day(payment_date),
                ],
            ],
        },
        fields=["name", "posting_date"],
    )

    later_references = [
        row.name
        for row in later_slips
        if getdate(row.posting_date) > payment_date
    ]

    if later_references:

        reasons.append(
            "Later submitted payroll exists in the same month."
        )

    history["later_same_month_salary_slips"] = (
        later_references
    )

    history["verified"] = False
    history["preview_only"] = True
    history["review_reasons"] = reasons

    history["employee"] = doc.employee
    history["company"] = doc.company
    history["intended_payment_date"] = str(payment_date)

    return history
