import frappe

from datetime import date
from types import SimpleNamespace

from frappe.utils import cint, flt, getdate


SETTING_FIELD = "allow_edf_carry_forward"

SETUP_DOCTYPE = "Mauritius Payroll Company Setup"


def is_carry_forward_enabled(company):

    records = frappe.get_all(
        SETUP_DOCTYPE,
        filters={"company": company},
        fields=["name", SETTING_FIELD],
        limit_page_length=2,
    )

    if len(records) > 1:

        frappe.throw(
            "Multiple Mauritius Payroll Company "
            "Setup records exist."
        )

    return bool(
        records
        and cint(records[0].get(SETTING_FIELD))
    )


def is_eligible_carry_forward_month(
    payroll_start,
    payroll_end,
    income_year_start,
    joining_date,
):

    start = getdate(payroll_start)
    end = getdate(payroll_end)
    year_start = getdate(income_year_start)

    if not joining_date:
        return False

    joining = getdate(joining_date)

    if (
        year_start.month != 7
        or year_start.day != 1
    ):
        return False

    if joining >= year_start:
        return False

    if end < start:
        return False

    if (
        start.year != year_start.year
        or end.year != year_start.year
    ):
        return False

    if (
        start.month not in (7, 8)
        or end.month != start.month
    ):
        return False

    return True


def get_previous_year_payroll_period(
    company,
    current_period,
):

    start = getdate(current_period.start_date)

    if start.month != 7 or start.day != 1:

        frappe.throw(
            "Invalid Mauritius income-year start."
        )

    previous_start = date(
        start.year - 1, 7, 1
    )

    previous_end = date(
        start.year, 6, 30
    )

    records = frappe.get_all(
        "Payroll Period",
        filters={
            "company": company,
            "start_date": previous_start,
            "end_date": previous_end,
        },
        fields=[
            "name",
            "company",
            "start_date",
            "end_date",
        ],
        limit_page_length=2,
    )

    if len(records) > 1:

        frappe.throw(
            "Multiple preceding income-year "
            "Payroll Periods exist."
        )

    return records[0] if records else None


def get_edf_carry_forward_source(salary_slip):

    from mauritius_payroll.payroll import (
        salary_slip as mss,
    )

    from mauritius_payroll.payroll.paye_employee_authorisation import (
        get_employee_paye_remuneration_type,
        STANDARD_EMPLOYEE,
    )

    if not is_carry_forward_enabled(
        salary_slip.company
    ):
        return None

    if salary_slip.payroll_frequency != "Monthly":
        return None

    if (
        frappe.local.site != "payroll-final-test.local"
        or not cint(
            frappe.conf.get(
                "mauritius_edf_transition_enabled", 0
            )
        )
    ):

        frappe.throw(
            "Previous-year EDF carry-forward is currently "
            "restricted to controlled development testing."
        )

    if (
        get_employee_paye_remuneration_type(
            salary_slip.employee
        ) != STANDARD_EMPLOYEE
    ):
        return None

    period = salary_slip.payroll_period

    if not period:
        return None

    period_name = (
        period if isinstance(period, str)
        else period.name
    )

    period = frappe.get_doc(
        "Payroll Period", period_name
    )

    if period.company != salary_slip.company:

        frappe.throw(
            "EDF carry-forward company mismatch."
        )

    employee = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        ["company", "date_of_joining"],
        as_dict=True,
    )

    if (
        not employee
        or employee.company != salary_slip.company
    ):

        frappe.throw(
            "EDF carry-forward employee "
            "company mismatch."
        )

    if not is_eligible_carry_forward_month(
        salary_slip.start_date,
        salary_slip.end_date,
        period.start_date,
        employee.date_of_joining,
    ):
        return None

    # A submitted current-year declaration takes
    # priority. Do not bypass unresolved cancellation.
    current_history = (
        mss.get_edf_declaration_history(salary_slip)
    )

    if current_history:
        return None

    previous_period = (
        get_previous_year_payroll_period(
            salary_slip.company,
            period,
        )
    )

    if not previous_period:
        return None

    previous_context = SimpleNamespace(
        employee=salary_slip.employee,
        company=salary_slip.company,
        payroll_period=previous_period.name,
        start_date=previous_period.start_date,
        end_date=previous_period.end_date,
    )

    declaration = (
        mss.get_effective_mauritius_edf(
            previous_context
        )
    )

    if declaration is None:
        return None

    return {
        "source": "Previous Income Year EDF",
        "declaration": declaration.name,
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "source_payroll_period": previous_period.name,
        "source_period_start": str(
            previous_period.start_date
        ),
        "source_period_end": str(
            previous_period.end_date
        ),
        "source_effective_from": str(
            declaration.custom_mauritius_edf_effective_from
        ),
        "annual_relief": flt(
            declaration.total_exemption_amount
        ),
        "temporary": True,
        "valid_until": str(
            date(
                getdate(period.start_date).year,
                8,
                31,
            )
        ),
    }


def get_edf_source_evidence(salary_slip):

    from mauritius_payroll.payroll import (
        salary_slip as mss,
    )

    declaration = (
        mss.get_effective_mauritius_edf(salary_slip)
    )

    if declaration is not None:

        return {
            "source": "Current Income Year EDF",
            "declaration": declaration.name,
            "employee": declaration.employee,
            "company": declaration.company,
            "source_payroll_period":
                declaration.payroll_period,
            "source_effective_from": str(
                declaration.custom_mauritius_edf_effective_from
            ),
            "annual_relief": flt(
                declaration.total_exemption_amount
            ),
            "temporary": False,
            "valid_until": None,
        }

    carry_forward = (
        get_edf_carry_forward_source(salary_slip)
    )

    if carry_forward is not None:

        return carry_forward

    return {
        "source": "No EDF",
        "declaration": None,
        "annual_relief": 0.0,
        "temporary": False,
    }
