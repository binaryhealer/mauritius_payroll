"""
Mauritius statutory EOY Bonus CSG calculation.
"""

import frappe

from decimal import Decimal, ROUND_HALF_UP
from frappe.utils import flt, getdate

from mauritius_payroll.payroll.payroll_opening import (
    get_payroll_opening_rows,
)


def round_eoy_csg_amount(amount):
    return float(
        Decimal(str(amount or 0)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    )


def calculate_eoy_csg_basic_entitlement(
    qualifying_basic_earnings,
):
    basic = Decimal(
        str(qualifying_basic_earnings or 0)
    )

    if basic < 0:
        frappe.throw(
            "EOY qualifying basic earnings cannot be negative."
        )

    return round_eoy_csg_amount(
        basic / Decimal("12")
    )


def get_eoy_csg_qualifying_basic_earnings(
    employee,
    year,
    for_update=False,
):
    from mauritius_payroll.payroll.eoy_bonus import (
        get_mauritius_eoy_year_end_draft_salary_slip,
    )

    year = int(year)

    year_start = getdate(f"{year}-01-01")
    year_end = getdate(f"{year}-12-31")

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company could not be determined."
        )

    historical_basic = 0.0
    submitted_basic = 0.0
    draft_basic = 0.0

    historical_months = set()
    submitted_months = set()

    rows = get_payroll_opening_rows(
        employee,
        company,
        for_update=for_update,
    )

    for row in rows:

        month = getdate(row.payroll_month)

        if month.year != year:
            continue

        basic = flt(row.basic_salary)
        qualifying = flt(row.eoy_qualifying_earnings)

        if basic < 0 or basic > qualifying:
            frappe.throw(
                f"Invalid historical EOY Basic Salary "
                f"for {employee}, {month:%Y-%m}."
            )

        if basic == 0 and qualifying > 0:
            frappe.throw(
                f"Historical EOY Basic Salary requires "
                f"verification for {employee}, "
                f"{month:%Y-%m}."
            )

        historical_basic += basic

        historical_months.add(
            month.strftime("%Y-%m")
        )

    def get_slip_basic(doc):

        amount = 0.0

        for row in doc.get("earnings", []):

            component = frappe.get_cached_doc(
                "Salary Component",
                row.salary_component,
            )

            if (
                component.get(
                    "custom_mauritius_csg_treatment"
                ) == "Regular Remuneration"

                and component.get(
                    "custom_mauritius_eoy_bonus_qualifying_earning"
                )
            ):

                amount += flt(row.amount)

        return amount

    submitted_slips = frappe.db.get_values(
        "Salary Slip",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "start_date": [
                "between",
                [year_start, year_end],
            ],
        },
        fieldname=["name"],
        as_dict=True,
        for_update=for_update,
    )

    for row in submitted_slips:

        doc = frappe.get_doc(
            "Salary Slip",
            row.name,
            for_update=for_update,
        )

        month = getdate(
            doc.start_date
        ).strftime("%Y-%m")

        if month in historical_months:
            frappe.throw(
                f"Historical payroll overlaps with "
                f"Salary Slip {doc.name}."
            )

        submitted_months.add(month)

        submitted_basic += get_slip_basic(doc)

    draft_name = (
        get_mauritius_eoy_year_end_draft_salary_slip(
            employee,
            year,
            for_update=for_update,
        )
    )

    if draft_name:

        draft = frappe.get_doc(
            "Salary Slip",
            draft_name,
            for_update=for_update,
        )

        if draft.company != company:
            frappe.throw(
                "Year-end draft company mismatch."
            )

        month = getdate(
            draft.start_date
        ).strftime("%Y-%m")

        if month in (
            historical_months | submitted_months
        ):
            frappe.throw(
                "Year-end draft overlaps with "
                "existing payroll history."
            )

        draft_basic = get_slip_basic(draft)

    return frappe._dict({
        "historical_basic": round_eoy_csg_amount(
            historical_basic
        ),
        "submitted_basic": round_eoy_csg_amount(
            submitted_basic
        ),
        "draft_basic": round_eoy_csg_amount(
            draft_basic
        ),
        "total_basic": round_eoy_csg_amount(
            historical_basic
            + submitted_basic
            + draft_basic
        ),
    })


