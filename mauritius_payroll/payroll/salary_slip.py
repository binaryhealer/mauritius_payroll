
import math

import frappe
from frappe import _
from frappe.utils import add_days, add_years, flt, getdate, get_last_day

from mauritius_payroll.payroll.previous_employment import (
    get_previous_employment_opening,
)

from mauritius_payroll.payroll.payroll_opening import (
    get_same_employer_payroll_opening,
    get_opening_previous_prescribed_eoy_bonus,
)

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_fsc_threshold as get_configured_mauritius_fsc_threshold,
    get_mauritius_reference_rate,
    get_mauritius_statutory_rule_set,
)



def refresh_mauritius_gross_pay(salary_slip):
    # Refresh gross salary using standard HRMS earning totals.

    salary_slip.gross_pay = (
        salary_slip.get_component_totals(
            "earnings",
            depends_on_payment_days=1,
        )
    )

    salary_slip.base_gross_pay = flt(
        flt(salary_slip.gross_pay)
        * flt(salary_slip.exchange_rate),
        salary_slip.precision("base_gross_pay"),
    )


def apply_regional_deductions(salary_slip):
    """
    Apply Mauritius statutory payroll calculations.

    Phase 1 supports monthly payroll, including PAYE,
    statutory contributions, EDF, fringe benefits,
    overtime, transport, arrears and EOY bonus.
    """

    from mauritius_payroll.payroll.payroll_frequency import (
        validate_salary_slip_frequency,
    )

    validate_salary_slip_frequency(salary_slip)

    # Regional dispatch is handled by HRMS. Retain this
    # guard for non-Mauritius direct callers.
    if salary_slip.payroll_frequency != "Monthly":
        return

    from mauritius_payroll.payroll.paye_employee_authorisation import (
        get_employee_paye_remuneration_type,
        STANDARD_EMPLOYEE,
    )

    from mauritius_payroll.payroll.director_remuneration import (
        get_director_remuneration_context,
    )

    director_context = get_director_remuneration_context(
        salary_slip
    )

    remuneration_type = director_context["remuneration_type"]

    from frappe.utils import cint

    from mauritius_payroll.payroll.director_remuneration import (
        validate_director_fee_recognition,
    )

    from mauritius_payroll.payroll.director_salary_structure import (
        get_structure_type,
        DIRECTOR_STRUCTURE,
    )

    if remuneration_type != STANDARD_EMPLOYEE:

        if not cint(
            frappe.conf.get(
                "mauritius_director_payroll_enabled", 0
            )
        ):

            frappe.throw(
                "Director fee payroll is not enabled "
                "for this site."
            )

        if has_submitted_mauritius_edf(salary_slip):

            frappe.throw(
                "Director fee payroll with EDF "
                "requires manual review."
            )

    if not salary_slip.salary_structure:

        frappe.throw(
            "Salary Structure is required."
        )

    structure = frappe.get_doc(
        "Salary Structure",
        salary_slip.salary_structure,
    )

    structure_type = get_structure_type(structure)

    if (
        director_context["fees_only"]
        != (structure_type == DIRECTOR_STRUCTURE)
    ):

        frappe.throw(
            "Director remuneration and Salary Structure "
            "classification do not match."
        )

    validate_director_fee_recognition(
        salary_slip,
        director_context,
    )

    start_date = getdate(salary_slip.start_date)

    # Load approved Overtime Requests before calculating statutory
    # overtime. If no approved requests exist, manually entered Salary
    # Slip overtime hours remain untouched as a fallback.
    load_approved_overtime_requests(salary_slip)

    # Calculate Mauritius statutory overtime before contribution,
    # FSC and PAYE bases are determined.
    apply_mauritius_overtime(salary_slip)

    # Populate employee Bus / Public Transport Fare before
    # calculating Mauritius transport tax treatment.
    apply_mauritius_bus_fare(salary_slip)

    # Snapshot Mauritius transport allowance tax treatment before
    # cumulative FSC/PAYE calculations.
    apply_mauritius_transport_allowance(salary_slip)

    # Calculate and snapshot taxable Mauritius fringe benefits.
    apply_mauritius_fringe_benefits(salary_slip)

    # Refresh gross after regional earnings are calculated.
    refresh_mauritius_gross_pay(salary_slip)

    period_number = get_mauritius_document_paye_period(
        salary_slip
    )

    if not period_number:
        return

    # Mauritius employee CSG is independent of PAYE.
    apply_mauritius_csg_employee(salary_slip)
    apply_mauritius_csg_employer(salary_slip)
    apply_mauritius_csg_eoy_bonus(salary_slip)
    apply_mauritius_nsf(salary_slip)
    apply_mauritius_hrdc_levy(salary_slip)
    apply_mauritius_prgf(salary_slip)

    # Preserve statutory calculation information.
    from mauritius_payroll.payroll.statutory_snapshot import (
        capture_statutory_snapshot,
    )

    capture_statutory_snapshot(salary_slip)

    # Historical arrear contributions are calculated separately
    # from regular monthly statutory contributions.
    from mauritius_payroll.payroll.arrear_salary_slip import (
        apply_mauritius_salary_slip_arrears,
    )

    apply_mauritius_salary_slip_arrears(salary_slip)

    # Refresh gross after arrears processing.
    refresh_mauritius_gross_pay(salary_slip)



    # Prepare tax slab for FSC.
    if not getattr(salary_slip, "_salary_structure_assignment", None):
        salary_slip.set_salary_structure_assignment()

    if not getattr(salary_slip, "tax_slab", None):
        salary_slip.tax_slab = salary_slip.get_income_tax_slabs()

    # Apply Mauritius FSC independently of PAYE.
    apply_mauritius_fsc(salary_slip)


    # PAYE must be calculated even when the result is zero.
    tax_row = get_income_tax_row(salary_slip)

    if not tax_row:

        frappe.throw(
            "Mauritius monthly payroll requires a PAYE "
            "deduction component in the Salary Structure, "
            "even when the calculated PAYE is zero."
        )

    # Use the Income Tax Slab selected on the
    # Salary Structure Assignment.
    tax_slab = getattr(salary_slip, "tax_slab", None)

    if not tax_slab:
        tax_slab = salary_slip.get_income_tax_slabs()

    # Current Salary Slip taxable emoluments.
    current_taxable_emoluments = get_current_taxable_emoluments(
        salary_slip
    )

    # Taxable emoluments from previous submitted Salary Slips.
    previous_taxable_emoluments = get_previous_taxable_emoluments(
        salary_slip,
        include_previous_employer=False,
    )

    cumulative_taxable_emoluments = (
        previous_taxable_emoluments
        + current_taxable_emoluments
    )

    rules = get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    if not has_submitted_mauritius_edf(salary_slip):
        # No EDF uses the statutory current-period flat
        # withholding rule instead of cumulative PAYE bands.
        current_paye = calculate_mauritius_no_edf_paye(
            salary_slip,
            current_taxable_emoluments,
            rules,
        )

    else:
        # Current annual EDF relief for reference/display.
        annual_edf_relief = get_annual_edf_relief(
            salary_slip
        )

        # Cumulative Mauritius EDF relief, including any
        # mid-year EDF revisions and their applicable variance.
        from mauritius_payroll.payroll.paye_employment import (
            get_paye_employment_context,
        )

        employment_context = get_paye_employment_context(
            salary_slip,
            period_number,
            int(rules.paye_periods),
        )

        cumulative_edf_relief = get_cumulative_edf_relief(
            salary_slip,
            period_number,
            employment_context=employment_context,
        )

        cumulative_chargeable_income = max(
            0,
            cumulative_taxable_emoluments
            - cumulative_edf_relief,
        )

        # Existing cumulative PAYE engine remains unchanged
        # when a submitted EDF exists.
        paye_periods = int(rules.paye_periods)

        cumulative_tax = calculate_mauritius_cumulative_tax(
            taxable_emoluments=cumulative_chargeable_income,
            tax_slab=tax_slab,
            period_number=employment_context["tax_band_period"],
            paye_periods=paye_periods,
            calculation_date=(
                salary_slip.posting_date
                or salary_slip.end_date
            ),
        )

        # Mauritius PAYE is rounded DOWN to the nearest rupee.
        cumulative_tax = math.floor(
            max(0, cumulative_tax)
        )

        # PAYE already deducted on previous submitted slips.
        previous_paye = get_previous_paye(
            salary_slip,
            tax_row.salary_component,
        )

        current_paye = max(
            0,
            cumulative_tax - math.floor(previous_paye),
        )

    # Replace ERPNext's standard tax amount.
    tax_row.amount = current_paye

    # Keep base amount consistent with Salary Slip currency conversion.
    tax_row.base_amount = (
        current_paye * flt(salary_slip.exchange_rate or 1)
    )



def get_mauritius_csg_base(salary_slip, treatment):

    from mauritius_payroll.payroll.director_remuneration import (
        is_director_csg_eligible,
    )

    if not is_director_csg_eligible(salary_slip):
        return 0

    total = 0
    for row in salary_slip.get("earnings", []):
        component_treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_csg_treatment",
        )
        if component_treatment == treatment:
            total += flt(row.amount)
    return total



def calculate_mauritius_contribution_amount(
    base,
    rate_percent,
    precision=2,
):
    """
    Calculate percentage-based payroll contributions using
    explicit decimal half-up rounding.

    Independent of ERPNext System Settings rounding method.
    """

    from decimal import Decimal, ROUND_HALF_UP

    amount = (
        Decimal(str(base or 0))
        * Decimal(str(rate_percent or 0))
        / Decimal("100")
    )

    quantum = Decimal("1").scaleb(-int(precision))

    return float(
        amount.quantize(
            quantum,
            rounding=ROUND_HALF_UP,
        )
    )


def apply_mauritius_csg_employee(salary_slip):
    regular_base = get_mauritius_csg_base(
        salary_slip,
        "Regular Remuneration",
    )

    if regular_base <= 0:
        add_mauritius_csg_component(
            salary_slip, "CSG Employee", 0, "deductions"
        )
        return

    if not frappe.db.exists("Salary Component", "CSG Employee"):
        return

    rules = get_mauritius_statutory_rule_set(salary_slip.start_date)
    csg_threshold = flt(rules.csg_threshold)

    employee_rate = (
        flt(rules.csg_employee_lower_rate) / 100
        if regular_base <= csg_threshold
        else flt(rules.csg_employee_upper_rate) / 100
    )

    precision = frappe.get_precision("Salary Detail", "amount") or 2
    csg_amount = calculate_mauritius_contribution_amount(
        regular_base,
        rules.csg_employee_lower_rate
        if regular_base <= csg_threshold
        else rules.csg_employee_upper_rate,
        precision,
    )

    component = frappe.get_cached_doc("Salary Component", "CSG Employee")
    component_data = frappe._dict({
        "salary_component": component.name,
        "abbr": component.salary_component_abbr,
        "depends_on_payment_days": component.get("depends_on_payment_days"),
        "do_not_include_in_total": component.get("do_not_include_in_total"),
        "do_not_include_in_accounts": component.get("do_not_include_in_accounts"),
        "accrual_component": component.get("accrual_component"),
        "is_tax_applicable": component.get("is_tax_applicable"),
        "is_flexible_benefit": component.get("is_flexible_benefit"),
        "variable_based_on_taxable_salary": component.get("variable_based_on_taxable_salary"),
        "exempted_from_income_tax": component.get("exempted_from_income_tax"),
        "deduct_full_tax_on_selected_payroll_date": component.get("deduct_full_tax_on_selected_payroll_date"),
    })

    salary_slip.update_component_row(
        component_data,
        csg_amount,
        "deductions",
        default_amount=csg_amount,
        remove_if_zero_valued=1,
    )


