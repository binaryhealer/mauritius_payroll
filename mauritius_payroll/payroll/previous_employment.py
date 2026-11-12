import frappe
from frappe.utils import flt, getdate


def get_mauritius_income_year_bounds(value):
    """
    Mauritius payroll income year used by this app:
    1 July to 30 June.
    """
    value = getdate(value)

    if value.month >= 7:
        start_year = value.year
    else:
        start_year = value.year - 1

    return (
        getdate(f"{start_year}-07-01"),
        getdate(f"{start_year + 1}-06-30"),
    )


def apply_mauritius_leave_encashment_rate(doc):
    """
    Set the standard Mauritius leave encashment daily rate.

    For the standard monthly Mauritius structure where Basic equals
    Salary Structure Assignment base, the normal daily wage used for
    leave encashment is base / 26.

    Custom salary structures are left untouched so employers can use
    the standard HRMS manual override when their remuneration structure
    requires a different basis.
    """

    if (
        not doc.company
        or not doc.salary_structure
        or not flt(doc.base or 0)
    ):
        return

    country = frappe.get_cached_value(
        "Company",
        doc.company,
        "country",
    )

    if country != "Mauritius":
        return

    structure = frappe.get_doc(
        "Salary Structure",
        doc.salary_structure,
    )

    if structure.payroll_frequency != "Monthly":
        return

    basic_row = next(
        (
            row
            for row in structure.earnings
            if row.salary_component == "Basic"
        ),
        None,
    )

    if not basic_row:
        return

    formula = (
        (basic_row.formula or "")
        .replace(" ", "")
        .lower()
    )

    basic_equals_base = (
        basic_row.amount_based_on_formula
        and formula in {
            "base",
            "base*1",
            "1*base",
        }
    )

    if not basic_equals_base:
        return

    doc.leave_encashment_amount_per_day = flt(
        flt(doc.base) / 26,
        2,
    )


def validate_salary_structure_assignment(doc, method=None):
    """
    Validate Mauritius Salary Structure Assignment configuration,
    including leave encashment rate and previous-employment opening.
    """

    apply_mauritius_leave_encashment_rate(doc)
    if not doc.get("custom_mauritius_has_previous_employment"):
        doc.custom_mauritius_previous_taxable_emoluments_total = 0
        return

    required = {
        "custom_mauritius_previous_employer": "Previous Employer",
        "custom_mauritius_previous_employment_from": "Previous Employment From",
        "custom_mauritius_previous_employment_to": "Previous Employment To",
    }

    for fieldname, label in required.items():
        if not doc.get(fieldname):
            frappe.throw(f"{label} is required when Previous Employment is enabled.")

    previous_from = getdate(
        doc.custom_mauritius_previous_employment_from
    )
    previous_to = getdate(
        doc.custom_mauritius_previous_employment_to
    )

    if previous_from > previous_to:
        frappe.throw(
            "Previous Employment From cannot be after Previous Employment To."
        )

    income_year_start, income_year_end = (
        get_mauritius_income_year_bounds(doc.from_date)
    )

    # The previous employment must overlap the same Mauritius income year.
    # The employee may have started with the old employer before 1 July,
    # but only current-income-year emoluments must be entered here.
    if (
        previous_to < income_year_start
        or previous_from > income_year_end
    ):
        frappe.throw(
            "Previous employment must overlap the same Mauritius income year "
            f"({income_year_start} to {income_year_end})."
        )

    employee = frappe.db.get_value(
        "Employee",
        doc.employee,
        ["date_of_joining"],
        as_dict=True,
    )

    current_employment_start = (
        getdate(employee.date_of_joining)
        if employee and employee.date_of_joining
        else getdate(doc.from_date)
    )

    if previous_to >= current_employment_start:
        frappe.throw(
            "Previous Employment To must be before the employee's "
            "Date of Joining with the current employer."
        )

    amount_fields = [
        "custom_mauritius_previous_cash_emoluments",
        "custom_mauritius_previous_fringe_benefits",
        "custom_mauritius_previous_other_taxable_emoluments",
        "custom_mauritius_previous_paye_deducted",
        "custom_mauritius_previous_fsc_deducted",
    ]

    for fieldname in amount_fields:
        if flt(doc.get(fieldname) or 0) < 0:
            frappe.throw(
                f"{doc.meta.get_label(fieldname)} cannot be negative."
            )

    taxable_total = (
        flt(doc.custom_mauritius_previous_cash_emoluments or 0)
        + flt(doc.custom_mauritius_previous_fringe_benefits or 0)
        + flt(
            doc.custom_mauritius_previous_other_taxable_emoluments
            or 0
        )
    )

    doc.custom_mauritius_previous_taxable_emoluments_total = (
        taxable_total
    )

    # Only one opening-balance source should exist for an employee/company
    # in a Mauritius income year. Later salary revisions must not duplicate it.
    duplicate = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": doc.employee,
            "company": doc.company,
            "name": ["!=", doc.name or ""],
            "docstatus": ["<", 2],
            "from_date": [
                "between",
                [income_year_start, income_year_end],
            ],
            "custom_mauritius_has_previous_employment": 1,
        },
        pluck="name",
        limit=1,
    )

    if duplicate:
        frappe.throw(
            "A Previous Employment / PAYE Opening Balance already exists "
            f"for this employee in the same income year on {duplicate[0]}."
        )


def get_previous_employment_opening(salary_slip):
    """
    Return the single previous-employer opening balance applicable to
    this Salary Slip.

    The earliest submitted Salary Structure Assignment carrying an
    opening balance in the current payroll period is used. This lets
    later salary revisions use the same opening balance without copying it.
    """
    if not getattr(salary_slip, "payroll_period", None):
        return frappe._dict(
            taxable_emoluments=0.0,
            paye=0.0,
            fsc=0.0,
            salary_structure_assignment=None,
        )

    period_start = getdate(
        salary_slip.payroll_period.start_date
    )

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "from_date": [
                "between",
                [period_start, getdate(salary_slip.end_date)],
            ],
            "custom_mauritius_has_previous_employment": 1,
        },
        fields=[
            "name",
            "custom_mauritius_previous_taxable_emoluments_total",
            "custom_mauritius_previous_paye_deducted",
            "custom_mauritius_previous_fsc_deducted",
        ],
        order_by="from_date asc, creation asc",
        limit=1,
    )

    if not assignments:
        return frappe._dict(
            taxable_emoluments=0.0,
            paye=0.0,
            fsc=0.0,
            salary_structure_assignment=None,
        )

    row = assignments[0]

    return frappe._dict(
        taxable_emoluments=flt(
            row.custom_mauritius_previous_taxable_emoluments_total
            or 0
        ),
        paye=flt(
            row.custom_mauritius_previous_paye_deducted or 0
        ),
        fsc=flt(
            row.custom_mauritius_previous_fsc_deducted or 0
        ),
        salary_structure_assignment=row.name,
    )
