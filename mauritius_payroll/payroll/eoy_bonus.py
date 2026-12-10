import frappe
from frappe.utils import flt, getdate, get_last_day

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)


from mauritius_payroll.payroll.payroll_opening import (
    get_eoy_payroll_opening,
    get_submitted_payroll_opening,
    validate_pending_payroll_opening,
    lock_payroll_employee,
)


EOY_QUALIFYING_FIELD = "custom_mauritius_eoy_bonus_qualifying_earning"


def get_mauritius_eoy_employment_dates(
    employee, for_update=False
):
    """
    Validate employment dates consistently before
    determining EOY employment coverage.
    """

    data = frappe.db.get_value(
        "Employee",
        employee,
        [
            "date_of_joining",
            "contract_end_date",
            "relieving_date",
            "date_of_retirement",
        ],
        as_dict=True,
        for_update=for_update,
    )

    if not data:
        frappe.throw(
            f"Employee {employee} was not found."
        )

    if not data.date_of_joining:
        frappe.throw(
            "Date of Joining is required for "
            "Mauritius EOY processing."
        )

    joining = getdate(data.date_of_joining)

    end_dates = []

    for fieldname in (
        "contract_end_date",
        "relieving_date",
        "date_of_retirement",
    ):

        value = data.get(fieldname)

        if not value:
            continue

        end_date = getdate(value)

        if end_date < joining:

            frappe.throw(
                "Employment end date precedes "
                "Date of Joining: {0}. "
                "Manual EOY review is required."
                .format(fieldname)
            )

        end_dates.append(end_date)

    return frappe._dict({
        "joining_date": joining,
        "employment_end_date": (
            min(end_dates)
            if end_dates
            else None
        ),
    })


def is_employee_employed_at_year_end(
    employee, year, for_update=False
):
    """
    Determine employment on 31 December.

    This is not a determination of statutory
    bonus eligibility for exit cases.
    """

    year_end = getdate(
        f"{int(year)}-12-31"
    )

    dates = get_mauritius_eoy_employment_dates(
        employee,
        for_update=for_update,
    )

    if dates.joining_date > year_end:
        return False

    if (
        dates.employment_end_date
        and dates.employment_end_date < year_end
    ):
        return False

    return True



def validate_eoy_submitted_payroll_coverage(
    employee,
    year,
    salary_slip_names,
    opening,
    for_update=False,
):
    """
    Prevent duplicate or ambiguous historical payroll
    from contributing to EOY entitlement and payments.
    """

    from frappe.utils import get_last_day

    year = int(year)

    year_start = getdate(f"{year}-01-01")
    year_end = getdate(f"{year}-12-31")

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    historical_months = set(
        opening.historical_months or []
    )

    periods = []

    for name in salary_slip_names:

        slip = frappe.get_doc(
            "Salary Slip",
            name,
            for_update=for_update,
        )

        if (
            slip.employee != employee
            or slip.company != company
            or slip.docstatus != 1
        ):
            frappe.throw(
                "Salary Slip identity or employer mismatch "
                "during EOY processing: {0}. "
                "Manual review is required.".format(name)
            )

        start = getdate(slip.start_date)
        end = getdate(slip.end_date)

        if (
            start > end
            or start < year_start
            or end > year_end
        ):
            frappe.throw(
                "Salary Slip crosses an EOY calendar-year "
                "boundary or has invalid dates: {0}. "
                "Manual review is required.".format(name)
            )

        for month in historical_months:

            month_start = getdate(month + "-01")
            month_end = getdate(
                get_last_day(month_start)
            )

            if (
                start <= month_end
                and end >= month_start
            ):
                frappe.throw(
                    "EOY payroll overlaps with imported "
                    "payroll history for {0}: {1}."
                    .format(month, name)
                )

        for previous_start, previous_end, previous_name in periods:

            if (
                start <= previous_end
                and end >= previous_start
            ):
                frappe.throw(
                    "Overlapping submitted Salary Slips "
                    "during EOY processing: {0} and {1}. "
                    "Manual review is required."
                    .format(previous_name, name)
                )

        periods.append(
            (start, end, name)
        )



def get_mauritius_eoy_qualifying_earnings(employee, year, for_update=False):
    year = int(year)
    start_date = f'{year}-01-01'
    end_date = f'{year}-12-31'
    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company is required for EOY processing."
        )

    salary_slips = frappe.db.get_values('Salary Slip', filters=[['Salary Slip', 'company', '=', company], ['Salary Slip', 'employee', '=', employee], ['Salary Slip', 'docstatus', '=', 1], ['Salary Slip', 'start_date', '<=', end_date], ['Salary Slip', 'end_date', '>=', start_date]], pluck=True, fieldname='name', for_update=for_update)
    opening = get_eoy_payroll_opening(employee, year, for_update=for_update)

    validate_eoy_submitted_payroll_coverage(
        employee,
        year,
        salary_slips,
        opening,
        for_update=for_update,
    )
    total = flt(opening.qualifying_earnings)
    for salary_slip_name in salary_slips:
        salary_slip = frappe.get_doc('Salary Slip', salary_slip_name, for_update=for_update)
        from mauritius_payroll.payroll.eoy_classification import (
            get_eoy_classified_earnings,
        )
        total += get_eoy_classified_earnings(salary_slip)
    return total


