import frappe
from frappe import _
from frappe.utils import getdate

from mauritius_payroll.payroll.previous_employment import (
    get_mauritius_income_year_bounds,
    get_previous_employment_opening,
)


EMPLOYMENT_FIELD = (
    "custom_mauritius_paye_employment_classification"
)


def get_income_year_period(value):

    month = getdate(value).month

    return {
        7: 1,
        8: 2,
        9: 3,
        10: 4,
        11: 5,
        12: 6,
        1: 8,
        2: 9,
        3: 10,
        4: 11,
        5: 12,
        6: 13,
    }[month]


def calculate_paye_employment_context(
    joining_date,
    payroll_date,
    income_year_period,
    classification,
    has_previous_employment=False,
    paye_periods=13,
):

    joining_date = getdate(joining_date)
    payroll_date = getdate(payroll_date)

    year_start, year_end = (
        get_mauritius_income_year_bounds(payroll_date)
    )

    if paye_periods != 13:
        frappe.throw(
            _("Monthly Mauritius PAYE requires 13 periods.")
        )

    if joining_date > payroll_date:
        frappe.throw(
            _("Payroll date cannot precede employment commencement.")
        )

    expected_period = get_income_year_period(payroll_date)

    allowed_periods = {expected_period}

    if payroll_date.month == 12:
        allowed_periods.add(7)

    if income_year_period not in allowed_periods:
        frappe.throw(
            _("Invalid Mauritius PAYE income-year period.")
        )

    if joining_date <= year_start:

        employment_type = "Continuing Employment"
        start_period = 1

    else:

        start_period = get_income_year_period(joining_date)

        if has_previous_employment:

            if classification == "First Employment":
                frappe.throw(
                    _("First Employment conflicts with recorded "
                      "previous employment.")
                )

            employment_type = "Previously Employed"

        elif classification in (
            "First Employment",
            "Previously Employed",
        ):

            employment_type = classification

        else:

            frappe.throw(
                _("Confirm the employee's PAYE Employment "
                  "Classification before calculating EDF-based PAYE.")
            )

    elapsed_periods = (
        income_year_period - start_period + 1
    )

    remaining_periods = (
        paye_periods - start_period + 1
    )

    if elapsed_periods <= 0:
        frappe.throw(
            _("Invalid employment PAYE period.")
        )

    if employment_type == "First Employment":

        edf_divisor = remaining_periods

    else:

        edf_divisor = paye_periods

    if employment_type == "Previously Employed":

        tax_band_period = elapsed_periods

    else:

        tax_band_period = income_year_period

    return {
        "employment_type": employment_type,
        "joining_date": str(joining_date),
        "income_year_start": str(year_start),
        "income_year_end": str(year_end),
        "income_year_period": income_year_period,
        "employment_start_period": start_period,
        "employment_elapsed_periods": elapsed_periods,
        "employment_remaining_periods_at_start": remaining_periods,
        "tax_band_period": tax_band_period,
        "edf_divisor": edf_divisor,
        "edf_elapsed_periods": elapsed_periods,
        "paye_periods": paye_periods,
    }


def get_paye_employment_context(
    salary_slip,
    income_year_period,
    paye_periods=13,
):

    employee = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        [
            "date_of_joining",
            EMPLOYMENT_FIELD,
        ],
        as_dict=True,
    )

    if not employee or not employee.date_of_joining:

        frappe.throw(
            _("Employee Date of Joining is required for PAYE.")
        )

    previous = get_previous_employment_opening(
        salary_slip
    )

    return calculate_paye_employment_context(
        joining_date=employee.date_of_joining,
        payroll_date=salary_slip.end_date,
        income_year_period=income_year_period,
        classification=employee.get(EMPLOYMENT_FIELD),
        has_previous_employment=bool(
            previous.salary_structure_assignment
        ),
        paye_periods=paye_periods,
    )