def apply_mauritius_csg_employer(salary_slip):
    regular_base = get_mauritius_csg_base(
        salary_slip,
        "Regular Remuneration",
    )

    if regular_base <= 0:
        add_mauritius_csg_component(
            salary_slip, "CSG Employer", 0, "employer_contributions"
        )
        return

    if not frappe.db.exists("Salary Component", "CSG Employer"):
        return

    rules = get_mauritius_statutory_rule_set(salary_slip.start_date)
    csg_threshold = flt(rules.csg_threshold)

    employer_rate = (
        flt(rules.csg_employer_lower_rate) / 100
        if regular_base <= csg_threshold
        else flt(rules.csg_employer_upper_rate) / 100
    )

    precision = frappe.get_precision("Salary Detail", "amount") or 2
    csg_amount = calculate_mauritius_contribution_amount(
        regular_base,
        rules.csg_employer_lower_rate
        if regular_base <= csg_threshold
        else rules.csg_employer_upper_rate,
        precision,
    )

    component = frappe.get_cached_doc("Salary Component", "CSG Employer")
    component_data = frappe._dict({
        "salary_component": component.name,
        "abbr": component.salary_component_abbr,
        "depends_on_payment_days": component.get("depends_on_payment_days"),
        "do_not_include_in_total": component.get("do_not_include_in_total"),
        "do_not_include_in_accounts": component.get("do_not_include_in_accounts"),
        "accrual_component": component.get("accrual_component"),
        "is_tax_applicable": component.get("is_tax_applicable"),
        "is_flexible_benefit": component.get("is_flexible_benefit"),
        "variable_based_on_taxable_salary": component.get("variable_based_on_taxable_salary"),
        "exempted_from_income_tax": component.get("exempted_from_income_tax"),
        "deduct_full_tax_on_selected_payroll_date": component.get("deduct_full_tax_on_selected_payroll_date"),
    })

    salary_slip.update_component_row(
        component_data,
        csg_amount,
        "employer_contributions",
        default_amount=csg_amount,
        remove_if_zero_valued=1,
    )


def get_previous_prescribed_eoy_bonus(salary_slip):
    start_date = getdate(salary_slip.start_date)
    year_start = getdate(f"{start_date.year}-01-01")

    previous_slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "start_date": ["between", [year_start, add_days(start_date, -1)]],
        },
        pluck="name",
    )

    opening_bonus = (
        get_opening_previous_prescribed_eoy_bonus(
            salary_slip
        )
    )

    if not previous_slips:
        return opening_bonus

    from mauritius_payroll.payroll.eoy_classification import get_historical_prescribed_bonus_amount

    total = opening_bonus

    for previous in previous_slips:
        slip = frappe.get_doc(
            "Salary Slip",
            previous,
        )

        total += flt(
            get_historical_prescribed_bonus_amount(slip)
        )

    return total


def add_mauritius_csg_component(salary_slip, component_name, amount, component_type):
    if not frappe.db.exists("Salary Component", component_name):
        return

    component = frappe.get_cached_doc("Salary Component", component_name)
    component_data = frappe._dict({
        "salary_component": component.name,
        "abbr": component.salary_component_abbr,
        "depends_on_payment_days": component.get("depends_on_payment_days"),
        "do_not_include_in_total": component.get("do_not_include_in_total"),
        "do_not_include_in_accounts": component.get("do_not_include_in_accounts"),
        "accrual_component": component.get("accrual_component"),
        "is_tax_applicable": component.get("is_tax_applicable"),
        "is_flexible_benefit": component.get("is_flexible_benefit"),
        "variable_based_on_taxable_salary": component.get("variable_based_on_taxable_salary"),
        "exempted_from_income_tax": component.get("exempted_from_income_tax"),
        "deduct_full_tax_on_selected_payroll_date": component.get("deduct_full_tax_on_selected_payroll_date"),
    })

    salary_slip.update_component_row(
        component_data,
        amount,
        component_type,
        default_amount=amount,
        remove_if_zero_valued=1,
    )


def apply_mauritius_csg_eoy_bonus(salary_slip):
    from mauritius_payroll.payroll.eoy_csg import (
        get_current_eoy_csg_base,
        get_previous_eoy_csg_base,
    )

    current_bonus = get_current_eoy_csg_base(
        salary_slip
    )

    if current_bonus <= 0:
        add_mauritius_csg_component(
            salary_slip, "CSG Employee - EOY Bonus", 0, "deductions"
        )
        add_mauritius_csg_component(
            salary_slip, "CSG Employer - EOY Bonus", 0, "employer_contributions"
        )
        return

    previous_bonus = get_previous_eoy_csg_base(salary_slip)
    cumulative_bonus = previous_bonus + current_bonus

    rules = get_mauritius_statutory_rule_set(salary_slip.start_date)
    csg_threshold = flt(rules.csg_threshold)

    employee_rate = (
        flt(rules.csg_employee_lower_rate) / 100
        if cumulative_bonus <= csg_threshold
        else flt(rules.csg_employee_upper_rate) / 100
    )
    employer_rate = (
        flt(rules.csg_employer_lower_rate) / 100
        if cumulative_bonus <= csg_threshold
        else flt(rules.csg_employer_upper_rate) / 100
    )

    precision = frappe.get_precision("Salary Detail", "amount") or 2

    employee_csg = calculate_mauritius_contribution_amount(
        current_bonus,
        rules.csg_employee_lower_rate
        if cumulative_bonus <= csg_threshold
        else rules.csg_employee_upper_rate,
        precision,
    )
    employer_csg = calculate_mauritius_contribution_amount(
        current_bonus,
        rules.csg_employer_lower_rate
        if cumulative_bonus <= csg_threshold
        else rules.csg_employer_upper_rate,
        precision,
    )

    add_mauritius_csg_component(
        salary_slip,
        "CSG Employee - EOY Bonus",
        employee_csg,
        "deductions",
    )
    add_mauritius_csg_component(
        salary_slip,
        "CSG Employer - EOY Bonus",
        employer_csg,
        "employer_contributions",
    )


def is_mauritius_nsf_age_eligible(salary_slip):
    date_of_birth = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        "date_of_birth",
    )

    if not date_of_birth:
        frappe.throw("Date of Birth is required to determine Mauritius NSF eligibility.")

    date_of_birth = getdate(date_of_birth)
    start_date = getdate(salary_slip.start_date)
    end_date = getdate(salary_slip.end_date)

    rules = get_mauritius_statutory_rule_set(start_date)
    minimum_age = int(rules.nsf_minimum_age)
    retirement_age = int(rules.nsf_retirement_age)

    minimum_age_birthday = add_years(date_of_birth, minimum_age)
    retirement_birthday = add_years(date_of_birth, retirement_age)

    if end_date < minimum_age_birthday:
        return False

    if start_date >= retirement_birthday:
        return False

    if start_date < minimum_age_birthday <= end_date:
        frappe.throw(
            f"Employee attains age {minimum_age} during this payroll period. "
            "Review NSF treatment for the transition month before processing payroll."
        )

    if start_date < retirement_birthday <= end_date:
        frappe.throw(
            f"Employee attains retirement age {retirement_age} during this payroll period. "
            "Review NSF treatment for the transition month before processing payroll."
        )

    return True


def get_mauritius_nsf_base(salary_slip):

    from mauritius_payroll.payroll.director_remuneration import (
        is_employment_contribution_eligible,
    )

    if not is_employment_contribution_eligible(salary_slip):
        return 0

    total = 0
    for row in salary_slip.get("earnings", []):
        is_nsf_base = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_nsf_base",
        )
        if is_nsf_base:
            total += flt(row.amount)
    return total


def apply_mauritius_nsf(salary_slip):
    raw_base = get_mauritius_nsf_base(salary_slip)

    if raw_base <= 0 or not is_mauritius_nsf_age_eligible(salary_slip):
        add_mauritius_csg_component(
            salary_slip, "NSF Employee", 0, "deductions"
        )
        add_mauritius_csg_component(
            salary_slip, "NSF Employer", 0, "employer_contributions"
        )
        return

    rules = get_mauritius_statutory_rule_set(salary_slip.start_date)

    minimum_base = flt(rules.nsf_minimum_base)
    maximum_base = flt(rules.nsf_maximum_base)
    employee_rate = flt(rules.nsf_employee_rate) / 100
    employer_rate = flt(rules.nsf_employer_rate) / 100

    insured_base = min(max(raw_base, minimum_base), maximum_base)

    # NSF is rounded to the nearest whole rupee (0.50 rounds upward).
    employee_nsf = math.floor((insured_base * employee_rate) + 0.5)
    employer_nsf = math.floor((insured_base * employer_rate) + 0.5)

    add_mauritius_csg_component(
        salary_slip,
        "NSF Employee",
        employee_nsf,
        "deductions",
    )
    add_mauritius_csg_component(
        salary_slip,
        "NSF Employer",
        employer_nsf,
        "employer_contributions",
    )


def get_mauritius_prgf_monthly_basic_salary(salary_slip):

    from mauritius_payroll.payroll.assignment_resolver import (
        resolve_current_assignment,
    )

    assignment = resolve_current_assignment(salary_slip)

    if not assignment:

        frappe.throw(
            "A submitted Salary Structure Assignment "
            "is required for Mauritius PRGF."
        )

    return flt(assignment.base)


def is_mauritius_prgf_eligible(salary_slip):
    employee = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        ["date_of_birth", "custom_mauritius_prgf_exemption"],
        as_dict=True,
    )

    if not employee or not employee.date_of_birth:
        frappe.throw("Date of Birth is required to determine Mauritius PRGF eligibility.")

    date_of_birth = getdate(employee.date_of_birth)
    start_date = getdate(salary_slip.start_date)
    end_date = getdate(salary_slip.end_date)

    rules = get_mauritius_statutory_rule_set(start_date)
    minimum_age = int(rules.prgf_minimum_age)
    monthly_basic_ceiling = flt(rules.prgf_monthly_basic_ceiling)

    minimum_age_birthday = add_years(date_of_birth, minimum_age)

    if end_date < minimum_age_birthday:
        return False

    if start_date < minimum_age_birthday <= end_date:
        frappe.throw(
            f"Employee attains age {minimum_age} during this payroll period. "
            "Review PRGF treatment for the transition month before processing payroll."
        )

    if (employee.custom_mauritius_prgf_exemption or "").strip():
        return False

    monthly_basic_salary = get_mauritius_prgf_monthly_basic_salary(salary_slip)
    if monthly_basic_salary > monthly_basic_ceiling:
        return False

    return True


def get_mauritius_prgf_base(salary_slip):

    from mauritius_payroll.payroll.director_remuneration import (
        is_employment_contribution_eligible,
    )

    if not is_employment_contribution_eligible(salary_slip):
        return 0

    total = 0
    for row in salary_slip.get("earnings", []):
        is_prgf_base = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_prgf_base",
        )
        if is_prgf_base:
            total += flt(row.amount)
    return total


def apply_mauritius_prgf(salary_slip):
    prgf_base = get_mauritius_prgf_base(salary_slip)

    if prgf_base <= 0:
        contribution = 0
    elif not is_mauritius_prgf_eligible(salary_slip):
        contribution = 0
    else:
        rules = get_mauritius_statutory_rule_set(salary_slip.start_date)
        prgf_rate = flt(rules.prgf_rate) / 100

        precision = frappe.get_precision("Salary Detail", "amount") or 2
        contribution = calculate_mauritius_contribution_amount(
            prgf_base,
            rules.prgf_rate,
            precision,
        )

    add_mauritius_csg_component(
        salary_slip,
        "PRGF Employer",
        contribution,
        "employer_contributions",
    )


def is_mauritius_hrdc_age_eligible(salary_slip):
    date_of_birth = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        "date_of_birth",
    )

    if not date_of_birth:
        frappe.throw("Date of Birth is required to determine Mauritius HRDC Levy eligibility.")

    date_of_birth = getdate(date_of_birth)
    start_date = getdate(salary_slip.start_date)
    end_date = getdate(salary_slip.end_date)

    rules = get_mauritius_statutory_rule_set(start_date)
    minimum_age = int(rules.hrdc_minimum_age)
    final_retirement_age = int(rules.hrdc_final_retirement_age)

    minimum_age_birthday = add_years(date_of_birth, minimum_age)
    final_retirement_birthday = add_years(
        date_of_birth,
        final_retirement_age,
    )

    if end_date < minimum_age_birthday:
        return False

    if start_date >= final_retirement_birthday:
        return False

    if start_date < minimum_age_birthday <= end_date:
        frappe.throw(
            f"Employee attains age {minimum_age} during this payroll period. "
            "Review HRDC Training Levy treatment for the transition month before processing payroll."
        )

    if start_date < final_retirement_birthday <= end_date:
        frappe.throw(
            f"Employee attains final retirement age {final_retirement_age} "
            "during this payroll period. Review HRDC Training Levy treatment "
            "for the transition month before processing payroll."
        )

    return True


def get_mauritius_hrdc_base(salary_slip):

    from mauritius_payroll.payroll.director_remuneration import (
        is_employment_contribution_eligible,
    )

    if not is_employment_contribution_eligible(salary_slip):
        return 0

    total = 0
    for row in salary_slip.get("earnings", []):
        is_hrdc_base = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_hrdc_levy_base",
        )
        if is_hrdc_base:
            total += flt(row.amount)
    return total