def get_mauritius_eoy_year_end_draft_salary_slip(employee, year, for_update=False):
    """
    Return the single Draft Salary Slip covering 31 December for an employee.

    A Draft is considered only when there is no submitted Salary Slip
    already covering 31 December.

    Multiple year-end Draft Salary Slips are treated as a data error.
    """
    year = int(year)
    year_end = getdate(f'{year}-12-31')
    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company is required for EOY processing."
        )

    submitted = frappe.db.get_values('Salary Slip', filters=[['Salary Slip', 'company', '=', company], ['Salary Slip', 'employee', '=', employee], ['Salary Slip', 'docstatus', '=', 1], ['Salary Slip', 'start_date', '<=', year_end], ['Salary Slip', 'end_date', '>=', year_end]], pluck=True, limit=1, fieldname='name', for_update=for_update)
    if submitted:
        return None
    drafts = frappe.db.get_values('Salary Slip', filters=[['Salary Slip', 'company', '=', company], ['Salary Slip', 'employee', '=', employee], ['Salary Slip', 'docstatus', '=', 0], ['Salary Slip', 'start_date', '<=', year_end], ['Salary Slip', 'end_date', '>=', year_end]], pluck=True, fieldname='name', for_update=for_update)
    if len(drafts) > 1:
        frappe.throw('Multiple Draft Salary Slips cover 31 December. Keep only one year-end Draft Salary Slip before EOY processing.', frappe.ValidationError)
    if drafts:
        opening = get_eoy_payroll_opening(employee, year, for_update=for_update)
        december = year_end.strftime('%Y-%m')
        if december in opening.historical_months:
            frappe.throw('December Draft Salary Slip overlaps with imported payroll history.')
    return drafts[0] if drafts else None


def get_mauritius_eoy_year_end_draft_qualifying_earnings(employee, year, for_update=False):
    """
    Return EOY-qualifying earnings from the single valid year-end Draft
    Salary Slip, if one exists.

    Submitted Salary Slips remain the normal source of qualifying earnings.
    This helper is only for the controlled year-end Draft workflow.
    """
    draft_salary_slip = get_mauritius_eoy_year_end_draft_salary_slip(employee, year, for_update=for_update)
    if not draft_salary_slip:
        return 0.0
    salary_slip = frappe.get_doc('Salary Slip', draft_salary_slip, for_update=for_update)
    total = 0.0
    from mauritius_payroll.payroll.eoy_classification import (
        get_eoy_classified_earnings,
    )
    total += get_eoy_classified_earnings(salary_slip)
    return total


def get_mauritius_eoy_preview_qualifying_earnings(employee, year, for_update=False):
    """
    Return qualifying earnings for EOY preview.

    Normal submitted Salary Slips remain authoritative.
    If no submitted Salary Slip covers 31 December, one valid
    year-end Draft Salary Slip may contribute its qualifying earnings.
    """
    submitted_earnings = get_mauritius_eoy_qualifying_earnings(employee, year, for_update=for_update)
    draft_earnings = get_mauritius_eoy_year_end_draft_qualifying_earnings(employee, year, for_update=for_update)
    return flt(submitted_earnings + draft_earnings)


def get_mauritius_eoy_monthly_basic_salary(
    employee, year, for_update=False
):
    """
    Resolve the submitted same-employer basic salary
    assignment effective at the end of the EOY year.
    """

    year_end = getdate(
        f"{int(year)}-12-31"
    )

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company is required for EOY processing."
        )

    assignments = frappe.db.get_values(
        "Salary Structure Assignment",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "from_date": ["<=", year_end],
        },
        fieldname=[
            "name",
            "base",
            "from_date",
            "salary_structure",
        ],
        order_by="from_date desc, name desc",
        limit=2,
        as_dict=True,
        for_update=for_update,
    )

    if not assignments:
        frappe.throw(
            "A submitted same-employer Salary Structure "
            "Assignment is required to determine the "
            "Mauritius EOY bonus regime."
        )

    assignment = assignments[0]

    if (
        len(assignments) > 1
        and getdate(assignments[1].from_date)
        == getdate(assignment.from_date)
    ):
        frappe.throw(
            "Multiple Salary Structure Assignments have "
            "the same effective date. Manual EOY review "
            "is required."
        )

    from mauritius_payroll.payroll.contractual_basic import (
        validate_historical_assignment_basic,
    )

    validate_historical_assignment_basic(
        assignment,
        company,
    )

    basic = flt(assignment.base)

    if basic <= 0:
        frappe.throw(
            "A positive monthly basic salary is required "
            "for Mauritius EOY processing."
        )

    return basic


def get_mauritius_eoy_regime(
    employee, year, for_update=False
):

    monthly_basic_salary = (
        get_mauritius_eoy_monthly_basic_salary(
            employee,
            year,
            for_update=for_update,
        )
    )

    if monthly_basic_salary <= 0:
        frappe.throw(
            "A positive monthly basic salary is required "
            "for Mauritius EOY processing."
        )

    year_end = getdate(
        f"{int(year)}-12-31"
    )

    rules = get_mauritius_statutory_rule_set(
        year_end
    )

    workers_rights_threshold = flt(
        rules.eoy_workers_rights_basic_threshold
    )

    if workers_rights_threshold <= 0:
        frappe.throw(
            "A positive EOY Workers Rights Act salary "
            "threshold is required in the applicable "
            "Statutory Rule Set."
        )

    if monthly_basic_salary <= workers_rights_threshold:
        return "Workers Rights Act"

    return "End of Year Gratuity Act"


