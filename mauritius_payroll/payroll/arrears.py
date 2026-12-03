"""
Mauritius payroll arrear validation and classification.
"""

import frappe

from frappe import _
from frappe.utils import flt, getdate, add_months
from decimal import Decimal, ROUND_HALF_UP


ARREAR_TYPES = (
    "Basic Salary Adjustment",
    "Statutory Salary Compensation",
    "Wage Relativity Adjustment",
    "Overtime Arrears",
    "Commission Arrears",
    "Bus Fare Arrears",
    "Private Car Allowance Arrears",
    "Other Arrears",
)


def is_mauritius_arrear(doc):
    if doc.salary_component != "Arrear":
        return False

    return frappe.db.get_value(
        "Company",
        doc.company,
        "country",
    ) == "Mauritius"


def validate_arrear_details(doc, complete=False):
    if not is_mauritius_arrear(doc):
        return

    arrear_type = doc.get(
        "custom_mauritius_arrear_type"
    )

    period_from = doc.get(
        "custom_mauritius_arrear_from"
    )

    period_to = doc.get(
        "custom_mauritius_arrear_to"
    )

    reason = (
        doc.get("custom_mauritius_arrear_reason")
        or ""
    ).strip()

    if complete:
        required = (
            (arrear_type, "Arrear Type"),
            (period_from, "Original Period From"),
            (period_to, "Original Period To"),
            (reason, "Reason for Arrear"),
            (doc.payroll_date, "Payroll Date"),
        )

        for value, label in required:
            if not value:
                frappe.throw(
                    _("{0} is mandatory for arrears.")
                    .format(label)
                )

    if arrear_type and arrear_type not in ARREAR_TYPES:
        frappe.throw(_("Invalid Arrear Type."))

    if complete and flt(doc.amount) <= 0:
        frappe.throw(
            _("Arrear amount must be positive.")
        )

    if period_from and period_to:
        if getdate(period_from) > getdate(period_to):
            frappe.throw(
                _("Original Period From cannot be "
                  "after Original Period To.")
            )

    if period_to and doc.payroll_date:
        if getdate(period_to) > getdate(doc.payroll_date):
            frappe.throw(
                _("Original Period To cannot be "
                  "after Payroll Date.")
            )

    if doc.is_recurring:
        frappe.throw(
            _("Arrears cannot be recurring.")
        )

    if doc.overwrite_salary_structure_amount:
        frappe.throw(
            _("Arrears must not overwrite "
              "Salary Structure amounts.")
        )


def classify_mauritius_arrear(doc):
    arrear_type = doc.get(
        "custom_mauritius_arrear_type"
    )

    if not arrear_type:
        return "Pending Review"

    # Automatic statutory calculations will be
    # enabled individually after verification.
    return "Manual Review Required"


def validate_mauritius_arrear(doc, method=None):
    if not is_mauritius_arrear(doc):
        return

    if doc.docstatus != 0:
        return

    validate_arrear_details(doc)

    validate_monthly_arrear_breakdown(
        doc,
        complete=False,
    )

    doc.custom_mauritius_arrear_review_status = (
        classify_mauritius_arrear(doc)
    )


def validate_mauritius_arrear_submission(
    doc, method=None
):
    if not is_mauritius_arrear(doc):
        return

    validate_arrear_details(
        doc,
        complete=True,
    )

    validate_monthly_arrear_breakdown(
        doc,
        complete=True,
    )

    if (
        frappe.conf.get("mauritius_automatic_arrears_enabled")
        and doc.custom_mauritius_arrear_type
        == "Basic Salary Adjustment"
    ):

        from mauritius_payroll.payroll.arrear_authorisation import (
            prepare_final_arrear_submission,
        )

        from mauritius_payroll.payroll.arrear_snapshot import (
            apply_arrear_calculation_snapshot,
        )

        snapshot = prepare_final_arrear_submission(doc)

        apply_arrear_calculation_snapshot(
            doc, snapshot
        )

        doc.custom_mauritius_arrear_review_status = (
            "Automatic Calculation Supported"
        )

        return

    status = classify_mauritius_arrear(doc)

    doc.custom_mauritius_arrear_review_status = status

    if status != "Automatic Calculation Supported":
        frappe.throw(
            _("This arrear requires statutory review "
              "before submission. Automatic statutory "
              "calculation is not yet supported "
              "for this arrear type.")
        )


