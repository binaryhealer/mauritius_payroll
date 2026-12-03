"""
Track arrears through standard ERPNext Salary Detail references.
"""

import frappe

from frappe import _
from mauritius_payroll.payroll.arrear_calculation import money


def get_arrear_payroll_usage(additional_salary):

    doc = frappe.get_doc(
        "Additional Salary",
        additional_salary,
    )

    doc.check_permission("read")

    if doc.salary_component != "Arrear":
        frappe.throw(_("Not an arrear transaction."))

    rows = frappe.get_all(
        "Salary Detail",
        filters={
            "additional_salary": doc.name,
            "parenttype": "Salary Slip",
            "parentfield": "earnings",
        },
        fields=[
            "name",
            "parent",
            "salary_component",
            "amount",
            "additional_amount",
        ],
    )

    submitted = []
    drafts = []
    cancelled = []
    issues = []

    for row in rows:

        ss = frappe.get_doc(
            "Salary Slip",
            row.parent,
        )

        ss.check_permission("read")

        if (
            ss.employee != doc.employee
            or ss.company != doc.company
            or ss.currency != doc.currency
        ):
            issues.append({
                "salary_slip": ss.name,
                "reason": "Payroll identity mismatch",
            })
            continue

        if row.salary_component != doc.salary_component:
            issues.append({
                "salary_slip": ss.name,
                "reason": "Salary Component mismatch",
            })
            continue

        detail = {
            "salary_slip": ss.name,
            "salary_detail": row.name,
            "start_date": str(ss.start_date),
            "end_date": str(ss.end_date),
            "amount": float(money(row.amount)),
            "additional_amount": row.additional_amount,
            "docstatus": ss.docstatus,
        }

        if ss.docstatus == 1:
            submitted.append(detail)

        elif ss.docstatus == 0:
            drafts.append(detail)

        elif ss.docstatus == 2:
            cancelled.append(detail)

    processed_amount = sum(
        (money(row["amount"]) for row in submitted),
        money(0),
    )

    if len(submitted) > 1:
        issues.append({
            "reason": "Multiple submitted payroll references",
        })

    if len(drafts) > 1 or (submitted and drafts):
        issues.append({
            "reason": "Multiple active payroll references",
        })

    if submitted and processed_amount != money(doc.amount):
        issues.append({
            "reason": "Processed arrear amount mismatch",
            "expected": float(money(doc.amount)),
            "actual": float(processed_amount),
        })

    if doc.is_recurring or doc.overwrite_salary_structure_amount:
        issues.append({
            "reason": "Unsupported arrear payment configuration",
        })

    if doc.docstatus != 1:
        status = "Requires Review"

    elif issues:
        status = "Requires Review"

    elif submitted:
        status = "Processed in Payroll"

    elif drafts:
        status = "Draft Payroll"

    else:
        status = "Pending Payroll"

    return {
        "additional_salary": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "arrear_amount": float(money(doc.amount)),
        "processed_amount": float(processed_amount),
        "payroll_status": status,
        "submitted_salary_slips": submitted,
        "draft_salary_slips": drafts,
        "cancelled_salary_slips": cancelled,
        "issues": issues,
    }
