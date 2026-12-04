import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


def validate_supplementary_source(doc):

    if not doc.additional_salary:
        return

    # Serialise source validation for the same employee.
    frappe.db.get_value(
        "Employee",
        doc.employee,
        "name",
        for_update=True,
    )

    source = frappe.db.get_value(
        "Additional Salary",
        doc.additional_salary,
        [
            "name",
            "employee",
            "company",
            "salary_component",
            "currency",
            "amount",
            "payroll_date",
            "docstatus",
            "is_recurring",
            "overwrite_salary_structure_amount",
        ],
        as_dict=True,
        for_update=True,
    )

    if not source:

        frappe.throw(
            "Additional Salary source does not exist."
        )

    if source.docstatus != 1:

        frappe.throw(
            "Additional Salary must be submitted."
        )

    if source.employee != doc.employee:

        frappe.throw(
            "Additional Salary belongs to another employee."
        )

    if source.company != doc.company:

        frappe.throw(
            "Additional Salary belongs to another company."
        )

    if source.currency != doc.currency:

        frappe.throw(
            "Additional Salary currency does not match."
        )

    if source.salary_component != doc.salary_component:

        frappe.throw(
            "Additional Salary Component does not match."
        )

    if as_amount(source.amount) != as_amount(doc.gross_amount):

        frappe.throw(
            "Gross Amount must match Additional Salary."
        )

    if source.is_recurring:

        frappe.throw(
            "Recurring Additional Salary is not supported "
            "for separate remuneration payments."
        )

    if source.overwrite_salary_structure_amount:

        frappe.throw(
            "Additional Salary that overwrites Salary "
            "Structure Amount requires manual review."
        )

    if not source.payroll_date:

        frappe.throw(
            "Additional Salary Payroll Date is required."
        )

    source_date = getdate(source.payroll_date)

    payment_date = getdate(doc.payment_date)

    if (
        source_date.year,
        source_date.month,
    ) != (
        payment_date.year,
        payment_date.month,
    ):

        frappe.throw(
            "Additional Salary and Payment Date must "
            "belong to the same calendar month."
        )

    existing = frappe.db.sql(
        """
        SELECT name
        FROM `tabMauritius Supplementary Payroll`
        WHERE additional_salary = %s
          AND docstatus < 2
          AND name != %s
        LIMIT 1
        FOR UPDATE
        """,
        (
            doc.additional_salary,
            doc.name or "",
        ),
        as_dict=True,
    )

    if existing:

        frappe.throw(
            "Additional Salary is already linked to "
            "Supplementary Payroll " + existing[0].name
        )

    processed = frappe.db.sql(
        """
        SELECT DISTINCT ss.name
        FROM `tabSalary Slip` ss
        INNER JOIN `tabSalary Detail` sd
            ON sd.parent = ss.name
           AND sd.parenttype = 'Salary Slip'
        WHERE ss.docstatus = 1
          AND sd.parentfield = 'earnings'
          AND sd.additional_salary = %s
        LIMIT 1
        FOR UPDATE
        """,
        (doc.additional_salary,),
        as_dict=True,
    )

    if processed:

        frappe.throw(
            "Additional Salary has already been included "
            "in submitted Salary Slip "
            + processed[0].name
        )

    return source