def round_arrear_amount(amount):
    return Decimal(str(amount or 0)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def get_arrear_months(period_from, period_to):
    if not period_from or not period_to:
        frappe.throw(
            _("Original arrear period is required.")
        )

    start = getdate(period_from)
    end = getdate(period_to)

    if start > end:
        frappe.throw(
            _("Invalid original arrear period.")
        )

    current = start.replace(day=1)
    last = end.replace(day=1)

    months = []

    while current <= last:
        months.append(current)
        current = getdate(
            add_months(current, 1)
        )

    return months


def generate_monthly_arrear_breakdown(doc):
    """
    Suggest an equal monthly allocation.

    Never overwrite an existing allocation.
    The payroll officer must verify the suggested amounts.
    """

    if not is_mauritius_arrear(doc):
        return []

    if doc.get("custom_mauritius_arrear_details"):
        frappe.throw(
            _("A monthly breakdown already exists. "
              "Review or clear it before regenerating.")
        )

    validate_arrear_details(doc, complete=True)

    months = get_arrear_months(
        doc.custom_mauritius_arrear_from,
        doc.custom_mauritius_arrear_to,
    )

    total = round_arrear_amount(doc.amount)

    if total <= 0:
        frappe.throw(
            _("Arrear amount must be positive.")
        )

    share = (
        total / Decimal(len(months))
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    final_share = (
        total - share * (len(months) - 1)
    )

    if share <= 0 or final_share <= 0:
        frappe.throw(
            _("Amount is too small for equal allocation. "
              "Enter the actual monthly breakdown.")
        )

    allocated = Decimal("0.00")

    for index, month in enumerate(months):

        if index == len(months) - 1:
            amount = total - allocated
        else:
            amount = share

        doc.append(
            "custom_mauritius_arrear_details",
            {
                "payroll_month": month,
                "arrear_amount": float(amount),
                "remarks": "Suggested allocation",
            },
        )

        allocated += amount

    return doc.custom_mauritius_arrear_details


def validate_monthly_arrear_breakdown(
    doc, complete=False
):
    if not is_mauritius_arrear(doc):
        return

    rows = doc.get(
        "custom_mauritius_arrear_details"
    ) or []

    if not rows:
        if complete:
            frappe.throw(
                _("Monthly Arrear Breakdown is required.")
            )
        return

    expected_months = set(
        get_arrear_months(
            doc.custom_mauritius_arrear_from,
            doc.custom_mauritius_arrear_to,
        )
    )

    seen = set()
    total = Decimal("0.00")

    for row in rows:

        if not row.payroll_month:
            frappe.throw(
                _("Original Payroll Month is required.")
            )

        month = getdate(row.payroll_month)

        if month.day != 1:
            frappe.throw(
                _("Payroll Month must be the first "
                  "day of the month.")
            )

        if month not in expected_months:
            frappe.throw(
                _("Payroll Month is outside the "
                  "original arrear period.")
            )

        if month in seen:
            frappe.throw(
                _("Duplicate payroll month: {0}")
                .format(month.strftime("%Y-%m"))
            )

        seen.add(month)

        amount = round_arrear_amount(
            row.arrear_amount
        )

        if amount < 0:
            frappe.throw(
                _("Monthly arrear amount cannot "
                  "be negative.")
            )

        total += amount

    if complete:

        if seen != expected_months:
            frappe.throw(
                _("Monthly breakdown does not cover "
                  "the complete original period.")
            )

        expected = round_arrear_amount(doc.amount)

        if expected <= 0:
            frappe.throw(
                _("Total arrear amount must be positive.")
            )

        if total != expected:
            frappe.throw(
                _("Monthly arrear total {0} does not "
                  "match Additional Salary amount {1}.")
                .format(total, expected)
            )

    return float(total)


@frappe.whitelist()
def preview_monthly_arrear_breakdown(doc):
    """
    Generate a suggested monthly arrear allocation
    without saving or submitting the document.
    """

    data = frappe.parse_json(doc)

    if data.get("doctype") != "Additional Salary":
        frappe.throw(
            _("Invalid document type.")
        )

    draft = frappe.get_doc(data)

    if draft.docstatus != 0:
        frappe.throw(
            _("Only draft arrears can be allocated.")
        )

    if draft.is_new():
        draft.check_permission("create")

    else:
        existing = frappe.get_doc(
            "Additional Salary",
            draft.name,
        )

        existing.check_permission("write")

        if existing.docstatus != 0:
            frappe.throw(
                _("Only draft arrears can be allocated.")
            )

        draft.check_permission("write")

    if not draft.employee or not draft.company:
        frappe.throw(
            _("Employee and Company are required.")
        )

    employee = frappe.get_doc(
        "Employee",
        draft.employee,
    )

    employee.check_permission("read")

    if employee.company != draft.company:
        frappe.throw(
            _("Employee and Company do not match.")
        )

    if not is_mauritius_arrear(draft):
        frappe.throw(
            _("This operation is only available "
              "for Mauritius arrears.")
        )

    rows = generate_monthly_arrear_breakdown(
        draft
    )

    return [
        {
            "payroll_month": str(
                row.payroll_month
            ),
            "arrear_amount": row.arrear_amount,
            "remarks": row.remarks,
        }
        for row in rows
    ]