def apply_mauritius_hrdc_levy(salary_slip):
    hrdc_base = get_mauritius_hrdc_base(salary_slip)

    if hrdc_base <= 0 or not is_mauritius_hrdc_age_eligible(salary_slip):
        add_mauritius_csg_component(
            salary_slip, "HRDC Training Levy", 0, "employer_contributions"
        )
        return

    rules = get_mauritius_statutory_rule_set(salary_slip.start_date)
    hrdc_rate = flt(rules.hrdc_rate) / 100

    precision = frappe.get_precision("Salary Detail", "amount") or 2
    levy_amount = calculate_mauritius_contribution_amount(
        hrdc_base,
        rules.hrdc_rate,
        precision,
    )

    add_mauritius_csg_component(
        salary_slip,
        "HRDC Training Levy",
        levy_amount,
        "employer_contributions",
    )


def get_mauritius_fringe_benefit_assignment(salary_slip):

    from mauritius_payroll.payroll.assignment_resolver import (
        resolve_current_assignment,
    )

    assignment = resolve_current_assignment(salary_slip)

    if not assignment:
        return None

    return frappe.get_doc(
        "Salary Structure Assignment",
        assignment.name,
    )


def get_mauritius_fringe_housing_base(salary_slip):
    """
    Return current-period emoluments used to value
    employer-owned housing.

    Prescribed EOY bonus and the Fringe Benefit earning itself
    are excluded.
    """

    total = 0.0

    for row in salary_slip.get("earnings", []):
        if row.salary_component == "Fringe Benefit":
            continue

        treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_csg_treatment",
        )

        if treatment == "Prescribed EOY Bonus":
            continue

        total += flt(row.amount)

    return total


def calculate_mauritius_fringe_non_housing(row, rules):
    """
    Calculate Company Car and Hotel fringe benefits.
    """

    benefit_type = (row.benefit_type or "").strip()
    contribution = flt(row.employee_contribution or 0)

    if contribution < 0:
        frappe.throw(
            "Fringe Benefit employee contribution cannot be negative."
        )

    if benefit_type == "Company Car":
        car_cost = flt(row.car_cost)

        if car_cost <= 0:
            frappe.throw(
                "Car Cost must be greater than zero "
                "for a Company Car fringe benefit."
            )

        threshold_1 = flt(
            rules.fringe_car_cost_threshold_1
        )
        threshold_2 = flt(
            rules.fringe_car_cost_threshold_2
        )
        threshold_3 = flt(
            rules.fringe_car_cost_threshold_3
        )

        if car_cost > threshold_3:
            statutory_value = flt(
                rules.fringe_car_over_8m_value
            )
            basis = (
                f"Car cost Rs {car_cost:.2f} > "
                f"Rs {threshold_3:.2f}"
            )

        elif car_cost > threshold_2:
            statutory_value = flt(
                rules.fringe_car_over_5m_to_8m_value
            )
            basis = (
                f"Car cost Rs {car_cost:.2f}: "
                f"over Rs {threshold_2:.2f} "
                f"to Rs {threshold_3:.2f}"
            )

        elif car_cost > threshold_1:
            statutory_value = flt(
                rules.fringe_car_over_3m_to_5m_value
            )
            basis = (
                f"Car cost Rs {car_cost:.2f}: "
                f"over Rs {threshold_1:.2f} "
                f"to Rs {threshold_2:.2f}"
            )

        elif row.car_is_electric:
            statutory_value = flt(
                rules.fringe_car_electric_value
            )
            basis = (
                "Electric car costing not more than "
                f"Rs {threshold_1:.2f}"
            )

        else:
            engine_cc = int(row.car_engine_cc or 0)

            if engine_cc <= 0:
                frappe.throw(
                    "Engine Capacity is required for a "
                    "non-electric Company Car fringe benefit."
                )

            if engine_cc <= 1600:
                statutory_value = flt(
                    rules.fringe_car_up_to_1600cc_value
                )
                basis = "Car up to 1600cc"

            elif engine_cc <= 2000:
                statutory_value = flt(
                    rules.fringe_car_1601_to_2000cc_value
                )
                basis = "Car 1601cc to 2000cc"

            else:
                statutory_value = flt(
                    rules.fringe_car_above_2000cc_value
                )
                basis = "Car above 2000cc"

        taxable_value = max(
            0,
            statutory_value - contribution,
        )

        return {
            "statutory_value": statutory_value,
            "employee_contribution": contribution,
            "taxable_value": taxable_value,
            "calculation_basis": basis,
        }

    if benefit_type == "Hotel Full Board & Lodging":
        if contribution:
            frappe.throw(
                "Employee Contribution is only deductible from "
                "car or housing fringe benefits."
            )

        status = (
            row.hotel_full_board_status or ""
        ).strip()

        if status == "Single":
            statutory_value = flt(
                rules.fringe_hotel_full_board_single_value
            )
        elif status == "Married":
            statutory_value = flt(
                rules.fringe_hotel_full_board_married_value
            )
        else:
            frappe.throw(
                "Full Board Status must be Single or Married."
            )

        return {
            "statutory_value": statutory_value,
            "employee_contribution": 0,
            "taxable_value": statutory_value,
            "calculation_basis": (
                f"Hotel full board and lodging - {status}"
            ),
        }

    if benefit_type == "Hotel Accommodation":
        if contribution:
            frappe.throw(
                "Employee Contribution is only deductible from "
                "car or housing fringe benefits."
            )

        category = (
            row.hotel_staff_category or ""
        ).strip()

        if category == "Managing/Supervisory":
            statutory_value = flt(
                rules.fringe_hotel_accommodation_management_value
            )
        elif category == "Other Staff":
            statutory_value = flt(
                rules.fringe_hotel_accommodation_other_value
            )
        else:
            frappe.throw(
                "Hotel Staff Category is required."
            )

        return {
            "statutory_value": statutory_value,
            "employee_contribution": 0,
            "taxable_value": statutory_value,
            "calculation_basis": (
                f"Hotel accommodation - {category}"
            ),
        }

    return None


def calculate_mauritius_fringe_housing(
    row,
    rules,
    housing_base,
):
    """
    Calculate employer-owned or employer-rented housing benefit.
    """

    benefit_type = (row.benefit_type or "").strip()
    contribution = flt(row.employee_contribution or 0)

    if contribution < 0:
        frappe.throw(
            "Fringe Benefit employee contribution cannot be negative."
        )

    if benefit_type == "Employer-Owned Housing":
        if row.housing_furnished:
            percentage = flt(
                rules.fringe_housing_owned_furnished_percent
            )
            furnishing = "Furnished"
        else:
            percentage = flt(
                rules.fringe_housing_owned_unfurnished_percent
            )
            furnishing = "Unfurnished"

        statutory_value = (
            flt(housing_base) * percentage / 100
        )

        basis = (
            f"{furnishing} employer-owned housing: "
            f"{percentage}% of emoluments Rs "
            f"{flt(housing_base):.2f}"
        )

    elif benefit_type == "Employer-Rented Housing":
        statutory_value = flt(row.monthly_rent)

        if statutory_value <= 0:
            frappe.throw(
                "Monthly Rent Paid by Employer must be "
                "greater than zero."
            )

        basis = (
            "Actual monthly rent paid by employer: "
            f"Rs {statutory_value:.2f}"
        )

    else:
        return None

    taxable_value = max(
        0,
        statutory_value - contribution,
    )

    return {
        "statutory_value": statutory_value,
        "employee_contribution": contribution,
        "taxable_value": taxable_value,
        "calculation_basis": basis,
    }


def calculate_mauritius_loan_fringe_benefits(
    salary_slip,
    rules,
    precision,
):
    """
    Calculate monthly taxable benefit for interest-free
    or reduced-interest employee loans.
    """

    rows = (
        salary_slip.get(
            "custom_mauritius_loan_fringe_benefits"
        )
        or []
    )

    if not rows:
        return {
            "total": 0,
            "rows": [],
        }

    rate_date = get_last_day(
        getdate(salary_slip.end_date)
    )

    reference = get_mauritius_reference_rate(
        rules,
        rate_date,
    )

    margin = flt(
        rules.fringe_loan_repo_margin_percent
    )

    statutory_rate = (
        flt(reference.reference_rate_percent)
        + margin
    )

    calculated_rows = []
    total = 0.0
    seen_loan_references = set()

    for row in rows:
        loan_reference = (
            row.loan_reference or ""
        ).strip()

        if not loan_reference:
            frappe.throw(
                "Loan Reference is required for a "
                "Mauritius Loan Fringe Benefit."
            )

        loan_reference_key = loan_reference.casefold()

        if loan_reference_key in seen_loan_references:
            frappe.throw(
                f"Duplicate Loan Reference: {loan_reference}. "
                "Each loan may only appear once per Salary Slip."
            )

        seen_loan_references.add(loan_reference_key)

        balance = flt(
            row.interest_calculation_balance
        )

        interest_paid = flt(
            row.interest_paid_by_employee
        )

        if balance < 0:
            frappe.throw(
                "Interest Calculation Balance cannot be "
                f"negative for loan {loan_reference}."
            )

        if interest_paid < 0:
            frappe.throw(
                "Interest Paid by Employee cannot be "
                f"negative for loan {loan_reference}."
            )

        statutory_interest = (
            balance
            * statutory_rate
            / 100
            / 12
        )

        taxable_value = max(
            0,
            statutory_interest - interest_paid,
        )

        statutory_interest = flt(
            statutory_interest,
            precision,
        )

        taxable_value = flt(
            taxable_value,
            precision,
        )

        row.reference_rate_effective_from = (
            reference.effective_from
        )

        row.reference_rate_percent = flt(
            reference.reference_rate_percent,
            4,
        )

        row.statutory_rate_percent = flt(
            statutory_rate,
            4,
        )

        row.statutory_interest_for_month = (
            statutory_interest
        )

        row.taxable_loan_benefit = taxable_value

        total += taxable_value

        calculated_rows.append(
            {
                "row": row,
                "loan_reference": loan_reference,
                "balance": balance,
                "interest_paid": interest_paid,
                "reference_rate_effective_from": (
                    reference.effective_from
                ),
                "reference_rate_percent": flt(
                    reference.reference_rate_percent,
                    4,
                ),
                "statutory_rate_percent": flt(
                    statutory_rate,
                    4,
                ),
                "statutory_interest": (
                    statutory_interest
                ),
                "taxable_value": taxable_value,
                "source_reference": (
                    reference.source_reference
                ),
            }
        )

    return {
        "total": flt(total, precision),
        "rows": calculated_rows,
    }


def apply_mauritius_fringe_benefits(salary_slip):
    """
    Calculate Mauritius recurring fringe benefits and employee
    loan fringe benefits.

    Recurring fringe benefits are sourced from the effective
    Salary Structure Assignment.

    Loan fringe benefits are sourced directly from the Salary
    Slip loan fringe benefit table.
    """

    salary_slip.set(
        "custom_mauritius_fringe_benefit_snapshot",
        [],
    )
    salary_slip.custom_mauritius_fringe_benefit_total = 0

    rules = get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    precision = (
        frappe.get_precision(
            "Salary Detail",
            "amount",
        )
        or 2
    )

    assignment = (
        get_mauritius_fringe_benefit_assignment(
            salary_slip
        )
    )

    calculated_rows = []
    fixed_taxable_total = 0.0

    loan_result = calculate_mauritius_loan_fringe_benefits(
        salary_slip,
        rules,
        precision,
    )

    loan_taxable_total = flt(
        loan_result["total"],
        precision,
    )

    if (
        assignment
        and assignment.get(
            "custom_mauritius_fringe_benefits"
        )
    ):
        non_housing_total = 0.0

        for row in assignment.get(
            "custom_mauritius_fringe_benefits",
            [],
        ):
            if row.benefit_type in (
                "Employer-Owned Housing",
                "Employer-Rented Housing",
            ):
                continue

            result = calculate_mauritius_fringe_non_housing(
                row,
                rules,
            )

            if result is None:
                frappe.throw(
                    "Unsupported Mauritius Fringe Benefit Type: "
                    f"{row.benefit_type}"
                )

            result["row"] = row
            calculated_rows.append(result)

            non_housing_total += flt(
                result["taxable_value"]
            )

        housing_base = (
            get_mauritius_fringe_housing_base(
                salary_slip
            )
            + non_housing_total
            + loan_taxable_total
        )

        for row in assignment.get(
            "custom_mauritius_fringe_benefits",
            [],
        ):
            if row.benefit_type not in (
                "Employer-Owned Housing",
                "Employer-Rented Housing",
            ):
                continue

            result = calculate_mauritius_fringe_housing(
                row,
                rules,
                housing_base,
            )

            result["row"] = row
            calculated_rows.append(result)

        for result in calculated_rows:
            row = result["row"]

            statutory_value = flt(
                result["statutory_value"],
                precision,
            )
            contribution = flt(
                result["employee_contribution"],
                precision,
            )
            taxable_value = flt(
                result["taxable_value"],
                precision,
            )

            fixed_taxable_total += taxable_value

            salary_slip.append(
                "custom_mauritius_fringe_benefit_snapshot",
                {
                    "benefit_type": row.benefit_type,
                    "description": row.description,
                    "statutory_value": statutory_value,
                    "employee_contribution": contribution,
                    "taxable_value": taxable_value,
                    "calculation_basis": (
                        result["calculation_basis"]
                    ),
                    "source_assignment": assignment.name,
                    "source_assignment_row": row.name,
                },
            )

    fixed_taxable_total = flt(
        fixed_taxable_total,
        precision,
    )

    taxable_total = flt(
        fixed_taxable_total + loan_taxable_total,
        precision,
    )

    salary_slip.custom_mauritius_fringe_benefit_total = (
        taxable_total
    )

    add_mauritius_csg_component(
        salary_slip,
        "Fringe Benefit",
        taxable_total,
        "earnings",
    )

    return {
        "total": taxable_total,
        "fixed_total": fixed_taxable_total,
        "loan_total": loan_taxable_total,
        "rows": calculated_rows,
        "loan_rows": loan_result["rows"],
    }