def get_mauritius_eoy_months_in_service(
    employee, year, for_update=False
):

    year = int(year)

    year_start = getdate(f"{year}-01-01")
    year_end = getdate(f"{year}-12-31")

    dates = get_mauritius_eoy_employment_dates(
        employee,
        for_update=for_update,
    )

    service_start = max(
        dates.joining_date,
        year_start,
    )

    service_end = year_end

    if dates.employment_end_date:

        service_end = min(
            service_end,
            dates.employment_end_date,
        )

    if service_start > service_end:
        return 0

    if (
        service_start > year_start
        and service_start.day != 1
    ):

        frappe.throw(
            "Employee joined partway through a month. "
            "Review End of Year Gratuity month-count "
            "treatment before processing."
        )

    if (
        service_end < year_end
        and service_end != get_last_day(service_end)
    ):

        frappe.throw(
            "Employee left partway through a month. "
            "Review End of Year Gratuity month-count "
            "treatment before processing."
        )

    return (
        (service_end.year - service_start.year) * 12
        + service_end.month
        - service_start.month
        + 1
    )


def calculate_mauritius_eoy_gratuity(employee, year, for_update=False):
    if not is_employee_employed_at_year_end(employee, year, for_update=for_update):
        frappe.throw('This gratuity calculation currently supports employees still employed at 31 December only.')
    monthly_basic_salary = get_mauritius_eoy_monthly_basic_salary(employee, year, for_update=for_update)
    months_in_service = get_mauritius_eoy_months_in_service(employee, year, for_update=for_update)
    precision = frappe.get_precision('Salary Detail', 'amount') or 2
    return flt(monthly_basic_salary * months_in_service / 12, precision)


def calculate_mauritius_statutory_eoy_bonus(employee, year, for_update=False):
    qualifying_earnings = get_mauritius_eoy_qualifying_earnings(employee, year, for_update=for_update)
    precision = frappe.get_precision('Salary Detail', 'amount') or 2
    return flt(qualifying_earnings / 12, precision)


EOY_BONUS_COMPONENT = "Statutory EOY Bonus"


def get_mauritius_eoy_bonus_already_paid(employee, year, for_update=False):
    year = int(year)
    start_date = f'{year}-01-01'
    end_date = f'{year}-12-31'
    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company is required for EOY processing."
        )

    salary_slips = frappe.db.get_values('Salary Slip', filters=[['Salary Slip', 'company', '=', company], ['Salary Slip', 'employee', '=', employee], ['Salary Slip', 'docstatus', '=', 1], ['Salary Slip', 'start_date', '<=', end_date], ['Salary Slip', 'end_date', '>=', start_date]], pluck=True, fieldname='name', for_update=for_update)
    opening = get_eoy_payroll_opening(employee, year, for_update=for_update)

    validate_eoy_submitted_payroll_coverage(
        employee,
        year,
        salary_slips,
        opening,
        for_update=for_update,
    )
    total = flt(opening.bonus_already_paid)
    for salary_slip_name in salary_slips:
        salary_slip = frappe.get_doc('Salary Slip', salary_slip_name, for_update=for_update)
        for row in salary_slip.get('earnings', []):
            if row.salary_component == EOY_BONUS_COMPONENT:
                total += flt(row.amount)
    return total


