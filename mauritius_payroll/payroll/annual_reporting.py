"""Shared annual reporting foundation for Mauritius ROE and SOE."""

from collections import defaultdict

import frappe
from frappe.utils import (
    getdate,
    add_months,
    get_last_day,
)

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)


def get_income_year_dates(income_year):

    year = str(income_year).strip()

    if (
        len(year) != 4
        or not year.isascii()
        or not year.isdigit()
        or not 2000 <= int(year) <= 9998
    ):
        raise ValueError("Income year must be YYYY")

    year = int(year)

    return (
        getdate(f"{year - 1}-07-01"),
        getdate(f"{year}-06-30"),
    )


def get_income_year_months(income_year):

    start, end = get_income_year_dates(income_year)

    return [
        add_months(start, index)
        for index in range(12)
    ]


def build_annual_coverage(
    company,
    income_year,
    as_of_date=None,
):

    validate_reporting_access(company)

    start, end = get_income_year_dates(income_year)
    months = get_income_year_months(income_year)

    cutoff = min(
        getdate(as_of_date or frappe.utils.today()),
        end,
    )

    sources = defaultdict(
        lambda: defaultdict(list)
    )

    employee_names = set()

    employees = frappe.get_all(
        "Employee",
        filters={"company": company},
        pluck="name",
    )

    for name in employees:

        doc = frappe.get_doc("Employee", name)

        if (
            doc.date_of_joining
            and getdate(doc.date_of_joining) > end
        ):
            continue

        if (
            doc.relieving_date
            and getdate(doc.relieving_date) < start
        ):
            continue

        doc.check_permission("read")
        employee_names.add(name)

    slips = frappe.get_all(
        "Salary Slip",
        filters={
            "company": company,
            "docstatus": 1,
            "start_date": ["<=", end],
            "end_date": [">=", start],
        },
        pluck="name",
    )

    for name in slips:

        slip = frappe.get_doc("Salary Slip", name)
        slip.check_permission("read")

        employee_names.add(slip.employee)

        for month in months:

            if (
                getdate(slip.start_date) <= get_last_day(month)
                and getdate(slip.end_date) >= month
            ):

                sources[slip.employee][month].append({
                    "source_type": "Salary Slip",
                    "source_name": slip.name,
                    "period_end": str(slip.end_date),
                    "included_in_totals": (
                        getdate(slip.end_date) <= cutoff
                    ),
                })

    openings = frappe.get_all(
        "Mauritius Payroll Opening",
        filters={
            "company": company,
            "docstatus": 1,
        },
        pluck="name",
    )

    for name in openings:

        opening = frappe.get_doc(
            "Mauritius Payroll Opening", name
        )

        relevant = [
            row for row in opening.monthly_history
            if start <= getdate(row.payroll_month) <= end
        ]

        if not relevant:
            continue

        opening.check_permission("read")
        employee_names.add(opening.employee)

        for row in relevant:

            month = getdate(row.payroll_month).replace(day=1)

            sources[opening.employee][month].append({
                "source_type": "Payroll Opening",
                "source_name": opening.name,
                "source_row": row.name,
                "period_end": str(get_last_day(month)),
                "included_in_totals": (
                    get_last_day(month) <= cutoff
                ),
                "history_verified": bool(
                    opening.history_verified
                    and row.history_confirmed
                ),
            })

    supplementary = defaultdict(list)

    supplementary_names = frappe.get_all(
        "Mauritius Supplementary Payroll",
        filters={
            "company": company,
            "docstatus": 1,
            "payment_date": ["between", [start, end]],
        },
        pluck="name",
    )

    for name in supplementary_names:

        doc = frappe.get_doc(
            "Mauritius Supplementary Payroll", name
        )

        doc.check_permission("read")
        employee_names.add(doc.employee)

        supplementary[doc.employee].append({
            "source_type": "Supplementary Payroll",
            "source_name": doc.name,
            "payment_date": str(doc.payment_date),
            "included_in_totals": (
                getdate(doc.payment_date) <= cutoff
            ),
        })

    rows = []

    for employee in sorted(employee_names):

        doc = frappe.get_doc("Employee", employee)
        doc.check_permission("read")

        joining = (
            getdate(doc.date_of_joining)
            if doc.date_of_joining
            else None
        )

        leaving = (
            getdate(doc.relieving_date)
            if doc.relieving_date
            else None
        )

        issues = []
        month_rows = []

        if doc.company != company:

            issues.append({
                "code": "EMPLOYEE_COMPANY_REVIEW",
                "message": "Current employee company differs "
                           "from historical payroll company.",
            })

        if not joining:

            issues.append({
                "code": "JOINING_DATE_MISSING",
            })

        for month in months:

            month_end = get_last_day(month)

            records = sources[employee][month]

            outside_employment = (
                (joining and month_end < joining)
                or (leaving and month > leaving)
            )

            future = month_end > cutoff

            excluded_records = [
                source for source in records
                if not source["included_in_totals"]
            ]

            for source in excluded_records:

                issues.append({
                    "code": "ANNUAL_SOURCE_AFTER_CUTOFF",
                    "message": (
                        "Payroll period ends after the reporting "
                        "cutoff and is excluded from recorded totals."
                    ),
                    "severity": "Blocking",
                    "month": str(month),
                    "source_name": source["source_name"],
                })

            if len(records) > 1:

                status = "Multiple Sources"

                issues.append({
                    "code": "MULTIPLE_PAYROLL_SOURCES",
                    "month": str(month),
                })

            elif records:

                status = records[0]["source_type"]

                if outside_employment:

                    issues.append({
                        "code": "OUTSIDE_EMPLOYMENT_RECORD",
                        "month": str(month),
                    })

                if future and records[0]["included_in_totals"]:

                    issues.append({
                        "code": "ANNUAL_PARTIAL_MONTH_REVIEW",
                        "message": (
                            "Payroll source ends before the cutoff "
                            "but the calendar month is incomplete."
                        ),
                        "month": str(month),
                        "source_name": records[0]["source_name"],
                    })

                if (
                    status == "Payroll Opening"
                    and not records[0]["history_verified"]
                ):

                    issues.append({
                        "code": "OPENING_HISTORY_UNVERIFIED",
                        "month": str(month),
                    })

            elif outside_employment:

                status = "Outside Employment"

            elif month_end > cutoff:

                status = "Period Not Completed"

            else:

                status = "Missing Payroll"

                issues.append({
                    "code": "MISSING_PAYROLL_MONTH",
                    "month": str(month),
                })

            month_rows.append({
                "month": str(month),
                "status": status,
                "sources": records,
            })

        rows.append({
            "employee": employee,
            "months": month_rows,
            "supplementary_sources":
                supplementary[employee],
            "issues": issues,
            "export_ready": False,
        })

    return {
        "company": company,
        "income_year": int(income_year),
        "start_date": str(start),
        "end_date": str(end),
        "as_of_date": str(cutoff),
        "year_complete": cutoff >= end,
        "employee_count": len(rows),
        "rows": rows,
        "export_ready": False,
    }