def get_outstanding_mauritius_overtime(salary_slip):
    """Identify unpaid approved overtime from earlier work periods."""

    if not all((
        salary_slip.employee,
        salary_slip.company,
        salary_slip.start_date,
    )):
        return []

    requests = frappe.get_all(
        "Mauritius Overtime Request",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "status": "Approved",
            "overtime_date": [
                "<", getdate(salary_slip.start_date)
            ],
        },
        fields=[
            "name",
            "overtime_date",
            "approved_on",
            "approved_hours",
            "approved_weekday_hours",
            "approved_public_holiday_normal_hours",
            "approved_public_holiday_overtime_hours",
            "salary_slip",
        ],
        order_by="overtime_date asc, name asc",
    )

    for row in requests:

        original = frappe.get_all(
            "Salary Slip",
            filters={
                "employee": salary_slip.employee,
                "company": salary_slip.company,
                "docstatus": ["in", [0, 1]],
                "start_date": ["<=", row.overtime_date],
                "end_date": [">=", row.overtime_date],
            },
            fields=["name", "docstatus"],
        )

        row.original_salary_slip = None

        if row.salary_slip or len(original) > 1:
            row.review_status = "Manual Review"

        elif original:

            row.original_salary_slip = original[0].name

            row.review_status = (
                "Closed Payroll"
                if original[0].docstatus == 1
                else "Open Payroll"
            )

        else:
            row.review_status = "Missing Payroll History"

    return requests


def prepare_late_mauritius_overtime(salary_slip):
    """Prepare historical overtime payment candidates."""

    if not salary_slip.end_date:
        return []

    rows = get_outstanding_mauritius_overtime(
        salary_slip
    )

    employee = frappe.get_doc(
        "Employee", salary_slip.employee
    )

    for row in rows:

        row.payment_ready = False
        row.historical_amount = None
        row.review_reason = None

        if row.review_status != "Closed Payroll":
            row.review_reason = row.review_status
            continue

        if (
            not row.approved_on
            or getdate(row.approved_on)
                > getdate(salary_slip.end_date)
        ):
            row.review_reason = "Approval after payment period"
            continue

        if (
            employee.relieving_date
            and getdate(employee.relieving_date)
                < getdate(salary_slip.start_date)
        ):
            row.review_reason = "Post-employment payment"
            continue

        original = frappe.get_doc(
            "Salary Slip",
            row.original_salary_slip
        )

        # Existing overtime may already compensate these hours.
        if (
            original.get(
                "custom_mauritius_overtime_request_names"
            )
            or original.get(
                "custom_mauritius_manual_overtime_reason"
            )
            or flt(original.get(
                "custom_mauritius_overtime_total"
            ))
            or any(
                earning.salary_component == "Overtime"
                and flt(earning.amount) != 0
                for earning in original.earnings
            )
        ):
            row.review_reason = (
                "Prior overtime payment requires reconciliation"
            )
            continue

        rate = get_mauritius_overtime_work_rate(
            salary_slip.employee,
            salary_slip.company,
            row.overtime_date,
        )

        hourly = rate["hourly_rate"]
        precision = rate["precision"]

        row.weekday_amount = flt(
            flt(row.approved_weekday_hours)
            * hourly * rate["weekday_multiplier"],
            precision
        )

        row.public_holiday_normal_amount = flt(
            flt(row.approved_public_holiday_normal_hours)
            * hourly
            * rate["public_holiday_normal_multiplier"],
            precision
        )

        row.public_holiday_overtime_amount = flt(
            flt(row.approved_public_holiday_overtime_hours)
            * hourly
            * rate["public_holiday_overtime_multiplier"],
            precision
        )

        row.historical_amount = flt(
            row.weekday_amount
            + row.public_holiday_normal_amount
            + row.public_holiday_overtime_amount,
            precision
        )

        row.historical_rate = rate

        row.payment_ready = (
            row.historical_amount > 0
        )

    return rows


def get_approved_overtime_requests(salary_slip):
    """
    Return approved, unprocessed Mauritius Overtime Requests falling
    inside this Salary Slip period.
    """

    if (
        not salary_slip.employee
        or not salary_slip.start_date
        or not salary_slip.end_date
    ):
        return []

    return frappe.get_all(
        "Mauritius Overtime Request",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "status": "Approved",
            "overtime_date": [
                "between",
                [
                    getdate(salary_slip.start_date),
                    getdate(salary_slip.end_date),
                ],
            ],
        },
        fields=[
            "name",
            "overtime_date",
            "approved_hours",
            "approved_weekday_hours",
            "approved_public_holiday_normal_hours",
            "approved_public_holiday_overtime_hours",
        ],
        order_by="overtime_date asc, name asc",
    )



def authorize_manual_overtime(salary_slip):

    fields = (
        "custom_mauritius_overtime_weekday_hours",
        "custom_mauritius_overtime_public_holiday_normal_hours",
        "custom_mauritius_overtime_public_holiday_overtime_hours",
    )

    reason_field = "custom_mauritius_manual_overtime_reason"
    user_field = "custom_mauritius_overtime_authorized_by"
    date_field = "custom_mauritius_overtime_authorized_on"

    hours = tuple(
        flt(salary_slip.get(f)) for f in fields
    )

    if any(h < 0 for h in hours):
        frappe.throw("Overtime hours cannot be negative.")

    if not any(hours):

        previous = (
            frappe.get_doc("Salary Slip", salary_slip.name)
            if salary_slip.name
            and frappe.db.exists("Salary Slip", salary_slip.name)
            else None
        )

        if (
            previous
            and previous.docstatus == 0
            and not previous.get(
                "custom_mauritius_overtime_request_names"
            )
            and previous.get(user_field)
            and previous.get(date_field)
            and any(flt(previous.get(f)) for f in fields)
            and frappe.session.user != "Administrator"
            and not set(frappe.get_roles()).intersection(
                {"HR Manager", "System Manager"}
            )
        ):
            frappe.throw(
                "Removing authorized manual overtime requires "
                "HR Manager or System Manager authorization.",
                frappe.PermissionError,
            )

        salary_slip.set(reason_field, None)
        salary_slip.set(user_field, None)
        salary_slip.set(date_field, None)
        return

    if not all(
        salary_slip.meta.has_field(f)
        for f in (reason_field, user_field, date_field)
    ):
        frappe.throw(
            "Manual overtime authorization fields must be installed."
        )

    reason = (salary_slip.get(reason_field) or "").strip()

    if not reason:
        frappe.throw("Manual Overtime Reason is required.")

    previous = (
        frappe.get_doc("Salary Slip", salary_slip.name)
        if salary_slip.name
        and frappe.db.exists("Salary Slip", salary_slip.name)
        else None
    )

    if (
        previous
        and previous.docstatus == 0
        and not previous.get("custom_mauritius_overtime_request_names")
        and previous.get(user_field)
        and previous.get(date_field)
        and previous.employee == salary_slip.employee
        and previous.company == salary_slip.company
        and getdate(previous.start_date) == getdate(salary_slip.start_date)
        and getdate(previous.end_date) == getdate(salary_slip.end_date)
        and tuple(flt(previous.get(f)) for f in fields) == hours
        and (previous.get(reason_field) or "").strip() == reason
    ):
        salary_slip.set(user_field, previous.get(user_field))
        salary_slip.set(date_field, previous.get(date_field))
        return

    if (
        frappe.session.user != "Administrator"
        and not set(frappe.get_roles()).intersection(
            {"HR Manager", "System Manager"}
        )
    ):
        frappe.throw(
            "Manual overtime requires HR Manager or System Manager authorization.",
            frappe.PermissionError,
        )

    from frappe.utils import now_datetime

    salary_slip.set(reason_field, reason)
    salary_slip.set(user_field, frappe.session.user)
    salary_slip.set(date_field, now_datetime())


def validate_outstanding_overtime(salary_slip):
    """Prevent silent omission of earlier unpaid overtime."""

    outstanding = get_outstanding_mauritius_overtime(
        salary_slip
    )

    if not outstanding:
        return

    details = ", ".join(
        "{0} ({1}: {2})".format(
            row.name,
            row.overtime_date,
            row.review_status,
        )
        for row in outstanding
    )

    frappe.throw(
        "Outstanding overtime from an earlier payroll "
        "period requires review before submission: "
        + details
    )


def load_approved_overtime_requests(salary_slip):
    """
    Aggregate approved Mauritius Overtime Requests into the existing
    Salary Slip overtime hour fields.

    Manual Salary Slip overtime entry remains available when there are
    no approved requests for the period.
    """

    if salary_slip.docstatus == 1:
        validate_outstanding_overtime(salary_slip)

    snapshot_names = [
        value.strip()
        for value in (
            salary_slip.get(
                "custom_mauritius_overtime_request_names"
            )
            or ""
        ).splitlines()
        if value.strip()
    ]

    # During submission, the draft snapshot becomes authoritative.
    # Do not silently rebuild or clear it if an approval changed after
    # the Salary Slip was calculated.
    if salary_slip.docstatus == 1 and snapshot_names:
        requests = frappe.get_all(
            "Mauritius Overtime Request",
            filters={
                "name": ["in", snapshot_names],
                "employee": salary_slip.employee,
                "company": salary_slip.company,
                "status": "Approved",
                "overtime_date": [
                    "between",
                    [
                        getdate(salary_slip.start_date),
                        getdate(salary_slip.end_date),
                    ],
                ],
            },
            fields=[
                "name",
                "overtime_date",
                "approved_hours",
                "approved_weekday_hours",
                "approved_public_holiday_normal_hours",
                "approved_public_holiday_overtime_hours",
            ],
            order_by="overtime_date asc, name asc",
        )

        valid_names = {
            row.name
            for row in requests
        }

        missing_requests = sorted(
            set(snapshot_names) - valid_names
        )

        if missing_requests:
            frappe.throw(
                _(
                    "Salary Slip cannot be submitted because the "
                    "following Overtime Requests are no longer "
                    "Approved or no longer match this payroll period: "
                    "{0}"
                ).format(
                    ", ".join(missing_requests)
                )
            )

    else:
        requests = get_approved_overtime_requests(
            salary_slip
        )

    if not requests:

        if snapshot_names:
            frappe.throw(
                "Previously linked overtime requests are no longer available. "
                "Review the Salary Slip before recalculating."
            )

        authorize_manual_overtime(salary_slip)

        salary_slip._mauritius_overtime_request_names = []
        salary_slip.custom_mauritius_overtime_request_names = ""
        return {
            "request_count": 0,
            "weekday_hours": flt(
                salary_slip.get(
                    "custom_mauritius_overtime_weekday_hours"
                )
                or 0
            ),
            "public_holiday_normal_hours": flt(
                salary_slip.get(
                    "custom_mauritius_overtime_public_holiday_normal_hours"
                )
                or 0
            ),
            "public_holiday_overtime_hours": flt(
                salary_slip.get(
                    "custom_mauritius_overtime_public_holiday_overtime_hours"
                )
                or 0
            ),
        }

    if salary_slip.get("custom_mauritius_manual_overtime_reason"):
        frappe.throw(
            "Manual overtime cannot be combined with approved Overtime Requests."
        )

    salary_slip.custom_mauritius_overtime_authorized_by = None
    salary_slip.custom_mauritius_overtime_authorized_on = None

    weekday_hours = sum(
        flt(row.approved_weekday_hours or 0)
        for row in requests
    )

    public_holiday_normal_hours = sum(
        flt(
            row.approved_public_holiday_normal_hours
            or 0
        )
        for row in requests
    )

    public_holiday_overtime_hours = sum(
        flt(
            row.approved_public_holiday_overtime_hours
            or 0
        )
        for row in requests
    )

    salary_slip.custom_mauritius_overtime_weekday_hours = flt(
        weekday_hours,
        2,
    )

    salary_slip.custom_mauritius_overtime_public_holiday_normal_hours = flt(
        public_holiday_normal_hours,
        2,
    )

    salary_slip.custom_mauritius_overtime_public_holiday_overtime_hours = flt(
        public_holiday_overtime_hours,
        2,
    )

    salary_slip._mauritius_overtime_request_names = [
        row.name
        for row in requests
    ]

    salary_slip.custom_mauritius_overtime_request_names = (
        "\n".join(
            salary_slip._mauritius_overtime_request_names
        )
    )

    return {
        "request_count": len(requests),
        "weekday_hours": flt(weekday_hours, 2),
        "public_holiday_normal_hours": flt(
            public_holiday_normal_hours,
            2,
        ),
        "public_holiday_overtime_hours": flt(
            public_holiday_overtime_hours,
            2,
        ),
        "requests": [
            row.name
            for row in requests
        ],
    }