def get_mauritius_eoy_bonus_pending_additional_salary(
    employee, year, for_update=False
):
    """
    Reserve active EOY Additional Salary amounts until
    fully reconciled with submitted regular payroll.

    Partial, excessive or duplicate consumption requires
    manual review.
    """

    from decimal import Decimal

    from mauritius_payroll.payroll.eoy_csg import (
        round_eoy_csg_amount,
    )

    year = int(year)

    start_date = f"{year}-01-01"
    end_date = f"{year}-12-31"

    company = frappe.db.get_value(
        "Employee",
        employee,
        "company",
        for_update=for_update,
    )

    if not company:
        frappe.throw(
            "Employee company is required for EOY "
            "payment reconciliation."
        )

    additional_salaries = frappe.db.get_values(
        "Additional Salary",
        filters={
            "company": company,
            "employee": employee,
            "salary_component": EOY_BONUS_COMPONENT,
            "docstatus": ["!=", 2],
            "disabled": 0,
            "is_recurring": 0,
            "payroll_date": [
                "between",
                [start_date, end_date],
            ],
        },
        fieldname=[
            "name",
            "employee",
            "company",
            "amount",
            "docstatus",
            "payroll_date",
        ],
        as_dict=True,
        for_update=for_update,
    )

    if not additional_salaries:
        return 0.0

    sources = {}

    for source in additional_salaries:

        if source.company != company:

            frappe.throw(
                "EOY Additional Salary employer mismatch: "
                + source.name
            )

        amount = Decimal(
            str(round_eoy_csg_amount(source.amount))
        )

        if amount <= 0:

            frappe.throw(
                "Invalid EOY Additional Salary amount: "
                + source.name
            )

        sources[source.name] = {
            "document": source,
            "amount": amount,
            "consumed": Decimal("0"),
            "references": [],
        }

    salary_slips = frappe.db.get_values(
        "Salary Slip",
        filters=[
            ["Salary Slip", "company", "=", company],
            ["Salary Slip", "employee",
             "=", employee],
            ["Salary Slip", "docstatus",
             "=", 1],
            ["Salary Slip", "start_date",
             "<=", end_date],
            ["Salary Slip", "end_date",
             ">=", start_date],
        ],
        fieldname=["name"],
        as_dict=True,
        for_update=for_update,
    )

    for row in salary_slips:

        slip = frappe.get_doc(
            "Salary Slip",
            row.name,
            for_update=for_update,
        )

        if slip.company != company:

            frappe.throw(
                "EOY Salary Slip employer mismatch: "
                + slip.name
            )

        for earning in slip.get("earnings", []):

            reference = earning.get(
                "additional_salary"
            )

            if reference not in sources:
                continue

            source = sources[reference]

            if (
                earning.salary_component
                != EOY_BONUS_COMPONENT
            ):
                frappe.throw(
                    "EOY payment has an incorrect "
                    "Salary Component reference: "
                    + reference
                )

            if source["document"].docstatus != 1:

                frappe.throw(
                    "Submitted Salary Slip references "
                    "an unsubmitted EOY Additional Salary: "
                    + reference
                )

            payroll_date = getdate(
                source["document"].payroll_date
            )

            if not (
                getdate(slip.start_date)
                <= payroll_date
                <= getdate(slip.end_date)
            ):
                frappe.throw(
                    "EOY payment payroll date does not "
                    "match its Salary Slip period: "
                    + reference
                )

            amount = Decimal(
                str(round_eoy_csg_amount(
                    earning.amount
                ))
            )

            if amount <= 0:

                frappe.throw(
                    "Invalid consumed EOY bonus amount: "
                    + reference
                )

            source["consumed"] += amount

            source["references"].append(
                slip.name
            )

    pending = Decimal("0")

    for name, source in sources.items():

        if not source["references"]:

            pending += source["amount"]
            continue

        if len(source["references"]) != 1:

            frappe.throw(
                "Duplicate EOY Additional Salary "
                "consumption requires review: " + name
            )

        if source["consumed"] != source["amount"]:

            frappe.throw(
                "EOY Additional Salary consumption "
                "amount does not reconcile: " + name
            )

    return float(
        round_eoy_csg_amount(pending)
    )


def preview_mauritius_statutory_eoy_bonus(employee, year, for_update=False):
    precision = frappe.get_precision('Salary Detail', 'amount') or 2
    qualifying_earnings = get_mauritius_eoy_preview_qualifying_earnings(employee, year, for_update=for_update)
    regime = get_mauritius_eoy_regime(employee, year, for_update=for_update)
    already_paid = get_mauritius_eoy_bonus_already_paid(employee, year, for_update=for_update)
    pending_additional_salary = get_mauritius_eoy_bonus_pending_additional_salary(employee, year, for_update=for_update)
    employed_at_year_end = is_employee_employed_at_year_end(employee, year, for_update=for_update)
    if not employed_at_year_end:
        processing_status = 'Manual Review - Exit Case'
        entitlement = None
        balance_due = None
        available_to_generate = None
        excess_paid = None
    elif regime == 'Workers Rights Act':
        processing_status = 'Ready'
        entitlement = flt(qualifying_earnings / 12, precision)
        balance_due = flt(max(entitlement - already_paid, 0), precision)
        available_to_generate = flt(max(entitlement - already_paid - pending_additional_salary, 0), precision)
        excess_paid = flt(max(already_paid - entitlement, 0), precision)
        if excess_paid > 0:
            processing_status = 'Manual Review - EOY Already Overpaid'
        elif pending_additional_salary > balance_due:
            processing_status = 'Manual Review - Pending EOY Exceeds Balance'
    elif regime == 'End of Year Gratuity Act':
        processing_status = 'Ready'
        entitlement = calculate_mauritius_eoy_gratuity(employee, year, for_update=for_update)
        balance_due = flt(max(entitlement - already_paid, 0), precision)
        available_to_generate = flt(max(entitlement - already_paid - pending_additional_salary, 0), precision)
        excess_paid = flt(max(already_paid - entitlement, 0), precision)
        if excess_paid > 0:
            processing_status = 'Manual Review - EOY Already Overpaid'
        elif pending_additional_salary > balance_due:
            processing_status = 'Manual Review - Pending EOY Exceeds Balance'
    else:
        processing_status = 'Manual Review'
        entitlement = None
        balance_due = None
        available_to_generate = None
        excess_paid = None
    return {'employee': employee, 'year': int(year), 'employed_at_year_end': employed_at_year_end, 'regime': regime, 'processing_status': processing_status, 'qualifying_earnings': qualifying_earnings, 'entitlement': entitlement, 'already_paid': already_paid, 'pending_additional_salary': pending_additional_salary, 'balance_due': balance_due, 'available_to_generate': available_to_generate, 'excess_paid': excess_paid}