def get_mauritius_eoy_csg_entitlement(
    employee,
    year,
    for_update=False,
):
    from mauritius_payroll.payroll.eoy_bonus import (
        preview_mauritius_eoy_bonus_company,
    )

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company could not be determined."
        )

    rows = preview_mauritius_eoy_bonus_company(
        company,
        year,
        employee_name=employee,
        for_update=for_update,
    )

    preview = next(
        (
            row for row in rows
            if row.get("employee") == employee
        ),
        None,
    )

    if not preview:
        frappe.throw(
            "EOY Bonus preview is not available."
        )

    if preview.get("processing_status") != "Ready":
        frappe.throw(
            "EOY CSG entitlement requires review: "
            + str(preview.get("processing_status"))
        )

    regime = preview.get("regime")

    entitlement = round_eoy_csg_amount(
        preview.get("entitlement")
    )

    basic_breakdown = None

    if regime == "Workers Rights Act":

        basic_breakdown = (
            get_eoy_csg_qualifying_basic_earnings(
                employee,
                year,
                for_update=for_update,
            )
        )

        csg_entitlement = (
            calculate_eoy_csg_basic_entitlement(
                basic_breakdown.total_basic
            )
        )

    elif regime == "End of Year Gratuity Act":

        csg_entitlement = entitlement

    else:
        frappe.throw(
            "Unsupported EOY Bonus regime."
        )

    if not 0 <= csg_entitlement <= entitlement:
        frappe.throw(
            "EOY CSG qualifying amount exceeds "
            "statutory bonus entitlement."
        )

    return frappe._dict({
        "employee": employee,
        "year": int(year),
        "regime": regime,
        "bonus_entitlement": entitlement,
        "csg_entitlement": csg_entitlement,
        "non_csg_entitlement": round_eoy_csg_amount(
            entitlement - csg_entitlement
        ),
        "basic_breakdown": basic_breakdown,
    })


def calculate_eoy_csg_balance(
    entitlement,
    csg_entitlement,
    paid,
    csg_paid,
):
    """
    Determine the outstanding statutory bonus and its
    remaining CSG qualifying portion.
    """

    entitlement, csg_entitlement, paid, csg_paid = [
        Decimal(str(value or 0))
        for value in (
            entitlement,
            csg_entitlement,
            paid,
            csg_paid,
        )
    ]

    if not 0 <= csg_entitlement <= entitlement:
        frappe.throw("Invalid EOY CSG entitlement.")

    if not 0 <= csg_paid <= paid <= entitlement:
        frappe.throw("Invalid previous EOY bonus payment.")

    remaining = entitlement - paid
    csg_remaining = csg_entitlement - csg_paid

    if not 0 <= csg_remaining <= remaining:
        frappe.throw(
            "Previous EOY CSG allocation requires review."
        )

    return frappe._dict({
        "remaining_bonus": round_eoy_csg_amount(
            remaining
        ),
        "remaining_csg_base": round_eoy_csg_amount(
            csg_remaining
        ),
    })