def process_mauritius_overtime_requests(
    salary_slip,
    method=None,
):
    """
    Mark approved Overtime Requests included in a submitted Salary Slip
    as Processed and link them to that Salary Slip.
    """

    if not salary_slip.name:
        return

    request_names = [
        value.strip()
        for value in (
            salary_slip.get(
                "custom_mauritius_overtime_request_names"
            )
            or ""
        ).splitlines()
        if value.strip()
    ]

    if not request_names:
        return

    if len(request_names) != len(set(request_names)):
        frappe.throw(
            _("Duplicate overtime request references are not allowed.")
        )

    placeholders = ", ".join(["%s"] * len(request_names))

    rows = frappe.db.sql(
        f"""
        SELECT name
        FROM `tabMauritius Overtime Request`
        WHERE name IN ({placeholders})
          AND employee = %s
          AND company = %s
          AND status = 'Approved'
          AND overtime_date BETWEEN %s AND %s
        ORDER BY name
        FOR UPDATE
        """,
        tuple(sorted(request_names)) + (
            salary_slip.employee,
            salary_slip.company,
            getdate(salary_slip.start_date),
            getdate(salary_slip.end_date),
        ),
    )

    requests = [row[0] for row in rows]

    missing_requests = sorted(
        set(request_names) - set(requests)
    )

    if missing_requests:
        frappe.throw(
            _(
                "Salary Slip cannot be submitted because the "
                "following Overtime Requests are no longer "
                "Approved or no longer match this payroll period: "
                "{0}"
            ).format(
                ", ".join(missing_requests)
            )
        )

    if not requests:
        return

    from frappe.utils import now_datetime

    processed_on = now_datetime()

    for request_name in requests:
        frappe.db.set_value(
            "Mauritius Overtime Request",
            request_name,
            {
                "status": "Processed",
                "salary_slip": salary_slip.name,
                "processed_on": processed_on,
            },
            update_modified=True,
        )


def release_mauritius_overtime_requests(
    salary_slip,
    method=None,
):
    """
    Release Overtime Requests when their Salary Slip is cancelled.
    """

    requests = frappe.get_all(
        "Mauritius Overtime Request",
        filters={
            "salary_slip": salary_slip.name,
            "status": "Processed",
        },
        pluck="name",
    )

    for request_name in requests:
        frappe.db.set_value(
            "Mauritius Overtime Request",
            request_name,
            {
                "status": "Approved",
                "salary_slip": None,
                "processed_on": None,
            },
            update_modified=True,
        )


def get_mauritius_overtime_assignment(salary_slip):

    from mauritius_payroll.payroll.assignment_resolver import (
        resolve_current_assignment,
    )

    assignment = resolve_current_assignment(salary_slip)

    if not assignment:

        frappe.throw(
            "A submitted Salary Structure Assignment "
            "is required for Mauritius overtime."
        )

    return assignment


def get_mauritius_overtime_rate(salary_slip):

    assignment = get_mauritius_overtime_assignment(
        salary_slip
    )

    monthly_basic = flt(assignment.base)

    if monthly_basic <= 0:
        frappe.throw(
            "Monthly Basic Salary must be greater than zero "
            "to calculate Mauritius overtime."
        )

    category = (
        assignment.custom_mauritius_overtime_category
        or "General"
    ).strip()

    rules = get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    if category == "General":
        divisor = flt(
            rules.overtime_general_hourly_divisor
        )
    elif category == "Garde Malade":
        divisor = flt(
            rules.overtime_garde_malade_hourly_divisor
        )
    else:
        frappe.throw(
            f"Unsupported Mauritius Overtime Category: {category}"
        )

    if divisor <= 0:
        frappe.throw(
            "Mauritius overtime hourly divisor must be "
            "greater than zero."
        )

    weekday_multiplier = flt(
        rules.overtime_weekday_multiplier
    )
    public_holiday_normal_multiplier = flt(
        rules.overtime_public_holiday_normal_multiplier
    )
    public_holiday_overtime_multiplier = flt(
        rules.overtime_public_holiday_overtime_multiplier
    )

    hourly_rate = monthly_basic / divisor

    precision = (
        frappe.get_precision(
            "Salary Detail",
            "amount",
        )
        or 2
    )

    return {
        "category": category,
        "divisor": divisor,
        "hourly_rate": hourly_rate,
        "weekday_multiplier": weekday_multiplier,
        "public_holiday_normal_multiplier": public_holiday_normal_multiplier,
        "public_holiday_overtime_multiplier": public_holiday_overtime_multiplier,
        "precision": precision,
    }


def get_mauritius_overtime_work_rate(
    employee, company, work_date
):
    work_date = getdate(work_date)

    context = frappe._dict({
        "employee": employee,
        "company": company,
        "start_date": work_date,
        "end_date": work_date,
    })

    return get_mauritius_overtime_rate(context)


def apply_mauritius_overtime(salary_slip):
    """
    Calculate Mauritius statutory overtime from hours entered
    on the Salary Slip.

    General full-time worker:
        hourly rate = monthly basic / configured general divisor

    Garde Malade:
        hourly rate = monthly basic / configured garde malade divisor

    The configured statutory multipliers are then applied to:
    - weekday overtime;
    - public holiday normal hours; and
    - public holiday overtime hours.
    """

    weekday_hours = flt(
        salary_slip.get(
            "custom_mauritius_overtime_weekday_hours"
        )
        or 0
    )
    public_holiday_normal_hours = flt(
        salary_slip.get(
            "custom_mauritius_overtime_public_holiday_normal_hours"
        )
        or 0
    )
    public_holiday_overtime_hours = flt(
        salary_slip.get(
            "custom_mauritius_overtime_public_holiday_overtime_hours"
        )
        or 0
    )

    hours = [
        weekday_hours,
        public_holiday_normal_hours,
        public_holiday_overtime_hours,
    ]

    if any(value < 0 for value in hours):
        frappe.throw(
            "Mauritius overtime hours cannot be negative."
        )

    total_hours = sum(hours)

    # Reset all calculated snapshot fields first.
    salary_slip.custom_mauritius_overtime_category = ""
    salary_slip.custom_mauritius_overtime_divisor = 0
    salary_slip.custom_mauritius_overtime_hourly_rate = 0
    salary_slip.custom_mauritius_overtime_weekday_amount = 0
    salary_slip.custom_mauritius_overtime_public_holiday_normal_amount = 0
    salary_slip.custom_mauritius_overtime_public_holiday_overtime_amount = 0
    salary_slip.custom_mauritius_overtime_total = 0

    if total_hours <= 0:
        add_mauritius_csg_component(
            salary_slip,
            "Overtime",
            0,
            "earnings",
        )

        return {
            "category": "",
            "divisor": 0,
            "hourly_rate": 0,
            "weekday_amount": 0,
            "public_holiday_normal_amount": 0,
            "public_holiday_overtime_amount": 0,
            "total": 0,
        }

    rate = get_mauritius_overtime_rate(salary_slip)

    category = rate["category"]
    divisor = rate["divisor"]
    hourly_rate = rate["hourly_rate"]
    weekday_multiplier = rate["weekday_multiplier"]
    public_holiday_normal_multiplier = rate["public_holiday_normal_multiplier"]
    public_holiday_overtime_multiplier = rate["public_holiday_overtime_multiplier"]
    precision = rate["precision"]

    weekday_amount = flt(
        weekday_hours
        * hourly_rate
        * weekday_multiplier,
        precision,
    )

    public_holiday_normal_amount = flt(
        public_holiday_normal_hours
        * hourly_rate
        * public_holiday_normal_multiplier,
        precision,
    )

    public_holiday_overtime_amount = flt(
        public_holiday_overtime_hours
        * hourly_rate
        * public_holiday_overtime_multiplier,
        precision,
    )

    overtime_total = flt(
        weekday_amount
        + public_holiday_normal_amount
        + public_holiday_overtime_amount,
        precision,
    )

    salary_slip.custom_mauritius_overtime_category = (
        category
    )
    salary_slip.custom_mauritius_overtime_divisor = (
        divisor
    )
    salary_slip.custom_mauritius_overtime_hourly_rate = (
        hourly_rate
    )
    salary_slip.custom_mauritius_overtime_weekday_amount = (
        weekday_amount
    )
    salary_slip.custom_mauritius_overtime_public_holiday_normal_amount = (
        public_holiday_normal_amount
    )
    salary_slip.custom_mauritius_overtime_public_holiday_overtime_amount = (
        public_holiday_overtime_amount
    )
    salary_slip.custom_mauritius_overtime_total = (
        overtime_total
    )

    # Update/create the single statutory Overtime earning.
    add_mauritius_csg_component(
        salary_slip,
        "Overtime",
        overtime_total,
        "earnings",
    )

    return {
        "category": category,
        "divisor": divisor,
        "hourly_rate": hourly_rate,
        "weekday_amount": weekday_amount,
        "public_holiday_normal_amount": (
            public_holiday_normal_amount
        ),
        "public_holiday_overtime_amount": (
            public_holiday_overtime_amount
        ),
        "total": overtime_total,
    }


def get_mauritius_bus_fare_employee_settings(salary_slip):
    """
    Return the employee's Mauritius transport method and configured
    monthly Bus / Public Transport Fare.
    """

    values = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        [
            "custom_mauritius_transport_method",
            "custom_mauritius_monthly_bus_fare",
        ],
        as_dict=True,
    )

    if not values:
        return frappe._dict({
            "transport_method": "",
            "monthly_bus_fare": 0.0,
        })

    return frappe._dict({
        "transport_method": (
            values.custom_mauritius_transport_method or ""
        ),
        "monthly_bus_fare": flt(
            values.custom_mauritius_monthly_bus_fare or 0
        ),
    })


def apply_mauritius_bus_fare(salary_slip):
    """
    Populate the recurring Bus Fare earning from the Employee master.

    The Bus Fare earning is used only when the employee's Mauritius
    Transport Method is Bus / Public Transport. For all other transport
    methods the recurring Bus Fare earning is removed/reset to zero.
    """

    settings = get_mauritius_bus_fare_employee_settings(
        salary_slip
    )

    amount = 0.0

    if settings.transport_method == "Bus / Public Transport":
        amount = flt(settings.monthly_bus_fare)

        if amount < 0:
            frappe.throw(
                "Monthly Bus / Public Transport Fare cannot be negative."
            )

    add_mauritius_csg_component(
        salary_slip,
        "Bus Fare",
        amount,
        "earnings",
    )

    return amount


def get_mauritius_bus_fare_total(salary_slip):
    """
    Return current Salary Slip earnings configured for the Mauritius
    Bus / Public Transport Fare treatment.
    """

    total = 0.0

    for row in salary_slip.get("earnings", []):
        if not row.is_tax_applicable:
            continue

        treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_transport_treatment",
        )

        if treatment == "Bus / Public Transport Fare":
            total += flt(row.amount)

    return total


def get_mauritius_transport_allowance_total(salary_slip):
    """
    Return current Salary Slip earnings configured for the
    Mauritius private-car transport allowance treatment.
    """

    total = 0.0

    for row in salary_slip.get("earnings", []):
        if not row.is_tax_applicable:
            continue

        treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_transport_treatment",
        )

        if treatment == "Private Car Transport Allowance":
            total += flt(row.amount)

    return total


