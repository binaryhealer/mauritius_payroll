import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)

from mauritius_payroll.payroll.paye_no_edf import (
    calculate_no_edf_payment,
)

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)

from mauritius_payroll.payroll.paye_authorisation_resolver import (
    resolve_applicable_paye_authorisation,
)

from mauritius_payroll.payroll.paye_employee_authorisation import (
    STANDARD_EMPLOYEE,
)


def simulate_supplementary_no_edf_paye(
    employee,
    company,
    payment_date,
    current_taxable,
    history,
):
    """
    Internal development simulation.

    Does not establish EDF eligibility.
    Does not verify payment history.
    Does not authorise deductions or recognise payments.
    """

    if frappe.local.site != "payroll-final-test.local":

        frappe.throw(
            "Supplementary PAYE simulation is restricted "
            "to development testing."
        )

    employee_doc = frappe.get_doc(
        "Employee",
        employee,
    )

    employee_doc.check_permission("read")

    if employee_doc.company != company:

        frappe.throw(
            "Employee and Company do not match."
        )

    payment_date = getdate(payment_date)

    rules = get_mauritius_statutory_rule_set(
        payment_date
    )

    current = as_amount(current_taxable)

    monthly_taxable = as_amount(
        history["same_month_taxable"]
    )

    monthly_paye = as_amount(
        history["same_month_paye"]
    )

    yearly_taxable = as_amount(
        history["previous_taxable"]
    )

    yearly_paye = as_amount(
        history["previous_paye"]
    )

    if min(
        current,
        monthly_taxable,
        monthly_paye,
        yearly_taxable,
        yearly_paye,
    ) < 0:

        frappe.throw(
            "Negative PAYE history requires manual review."
        )

    if (
        monthly_taxable > yearly_taxable
        or monthly_paye > yearly_paye
    ):

        frappe.throw(
            "Monthly payment history does not reconcile "
            "with income-year history."
        )

    threshold = as_amount(
        rules.paye_no_edf_monthly_threshold
    )

    authorisation = resolve_applicable_paye_authorisation(
        employee=employee,
        company=company,
        payment_date=payment_date,
        monthly_taxable=monthly_taxable + current,
        threshold=threshold,
        edf_present=False,
    )

    if (
        authorisation["remuneration_type"]
        != STANDARD_EMPLOYEE
    ):

        frappe.throw(
            "Director remuneration requires separate review."
        )

    result = calculate_no_edf_payment(
        current_taxable=current,
        previous_month_taxable=monthly_taxable,
        previous_month_paye=monthly_paye,
        threshold=threshold,
        default_rate=rules.paye_no_edf_default_rate,
        election_rate=authorisation["rate"],
    )

    reasons = list(
        history.get("review_reasons") or []
    )

    reasons.extend([
        "Development financial simulation only.",
        "EDF eligibility has not been established.",
        "Statutory treatment requires final verification.",
        "Payment history has not been authorised for processing.",
    ])

    result.update({
        "employee": employee,
        "company": company,
        "intended_payment_date": str(payment_date),
        "rule_set": rules.name,
        "method": "No EDF PAYE Simulation",
        "authorisation": authorisation,
        "review_reasons": sorted(set(reasons)),
        "verified": False,
        "preview_only": True,
        "development_only": True,
        "edf_eligibility_verified": False,
        "financial_calculation_complete": False,
        "authorised_for_payment": False,
        "payment_recognised": False,
    })

    return result