def preview_mauritius_eoy_bonus_company(
    company, year, employee_name=None, for_update=False
):

    year = int(year)

    year_start = getdate(f"{year}-01-01")
    year_end = getdate(f"{year}-12-31")

    employee_filters = {"company": company}

    if employee_name:
        employee_filters["name"] = employee_name

    if for_update and not employee_name:
        frappe.throw(
            "Locked EOY calculation requires one employee."
        )

    employees = frappe.db.get_values(
        "Employee",
        filters=employee_filters,
        fieldname=["name", "employee_name"],
        order_by="name",
        as_dict=True,
        for_update=for_update,
    )

    results = []

    for employee in employees:

        row = {
            "employee": employee.name,
            "employee_name": employee.employee_name,
            "year": year,
            "processing_status": None,
            "entitlement": None,
            "balance_due": None,
            "available_to_generate": None,
            "excess_paid": None,
            "salary_slip_count": 0,
            "actual_payroll_months": 0,
            "expected_payroll_months": 0,
            "historical_payroll_months": 0,
            "historical_qualifying_earnings": 0,
            "historical_bonus_already_paid": 0,
            "missing_payroll_months": [],
            "unexpected_payroll_months": [],
        }

        try:

            dates = get_mauritius_eoy_employment_dates(
                employee.name,
                for_update=for_update,
            )

            if dates.joining_date > year_end:
                continue

            if (
                dates.employment_end_date
                and dates.employment_end_date < year_start
            ):
                continue

            employed_at_year_end = (
                not dates.employment_end_date
                or dates.employment_end_date >= year_end
            )

            row["employed_at_year_end"] = (
                employed_at_year_end
            )

            validate_pending_payroll_opening(
                employee.name,
                company,
                for_update=for_update,
            )

            opening = get_eoy_payroll_opening(
                employee.name,
                year,
                for_update=for_update,
            )

            historical_months = set(
                opening.historical_months or []
            )

            row.update({
                "historical_payroll_months":
                    len(historical_months),
                "historical_qualifying_earnings":
                    flt(opening.qualifying_earnings),
                "historical_bonus_already_paid":
                    flt(opening.bonus_already_paid),
            })

            salary_slips = frappe.db.get_values(
                "Salary Slip",
                filters=[
                    ["Salary Slip", "company", "=", company],
                    ["Salary Slip", "employee",
                     "=", employee.name],
                    ["Salary Slip", "docstatus",
                     "=", 1],
                    ["Salary Slip", "start_date",
                     "<=", year_end],
                    ["Salary Slip", "end_date",
                     ">=", year_start],
                ],
                fieldname=[
                    "name",
                    "start_date",
                    "end_date",
                    "company",
                ],
                as_dict=True,
                for_update=for_update,
            )

            row["salary_slip_count"] = len(
                salary_slips
            )

            validate_eoy_submitted_payroll_coverage(
                employee.name,
                year,
                [slip.name for slip in salary_slips],
                opening,
                for_update=for_update,
            )

            submitted_months = set()

            for slip in salary_slips:

                start = getdate(slip.start_date)
                end = getdate(slip.end_date)

                if (
                    start.day != 1
                    or end != get_last_day(start)
                ):
                    frappe.throw(
                        "Non-standard monthly Salary Slip "
                        "requires manual EOY coverage review: "
                        + slip.name
                    )

                submitted_months.add(
                    start.strftime("%Y-%m")
                )

            actual_months = (
                submitted_months | historical_months
            )

            draft_name = (
                get_mauritius_eoy_year_end_draft_salary_slip(
                    employee.name,
                    year,
                    for_update=for_update,
                )
                if employed_at_year_end
                else None
            )

            if draft_name:

                draft = frappe.get_doc(
                    "Salary Slip",
                    draft_name,
                    for_update=for_update,
                )

                december = year_end.strftime("%Y-%m")

                if (
                    draft.employee != employee.name
                    or draft.company != company
                    or draft.docstatus != 0
                    or getdate(draft.start_date)
                       != getdate(f"{year}-12-01")
                    or getdate(draft.end_date)
                       != year_end
                ):
                    frappe.throw(
                        "Invalid December Draft Salary Slip "
                        "for EOY processing: " + draft_name
                    )

                if december in actual_months:
                    frappe.throw(
                        "December Draft Salary Slip overlaps "
                        "with existing payroll history."
                    )

                actual_months.add(december)

                row["salary_slip_count"] += 1

            row["actual_payroll_months"] = len(
                actual_months
            )

            if not employed_at_year_end:

                row["processing_status"] = (
                    "Manual Review - Exit Case"
                )

                results.append(row)
                continue

            expected_count = (
                get_mauritius_eoy_months_in_service(
                    employee.name,
                    year,
                    for_update=for_update,
                )
            )

            service_start = max(
                dates.joining_date,
                year_start,
            )

            start_month_index = (
                service_start.year * 12
                + service_start.month - 1
            )

            expected_months = {
                f"{(start_month_index + offset) // 12:04d}-"
                f"{(start_month_index + offset) % 12 + 1:02d}"
                for offset in range(expected_count)
            }

            missing = sorted(
                expected_months - actual_months
            )

            unexpected = sorted(
                actual_months - expected_months
            )

            row.update({
                "expected_payroll_months":
                    expected_count,
                "missing_payroll_months":
                    missing,
                "unexpected_payroll_months":
                    unexpected,
            })

            if unexpected:

                row["processing_status"] = (
                    "Manual Review - Unexpected Payroll History"
                )

                results.append(row)
                continue

            if missing:

                row["processing_status"] = (
                    "Manual Review - Incomplete Payroll History"
                )

                results.append(row)
                continue

            # Calculate entitlement only after payroll
            # coverage has been successfully validated.

            entitlement_preview = (
                preview_mauritius_statutory_eoy_bonus(
                    employee.name,
                    year,
                    for_update=for_update,
                )
            )

            row.update(entitlement_preview)

        except frappe.ValidationError as exc:

            message = str(exc)

            row["processing_status"] = (
                "Manual Review - Data Error"
            )

            if (
                "Historical statutory snapshot is missing"
                in message
            ):
                row["processing_status"] = (
                    "Manual Review - Historical Verification Required"
                )

            row["error"] = message

            for fieldname in (
                "entitlement",
                "balance_due",
                "available_to_generate",
                "excess_paid",
            ):
                row[fieldname] = None

        results.append(row)

    return results