def get_mauritius_transport_assignment(salary_slip):

    from mauritius_payroll.payroll.assignment_resolver import (
        resolve_current_assignment,
    )

    assignment = resolve_current_assignment(salary_slip)

    if not assignment:

        frappe.throw(
            "A submitted Salary Structure Assignment "
            "is required for Mauritius transport."
        )

    return assignment


def apply_mauritius_transport_allowance(salary_slip):
    """
    Calculate and snapshot Mauritius private-car transport allowance
    treatment on the Salary Slip.

    Exempt amount is the lesser of:
    - actual eligible transport allowance paid;
    - configured percentage of monthly basic salary; and
    - configured maximum exemption.
    """

    private_car_transport = (
        get_mauritius_transport_allowance_total(
            salary_slip
        )
    )
    bus_fare = get_mauritius_bus_fare_total(
        salary_slip
    )

    if private_car_transport < 0 or bus_fare < 0:
        frappe.throw(
            "Negative transport earnings require manual review."
        )

    if private_car_transport > 0 and bus_fare > 0:
        frappe.throw(
            "Both Bus Fare and Private Car Transport Allowance "
            "are present on this Salary Slip. Review the employee's "
            "transport arrangement before processing payroll."
        )

    total_transport = private_car_transport + bus_fare

    salary_slip.custom_mauritius_transport_allowance_total = (
        total_transport
    )

    # Bus / Public Transport Fare is exempt in full. Private-car
    # allowance remains subject to its separate statutory cap below.
    salary_slip.custom_mauritius_transport_exempt_amount = (
        bus_fare
    )
    salary_slip.custom_mauritius_transport_taxable_amount = (
        private_car_transport
    )

    if private_car_transport <= 0:
        return {
            "total": total_transport,
            "exempt": bus_fare,
            "taxable": 0.0,
        }

    assignment = get_mauritius_transport_assignment(salary_slip)

    if not assignment.custom_mauritius_private_car_transport_eligible:
        return {
            "total": total_transport,
            "exempt": bus_fare,
            "taxable": private_car_transport,
        }

    registration = (
        assignment.custom_mauritius_private_car_registration or ""
    ).strip()

    if not registration:
        frappe.throw(
            "Private Car Registration is required when the employee "
            "is marked eligible for the Mauritius private-car "
            "transport exemption."
        )

    rules = get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    basic_percent = (
        flt(rules.transport_private_car_basic_percent) / 100
    )
    maximum_exemption = flt(
        rules.transport_private_car_max_exemption
    )
    monthly_basic = flt(assignment.base)

    exempt_amount = min(
        private_car_transport,
        monthly_basic * basic_percent,
        maximum_exemption,
    )

    precision = (
        frappe.get_precision(
            "Salary Slip",
            "custom_mauritius_transport_exempt_amount",
        )
        or 2
    )

    private_car_exempt_amount = flt(
        exempt_amount,
        precision,
    )
    private_car_taxable_amount = flt(
        max(
            0,
            private_car_transport
            - private_car_exempt_amount,
        ),
        precision,
    )

    total_exempt_amount = flt(
        bus_fare + private_car_exempt_amount,
        precision,
    )
    total_taxable_amount = flt(
        private_car_taxable_amount,
        precision,
    )

    salary_slip.custom_mauritius_transport_exempt_amount = (
        total_exempt_amount
    )
    salary_slip.custom_mauritius_transport_taxable_amount = (
        total_taxable_amount
    )

    return {
        "total": total_transport,
        "exempt": total_exempt_amount,
        "taxable": total_taxable_amount,
    }


def get_previous_mauritius_transport_exempt_amount(salary_slip):
    """
    Return transport exemption already snapshotted on previous
    submitted Salary Slips in the same payroll period.
    """

    start_date = getdate(salary_slip.start_date)

    if start_date.month == 7:
        return 0.0

    period_start = getdate(
        salary_slip.payroll_period.start_date
    )
    previous_period_end = add_days(start_date, -1)

    previous_slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "docstatus": 1,
            "start_date": [">=", period_start],
            "end_date": ["<=", previous_period_end],
        },
        fields=[
            "custom_mauritius_transport_exempt_amount",
        ],
    )

    return sum(
        flt(
            row.custom_mauritius_transport_exempt_amount
            or 0
        )
        for row in previous_slips
    )


def get_current_mauritius_fsc_taxable_emoluments(salary_slip):
    """
    Split current taxable earnings between normal emoluments
    and prescribed EOY bonus for Mauritius FSC processing.
    """

    normal_taxable = 0.0
    prescribed_eoy_bonus = 0.0

    for row in salary_slip.get("earnings", []):
        if not row.is_tax_applicable:
            continue

        treatment = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            "custom_mauritius_csg_treatment",
        )

        if treatment == "Prescribed EOY Bonus":
            prescribed_eoy_bonus += flt(row.amount)
        else:
            normal_taxable += flt(row.amount)

    exempt_transport = flt(
        salary_slip.get(
            "custom_mauritius_transport_exempt_amount"
        )
        or 0
    )

    normal_taxable = max(
        0,
        normal_taxable - exempt_transport,
    )

    return {
        "normal_taxable": normal_taxable,
        "prescribed_eoy_bonus": prescribed_eoy_bonus,
        "total_taxable": normal_taxable + prescribed_eoy_bonus,
    }



def get_previous_mauritius_fsc(salary_slip):
    """
    Return FSC previously deducted by the current employer.

    Include submitted same-company Salary Slips and
    same-employer Payroll Opening only.

    Former-employer FSC is reference only.
    """

    from mauritius_payroll.payroll.paye_history import (
        get_previous_current_employer_paye,
    )

    same_employer = get_same_employer_payroll_opening(
        salary_slip
    )

    return (
        get_previous_current_employer_paye(
            salary_slip,
            "Fair Share Contribution",
        )
        + flt(same_employer.fsc)
    )

def calculate_mauritius_fsc_deduction(
    cumulative_chargeable_income,
    threshold,
    previous_fsc=0,
    fsc_rate_percent=None,
):
    """
    Calculate current-period Mauritius Fair Share Contribution.

    FSC is the configured statutory percentage of cumulative
    chargeable income above the applicable cumulative FSC threshold,
    less FSC already withheld.
    """

    if fsc_rate_percent is None:
        frappe.throw("Mauritius FSC rate is required for the calculation.")

    fsc_rate = flt(fsc_rate_percent) / 100

    cumulative_liability = math.floor(
        max(
            0,
            (flt(cumulative_chargeable_income) - flt(threshold)) * fsc_rate,
        )
    )

    return max(
        0,
        cumulative_liability - math.floor(flt(previous_fsc)),
    )


def get_mauritius_fsc_period_number(value):
    """
    Return the statutory FSC period for a normal payroll month.

    The prescribed EOY bonus is separate period 6.
    December regular emoluments are always period 7.
    """

    month = getdate(value).month

    periods = {
        7: 1,
        8: 2,
        9: 3,
        10: 4,
        11: 5,
        12: 7,
        1: 8,
        2: 9,
        3: 10,
        4: 11,
        5: 12,
        6: 13,
    }

    return periods.get(month)


def calculate_mauritius_fsc_for_salary_slip(salary_slip):
    """
    Calculate current Mauritius FSC withholding for a Salary Slip.

    Normal periods are calculated cumulatively.

    Where a December Salary Slip contains the prescribed EOY bonus,
    FSC is calculated in two statutory stages:
    period 6 - prescribed EOY bonus
    period 7 - December regular emoluments
    """

    # Finance Act 2026, section 7(b):
    # Individual FSC applies only to income year 2025-2026.
    fsc_date = getdate(salary_slip.start_date)

    if not (
        getdate("2025-07-01")
        <= fsc_date
        < getdate("2026-07-01")
    ):
        return 0.0

    applicable_rules = get_mauritius_statutory_rule_set(
        fsc_date
    )

    if not flt(applicable_rules.fsc_rate):
        return 0.0


    split = get_current_mauritius_fsc_taxable_emoluments(
        salary_slip
    )

    previous_taxable = get_previous_taxable_emoluments(
        salary_slip,
        include_previous_employer=False,
    )

    previous_fsc = get_previous_mauritius_fsc(
        salary_slip
    )

    start_date = getdate(salary_slip.start_date)

    rules = get_mauritius_statutory_rule_set(start_date)
    fsc_rate_percent = flt(rules.fsc_rate)

    normal_taxable = flt(split["normal_taxable"])
    prescribed_bonus = flt(split["prescribed_eoy_bonus"])
    total_taxable = flt(split["total_taxable"])

    # December containing the prescribed EOY bonus must preserve
    # the statutory bonus period before the December period.
    if start_date.month == 12 and prescribed_bonus > 0:
        bonus_cumulative_taxable = (
            previous_taxable
            + prescribed_bonus
        )

        bonus_cumulative_edf = get_cumulative_edf_relief(
            salary_slip,
            6,
        )

        bonus_chargeable = max(
            0,
            bonus_cumulative_taxable - bonus_cumulative_edf,
        )

        bonus_fsc = calculate_mauritius_fsc_deduction(
            bonus_chargeable,
            get_mauritius_fsc_threshold_for_period(start_date, 6),
            previous_fsc,
            fsc_rate_percent=fsc_rate_percent,
        )

        fsc_after_bonus = previous_fsc + bonus_fsc

        december_cumulative_taxable = (
            previous_taxable
            + prescribed_bonus
            + normal_taxable
        )

        december_cumulative_edf = get_cumulative_edf_relief(
            salary_slip,
            7,
        )

        december_chargeable = max(
            0,
            december_cumulative_taxable
            - december_cumulative_edf,
        )

        december_fsc = calculate_mauritius_fsc_deduction(
            december_chargeable,
            get_mauritius_fsc_threshold_for_period(start_date, 7),
            fsc_after_bonus,
            fsc_rate_percent=fsc_rate_percent,
        )

        return bonus_fsc + december_fsc

    period_number = get_mauritius_fsc_period_number(
        start_date
    )

    if not period_number:
        return 0.0

    cumulative_taxable = (
        previous_taxable
        + total_taxable
    )

    cumulative_edf = get_cumulative_edf_relief(
        salary_slip,
        period_number,
    )

    cumulative_chargeable = max(
        0,
        cumulative_taxable - cumulative_edf,
    )

    return calculate_mauritius_fsc_deduction(
        cumulative_chargeable,
        get_mauritius_fsc_threshold_for_period(
            start_date,
            period_number,
        ),
        previous_fsc,
        fsc_rate_percent=fsc_rate_percent,
    )


def get_mauritius_fsc_threshold_for_period(value, period_number):
    """
    Return the configured cumulative Mauritius FSC threshold
    for statutory periods 1 through 13.
    """

    return get_configured_mauritius_fsc_threshold(
        value,
        period_number,
    )


def get_mauritius_fsc_threshold(value, prescribed_eoy_bonus=False):
    """
    Return the configured cumulative Mauritius FSC income threshold.

    Prescribed EOY bonus uses statutory period 6.
    Normal December remuneration uses statutory period 7.
    """

    if prescribed_eoy_bonus:
        period_number = 6
    else:
        period_number = get_mauritius_fsc_period_number(value)

    if not period_number:
        return None

    return get_configured_mauritius_fsc_threshold(
        value,
        period_number,
    )


def get_previous_paye_prescribed_bonus(salary_slip):
    """
    Retrieve prescribed EOY bonus within the PAYE income year.

    PAYE: July to June.
    CSG bonus history retains its separate calendar-year logic.
    """

    from mauritius_payroll.payroll.paye_payment_history import (
        get_income_year_bounds,
    )

    from mauritius_payroll.payroll.payroll_opening import (
        get_payroll_opening_rows,
    )

    start_date = getdate(salary_slip.start_date)

    year_start, year_end = get_income_year_bounds(
        start_date
    )

    if start_date == year_start:
        return 0.0

    previous_slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "start_date": [
                "between",
                [year_start, add_days(start_date, -1)],
            ],
        },
        fields=["name", "start_date"],
    )

    live_months = {
        getdate(row.start_date).replace(day=1)
        for row in previous_slips
    }

    total = 0.0
    opening_months = set()

    opening_rows = get_payroll_opening_rows(
        salary_slip.employee,
        salary_slip.company,
    )

    for row in opening_rows:

        month = getdate(row.get("payroll_month")).replace(day=1)

        if not year_start <= month < start_date:
            continue

        if month in opening_months:
            frappe.throw(
                "Duplicate Payroll Opening month in PAYE history."
            )

        if month in live_months:
            frappe.throw(
                "Payroll Opening overlaps submitted payroll "
                "in PAYE bonus history."
            )

        opening_months.add(month)

        total += flt(
            row.get("prescribed_eoy_bonus_paid")
        )

    if previous_slips:

        from mauritius_payroll.payroll.eoy_classification import get_historical_prescribed_bonus_amount

        for previous in previous_slips:
            slip = frappe.get_doc(
                "Salary Slip",
                previous.name,
            )

            total += flt(
                get_historical_prescribed_bonus_amount(slip)
            )

    return total


