"""Historical annual reporting source evidence."""

from decimal import Decimal

import frappe

from frappe.utils import getdate, get_last_day

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_snapshot import (
    SNAPSHOT_FIELD,
)

from mauritius_payroll.payroll.statutory_reporting import (
    collect_salary_slip_reporting_data,
)


DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)

ZERO = Decimal("0")


def validate_source_access(source):

    source.check_permission("read")

    if source.docstatus != 1:

        frappe.throw(
            "Historical source must be submitted."
        )

    company = frappe.get_doc(
        "Company", source.company
    )

    company.check_permission("read")

    employee = frappe.get_doc(
        "Employee", source.employee
    )

    employee.check_permission("read")

    if company.country != "Mauritius":

        frappe.throw(
            "Annual verification requires a Mauritius company."
        )

    if source.currency != "MUR":

        frappe.throw(
            "Annual verification requires MUR currency."
        )

    return employee


def get_income_year(month):

    month = getdate(month)

    return month.year + (
        1 if month.month >= 7 else 0
    )


def collect_salary_slip_source(salary_slip):

    slip = frappe.get_doc(
        "Salary Slip", salary_slip
    )

    employee = validate_source_access(slip)

    if slip.get(SNAPSHOT_FIELD):

        frappe.throw(
            "An original annual reporting snapshot already "
            "exists. Historical replacement is not permitted."
        )

    start = getdate(slip.start_date)
    end = getdate(slip.end_date)

    month = start.replace(day=1)

    if (
        slip.payroll_frequency != "Monthly"
        or start.year != end.year
        or start.month != end.month
    ):

        frappe.throw(
            "Non-monthly or multi-month Salary Slips "
            "require a separate review."
        )

    reporting = collect_salary_slip_reporting_data(
        slip
    )

    issues = []

    gross = amount(slip.gross_pay)

    fringe_rows = [
        row
        for row in slip.get("earnings", [])
        if row.salary_component == "Fringe Benefit"
    ]

    fringe = None

    if not fringe_rows:

        fringe = ZERO

    elif len(fringe_rows) == 1:

        fringe = amount(fringe_rows[0].amount)

    else:

        issues.append(make_issue(
            "HISTORICAL_FRINGE_DUPLICATE",
            "Duplicate combined fringe benefit rows.",
        ))

    if fringe is None:

        issues.append(make_issue(
            "HISTORICAL_FRINGE_AMOUNT_REVIEW",
            "Original fringe benefit amount requires review.",
        ))

    paye = amount(reporting.get("paye"))

    if paye is None:

        issues.append(make_issue(
            "HISTORICAL_PAYE_MISSING",
            "Original PAYE deduction requires review.",
        ))

    if gross is None:

        issues.append(make_issue(
            "HISTORICAL_GROSS_MISSING",
            "Original gross earnings require review.",
        ))

    issues.append(make_issue(
        "HISTORICAL_ANNUAL_CLASSIFICATION_REQUIRED",
        "Verify historical annual reporting breakdown.",
    ))

    return {
        "source_type": "Salary Slip",
        "salary_slip": slip.name,
        "payroll_opening": None,
        "opening_detail": None,
        "employee": slip.employee,
        "employee_name": employee.employee_name,
        "company": slip.company,
        "currency": slip.currency,
        "payroll_month": str(month),
        "income_year": get_income_year(month),
        "recorded_gross_cash": gross,
        "recorded_fringe_benefits": fringe,
        "recorded_taxable_emoluments": amount(
            reporting.get("taxable_emoluments")
        ),
        "recorded_paye": paye,
        "recorded_fsc": amount(
            reporting.get("fsc")
        ),
        "issues": issues,
        "export_ready": False,
    }


def collect_payroll_opening_source(
    payroll_opening,
    payroll_month,
):

    opening = frappe.get_doc(
        "Mauritius Payroll Opening",
        payroll_opening,
    )

    employee = validate_source_access(opening)

    if not payroll_month:

        frappe.throw(
            "Select the historical payroll month."
        )

    month = getdate(payroll_month)

    if month.day != 1:

        frappe.throw(
            "Payroll Month must be the first day "
            "of the selected month."
        )

    matches = [
        row
        for row in opening.monthly_history
        if getdate(row.payroll_month) == month
    ]

    if len(matches) != 1:

        frappe.throw(
            "Exactly one matching Payroll Opening "
            "month is required."
        )

    row = matches[0]

    if not (
        opening.history_verified
        and row.history_confirmed
    ):

        frappe.throw(
            "The original payroll history "
            "has not been confirmed."
        )

    gross = amount(row.gross_cash_earnings)
    taxable = amount(row.taxable_emoluments)
    paye = amount(row.paye_deducted)

    issues = []

    if (
        gross == ZERO
        and taxable is not None
        and taxable > ZERO
    ):

        issues.append(make_issue(
            "HISTORICAL_OPENING_GROSS_REVIEW",
            "Zero gross cash with positive taxable "
            "emoluments requires supporting evidence.",
        ))

    issues.append(make_issue(
        "HISTORICAL_OPENING_FRINGE_UNKNOWN",
        "Original fringe benefit breakdown "
        "must be independently established.",
    ))

    issues.append(make_issue(
        "HISTORICAL_ANNUAL_CLASSIFICATION_REQUIRED",
        "Complete historical annual reporting breakdown.",
    ))

    return {
        "source_type": "Payroll Opening",
        "salary_slip": None,
        "payroll_opening": opening.name,
        "opening_detail": row.name,
        "employee": opening.employee,
        "employee_name": employee.employee_name,
        "company": opening.company,
        "currency": opening.currency,
        "payroll_month": str(month),
        "income_year": get_income_year(month),
        "recorded_gross_cash": gross,
        "recorded_fringe_benefits": None,
        "recorded_taxable_emoluments": taxable,
        "recorded_paye": paye,
        "recorded_fsc": amount(row.fsc_deducted),
        "issues": issues,
        "export_ready": False,
    }


def collect_historical_source(
    source_type,
    salary_slip=None,
    payroll_opening=None,
    payroll_month=None,
):

    if source_type == "Salary Slip":

        if not salary_slip or payroll_opening:

            frappe.throw(
                "Select only the Salary Slip source."
            )

        evidence = collect_salary_slip_source(
            salary_slip
        )

        if (
            payroll_month
            and getdate(payroll_month)
                != getdate(evidence["payroll_month"])
        ):

            frappe.throw(
                "Selected month differs from Salary Slip."
            )

        return evidence

    if source_type == "Payroll Opening":

        if not payroll_opening or salary_slip:

            frappe.throw(
                "Select only the Payroll Opening source."
            )

        return collect_payroll_opening_source(
            payroll_opening,
            payroll_month,
        )

    frappe.throw(
        "Invalid historical payroll source type."
    )


@frappe.whitelist()
def get_historical_annual_source(
    source_type,
    salary_slip=None,
    payroll_opening=None,
    payroll_month=None,
):

    if not (
        frappe.has_permission(DOCTYPE, "create")
        or frappe.has_permission(DOCTYPE, "write")
    ):

        frappe.throw(
            "Not permitted.",
            frappe.PermissionError,
        )

    evidence = collect_historical_source(
        source_type=source_type,
        salary_slip=salary_slip,
        payroll_opening=payroll_opening,
        payroll_month=payroll_month,
    )

    return evidence
