import frappe
from frappe import _
from frappe.utils import flt, getdate, get_last_day

from mauritius_payroll.payroll.previous_employment import (
    get_mauritius_income_year_bounds,
)


OPENING_DOCTYPE = "Mauritius Payroll Opening"
DETAIL_DOCTYPE = "Mauritius Payroll Opening Detail"


def lock_payroll_employee(employee):
    if not employee:
        return

    name = frappe.db.get_value(
        "Employee",
        employee,
        "name",
        for_update=True,
    )

    if not name:
        frappe.throw(_("Employee does not exist."))


def get_submitted_payroll_opening(
    employee, company, for_update=False
):
    openings = frappe.db.get_values(
        OPENING_DOCTYPE,
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
        },
        fieldname=["name", "payroll_go_live_date"],
        as_dict=True,
        for_update=for_update,
        limit=2,
    )

    if len(openings) > 1:
        frappe.throw(
            _("Multiple submitted Payroll Openings exist for employee {0}.")
            .format(employee)
        )

    return openings[0] if openings else None


def get_payroll_opening_rows(
    employee, company, for_update=False
):
    opening = get_submitted_payroll_opening(
        employee, company, for_update=for_update
    )

    if not opening:
        return []

    rows = frappe.db.get_values(
        DETAIL_DOCTYPE,
        filters={
            "parent": opening.name,
            "parenttype": OPENING_DOCTYPE,
            "parentfield": "monthly_history",
        },
        fieldname=[
            "payroll_month",
            "basic_salary",
            "gross_cash_earnings",
            "taxable_emoluments",
            "paye_deducted",
            "fsc_deducted",
            "eoy_qualifying_earnings",
            "prescribed_eoy_bonus_paid",
            "prescribed_eoy_bonus_csg_base",
            "eoy_csg_history_verified",
            "other_eoy_bonus_paid",
            "history_confirmed",
        ],
        order_by="payroll_month asc",
        as_dict=True,
        for_update=for_update,
    )

    for row in rows:
        if not row.history_confirmed:
            frappe.throw(
                _("Unconfirmed payroll history found in {0}.")
                .format(opening.name)
            )

    return rows


def get_same_employer_payroll_opening(salary_slip):
    result = frappe._dict(
        taxable_emoluments=0.0,
        paye=0.0,
        fsc=0.0,
    )

    if not salary_slip.start_date:
        return result

    start_date = getdate(salary_slip.start_date)

    year_start, year_end = (
        get_mauritius_income_year_bounds(start_date)
    )

    flags = getattr(salary_slip, "flags", None)

    rows = get_payroll_opening_rows(
        salary_slip.employee,
        salary_slip.company,
        for_update=bool(
            flags
            and flags.get(
                "mauritius_payroll_employee_locked"
            )
        ),
    )

    for row in rows:
        month = getdate(row.payroll_month)
        month_end = getdate(get_last_day(month))

        if (
            year_start <= month <= year_end
            and month_end < start_date
        ):
            result.taxable_emoluments += flt(
                row.taxable_emoluments
            )

            result.paye += flt(
                row.paye_deducted
            )

            result.fsc += flt(
                row.fsc_deducted
            )

    return result


def get_opening_previous_prescribed_eoy_bonus(salary_slip):
    start_date = getdate(salary_slip.start_date)

    total = 0.0

    flags = getattr(salary_slip, "flags", None)

    rows = get_payroll_opening_rows(
        salary_slip.employee,
        salary_slip.company,
        for_update=bool(
            flags
            and flags.get(
                "mauritius_payroll_employee_locked"
            )
        ),
    )

    for row in rows:
        month = getdate(row.payroll_month)

        if (
            month.year == start_date.year
            and getdate(get_last_day(month)) < start_date
        ):
            total += flt(
                row.prescribed_eoy_bonus_paid
            )

    return total


def get_eoy_payroll_opening(
    employee, year, for_update=False
):
    """
    Return confirmed same-employer historical payroll
    for the requested EOY calendar year.
    """

    year = int(year)

    result = frappe._dict(
        qualifying_earnings=0.0,
        bonus_already_paid=0.0,
        historical_months=[],
    )

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        return result

    rows = get_payroll_opening_rows(
        employee,
        company,
        for_update=for_update,
    )

    for row in rows:
        month = getdate(row.payroll_month)

        if month.year != year:
            continue

        result.qualifying_earnings += flt(
            row.eoy_qualifying_earnings
        )

        result.bonus_already_paid += flt(
            row.prescribed_eoy_bonus_paid
        )

        result.historical_months.append(
            month.strftime("%Y-%m")
        )

    result.historical_months = sorted(
        set(result.historical_months)
    )

    return result


def validate_salary_slip_opening_overlap(doc, method=None):
    """
    Prevent Salary Slips from overlapping submitted
    same-employer historical payroll.
    """

    if not (
        doc.employee
        and doc.company
        and doc.start_date
        and doc.end_date
    ):
        return

    lock_payroll_employee(doc.employee)

    doc.flags.mauritius_payroll_employee_locked = True

    validate_pending_payroll_opening(
        doc.employee,
        doc.company,
        for_update=True,
    )

    rows = get_payroll_opening_rows(
        doc.employee,
        doc.company,
        for_update=True,
    )

    slip_start = getdate(doc.start_date)
    slip_end = getdate(doc.end_date)

    for row in rows:
        month_start = getdate(row.payroll_month)
        month_end = getdate(get_last_day(month_start))

        if (
            slip_start <= month_end
            and slip_end >= month_start
        ):
            frappe.throw(
                _(
                    "Salary Slip overlaps with imported "
                    "payroll history for {0}. "
                    "Historical payroll must not be "
                    "processed twice."
                ).format(
                    month_start.strftime("%B %Y")
                )
            )


def validate_pending_payroll_opening(
    employee, company, for_update=False
):
    pending = frappe.db.get_value(
        OPENING_DOCTYPE,
        {
            "employee": employee,
            "company": company,
            "docstatus": 0,
        },
        "name",
        for_update=for_update,
    )

    if pending:
        frappe.throw(
            _(
                "Payroll Opening {0} is still in Draft. "
                "Complete and submit the opening before "
                "processing payroll for this employee."
            ).format(pending)
        )