def get_previous_eoy_csg_payments(
    employee,
    year,
    for_update=False,
):
    """
    Retrieve verified historical and submitted bonus payments.

    Never assume that the entire previous bonus was subject
    to CSG, or that an unverified zero means no CSG applied.
    """

    year = int(year)

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw("Employee company not found.")

    historical_paid = Decimal("0")
    historical_csg = Decimal("0")
    live_paid = Decimal("0")
    live_csg = Decimal("0")

    rows = get_payroll_opening_rows(
        employee,
        company,
        for_update=for_update,
    )

    for row in rows:

        month = getdate(row.payroll_month)

        if month.year != year:
            continue

        paid = Decimal(
            str(row.prescribed_eoy_bonus_paid or 0)
        )

        base = Decimal(
            str(row.prescribed_eoy_bonus_csg_base or 0)
        )

        if not 0 <= base <= paid:
            frappe.throw(
                f"Invalid historical EOY CSG base "
                f"for {employee}, {month:%Y-%m}."
            )

        if paid > 0 and not row.eoy_csg_history_verified:
            frappe.throw(
                f"Historical EOY bonus CSG breakdown "
                f"requires verification for "
                f"{employee}, {month:%Y-%m}."
            )

        historical_paid += paid
        historical_csg += base

    slips = frappe.db.get_values(
        "Salary Slip",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "start_date": [
                "between",
                [
                    f"{year}-01-01",
                    f"{year}-12-31",
                ],
            ],
        },
        fieldname=["name"],
        as_dict=True,
        for_update=for_update,
    )

    for row in slips:

        slip = frappe.get_doc(
            "Salary Slip",
            row.name,
            for_update=for_update,
        )

        paid = Decimal("0")

        for earning in slip.get("earnings", []):

            treatment = frappe.get_cached_value(
                "Salary Component",
                earning.salary_component,
                "custom_mauritius_csg_treatment",
            )

            if treatment == "Prescribed EOY Bonus":

                paid += Decimal(
                    str(earning.amount or 0)
                )

        if paid < 0:
            frappe.throw(
                f"Negative EOY bonus on {slip.name} "
                "requires review."
            )

        if paid == 0:
            continue

        if not slip.custom_mauritius_eoy_csg_base_verified:
            frappe.throw(
                f"Previous EOY bonus CSG breakdown "
                f"requires verification on {slip.name}."
            )

        base = Decimal(
            str(
                slip.custom_mauritius_eoy_csg_base
                or 0
            )
        )

        if not 0 <= base <= paid:
            frappe.throw(
                f"Invalid EOY CSG base on {slip.name}."
            )

        live_paid += paid
        live_csg += base

    return frappe._dict({
        "historical_bonus_paid": round_eoy_csg_amount(
            historical_paid
        ),
        "historical_csg_base": round_eoy_csg_amount(
            historical_csg
        ),
        "live_bonus_paid": round_eoy_csg_amount(
            live_paid
        ),
        "live_csg_base": round_eoy_csg_amount(
            live_csg
        ),
        "total_bonus_paid": round_eoy_csg_amount(
            historical_paid + live_paid
        ),
        "total_csg_base_paid": round_eoy_csg_amount(
            historical_csg + live_csg
        ),
    })


def prepare_eoy_csg_allocation(
    employee,
    year,
    amount,
    preview,
    for_update=False,
):
    """
    Allocate the outstanding CSG qualifying portion
    to the final statutory EOY bonus payment.

    Partial or competing payments require review.
    """

    entitlement = get_mauritius_eoy_csg_entitlement(
        employee,
        year,
        for_update=for_update,
    )

    previous = get_previous_eoy_csg_payments(
        employee,
        year,
        for_update=for_update,
    )

    if round_eoy_csg_amount(
        preview.get("already_paid")
    ) != previous.total_bonus_paid:

        frappe.throw(
            "Previous EOY bonus payments do not "
            "reconcile with verified payroll history."
        )

    if flt(
        preview.get("pending_additional_salary")
    ) > 0:

        frappe.throw(
            "A pending EOY bonus payment exists. "
            "Complete or review it before generating "
            "another payment."
        )

    balance = calculate_eoy_csg_balance(
        entitlement.bonus_entitlement,
        entitlement.csg_entitlement,
        previous.total_bonus_paid,
        previous.total_csg_base_paid,
    )

    amount = round_eoy_csg_amount(amount)

    if amount <= 0:
        frappe.throw(
            "EOY bonus amount must be positive."
        )

    if amount != balance.remaining_bonus:

        frappe.throw(
            "Automatic EOY CSG allocation requires "
            "the full outstanding bonus balance. "
            "Partial payments require manual review."
        )

    return frappe._dict({
        "bonus_amount": amount,
        "csg_base": balance.remaining_csg_base,
        "verified": 1,
    })


