import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
    get_income_year_bounds,
    summarise_payment_history,
)


def get_salary_slip_payment_events(
    employee,
    company,
    payment_date,
):

    payment_date = getdate(payment_date)

    year_start, year_end = get_income_year_bounds(
        payment_date
    )

    slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "posting_date": [
                "between",
                [year_start, payment_date],
            ],
        },
        fields=[
            "name",
            "employee",
            "company",
            "posting_date",
            "start_date",
            "end_date",
            "custom_mauritius_transport_exempt_amount",
        ],
        order_by="posting_date asc, name asc",
    )

    events = []

    for slip in slips:

        details = frappe.get_all(
            "Salary Detail",
            filters={
                "parent": slip.name,
                "parenttype": "Salary Slip",
            },
            fields=[
                "parentfield",
                "salary_component",
                "amount",
                "is_tax_applicable",
                "additional_salary",
            ],
        )

        taxable = sum(
            as_amount(row.amount)
            for row in details
            if row.parentfield == "earnings"
            and row.is_tax_applicable
        )

        transport_exempt = as_amount(
            slip.custom_mauritius_transport_exempt_amount
        )

        taxable = max(
            as_amount(0),
            taxable - transport_exempt,
        )

        paye = sum(
            as_amount(row.amount)
            for row in details
            if row.parentfield == "deductions"
            and row.salary_component == "PAYE"
        )

        bonus = sum(
            as_amount(row.amount)
            for row in details
            if row.parentfield == "earnings"
            and row.salary_component == "Statutory EOY Bonus"
        )

        sources = sorted({
            row.additional_salary
            for row in details
            if row.additional_salary
            and row.parentfield == "earnings"
        })

        events.append({
            "reference": slip.name,
            "employee": employee,
            "company": company,
            "payment_date": slip.posting_date,
            "period_start": slip.start_date,
            "period_end": slip.end_date,
            "taxable_emoluments": taxable,
            "paye": paye,
            "prescribed_bonus": bonus,
            "additional_salary_sources": sources,
            "docstatus": 1,
            "date_basis": "Salary Slip Posting Date",
            "actual_payment_verified": False,
        })

    return events


def preview_salary_slip_payment_history(
    employee,
    company,
    payment_date,
    current_reference=None,
):

    events = get_salary_slip_payment_events(
        employee,
        company,
        payment_date,
    )

    summary = summarise_payment_history(
        events,
        employee=employee,
        company=company,
        payment_date=payment_date,
        current_reference=current_reference,
    )

    included = [
        event for event in events
        if event["reference"] in summary["references"]
    ]

    sources = {}

    for event in included:

        for source in event["additional_salary_sources"]:

            sources.setdefault(source, []).append(
                event["reference"]
            )

    repeated_sources = {
        source: references
        for source, references in sources.items()
        if len(references) > 1
    }

    summary["events"] = included
    summary["repeated_additional_salary_sources"] = repeated_sources

    summary["same_day_references"] = [
        event["reference"]
        for event in included
        if getdate(event["payment_date"])
        == getdate(payment_date)
    ]

    summary["opening_balances_included"] = False
    summary["actual_payment_dates_verified"] = False
    summary["preview_only"] = True

    return summary



def preview_combined_paye_history(salary_slip):

    from frappe.utils import get_last_day

    from mauritius_payroll.payroll.payroll_opening import (
        get_payroll_opening_rows,
    )

    start_date = getdate(salary_slip.start_date)
    end_date = getdate(salary_slip.end_date)
    payment_date = getdate(salary_slip.posting_date)

    year_start, year_end = get_income_year_bounds(
        start_date
    )

    if not year_start <= end_date <= year_end:
        frappe.throw(
            "Salary Slip crosses a Mauritius income-year boundary."
        )

    if not year_start <= payment_date <= year_end:
        frappe.throw(
            "Payroll and posting dates belong to different "
            "income years. Manual PAYE review is required."
        )

    summary = preview_salary_slip_payment_history(
        salary_slip.employee,
        salary_slip.company,
        payment_date,
        current_reference=salary_slip.name,
    )

    flags = getattr(salary_slip, "flags", None)

    rows = get_payroll_opening_rows(
        salary_slip.employee,
        salary_slip.company,
        for_update=bool(
            flags and flags.get(
                "mauritius_payroll_employee_locked"
            )
        ),
    )

    opening_taxable = as_amount(0)
    opening_paye = as_amount(0)
    opening_bonus = as_amount(0)

    included_months = []
    excluded_months = []
    seen_months = set()

    for row in rows:

        month_start = getdate(row.payroll_month)
        month_end = getdate(get_last_day(month_start))

        if not year_start <= month_start <= year_end:

            excluded_months.append(str(month_start))
            continue

        if month_start in seen_months:

            frappe.throw(
                "Duplicate historical payroll month: "
                + str(month_start)
            )

        seen_months.add(month_start)

        if (
            start_date <= month_end
            and end_date >= month_start
        ):

            frappe.throw(
                "Current payroll overlaps imported payroll "
                "history for " + str(month_start)
            )

        if month_end >= start_date:

            excluded_months.append(str(month_start))
            continue

        for event in summary["events"]:

            if (
                getdate(event["period_start"]) <= month_end
                and getdate(event["period_end"]) >= month_start
            ):

                frappe.throw(
                    "Live payroll overlaps imported payroll "
                    "history: " + event["reference"]
                )

        taxable = as_amount(row.taxable_emoluments)
        paye = as_amount(row.paye_deducted)
        bonus = as_amount(row.prescribed_eoy_bonus_paid)

        if min(taxable, paye, bonus) < 0:

            frappe.throw(
                "Negative historical PAYE amounts "
                "require manual review."
            )

        opening_taxable += taxable
        opening_paye += paye
        opening_bonus += bonus

        included_months.append(str(month_start))

    summary["live_previous_taxable"] = (
        summary["previous_taxable"]
    )

    summary["live_previous_paye"] = (
        summary["previous_paye"]
    )

    summary["live_previous_prescribed_bonus"] = (
        summary["previous_prescribed_bonus"]
    )

    summary["opening_taxable"] = opening_taxable
    summary["opening_paye"] = opening_paye
    summary["opening_prescribed_bonus"] = opening_bonus

    summary["previous_taxable"] += opening_taxable
    summary["previous_paye"] += opening_paye
    summary["previous_prescribed_bonus"] += opening_bonus

    summary["opening_months"] = included_months
    summary["excluded_opening_months"] = excluded_months

    summary["opening_balances_included"] = True
    summary["previous_employer_balances_included"] = False

    summary["preview_only"] = True

    return summary