def simulate_supplementary_edf_paye(
    salary_slip_name,
    payment_date,
    current_taxable,
    history,
):
    """
    Development-only EDF simulation for a supplementary
    payment within an existing regular payroll month.

    History contains current-employer remuneration only.
    Previous-employer balances are retained for reference
    but excluded from the current employer PAYE calculation.

    Does not authorise deductions or recognise payments.
    """

    from decimal import Decimal, ROUND_FLOOR

    from mauritius_payroll.payroll import salary_slip as ss

    from mauritius_payroll.payroll.paye_employment import (
        get_paye_employment_context,
    )

    from mauritius_payroll.payroll.paye_periods import (
        calculate_regular_paye_period_context,
    )

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Supplementary PAYE simulation is restricted "
            "to development testing."
        )

    slip = frappe.get_doc(
        "Salary Slip",
        salary_slip_name,
    )

    slip.check_permission("read")

    if slip.docstatus != 1:
        frappe.throw(
            "A submitted reference Salary Slip is required."
        )

    if slip.payroll_frequency != "Monthly":
        frappe.throw(
            "Only monthly payroll is supported."
        )

    payment_date = getdate(payment_date)

    if not (
        getdate(slip.start_date)
        <= payment_date
        <= getdate(slip.end_date)
    ):
        frappe.throw(
            "The supplementary payment must belong "
            "to the reference payroll month."
        )

    if history.get("employee") != slip.employee:
        frappe.throw("Payment history employee mismatch.")

    if history.get("company") != slip.company:
        frappe.throw("Payment history company mismatch.")

    if history.get("intended_payment_date") != str(payment_date):
        frappe.throw("Payment history date mismatch.")

    if history.get("previous_employer_balances_included"):
        frappe.throw(
            "Previous employment must not be included twice."
        )

    slip.set_salary_structure_assignment()

    if not getattr(slip, "payroll_period", None):

        periods = frappe.get_all(
            "Payroll Period",
            filters={
                "company": slip.company,
                "start_date": ["<=", slip.start_date],
                "end_date": [">=", slip.end_date],
            },
            fields=["name"],
        )

        if len(periods) != 1:
            frappe.throw(
                "Exactly one Payroll Period is required."
            )

        slip.payroll_period = frappe.get_doc(
            "Payroll Period",
            periods[0].name,
        )

    elif isinstance(slip.payroll_period, str):

        slip.payroll_period = frappe.get_doc(
            "Payroll Period",
            slip.payroll_period,
        )

    slip.tax_slab = slip.get_income_tax_slabs()

    if not slip.tax_slab:
        frappe.throw("Income Tax Slab is required.")

    declaration = ss.get_effective_mauritius_edf(slip)

    if declaration is None:
        frappe.throw(
            "An effective current-year EDF declaration "
            "is required for this simulation."
        )

    effective_date = getdate(
        declaration.custom_mauritius_edf_effective_from
        or slip.payroll_period.start_date
    )

    if effective_date > payment_date:
        frappe.throw(
            "EDF is not effective on the intended payment date."
        )

    rules = get_mauritius_statutory_rule_set(
        payment_date
    )

    paye_periods = int(rules.paye_periods)

    if paye_periods != 13:
        frappe.throw(
            "Unsupported PAYE period configuration."
        )

    current = as_amount(current_taxable)

    previous_taxable = as_amount(
        history["previous_taxable"]
    )

    previous_paye = as_amount(
        history["previous_paye"]
    )

    monthly_taxable = as_amount(
        history["same_month_taxable"]
    )

    monthly_paye = as_amount(
        history["same_month_paye"]
    )

    previous_bonus = as_amount(
        history["previous_prescribed_bonus"]
    )

    if min(
        current,
        previous_taxable,
        previous_paye,
        monthly_taxable,
        monthly_paye,
        previous_bonus,
    ) < 0:
        frappe.throw(
            "Negative PAYE inputs require manual review."
        )

    if (
        monthly_taxable > previous_taxable
        or monthly_paye > previous_paye
        or previous_bonus > previous_taxable
    ):
        frappe.throw(
            "Payment history amounts do not reconcile."
        )

    authorisation = resolve_applicable_paye_authorisation(
        employee=slip.employee,
        company=slip.company,
        payment_date=payment_date,
        monthly_taxable=monthly_taxable + current,
        threshold=rules.paye_no_edf_monthly_threshold,
        edf_present=True,
    )

    if (
        authorisation["remuneration_type"]
        != STANDARD_EMPLOYEE
    ):
        frappe.throw(
            "Director remuneration requires separate review."
        )

    period_context = calculate_regular_paye_period_context(
        payment_date,
        current_prescribed_bonus=0,
        previous_prescribed_bonus=previous_bonus,
    )

    income_year_period = period_context[
        "income_year_period"
    ]

    employment_context = get_paye_employment_context(
        slip,
        income_year_period,
        paye_periods,
    )

    tax_band_period = employment_context[
        "tax_band_period"
    ]

    cumulative_relief = as_amount(
        ss.get_cumulative_edf_relief(
            slip,
            income_year_period,
            employment_context,
        )
    )

    previous_employment = (
        ss.get_previous_employment_opening(slip)
    )

    employer_opening_taxable = as_amount(
        previous_employment.taxable_emoluments
    )

    employer_opening_paye = as_amount(
        previous_employment.paye
    )

    if min(
        employer_opening_taxable,
        employer_opening_paye,
        cumulative_relief,
    ) < 0:
        frappe.throw(
            "Previous employment or EDF requires review."
        )

    # Match the existing regular Mauritius PAYE engine.
    # Previous employment affects employment classification
    # but previous-employer financial balances are excluded.

    cumulative_taxable = (
        previous_taxable
        + current
    )

    total_previous_paye = previous_paye

    cumulative_chargeable = max(
        Decimal(0),
        cumulative_taxable - cumulative_relief,
    )

    cumulative_tax = as_amount(
        ss.calculate_mauritius_cumulative_tax(
            cumulative_chargeable,
            slip.tax_slab,
            tax_band_period,
            paye_periods,
        )
    )

    cumulative_tax = cumulative_tax.to_integral_value(
        rounding=ROUND_FLOOR
    )

    current_paye = max(
        Decimal(0),
        cumulative_tax
        - total_previous_paye.to_integral_value(
            rounding=ROUND_FLOOR
        ),
    )

    # Calculate the historical position independently
    # from the current supplementary remuneration.

    baseline_chargeable = max(
        Decimal(0),
        previous_taxable - cumulative_relief,
    )

    baseline_tax = as_amount(
        ss.calculate_mauritius_cumulative_tax(
            baseline_chargeable,
            slip.tax_slab,
            tax_band_period,
            paye_periods,
        )
    ).to_integral_value(rounding=ROUND_FLOOR)

    historical_paye_shortfall = max(
        Decimal(0),
        baseline_tax
        - total_previous_paye.to_integral_value(
            rounding=ROUND_FLOOR
        ),
    )

    historical_paye_excess = max(
        Decimal(0),
        total_previous_paye.to_integral_value(
            rounding=ROUND_FLOOR
        ) - baseline_tax,
    )

    incremental_tax = max(
        Decimal(0),
        cumulative_tax - baseline_tax,
    )

    reasons = list(
        history.get("review_reasons") or []
    )

    if historical_paye_shortfall:
        reasons.append(
            "Historical PAYE shortfall under current "
            "calculation requires reconciliation."
        )

    if historical_paye_excess:
        reasons.append(
            "Historical PAYE excess under current "
            "calculation requires reconciliation."
        )

    reasons.extend([
        "Development financial simulation only.",
        "Payment history remains unauthorised.",
        "Tax schedule requires final statutory verification.",
        "Supplementary taxable amount supplied manually.",
        "Current prescribed bonus payments are not supported.",
    ])

    return {
        "employee": slip.employee,
        "company": slip.company,
        "reference_salary_slip": slip.name,
        "intended_payment_date": str(payment_date),
        "method": "Cumulative EDF PAYE Simulation",
        "rule_set": rules.name,
        "tax_slab": slip.tax_slab.name,
        "edf_declaration": declaration.name,
        "annual_edf_relief": as_amount(
            ss.get_annual_edf_relief(slip)
        ),
        "cumulative_edf_relief": cumulative_relief,
        "income_year_period": income_year_period,
        "tax_band_period": tax_band_period,
        "period_context": period_context,
        "employment_context": employment_context,
        "current_taxable": current,
        "previous_taxable": previous_taxable,
        "previous_paye": previous_paye,
        "previous_employment_taxable": employer_opening_taxable,
        "previous_employment_paye": employer_opening_paye,
        "previous_employer_balances_included": False,
        "previous_employer_balances_reference_only": True,
        "cumulative_taxable": cumulative_taxable,
        "total_previous_paye": total_previous_paye,
        "cumulative_chargeable": cumulative_chargeable,
        "cumulative_tax": cumulative_tax,
        "baseline_chargeable": baseline_chargeable,
        "baseline_cumulative_tax": baseline_tax,
        "historical_paye_shortfall": historical_paye_shortfall,
        "historical_paye_excess": historical_paye_excess,
        "incremental_supplementary_tax": incremental_tax,
        "historical_reconciliation_required": bool(
            historical_paye_shortfall
            or historical_paye_excess
        ),
        "current_paye": current_paye,
        "excess_previous_paye": max(
            Decimal(0),
            total_previous_paye - cumulative_tax,
        ),
        "authorisation": authorisation,
        "review_reasons": sorted(set(reasons)),
        "verified": False,
        "preview_only": True,
        "development_only": True,
        "financial_calculation_complete": False,
        "authorised_for_payment": False,
        "payment_recognised": False,
    }