def validate_eoy_csg_additional_salary(doc, method=None):
    """
    Protect prescribed EOY bonus submissions, including
    those submitted outside the Mauritius EOY page.
    """

    if doc.salary_component != "Statutory EOY Bonus":
        return

    company_country = frappe.db.get_value(
        "Company",
        doc.company,
        "country",
    )

    if company_country != "Mauritius":
        return

    from mauritius_payroll.payroll.eoy_bonus import (
        preview_mauritius_eoy_bonus_company,
        lock_payroll_employee,
    )

    lock_payroll_employee(doc.employee)

    if doc.is_recurring:
        frappe.throw(
            "Statutory EOY bonus cannot be recurring."
        )

    if doc.overwrite_salary_structure_amount:
        frappe.throw(
            "Statutory EOY bonus must not overwrite "
            "salary structure amounts."
        )

    amount = round_eoy_csg_amount(doc.amount)

    base = round_eoy_csg_amount(
        doc.custom_mauritius_eoy_csg_base
    )

    if amount <= 0:
        frappe.throw(
            "Statutory EOY bonus must be positive."
        )

    if not doc.custom_mauritius_eoy_csg_base_verified:
        frappe.throw(
            "The EOY CSG qualifying amount must be "
            "verified before submission."
        )

    if not 0 <= base <= amount:
        frappe.throw(
            "EOY CSG qualifying amount must be "
            "between zero and the bonus amount."
        )

    if not doc.custom_mauritius_eoy_generated:
        frappe.throw(
            "Manual statutory EOY bonus payments require "
            "review. Use the Mauritius EOY processing "
            "workflow for the final bonus balance."
        )

    year = int(doc.custom_mauritius_eoy_year or 0)

    if not year or getdate(doc.payroll_date).year != year:
        frappe.throw(
            "EOY year and payroll date do not match."
        )

    rows = preview_mauritius_eoy_bonus_company(
        doc.company,
        year,
        employee_name=doc.employee,
        for_update=True,
    )

    preview = next(
        (
            row for row in rows
            if row.get("employee") == doc.employee
        ),
        None,
    )

    if not preview:
        frappe.throw("EOY bonus preview is unavailable.")

    if preview.get("processing_status") != "Ready":
        frappe.throw(
            "EOY bonus requires review: "
            + str(preview.get("processing_status"))
        )

    entitlement = get_mauritius_eoy_csg_entitlement(
        doc.employee,
        year,
        for_update=True,
    )

    previous = get_previous_eoy_csg_payments(
        doc.employee,
        year,
        for_update=True,
    )

    if round_eoy_csg_amount(
        preview.get("already_paid")
    ) != previous.total_bonus_paid:

        frappe.throw(
            "Previous EOY bonus payments do not reconcile."
        )

    balance = calculate_eoy_csg_balance(
        entitlement.bonus_entitlement,
        entitlement.csg_entitlement,
        previous.total_bonus_paid,
        previous.total_csg_base_paid,
    )

    if amount != balance.remaining_bonus:
        frappe.throw(
            "EOY bonus entitlement has changed. "
            "Regenerate the EOY bonus draft."
        )

    if base != balance.remaining_csg_base:
        frappe.throw(
            "EOY CSG qualifying amount has changed. "
            "Regenerate the EOY bonus draft."
        )

    pending = round_eoy_csg_amount(
        preview.get("pending_additional_salary")
    )

    if pending != amount:
        frappe.throw(
            "Pending EOY bonus payments do not reconcile. "
            "Review other bonus records before submission."
        )


