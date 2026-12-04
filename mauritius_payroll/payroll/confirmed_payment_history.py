import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
    get_income_year_bounds,
    summarise_payment_history,
)

from mauritius_payroll.payroll.payment_evidence_reader import (
    read_salary_payment_evidence,
)


def preview_confirmed_salary_payment_history(
    employee,
    company,
    payment_date,
    current_reference=None,
):
    """
    Development-only confirmed payment history preview.

    Uses actual payment dates where evidence is valid.
    Does not authorise supplementary payroll submission.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Confirmed payment history is restricted "
            "to development testing."
        )

    payment_date = getdate(payment_date)

    employee_doc = frappe.get_doc("Employee", employee)

    employee_doc.check_permission("read")

    if employee_doc.company != company:
        frappe.throw("Employee and Company do not match.")

    year_start, year_end = get_income_year_bounds(
        payment_date
    )

    # Include submitted slips outside the target income
    # year because their actual settlement date may differ.

    slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
        },
        fields=["name"],
        order_by="posting_date asc, name asc",
    )

    events = []
    review_reasons = []
    excluded = []
    settlement_references = set()

    from mauritius_payroll.payroll import salary_slip as mss

    for row in slips:

        if row.name == current_reference:
            continue

        slip = frappe.get_doc("Salary Slip", row.name)

        slip.check_permission("read")

        posting_date = getdate(slip.posting_date)

        evidence = read_salary_payment_evidence(slip)

        if not evidence["verified"]:

            if (
                posting_date <= year_end
                or getdate(slip.start_date) <= year_end
            ):

                for reason in evidence["review_reasons"]:

                    review_reasons.append(
                        slip.name + ": " + reason
                    )

            continue

        actual_date = getdate(
            evidence["actual_payment_date"]
        )

        if (
            actual_date.year,
            actual_date.month,
        ) != (
            posting_date.year,
            posting_date.month,
        ):

            review_reasons.append(
                slip.name
                + ": Payment and posting dates belong "
                  "to different calendar months."
            )

        if get_income_year_bounds(
            actual_date
        ) != get_income_year_bounds(posting_date):

            review_reasons.append(
                slip.name
                + ": Payment crosses an income-year boundary."
            )

        if not year_start <= actual_date <= year_end:

            excluded.append(slip.name)
            continue

        if actual_date > payment_date:

            excluded.append(slip.name)

            review_reasons.append(
                slip.name
                + ": Later confirmed payment already exists."
            )

            continue

        reference = evidence["payment_reference"]

        if reference in settlement_references:

            review_reasons.append(
                "Repeated settlement reference requires review: "
                + reference
            )

        settlement_references.add(reference)

        tax_row = mss.get_income_tax_row(slip)

        if not tax_row:

            review_reasons.append(
                slip.name + ": PAYE component is missing."
            )

            continue

        taxable = as_amount(
            mss.get_current_taxable_emoluments(slip)
        )

        paye = as_amount(tax_row.amount)

        bonus = as_amount(
            mss.get_mauritius_csg_base(
                slip,
                "Prescribed EOY Bonus",
            )
        )

        events.append({
            "reference": slip.name,
            "employee": employee,
            "company": company,
            "payment_date": actual_date,
            "posting_date": posting_date,
            "taxable_emoluments": taxable,
            "paye": paye,
            "prescribed_bonus": bonus,
            "docstatus": 1,
            "date_basis": "Confirmed Actual Payment Date",
            "payment_evidence": evidence,
        })

        if actual_date == payment_date:

            review_reasons.append(
                slip.name
                + ": Same-day payment sequencing "
                  "requires review."
            )

    summary = summarise_payment_history(
        events,
        employee=employee,
        company=company,
        payment_date=payment_date,
        current_reference=current_reference,
    )

    from mauritius_payroll.payroll.payroll_opening import (
        get_payroll_opening_rows,
    )

    opening_rows = get_payroll_opening_rows(
        employee,
        company,
    )

    opening_months = [
        str(getdate(row.payroll_month))
        for row in opening_rows
        if (
            year_start
            <= getdate(row.payroll_month)
            <= payment_date
        )
    ]

    if opening_months:

        review_reasons.append(
            "Imported payroll history requires "
            "separate payment-history reconciliation."
        )

    summary.update({
        "employee": employee,
        "company": company,
        "intended_payment_date": str(payment_date),
        "events": events,
        "excluded_salary_slips": excluded,
        "opening_months_requiring_review": opening_months,
        "review_reasons": sorted(set(review_reasons)),
        "salary_slip_evidence_complete": not review_reasons,
        "opening_balances_included": False,
        "supplementary_payments_included": False,
        "verified": False,
        "preview_only": True,
        "development_only": True,
    })

    return summary