def get_mauritius_document_paye_period(salary_slip):
    """
    Resolve the regular PAYE period using the prescribed
    bonus included in this slip and recorded prior payroll.

    Development site only pending final statutory validation.
    """

    if (
        frappe.local.site != "payroll-final-test.local"
        or not frappe.conf.get(
            "mauritius_dynamic_paye_period_enabled", 0
        )
    ):

        period_number = get_mauritius_period_number(
            salary_slip.start_date
        )

        if (
            getdate(salary_slip.start_date).month == 12
            and get_mauritius_csg_base(
                salary_slip,
                "Prescribed EOY Bonus",
            ) > 0
        ):
            period_number = 7

        return period_number

    from mauritius_payroll.payroll.paye_periods import (
        calculate_regular_paye_period_context,
    )

    current_bonus = get_mauritius_csg_base(
        salary_slip,
        "Prescribed EOY Bonus",
    )

    previous_bonus = get_previous_paye_prescribed_bonus(
        salary_slip
    )

    context = calculate_regular_paye_period_context(
        salary_slip.start_date,
        current_prescribed_bonus=current_bonus,
        previous_prescribed_bonus=previous_bonus,
    )

    return context["income_year_period"]


def get_mauritius_period_number(value):
    """
    Return the cumulative Mauritius monthly PAYE period number.

    December salary together with the prescribed EOY bonus
    brings the cumulative PAYE period number to 7.
    """

    month = getdate(value).month

    period_number_by_month = {
        7: 1,
        8: 2,
        9: 3,
        10: 4,
        11: 5,
        12: 6,
        1: 8,
        2: 9,
        3: 10,
        4: 11,
        5: 12,
        6: 13,
    }

    return period_number_by_month.get(month)


def get_mauritius_edf_start_period(value):
    """
    Return the first Mauritius PAYE period affected by
    an EDF effective date.

    December starts at period 6 because December salary
    is one PAYE period and the prescribed EOY bonus is
    the additional period 7.
    """

    month = getdate(value).month

    start_period_by_month = {
        7: 1,
        8: 2,
        9: 3,
        10: 4,
        11: 5,
        12: 6,
        1: 8,
        2: 9,
        3: 10,
        4: 11,
        5: 12,
        6: 13,
    }

    return start_period_by_month.get(month)


def get_effective_mauritius_edf(salary_slip):
    """
    Return the EDF applicable to the Salary Slip period.

    A submitted EDF with zero relief remains a valid EDF.
    Preserve earlier declarations in an amendment chain.
    """

    payroll_period = salary_slip.payroll_period

    if not payroll_period:
        return None

    if isinstance(payroll_period, str):
        payroll_period = frappe.get_doc(
            "Payroll Period",
            payroll_period,
        )

        # Keep the resolved Payroll Period local.

    period_start = getdate(payroll_period.start_date)
    period_end = getdate(payroll_period.end_date)

    slip_end = getdate(salary_slip.end_date)

    applicable = None

    for declaration in get_edf_declaration_history(
        salary_slip
    ):
        effective_date = getdate(
            declaration.custom_mauritius_edf_effective_from
            or period_start
        )

        if not period_start <= effective_date <= period_end:
            frappe.throw(
                "EDF effective date is outside its Payroll Period."
            )

        if effective_date <= slip_end:
            applicable = declaration

    return applicable


def has_submitted_mauritius_edf(salary_slip):
    """
    Return True when an EDF is effective for this Salary Slip.
    """

    if get_effective_mauritius_edf(
        salary_slip
    ) is not None:
        return True

    from mauritius_payroll.payroll.edf_carry_forward import (
        get_edf_carry_forward_source,
    )

    return (
        get_edf_carry_forward_source(salary_slip)
        is not None
    )


def calculate_mauritius_no_edf_paye(
    salary_slip,
    current_taxable_emoluments,
    rules,
    previous_month_taxable=0,
    previous_month_paye=0,
    calculation_date=None,
    return_details=False,
):
    """
    Calculate no-EDF PAYE using applicable Employee
    authorisation and the shared withholding engine.
    """

    from mauritius_payroll.payroll.paye_no_edf import (
        calculate_no_edf_payment,
    )

    from mauritius_payroll.payroll.paye_payment_history import (
        as_amount,
    )

    from mauritius_payroll.payroll.paye_employee_authorisation import (
        STANDARD_EMPLOYEE,
    )

    from mauritius_payroll.payroll.paye_authorisation_resolver import (
        resolve_applicable_paye_authorisation,
    )

    date_basis = (
        "Explicit Calculation Date"
        if calculation_date
        else (
            "Salary Slip Posting Date"
            if salary_slip.posting_date
            else "Salary Slip End Date"
        )
    )

    calculation_date = (
        calculation_date
        or salary_slip.posting_date
        or salary_slip.end_date
    )

    if not calculation_date:
        frappe.throw(
            "PAYE calculation date is required."
        )

    threshold = as_amount(
        rules.paye_no_edf_monthly_threshold
    )

    monthly_taxable = (
        as_amount(current_taxable_emoluments)
        + as_amount(previous_month_taxable)
    )

    # Future projections contain recurring earnings only.
    # Never subtract the current slip's bonus from them.
    is_projection = (
        getdate(calculation_date)
        > getdate(
            salary_slip.posting_date
            or salary_slip.end_date
        )
    )

    prescribed_bonus = as_amount(0)

    if not is_projection:
        for row in salary_slip.get("earnings", []):
            if not row.is_tax_applicable:
                continue

            treatment = frappe.get_cached_value(
                "Salary Component",
                row.salary_component,
                "custom_mauritius_csg_treatment",
            )

            if treatment == "Prescribed EOY Bonus":
                prescribed_bonus += as_amount(row.amount)

    if (
        prescribed_bonus < 0
        or prescribed_bonus > as_amount(
            current_taxable_emoluments
        )
    ):
        frappe.throw(
            "Invalid prescribed bonus PAYE breakdown."
        )

    authorisation = resolve_applicable_paye_authorisation(
        employee=salary_slip.employee,
        company=salary_slip.company,
        payment_date=calculation_date,
        monthly_taxable=(
            monthly_taxable - prescribed_bonus
        ),
        threshold=threshold,
        edf_present=False,
    )

    from mauritius_payroll.payroll.director_remuneration import (
        get_director_remuneration_context,
        validate_director_fee_recognition,
    )

    director_context = get_director_remuneration_context(
        salary_slip
    )

    if (
        authorisation["remuneration_type"]
        != director_context["remuneration_type"]
    ):

        frappe.throw(
            "PAYE remuneration classification mismatch."
        )

    if prescribed_bonus and director_context["is_director"]:
        frappe.throw(
            "Director prescribed bonus PAYE requires "
            "manual review."
        )

    recognition = validate_director_fee_recognition(
        salary_slip,
        director_context,
    )

    is_future_estimate = (
        getdate(calculation_date)
        > getdate(
            salary_slip.posting_date
            or salary_slip.end_date
        )
    )

    if (
        is_future_estimate
        and director_context["is_director"]
    ):

        recognition = {
            "recognition_required": (
                director_context["director_fees"] > 0
            ),
            "recognition_date": None,
            "recognition_confirmed": False,
            "already_accrued": None,
            "estimated": True,
            "projected_calculation_date": str(
                getdate(calculation_date)
            ),
        }

    try:

        result = calculate_no_edf_payment(
            current_taxable=current_taxable_emoluments or 0,
            previous_month_taxable=previous_month_taxable,
            previous_month_paye=previous_month_paye,
            threshold=threshold,
            default_rate=rules.paye_no_edf_default_rate,
            election_rate=authorisation["rate"],
            fees_only=director_context["fees_only"],
            prescribed_bonus=prescribed_bonus,
        )

    except ValueError as error:

        frappe.throw(str(error))

    if return_details:

        return {
            "calculation_date": str(getdate(calculation_date)),
            "date_basis": date_basis,
            "actual_payment_date_verified": False,
            "rule_set": rules.name,
            "threshold": float(result["threshold"]),
            "default_rate": float(rules.paye_no_edf_default_rate),
            "applied_rate": float(result["rate"]),
            "prescribed_bonus": float(
                result["prescribed_bonus"]
            ),
            "regular_taxable": float(
                result["regular_taxable"]
            ),
            "prescribed_bonus_exempt_from_withholding": (
                result["prescribed_bonus_exempt_from_withholding"]
            ),
            "current_taxable": float(result["current_taxable"]),
            "previous_month_taxable": float(
                result["previous_month_taxable"]
            ),
            "cumulative_month_taxable": float(
                result["cumulative_month_taxable"]
            ),
            "previous_month_paye": float(
                result["previous_month_paye"]
            ),
            "current_paye": float(result["current_paye"]),
            "rounding_method": "Whole Rupee Floor",
            "authorisation": authorisation,
            **(
                {
                    "director_remuneration": director_context,
                    "director_recognition": recognition,
                }
                if director_context["is_director"]
                else {}
            ),
        }

    return float(result["current_paye"])


def get_edf_declaration_history(salary_slip):
    """
    Return the submitted EDF and its validated amendment
    history, ordered from oldest to newest.
    """

    payroll_period = salary_slip.payroll_period

    if not payroll_period:
        return []

    # HRMS may supply a partial Payroll Period object.
    # Resolve the authoritative document before validating
    # its company and income-year identity.

    period_name = (
        payroll_period
        if isinstance(payroll_period, str)
        else payroll_period.name
    )

    payroll_period = frappe.get_doc(
        "Payroll Period",
        period_name,
    )

    if payroll_period.company != salary_slip.company:
        frappe.throw(
            "EDF Payroll Period company mismatch."
        )

    period_start = getdate(payroll_period.start_date)
    period_end = getdate(payroll_period.end_date)

    doctype = "Employee Tax Exemption Declaration"

    records = frappe.get_all(
        doctype,
        filters={
            "employee": salary_slip.employee,
            "payroll_period": payroll_period.name,
            "docstatus": 1,
        },
        fields=["name", "company"],
        limit_page_length=2,
    )

    if not records:

        if frappe.db.exists(
            doctype,
            {
                "employee": salary_slip.employee,
                "payroll_period": payroll_period.name,
                "docstatus": 2,
            },
        ):

            frappe.throw(
                "EDF cancellation or amendment is unresolved. "
                "Complete the EDF amendment workflow "
                "before processing payroll."
            )

        return []

    if len(records) != 1:
        frappe.throw(
            "Multiple submitted EDF declarations exist "
            "for the same employee and Payroll Period."
        )

    if records[0].company != salary_slip.company:
        frappe.throw("EDF declaration company mismatch.")

    history = []
    seen = set()

    declaration_name = records[0].name

    while declaration_name:

        if declaration_name in seen:
            frappe.throw(
                "Circular EDF amendment chain detected."
            )

        seen.add(declaration_name)

        declaration = frappe.db.get_value(
            doctype,
            declaration_name,
            [
                "name",
                "employee",
                "company",
                "payroll_period",
                "docstatus",
                "amended_from",
                "total_exemption_amount",
                "custom_mauritius_edf_effective_from",
            ],
            as_dict=True,
        )

        if not declaration:
            frappe.throw(
                "Missing EDF amendment predecessor: "
                + declaration_name
            )

        if (
            declaration.employee != salary_slip.employee
            or declaration.company != salary_slip.company
            or declaration.payroll_period
            != payroll_period.name
        ):
            frappe.throw(
                "EDF amendment identity mismatch: "
                + declaration.name
            )

        expected_status = 1 if not history else 2

        if declaration.docstatus != expected_status:
            frappe.throw(
                "Invalid EDF amendment document status: "
                + declaration.name
            )

        if not declaration.custom_mauritius_edf_effective_from:
            frappe.throw(
                "Missing EDF effective date: "
                + declaration.name
            )

        effective_date = getdate(
            declaration.custom_mauritius_edf_effective_from
        )

        if (
            not period_start <= effective_date <= period_end
            or effective_date.day != 1
        ):
            frappe.throw(
                "Invalid EDF effective date: "
                + declaration.name
            )

        if flt(declaration.total_exemption_amount) < 0:
            frappe.throw(
                "EDF annual relief cannot be negative."
            )

        if history:

            successor_date = getdate(
                history[-1]
                .custom_mauritius_edf_effective_from
            )

            if effective_date >= successor_date:
                frappe.throw(
                    "EDF amendment dates must be "
                    "strictly chronological."
                )

        history.append(declaration)

        declaration_name = declaration.amended_from

    history.reverse()

    return history