def get_current_eoy_csg_base(salary_slip):
    """
    Resolve the verified CSG portion of the current
    prescribed EOY bonus without changing its cash value.
    """

    bonus_rows = []

    for row in salary_slip.get("earnings", []):

        treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_csg_treatment",
        )

        if treatment == "Prescribed EOY Bonus":
            bonus_rows.append(row)

    total_bonus = round_eoy_csg_amount(
        sum(flt(row.amount) for row in bonus_rows)
    )

    salary_slip.custom_mauritius_eoy_csg_base = 0
    salary_slip.custom_mauritius_eoy_csg_base_verified = 0

    if not bonus_rows:
        return 0.0

    if total_bonus < 0:
        frappe.throw(
            "Negative statutory EOY bonus requires review."
        )

    if any(
        flt(row.amount) < 0
        for row in bonus_rows
    ):
        frappe.throw(
            "Negative EOY bonus earnings require review."
        )

    if total_bonus == 0:
        return 0.0

    if len(bonus_rows) != 1:
        frappe.throw(
            "Multiple prescribed EOY bonus earning rows "
            "require manual review."
        )

    row = bonus_rows[0]

    if row.salary_component != "Statutory EOY Bonus":
        frappe.throw(
            "Unsupported prescribed EOY bonus component."
        )

    records = frappe.db.get_values(
        "Additional Salary",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "salary_component": "Statutory EOY Bonus",
            "docstatus": 1,
            "disabled": 0,
            "payroll_date": [
                "between",
                [
                    salary_slip.start_date,
                    salary_slip.end_date,
                ],
            ],
        },
        fieldname=["name"],
        as_dict=True,
        for_update=True,
    )

    if len(records) != 1:
        frappe.throw(
            "Expected one submitted Statutory EOY Bonus "
            "Additional Salary for this payroll period. "
            "Review the bonus source records."
        )

    doc = frappe.get_doc(
        "Additional Salary",
        records[0].name,
        for_update=True,
    )

    if (
        row.get("additional_salary")
        and row.additional_salary != doc.name
    ):
        frappe.throw(
            "EOY bonus Additional Salary reference "
            "does not match the source payment."
        )

    if doc.is_recurring:
        frappe.throw(
            "Recurring statutory EOY bonus is unsupported."
        )

    if doc.overwrite_salary_structure_amount:
        frappe.throw(
            "Statutory EOY bonus cannot overwrite "
            "salary structure amounts."
        )

    if getdate(doc.payroll_date).year != getdate(
        salary_slip.start_date
    ).year:
        frappe.throw(
            "EOY bonus payroll year mismatch."
        )

    if not doc.custom_mauritius_eoy_csg_base_verified:
        frappe.throw(
            f"EOY CSG qualifying amount requires "
            f"verification on {doc.name}."
        )

    if round_eoy_csg_amount(doc.amount) != total_bonus:
        frappe.throw(
            "Salary Slip EOY bonus amount does not "
            "reconcile with Additional Salary."
        )

    base = round_eoy_csg_amount(
        doc.custom_mauritius_eoy_csg_base
    )

    if not 0 <= base <= total_bonus:
        frappe.throw(
            "Invalid EOY bonus CSG qualifying amount."
        )

    salary_slip.custom_mauritius_eoy_csg_base = base

    salary_slip.custom_mauritius_eoy_csg_base_verified = 1

    return base


def get_previous_eoy_csg_base(salary_slip):
    """
    Return verified qualifying bonus portions paid
    earlier in the same calendar year.
    """

    from frappe.utils import get_last_day

    start_date = getdate(salary_slip.start_date)

    year_start = getdate(
        f"{start_date.year}-01-01"
    )

    total = Decimal("0")

    rows = get_payroll_opening_rows(
        salary_slip.employee,
        salary_slip.company,
        for_update=True,
    )

    for row in rows:

        month = getdate(row.payroll_month)

        if month.year != start_date.year:
            continue

        if getdate(get_last_day(month)) >= start_date:
            continue

        paid = Decimal(
            str(row.prescribed_eoy_bonus_paid or 0)
        )

        base = Decimal(
            str(row.prescribed_eoy_bonus_csg_base or 0)
        )

        if not 0 <= base <= paid:
            frappe.throw(
                "Invalid historical EOY CSG base."
            )

        if paid > 0 and not row.eoy_csg_history_verified:
            frappe.throw(
                f"Historical EOY CSG breakdown requires "
                f"verification for {month:%Y-%m}."
            )

        total += base

    previous_slips = frappe.db.get_values(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "start_date": [">=", year_start],
            "end_date": ["<", start_date],
        },
        fieldname=["name"],
        as_dict=True,
        for_update=True,
    )

    for row in previous_slips:

        slip = frappe.get_doc(
            "Salary Slip",
            row.name,
            for_update=True,
        )

        paid = Decimal("0")

        for earning in slip.get("earnings", []):

            treatment = frappe.get_cached_value(
                "Salary Component",
                earning.salary_component,
                "custom_mauritius_csg_treatment",
            )

            if treatment == "Prescribed EOY Bonus":

                paid += Decimal(
                    str(earning.amount or 0)
                )

        if paid < 0:
            frappe.throw(
                f"Negative previous EOY bonus "
                f"on {slip.name} requires review."
            )

        if paid == 0:
            continue

        if not slip.custom_mauritius_eoy_csg_base_verified:
            frappe.throw(
                f"Previous EOY CSG qualifying amount "
                f"requires verification on {slip.name}."
            )

        base = Decimal(
            str(
                slip.custom_mauritius_eoy_csg_base
                or 0
            )
        )

        if not 0 <= base <= paid:
            frappe.throw(
                f"Invalid previous EOY CSG base "
                f"on {slip.name}."
            )

        total += base

    return round_eoy_csg_amount(total)
