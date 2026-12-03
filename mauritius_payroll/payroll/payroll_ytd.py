import frappe

from frappe.utils import flt, getdate, get_last_day

from mauritius_payroll.payroll.payroll_opening import (
    get_payroll_opening_rows,
)

from mauritius_payroll.payroll.previous_employment import (
    get_mauritius_income_year_bounds,
)


def get_gross_cash_earnings(slip):
    """
    Gross pay excluding the Mauritius non-cash
    Fringe Benefit earning included in gross pay.
    """

    gross = flt(slip.gross_pay)

    non_cash = sum(
        flt(row.amount)
        for row in slip.earnings
        if row.salary_component == "Fringe Benefit"
        and not row.do_not_include_in_total
        and not row.get("statistical_component")
    )

    return gross - non_cash


def get_historical_gross_cash(slip):

    year_start, year_end = (
        get_mauritius_income_year_bounds(
            slip.start_date
        )
    )

    rows = get_payroll_opening_rows(
        slip.employee,
        slip.company,
        for_update=bool(
            slip.flags.get(
                "mauritius_payroll_employee_locked"
            )
        ),
    )

    return sum(
        flt(row.gross_cash_earnings)
        for row in rows
        if year_start <= getdate(row.payroll_month) <= year_end
        and getdate(
            get_last_day(row.payroll_month)
        ) < getdate(slip.start_date)
    )


def update_mauritius_gross_cash_ytd(
    slip, method=None
):

    if not (
        slip.company
        and slip.employee
        and slip.start_date
    ):
        return

    country = frappe.get_cached_value(
        "Company",
        slip.company,
        "country",
    )

    if country != "Mauritius":
        return

    year_start, year_end = (
        get_mauritius_income_year_bounds(
            slip.start_date
        )
    )

    precision = slip.precision("gross_pay")

    current = flt(
        get_gross_cash_earnings(slip),
        precision,
    )

    historical = flt(
        get_historical_gross_cash(slip),
        precision,
    )

    previous_slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": slip.employee,
            "company": slip.company,
            "docstatus": 1,
            "start_date": [">=", year_start],
            "end_date": ["<", slip.start_date],
            "name": ["!=", slip.name or ""],
        },
        pluck="name",
    )

    previous_cash = 0.0

    for name in previous_slips:

        previous = frappe.get_doc(
            "Salary Slip", name
        )

        previous_cash += get_gross_cash_earnings(
            previous
        )

    slip.custom_mauritius_gross_cash_earnings = current

    slip.custom_mauritius_historical_gross_cash = historical

    slip.custom_mauritius_gross_cash_ytd = flt(
        historical + previous_cash + current,
        precision,
    )