def get_cumulative_edf_relief(
    salary_slip,
    period_number,
    employment_context=None,
):

    from mauritius_payroll.payroll.paye_employment import (
        get_paye_employment_context,
    )

    if not salary_slip.tax_slab.allow_tax_exemption:
        return 0.0

    rules = get_mauritius_statutory_rule_set(
        salary_slip.start_date
    )

    paye_periods = int(rules.paye_periods)

    if employment_context is None:
        employment_context = get_paye_employment_context(
            salary_slip,
            period_number,
            paye_periods,
        )

    start_period = employment_context[
        "employment_start_period"
    ]

    elapsed_periods = employment_context[
        "edf_elapsed_periods"
    ]

    initial_divisor = employment_context[
        "edf_divisor"
    ]

    standard_exemption = flt(
        salary_slip.tax_slab.standard_tax_exemption_amount
        or 0
    )

    cumulative_relief = (
        standard_exemption
        * flt(elapsed_periods)
        / flt(initial_divisor)
    )

    history = get_edf_declaration_history(salary_slip)

    if not history:

        from mauritius_payroll.payroll.edf_carry_forward import (
            get_edf_carry_forward_source,
        )

        carry_forward = (
            get_edf_carry_forward_source(salary_slip)
        )

        if carry_forward is not None:

            if period_number not in (1, 2):

                frappe.throw(
                    "Temporary EDF relief cannot be "
                    "extended beyond July and August."
                )

            cumulative_relief += (
                flt(carry_forward["annual_relief"])
                * flt(elapsed_periods)
                / flt(initial_divisor)
            )

            return max(0.0, cumulative_relief)

    payroll_period = salary_slip.payroll_period

    if isinstance(payroll_period, str):
        payroll_period = frappe.get_doc(
            "Payroll Period", payroll_period
        )

    period_start = getdate(payroll_period.start_date)
    period_end = getdate(payroll_period.end_date)
    slip_end = getdate(salary_slip.end_date)

    previous_annual_amount = None
    previous_effective_date = None

    for declaration in history:

        effective_date = getdate(
            declaration.custom_mauritius_edf_effective_from
            or period_start
        )

        if not period_start <= effective_date <= period_end:
            frappe.throw(
                "EDF effective date is outside its Payroll Period."
            )

        if (
            previous_effective_date
            and effective_date < previous_effective_date
        ):
            frappe.throw(
                "EDF amendment dates must be chronological."
            )

        previous_effective_date = effective_date

        if effective_date > slip_end:
            continue

        annual_amount = flt(
            declaration.total_exemption_amount or 0
        )

        if annual_amount < 0:
            frappe.throw(
                "EDF annual relief cannot be negative."
            )

        if previous_annual_amount is None:

            # Initial EDF relief is based on employment
            # commencement, including a late initial EDF.

            transition = None

            if frappe.conf.get(
                "mauritius_edf_transition_enabled", 0
            ):

                from mauritius_payroll.payroll.edf_transition_history import (
                    resolve_edf_transition,
                )

                transition = resolve_edf_transition(
                    salary_slip,
                    declaration,
                    period_number,
                    total_periods=paye_periods,
                )

            if transition is not None:

                cumulative_relief += flt(
                    transition["calculation"]
                    ["cumulative_relief"]
                )

            else:

                cumulative_relief += (
                    annual_amount
                    * flt(elapsed_periods)
                    / flt(initial_divisor)
                )

        else:

            # Subsequent EDF amendments allocate only
            # the variance over remaining income-year periods.

            revision_period = max(
                start_period,
                get_mauritius_edf_start_period(
                    effective_date
                ),
            )

            variance = annual_amount - previous_annual_amount

            if period_number >= revision_period:

                remaining = (
                    paye_periods - revision_period + 1
                )

                elapsed = (
                    period_number - revision_period + 1
                )

                cumulative_relief += (
                    variance
                    * flt(elapsed)
                    / flt(remaining)
                )

        previous_annual_amount = annual_amount

    return max(0.0, cumulative_relief)



def get_annual_edf_relief(salary_slip):
    """
    Return annual EDF relief applicable to this Salary Slip.
    """

    if not salary_slip.tax_slab.allow_tax_exemption:
        return 0.0

    declaration = get_effective_mauritius_edf(
        salary_slip
    )

    annual_relief = (
        flt(declaration.total_exemption_amount or 0)
        if declaration is not None
        else 0.0
    )

    if declaration is None:

        from mauritius_payroll.payroll.edf_carry_forward import (
            get_edf_carry_forward_source,
        )

        carry_forward = (
            get_edf_carry_forward_source(salary_slip)
        )

        if carry_forward is not None:

            annual_relief = flt(
                carry_forward["annual_relief"]
            )

    annual_relief += flt(
        salary_slip.tax_slab.standard_tax_exemption_amount
        or 0
    )

    return annual_relief

def get_income_tax_row(salary_slip):
    """
    Return the configured income tax deduction row.
    Reject ambiguous multiple income tax components.
    """

    rows = []

    for row in salary_slip.get("deductions", []):

        component = frappe.get_cached_value(
            "Salary Component",
            row.salary_component,
            [
                "variable_based_on_taxable_salary",
                "is_income_tax_component",
            ],
            as_dict=True,
        )

        if (
            component
            and component.variable_based_on_taxable_salary
            and component.is_income_tax_component
        ):

            rows.append(row)

    if len(rows) > 1:

        frappe.throw(
            "Multiple income tax deduction rows found. "
            "Mauritius payroll requires exactly one PAYE "
            "deduction component."
        )

    return rows[0] if rows else None


def get_current_taxable_emoluments(salary_slip):
    """
    Sum taxable earnings on the current Salary Slip.
    """

    taxable_emoluments = 0.0

    for row in salary_slip.get("earnings"):
        if row.is_tax_applicable:
            taxable_emoluments += flt(row.amount)

    exempt_transport = flt(
        salary_slip.get(
            "custom_mauritius_transport_exempt_amount"
        )
        or 0
    )

    return max(
        0,
        taxable_emoluments - exempt_transport,
    )



def get_previous_taxable_emoluments(
    salary_slip,
    include_previous_employer=False,
):
    """
    Return cumulative taxable emoluments attributable
    exclusively to the current employer.

    Former-employer balances are reference only.
    Same-employer Payroll Opening remains included.
    """

    if include_previous_employer:
        frappe.throw(
            "Former-employer emoluments must not be "
            "included in current-employer payroll calculations."
        )

    from mauritius_payroll.payroll.paye_history import (
        get_previous_current_employer_taxable,
    )

    same_employer = get_same_employer_payroll_opening(
        salary_slip
    )

    return (
        get_previous_current_employer_taxable(salary_slip)
        + flt(same_employer.taxable_emoluments)
    )


def get_previous_paye(salary_slip, tax_component):
    """
    Return actual PAYE deducted by the current employer,
    including verified same-employer Payroll Opening.
    """

    from mauritius_payroll.payroll.paye_history import (
        get_previous_current_employer_paye,
    )

    same_employer = get_same_employer_payroll_opening(
        salary_slip
    )

    return (
        get_previous_current_employer_paye(
            salary_slip,
            tax_component,
        )
        + flt(same_employer.paye)
    )



def calculate_mauritius_cumulative_tax(
    taxable_emoluments,
    tax_slab,
    period_number,
    paye_periods,
    calculation_date=None,
):
    """
    Calculate cumulative Mauritius PAYE using the annual ERPNext
    Income Tax Slab prorated over the configured PAYE periods.
    """

    # Use the exact effective-dated statutory schedule
    # independently of the installation site name.
    #
    # Older schedules and existing callers without an
    # explicit calculation date retain the legacy engine.

    if calculation_date:

        from mauritius_payroll.payroll.paye_cumulative_tax import (
            PREVIOUS_SCHEDULE_EFFECTIVE_FROM,
            calculate_effective_schedule_tax,
        )

        effective_date = getdate(calculation_date)

        if (
            getdate(PREVIOUS_SCHEDULE_EFFECTIVE_FROM)
            <= effective_date
            <= getdate("2027-06-30")
        ):

            if paye_periods != 13:
                frappe.throw(
                    "Mauritius statutory PAYE requires "
                    "13 calculation periods."
                )

            return calculate_effective_schedule_tax(
                taxable_emoluments,
                period_number,
                effective_date,
            )


    remaining_income = flt(taxable_emoluments)
    tax_amount = 0.0

    paye_periods = int(paye_periods or 0)
    if paye_periods <= 0:
        frappe.throw("Mauritius PAYE period count must be greater than zero.")

    period_fraction = (
        flt(period_number)
        / flt(paye_periods)
    )

    slabs = sorted(
        tax_slab.slabs,
        key=lambda slab: flt(slab.from_amount),
    )

    for slab in slabs:
        if remaining_income <= 0:
            break

        from_amount = flt(slab.from_amount)
        to_amount = flt(slab.to_amount)
        rate = flt(slab.percent_deduction) / 100.0

        # Open-ended final tax band.
        if not to_amount:
            tax_amount += remaining_income * rate
            break

        # Convert ERPNext's inclusive slab limits into
        # the actual annual band width.
        annual_band_width = to_amount - from_amount

        if from_amount > 0:
            annual_band_width += 1

        cumulative_band_width = (
            annual_band_width * period_fraction
        )

        income_in_band = min(
            remaining_income,
            cumulative_band_width,
        )

        tax_amount += income_in_band * rate
        remaining_income -= income_in_band

    return tax_amount



def update_mauritius_income_tax_breakup(
    salary_slip,
    method=None,
):
    """
    Display Mauritius-specific PAYE withholding estimates.

    Actual monthly PAYE remains calculated independently
    by apply_regional_deductions().
    """

    country = frappe.get_cached_value(
        "Company",
        salary_slip.company,
        "country",
    )

    if country != "Mauritius":
        return

    if salary_slip.payroll_frequency != "Monthly":
        return

    if not salary_slip.payroll_period:
        return

    if not getattr(
        salary_slip,
        "_salary_structure_assignment",
        None,
    ):
        salary_slip.set_salary_structure_assignment()

    tax_slab = getattr(
        salary_slip,
        "tax_slab",
        None,
    )

    if not tax_slab:
        tax_slab = salary_slip.get_income_tax_slabs()

    salary_slip.tax_slab = tax_slab

    tax_row = get_income_tax_row(salary_slip)

    if not tax_row:
        return

    from mauritius_payroll.payroll.paye_projection import (
        calculate_mauritius_paye_projection,
    )

    result = calculate_mauritius_paye_projection(
        salary_slip
    )

    standard_exemption = flt(
        tax_slab.standard_tax_exemption_amount or 0
    )

    annual_relief = (
        get_annual_edf_relief(salary_slip)
        if result["edf_present"]
        else 0.0
    )

    salary_slip.standard_tax_exemption_amount = (
        standard_exemption
        if result["edf_present"]
        else 0.0
    )

    salary_slip.tax_exemption_declaration = max(
        0,
        annual_relief - standard_exemption,
    )

    salary_slip.total_earnings = (
        result["projected_taxable"]
    )

    # Projected taxable emoluments already exclude
    # applicable Mauritius transport exemptions.
    salary_slip.non_taxable_earnings = 0.0

    salary_slip.deductions_before_tax_calculation = 0.0

    salary_slip.annual_taxable_amount = (
        result["projected_chargeable"]
    )

    salary_slip.total_income_tax = (
        result["projected_paye"]
    )

    salary_slip.current_month_income_tax = (
        result["current_paye"]
    )

    salary_slip.income_tax_deducted_till_date = (
        result["deducted_to_date"]
    )

    salary_slip.future_income_tax_deductions = (
        result["future_paye"]
    )

    salary_slip.flags.mauritius_paye_projection = result

    from mauritius_payroll.payroll.paye_snapshot import (
        capture_paye_snapshot,
    )

    capture_paye_snapshot(
        salary_slip,
        result,
    )





def apply_mauritius_fsc(salary_slip):
    """
    Apply Mauritius Fair Share Contribution
    to Salary Slip deductions.
    """

    if not frappe.db.exists(
        "Salary Component",
        "Fair Share Contribution",
    ):
        frappe.throw(
            "Fair Share Contribution Salary Component is missing."
        )

    fsc_amount = calculate_mauritius_fsc_for_salary_slip(
        salary_slip
    )

    add_mauritius_csg_component(
        salary_slip,
        "Fair Share Contribution",
        fsc_amount,
        "deductions",
    )
