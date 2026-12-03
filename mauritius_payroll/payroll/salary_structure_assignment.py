import frappe

from frappe.utils import (
    getdate,
    get_first_day,
    get_last_day,
    add_months,
)

from mauritius_payroll.payroll.payroll_opening import (
    get_payroll_opening_rows,
)

from mauritius_payroll.payroll.previous_employment import (
    get_mauritius_income_year_bounds,
)


def has_complete_current_employer_history(doc):

    if not (
        doc.employee
        and doc.company
        and doc.from_date
    ):
        return False

    country = frappe.get_cached_value(
        "Company",
        doc.company,
        "country",
    )

    if country != "Mauritius":
        return False

    assignment_date = getdate(doc.from_date)

    joining_date = frappe.db.get_value(
        "Employee",
        doc.employee,
        "date_of_joining",
    )

    if not joining_date:
        return False

    joining_date = getdate(joining_date)

    year_start, year_end = (
        get_mauritius_income_year_bounds(
            assignment_date
        )
    )

    required_start = max(
        year_start,
        joining_date,
    )

    if required_start >= assignment_date:
        return False

    intervals = []

    opening_rows = get_payroll_opening_rows(
        doc.employee,
        doc.company,
    )

    for row in opening_rows:

        month_start = getdate(
            row.payroll_month
        )

        month_end = getdate(
            get_last_day(month_start)
        )

        if month_end < assignment_date:

            intervals.append((
                month_start,
                month_end,
            ))

    slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": doc.employee,
            "company": doc.company,
            "docstatus": 1,
            "end_date": ["<", assignment_date],
            "start_date": [">=", year_start],
        },
        fields=[
            "start_date",
            "end_date",
        ],
    )

    for slip in slips:

        intervals.append((
            getdate(slip.start_date),
            getdate(slip.end_date),
        ))

    from datetime import timedelta

    covered_until = (
        required_start - timedelta(days=1)
    )

    for start, end in sorted(intervals):

        if end < required_start:
            continue

        if start > covered_until + timedelta(days=1):
            return False

        covered_until = max(
            covered_until,
            end,
        )

        if covered_until >= (
            assignment_date - timedelta(days=1)
        ):
            return True

    return False


class MauritiusSalaryStructureAssignmentMixin:

    def warn_about_missing_opening_entries(self):

        if has_complete_current_employer_history(self):
            return

        return super().warn_about_missing_opening_entries()
