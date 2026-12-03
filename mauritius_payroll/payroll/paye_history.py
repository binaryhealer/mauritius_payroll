import frappe

from frappe.utils import add_days, flt, getdate

from mauritius_payroll.payroll.previous_employment import (
    get_mauritius_income_year_bounds,
)


def get_previous_paye_salary_slips(salary_slip):

    start_date = getdate(salary_slip.start_date)

    year_start, year_end = (
        get_mauritius_income_year_bounds(start_date)
    )

    previous_end = add_days(start_date, -1)

    if previous_end < year_start:
        return []

    return frappe.get_all(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "start_date": [">=", year_start],
            "end_date": ["<=", previous_end],
        },
        fields=[
            "name",
            "custom_mauritius_transport_exempt_amount",
        ],
        order_by="start_date asc, name asc",
    )


def get_previous_current_employer_taxable(salary_slip):

    slips = get_previous_paye_salary_slips(salary_slip)

    if not slips:
        return 0.0

    names = [row.name for row in slips]

    earnings = frappe.get_all(
        "Salary Detail",
        filters={
            "parent": ["in", names],
            "parenttype": "Salary Slip",
            "parentfield": "earnings",
            "is_tax_applicable": 1,
        },
        fields=["amount"],
    )

    taxable = sum(
        flt(row.amount) for row in earnings
    )

    exempt_transport = sum(
        flt(row.custom_mauritius_transport_exempt_amount)
        for row in slips
    )

    return max(0.0, taxable - exempt_transport)


def get_previous_current_employer_paye(
    salary_slip,
    tax_component,
):

    slips = get_previous_paye_salary_slips(salary_slip)

    if not slips:
        return 0.0

    names = [row.name for row in slips]

    deductions = frappe.get_all(
        "Salary Detail",
        filters={
            "parent": ["in", names],
            "parenttype": "Salary Slip",
            "parentfield": "deductions",
            "salary_component": tax_component,
        },
        fields=["amount"],
    )

    return sum(
        flt(row.amount) for row in deductions
    )