def prepare_mauritius_eoy_bonus_additional_salary(employee, year, payroll_date, for_update=False):
    """
    Prepare the values for a Mauritius statutory EOY bonus Additional Salary.

    This function is read-only. It does not insert or submit any document.
    """
    year = int(year)
    payroll_date = getdate(payroll_date)
    if payroll_date.year != year:
        frappe.throw(f'Payroll Date {payroll_date} must fall within EOY year {year}.')
    company = frappe.db.get_value('Employee', employee, 'company', for_update=for_update)
    if not company:
        frappe.throw(f'Employee {employee} was not found or has no Company.')
    validate_pending_payroll_opening(employee, company, for_update=for_update)
    opening = get_submitted_payroll_opening(employee, company, for_update=for_update)
    if opening and payroll_date < getdate(opening.payroll_go_live_date):
        frappe.throw('EOY Bonus payroll date cannot precede the Payroll Go-Live Date.')
    preview_rows = preview_mauritius_eoy_bonus_company(company, year, employee_name=employee, for_update=for_update)
    preview = next((row for row in preview_rows if row.get('employee') == employee), None)
    if not preview:
        frappe.throw(f'Employee {employee} is not eligible for EOY processing for {year}.')
    if preview.get('processing_status') != 'Ready':
        frappe.throw(f"EOY bonus cannot be prepared for {employee}: {preview.get('processing_status')}.")
    amount = flt(preview.get('available_to_generate') or 0)
    if amount <= 0:
        frappe.throw(f'No EOY bonus amount is available to generate for {employee}.')
    from mauritius_payroll.payroll.eoy_csg import (
        prepare_eoy_csg_allocation,
    )

    allocation = prepare_eoy_csg_allocation(
        employee,
        year,
        amount,
        preview,
        for_update=for_update,
    )

    values = {'doctype': 'Additional Salary', 'employee': employee, 'company': company, 'salary_component': EOY_BONUS_COMPONENT, 'payroll_date': payroll_date, 'amount': amount, 'is_recurring': 0, 'overwrite_salary_structure_amount': 0, 'deduct_full_tax_on_selected_payroll_date': 0, 'custom_mauritius_eoy_generated': 1, 'custom_mauritius_eoy_year': year, 'preview': preview}

    values.update({
        "custom_mauritius_eoy_csg_base": allocation.csg_base,
        "custom_mauritius_eoy_csg_base_verified": allocation.verified,
    })

    return values

def create_mauritius_eoy_bonus_additional_salary(employee, year, payroll_date):
    """
    Create one Draft Additional Salary for the Mauritius statutory EOY bonus.

    The document is inserted as Draft only. It is not submitted.
    """
    lock_payroll_employee(employee)
    company = frappe.db.get_value('Employee', employee, 'company', for_update=True)
    if not company:
        frappe.throw('Employee Company was not found.')
    validate_pending_payroll_opening(employee, company, for_update=True)
    opening = get_submitted_payroll_opening(employee, company, for_update=True)
    if opening and getdate(payroll_date) < getdate(opening.payroll_go_live_date):
        frappe.throw('EOY Bonus payroll date cannot precede the Payroll Go-Live Date.')
    prepared = prepare_mauritius_eoy_bonus_additional_salary(employee, year, payroll_date, for_update=True)
    values = {key: value for key, value in prepared.items() if key != 'preview'}
    doc = frappe.get_doc(values)
    doc.insert()
    return {'name': doc.name, 'docstatus': doc.docstatus, 'employee': doc.employee, 'company': doc.company, 'salary_component': doc.salary_component, 'payroll_date': doc.payroll_date, 'amount': flt(doc.amount)}

