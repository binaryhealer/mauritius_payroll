import math

from frappe.utils import flt, getdate

from mauritius_payroll.payroll.paye_employment import (
    get_paye_employment_context,
)


def calculate_mauritius_paye_projection(salary_slip):

    from mauritius_payroll.payroll import salary_slip as mss

    rules = mss.get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    periods = int(rules.paye_periods)

    current_period = mss.get_mauritius_period_number(
        salary_slip.start_date
    )

    start_date = getdate(salary_slip.start_date)

    if (
        start_date.month == 12
        and mss.get_mauritius_csg_base(
            salary_slip,
            "Prescribed EOY Bonus",
        ) > 0
    ):
        current_period = 7

    tax_row = mss.get_income_tax_row(salary_slip)

    current_paye = flt(
        tax_row.amount if tax_row else 0
    )

    previous_paye = mss.get_previous_paye(
        salary_slip,
        tax_row.salary_component,
    ) if tax_row else 0.0

    previous_taxable = (
        mss.get_previous_taxable_emoluments(
            salary_slip,
            include_previous_employer=False,
        )
    )

    current_taxable = (
        mss.get_current_taxable_emoluments(
            salary_slip
        )
    )

    # Estimate recurring taxable earnings using the
    # current Salary Slip, excluding one-off payments.

    recurring_taxable = 0.0

    for row in salary_slip.get("earnings", []):

        if not row.is_tax_applicable:
            continue

        treatment = mss.frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_csg_treatment",
        )

        if treatment == "Prescribed EOY Bonus":
            continue

        if row.salary_component in (
            "Arrear",
            "Overtime",
        ):
            continue

        recurring_taxable += (
            flt(row.amount)
            - flt(row.additional_amount)
        )

    recurring_taxable = max(
        0,
        recurring_taxable
        - flt(
            salary_slip.get(
                "custom_mauritius_transport_exempt_amount"
            )
        ),
    )

    # Count remaining regular calendar months.
    # July to June is the Mauritius income year.

    remaining_months = (
        (6 - start_date.month) % 12
    )

    future_taxable = (
        recurring_taxable * remaining_months
    )

    projected_taxable = (
        previous_taxable
        + current_taxable
        + future_taxable
    )

    edf_present = (
        mss.has_submitted_mauritius_edf(salary_slip)
    )

    projected_relief = 0.0
    projected_tax_periods = None
    future_monthly_breakdown = []

    from mauritius_payroll.payroll.edf_carry_forward import (
        get_edf_source_evidence,
    )

    edf_evidence = get_edf_source_evidence(
        salary_slip
    )

    temporary_edf = bool(
        edf_evidence.get("temporary")
    )

    if temporary_edf:

        from frappe.utils import add_months, get_last_day

        future_paye_total = 0.0

        projected_chargeable = None

        projected_relief = None

        projected_tax_periods = None

        for month_offset in range(
            1, remaining_months + 1
        ):

            future_date = get_last_day(
                add_months(start_date, month_offset)
            )

            future_rules = (
                mss.get_mauritius_statutory_rule_set(
                    future_date
                )
            )

            if future_date.month == 8:

                context = get_paye_employment_context(
                    salary_slip,
                    current_period,
                    periods,
                )

                august_context = dict(context)

                period_advance = 2 - current_period

                august_context["income_year_period"] = 2

                august_context["edf_elapsed_periods"] += (
                    period_advance
                )

                august_context["tax_band_period"] += (
                    period_advance
                )

                relief = mss.get_cumulative_edf_relief(
                    salary_slip,
                    2,
                    employment_context=august_context,
                )

                cumulative_income = (
                    previous_taxable
                    + current_taxable
                    + recurring_taxable
                )

                chargeable = max(
                    0,
                    cumulative_income - relief,
                )

                cumulative_tax = math.floor(
                    max(
                        0,
                        mss.calculate_mauritius_cumulative_tax(
                            chargeable,
                            salary_slip.tax_slab,
                            august_context["tax_band_period"],
                            periods,
                            calculation_date=(
                                frappe.utils.getdate(
                                    salary_slip.payroll_period.start_date
                                ).replace(month=8, day=31)
                            ),
                        ),
                    )
                )

                future_paye = max(
                    0,
                    cumulative_tax
                    - math.floor(
                        previous_paye + current_paye
                    ),
                )

                details = {
                    "calculation_date": str(future_date),
                    "calculation_method":
                        "Temporary EDF Carry-Forward",
                    "current_taxable": recurring_taxable,
                    "cumulative_edf_relief": relief,
                    "current_paye": future_paye,
                    "edf_source_evidence": edf_evidence,
                    "estimated": True,
                }

            else:

                details = (
                    mss.calculate_mauritius_no_edf_paye(
                        salary_slip,
                        recurring_taxable,
                        future_rules,
                        calculation_date=future_date,
                        return_details=True,
                    )
                )

                details["estimated"] = True

                details["calculation_method"] = (
                    "No EDF Flat Withholding"
                )

            future_monthly_breakdown.append(details)

            future_paye_total += details["current_paye"]

        projected_tax = (
            previous_paye
            + current_paye
            + future_paye_total
        )

    elif edf_present:

        context = get_paye_employment_context(
            salary_slip,
            current_period,
            periods,
        )

        projected_tax_periods = (
            context["tax_band_period"]
            + periods
            - current_period
        )

        projected_context = dict(context)

        projected_context["income_year_period"] = periods

        projected_context["edf_elapsed_periods"] += (
            periods - current_period
        )

        projected_relief = (
            mss.get_cumulative_edf_relief(
                salary_slip,
                periods,
                employment_context=projected_context,
            )
        )

        projected_chargeable = max(
            0,
            projected_taxable - projected_relief,
        )

        projected_tax = math.floor(
            max(
                0,
                mss.calculate_mauritius_cumulative_tax(
                    projected_chargeable,
                    salary_slip.tax_slab,
                    projected_tax_periods,
                    periods,
                    calculation_date=(
                        salary_slip.payroll_period.end_date
                    ),
                ),
            )
        )

    else:

        projected_chargeable = projected_taxable

        from frappe.utils import add_months, get_last_day

        future_paye_total = 0.0

        for month_offset in range(
            1, remaining_months + 1
        ):

            future_date = get_last_day(
                add_months(start_date, month_offset)
            )

            future_rules = (
                mss.get_mauritius_statutory_rule_set(
                    future_date
                )
            )

            details = (
                mss.calculate_mauritius_no_edf_paye(
                    salary_slip,
                    recurring_taxable,
                    future_rules,
                    calculation_date=future_date,
                    return_details=True,
                )
            )

            details["estimated"] = True

            future_monthly_breakdown.append(details)

            future_paye_total += details["current_paye"]

        projected_tax = (
            previous_paye
            + current_paye
            + future_paye_total
        )

    deducted_to_date = (
        previous_paye + current_paye
    )

    return {
        "previous_taxable": previous_taxable,
        "current_taxable": current_taxable,
        "cumulative_taxable": (
            previous_taxable + current_taxable
        ),
        "recurring_monthly_taxable": recurring_taxable,
        "remaining_regular_months": remaining_months,
        "future_taxable": future_taxable,
        "projected_taxable": projected_taxable,
        "projected_edf_relief": projected_relief,
        "projected_tax_periods": projected_tax_periods,
        "projected_chargeable": projected_chargeable,
        "projected_paye": projected_tax,
        "previous_paye": previous_paye,
        "current_paye": current_paye,
        "deducted_to_date": deducted_to_date,
        "future_paye": max(
            0,
            projected_tax - deducted_to_date,
        ),
        "edf_present": edf_present,
        "edf_source_evidence": edf_evidence,
        "temporary_edf": temporary_edf,
        "estimated": True,
        "future_monthly_breakdown": future_monthly_breakdown,
    }
