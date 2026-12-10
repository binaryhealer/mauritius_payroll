"""
Company-specific Salary Structure Assignment resolution
for Mauritius monthly payroll.

Current payroll must use one consistent assignment
throughout the payroll period.
"""

import frappe

from frappe import _
from frappe.utils import getdate

from mauritius_payroll.payroll.payroll_frequency import (
    is_mauritius_company,
    require_monthly_payroll,
)

from mauritius_payroll.payroll.contractual_basic import (
    validate_contractual_basic_structure,
)


def resolve_current_assignment(salary_slip):

    if not is_mauritius_company(salary_slip.company):
        return None

    employee = salary_slip.employee
    company = salary_slip.company

    if not all((
        employee,
        company,
        salary_slip.start_date,
        salary_slip.end_date,
    )):

        frappe.throw(
            _("Employee, company and payroll dates are required.")
        )

    employee_details = frappe.db.get_value(
        "Employee",
        employee,
        ["company", "date_of_joining", "relieving_date"],
        as_dict=True,
    )

    if (
        not employee_details
        or employee_details.company != company
    ):

        frappe.throw(
            _("Employee company does not match payroll company.")
        )

    start_date = getdate(salary_slip.start_date)
    end_date = getdate(salary_slip.end_date)

    if employee_details.date_of_joining:

        start_date = max(
            start_date,
            getdate(employee_details.date_of_joining),
        )

    if employee_details.relieving_date:

        end_date = min(
            end_date,
            getdate(employee_details.relieving_date),
        )

    if start_date > end_date:

        frappe.throw(
            _("Employee has no active employment "
              "during this payroll period.")
        )

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "from_date": ["<=", start_date],
        },
        fields=["*"],
        order_by="from_date desc, name desc",
        limit_page_length=2,
    )

    if not assignments:

        frappe.throw(
            _(
                "A submitted same-company Salary Structure "
                "Assignment effective from or before {0} "
                "is required."
            ).format(start_date)
        )

    assignment = assignments[0]

    if (
        len(assignments) > 1
        and getdate(assignments[1].from_date)
        == getdate(assignment.from_date)
    ):

        frappe.throw(
            _("Conflicting Salary Structure Assignments. "
              "Manual payroll review is required.")
        )

    changes = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "from_date": [
                "between",
                [start_date, end_date],
            ],
        },
        fields=["name", "from_date"],
        order_by="from_date asc, name asc",
        limit_page_length=0,
    )

    if any(
        getdate(row.from_date) > start_date
        for row in changes
    ):

        frappe.throw(
            _("Salary Structure Assignment changed during "
              "the payroll period. Manual payroll review "
              "is required before processing.")
        )

    structure = frappe.get_doc(
        "Salary Structure",
        assignment.salary_structure,
    )

    if structure.company != company:

        frappe.throw(
            _("Salary Structure company does not match "
              "payroll company.")
        )

    if (
        structure.docstatus != 1
        or structure.is_active != "Yes"
    ):

        frappe.throw(
            _("An active submitted Salary Structure is required.")
        )

    require_monthly_payroll(
        company,
        structure.payroll_frequency,
        "Assigned Salary Structure",
    )

    validate_contractual_basic_structure(structure)

    return assignment