def validate_mauritius_eoy_bonus_additional_salary_for_submission(additional_salary, year=None, for_update=False):
    """
    Validate one Draft Additional Salary before Mauritius EOY submission.

    This function is read-only. It does not save or submit the document.
    """
    doc = frappe.get_doc('Additional Salary', additional_salary, for_update=for_update)
    if doc.docstatus != 0:
        frappe.throw(f'Additional Salary {doc.name} must be in Draft status.')
    if int(doc.get('custom_mauritius_eoy_generated') or 0) != 1:
        frappe.throw(f'Additional Salary {doc.name} was not generated by the Mauritius EOY process.')
    eoy_year = int(doc.get('custom_mauritius_eoy_year') or 0)
    if not eoy_year:
        frappe.throw(f'Additional Salary {doc.name} has no Mauritius EOY year.')
    if year is not None and eoy_year != int(year):
        frappe.throw(f'Additional Salary {doc.name} belongs to EOY year {eoy_year}, not {int(year)}.')
    if doc.salary_component != EOY_BONUS_COMPONENT:
        frappe.throw(f'Additional Salary {doc.name} does not use {EOY_BONUS_COMPONENT}.')
    payroll_date = getdate(doc.payroll_date)
    if payroll_date.year != eoy_year:
        frappe.throw(f'Payroll Date {payroll_date} does not match EOY year {eoy_year}.')
    if int(doc.get('is_recurring') or 0):
        frappe.throw(f'Additional Salary {doc.name} must be non-recurring.')
    if int(doc.get('disabled') or 0):
        frappe.throw(f'Additional Salary {doc.name} is disabled.')
    if flt(doc.amount) <= 0:
        frappe.throw(f'Additional Salary {doc.name} must have a positive amount.')
    employee_company = frappe.db.get_value('Employee', doc.employee, 'company', for_update=for_update)
    if not employee_company or employee_company != doc.company:
        frappe.throw(f'Employee {doc.employee} does not match company {doc.company}.')
    preview_rows = preview_mauritius_eoy_bonus_company(doc.company, eoy_year, employee_name=doc.employee, for_update=for_update)
    preview = next((row for row in preview_rows if row.get('employee') == doc.employee), None)
    if not preview:
        frappe.throw(f'Employee {doc.employee} is not eligible for EOY processing for {eoy_year}.')
    if preview.get('processing_status') != 'Ready':
        frappe.throw(f"EOY Additional Salary {doc.name} cannot be submitted: {preview.get('processing_status')}.")
    return {'name': doc.name, 'employee': doc.employee, 'company': doc.company, 'year': eoy_year, 'payroll_date': payroll_date, 'amount': flt(doc.amount), 'processing_status': preview.get('processing_status'), 'balance_due': preview.get('balance_due'), 'pending_additional_salary': preview.get('pending_additional_salary')}

def refresh_mauritius_eoy_year_end_draft_salary_slip(employee, year):
    """
    Rebuild the single valid year-end Draft Salary Slip, if one exists.

    This uses HRMS's native Salary Slip rebuild path so newly submitted
    Additional Salary records are pulled into the existing December Draft.
    """

    draft_salary_slip = get_mauritius_eoy_year_end_draft_salary_slip(
        employee,
        year,
    )

    if not draft_salary_slip:
        return {
            "refreshed": False,
            "salary_slip": None,
        }

    salary_slip = frappe.get_doc(
        "Salary Slip",
        draft_salary_slip,
    )

    salary_slip.get_emp_and_working_day_details()
    salary_slip.save(ignore_permissions=True)

    return {
        "refreshed": True,
        "salary_slip": salary_slip.name,
    }


def submit_mauritius_eoy_bonus_additional_salary(additional_salary, year):
    """
    Validate and submit one Mauritius EOY Additional Salary.
    """
    employee = frappe.db.get_value('Additional Salary', additional_salary, 'employee')
    if not employee:
        frappe.throw('EOY Additional Salary was not found.')
    lock_payroll_employee(employee)
    doc = frappe.get_doc('Additional Salary', additional_salary, for_update=True)
    doc.check_permission('submit')
    if doc.employee != employee:
        frappe.throw('Additional Salary employee has changed. Refresh and try again.')
    if doc.docstatus != 0:
        frappe.throw('EOY Additional Salary is no longer in Draft.')
    validate_pending_payroll_opening(doc.employee, doc.company, for_update=True)
    opening = get_submitted_payroll_opening(doc.employee, doc.company, for_update=True)
    if opening and getdate(doc.payroll_date) < getdate(opening.payroll_go_live_date):
        frappe.throw('EOY Bonus payroll date cannot precede the Payroll Go-Live Date.')
    validated = validate_mauritius_eoy_bonus_additional_salary_for_submission(additional_salary, year, for_update=True)
    doc.submit()
    refresh_result = refresh_mauritius_eoy_year_end_draft_salary_slip(doc.employee, year)
    return {'name': doc.name, 'docstatus': doc.docstatus, 'employee': doc.employee, 'company': doc.company, 'year': int(doc.custom_mauritius_eoy_year), 'salary_component': doc.salary_component, 'payroll_date': getdate(doc.payroll_date), 'amount': flt(doc.amount), 'year_end_draft_refreshed': refresh_result.get('refreshed'), 'year_end_draft_salary_slip': refresh_result.get('salary_slip')}

def preview_mauritius_eoy_bonus_bulk_generation(
    company,
    year,
    payroll_date,
):
    """
    Preview bulk Mauritius EOY bonus generation for a company.

    This function is read-only. It does not create or submit
    any Additional Salary documents.
    """

    year = int(year)
    payroll_date = getdate(payroll_date)

    if payroll_date.year != year:
        frappe.throw(
            f"Payroll Date {payroll_date} must fall within "
            f"EOY year {year}."
        )

    preview_rows = preview_mauritius_eoy_bonus_company(
        company,
        year,
    )

    results = []

    for row in preview_rows:
        result = dict(row)
        result["payroll_date"] = payroll_date

        processing_status = row.get("processing_status")
        available = row.get("available_to_generate")

        if processing_status != "Ready":
            result["bulk_status"] = "Skipped / Manual Review"

        elif flt(available or 0) <= 0:
            result["bulk_status"] = "Nothing to Generate"

        else:
            result["bulk_status"] = "Ready to Generate"

        results.append(result)

    return results

def create_mauritius_eoy_bonus_bulk_drafts(
    company,
    year,
    payroll_date,
):
    """
    Create Draft Mauritius EOY Additional Salary records in bulk.

    Only employees classified as Ready to Generate are processed.
    Documents are created as Draft only and are not submitted.
    """

    year = int(year)
    payroll_date = getdate(payroll_date)

    preview_rows = preview_mauritius_eoy_bonus_bulk_generation(
        company,
        year,
        payroll_date,
    )

    results = []

    for row in preview_rows:
        result = {
            "employee": row.get("employee"),
            "employee_name": row.get("employee_name"),
            "processing_status": row.get("processing_status"),
            "bulk_status": row.get("bulk_status"),
            "available_to_generate": row.get(
                "available_to_generate"
            ),
            "payroll_date": payroll_date,
            "additional_salary": None,
        }

        if row.get("bulk_status") != "Ready to Generate":
            result["generation_status"] = "Skipped"
            results.append(result)
            continue

        frappe.db.savepoint("mauritius_eoy_generation")

        try:
            created = create_mauritius_eoy_bonus_additional_salary(
                row.get("employee"),
                year,
                payroll_date,
            )

            result["generation_status"] = "Draft Created"
            result["additional_salary"] = created.get("name")
            result["amount"] = created.get("amount")

        except frappe.ValidationError as exc:
            frappe.db.rollback(
                save_point="mauritius_eoy_generation"
            )

            result["generation_status"] = "Validation Error"
            result["error"] = str(exc)

        results.append(result)

    return results

def preview_mauritius_eoy_bonus_bulk_submission(
    company,
    year,
):
    """
    Preview Mauritius EOY generated Drafts for bulk submission.

    This function is read-only. It does not save or submit
    any Additional Salary documents.
    """

    year = int(year)

    drafts = frappe.get_all(
        "Additional Salary",
        filters={
            "company": company,
            "docstatus": 0,
            "custom_mauritius_eoy_generated": 1,
            "custom_mauritius_eoy_year": year,
        },
        fields=[
            "name",
            "employee",
            "salary_component",
            "payroll_date",
            "amount",
        ],
        order_by="employee, name",
    )

    results = []

    for draft in drafts:
        result = {
            "additional_salary": draft.name,
            "employee": draft.employee,
            "company": company,
            "year": year,
            "salary_component": draft.salary_component,
            "payroll_date": getdate(draft.payroll_date),
            "amount": flt(draft.amount),
        }

        try:
            validated = (
                validate_mauritius_eoy_bonus_additional_salary_for_submission(
                    draft.name,
                    year,
                )
            )

            result["submission_status"] = "Ready to Submit"
            result["processing_status"] = validated.get(
                "processing_status"
            )
            result["balance_due"] = validated.get("balance_due")
            result["pending_additional_salary"] = validated.get(
                "pending_additional_salary"
            )

        except frappe.ValidationError as exc:
            result["submission_status"] = (
                "Manual Review / Validation Error"
            )
            result["error"] = str(exc)

        results.append(result)

    return results

def submit_mauritius_eoy_bonus_bulk_drafts(
    company,
    year,
):
    """
    Submit Mauritius-generated EOY Additional Salary Drafts in bulk.

    Only Drafts classified as Ready to Submit are processed.
    Each Draft is revalidated immediately before submission.
    """

    year = int(year)

    preview_rows = preview_mauritius_eoy_bonus_bulk_submission(
        company,
        year,
    )

    results = []

    for row in preview_rows:
        result = {
            "additional_salary": row.get("additional_salary"),
            "employee": row.get("employee"),
            "company": company,
            "year": year,
            "amount": row.get("amount"),
            "submission_status": row.get("submission_status"),
        }

        if row.get("submission_status") != "Ready to Submit":
            result["bulk_submission_status"] = "Skipped"
            result["error"] = row.get("error")
            results.append(result)
            continue

        frappe.db.savepoint("mauritius_eoy_submission")

        try:
            submitted = submit_mauritius_eoy_bonus_additional_salary(
                row.get("additional_salary"),
                year,
            )

            result["bulk_submission_status"] = "Submitted"
            result["docstatus"] = submitted.get("docstatus")
            result["amount"] = submitted.get("amount")

        except frappe.ValidationError as exc:
            frappe.db.rollback(
                save_point="mauritius_eoy_submission"
            )

            result["bulk_submission_status"] = "Validation Error"
            result["error"] = str(exc)

        results.append(result)

    return results
