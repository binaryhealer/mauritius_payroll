import frappe

from frappe.utils import cint, flt

from mauritius_payroll.payroll.director_remuneration import (
    DIRECTOR_FEES,
    FEES_ONLY,
    STANDARD_EMPLOYEE,
    validate_director_classification,
    validate_director_employment_relationship,
)


EMPLOYMENT_STRUCTURE = "Employment Payroll"
DIRECTOR_STRUCTURE = "Director Fees Only"

STRUCTURE_TYPE_FIELD = (
    "custom_mauritius_structure_type"
)


def get_structure_type(structure):

    return (
        structure.get(STRUCTURE_TYPE_FIELD)
        or EMPLOYMENT_STRUCTURE
    )


def validate_director_salary_structure(
    doc,
    method=None,
):

    if not doc.company:
        return

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    structure_type = get_structure_type(doc)

    if structure_type not in (
        EMPLOYMENT_STRUCTURE,
        DIRECTOR_STRUCTURE,
    ):

        frappe.throw(
            "Invalid Mauritius payroll structure type."
        )

    if structure_type != DIRECTOR_STRUCTURE:
        return

    if doc.currency != "MUR":

        frappe.throw(
            "Director fee structures must use MUR."
        )

    if doc.payroll_frequency != "Monthly":

        frappe.throw(
            "Director fee structures must use monthly payroll."
        )

    if cint(doc.salary_slip_based_on_timesheet):

        frappe.throw(
            "Director fee structures cannot be "
            "based on timesheets."
        )

    earnings = doc.get("earnings", [])

    if (
        len(earnings) != 1
        or earnings[0].salary_component
        != DIRECTOR_FEES
    ):

        frappe.throw(
            "Director Fees Only structure must contain "
            "exactly one earning: Director's Fees."
        )

    row = earnings[0]

    formula = (
        (row.formula or "")
        .replace(" ", "")
        .lower()
    )

    if (
        not cint(row.amount_based_on_formula)
        or formula not in ("base", "base*1", "1*base")
    ):

        frappe.throw(
            "Director's Fees must use the "
            "Salary Structure Assignment base formula."
        )

    if cint(row.depends_on_payment_days):

        frappe.throw(
            "Director's Fees must not depend "
            "on employee payment days."
        )

    if cint(row.statistical_component):

        frappe.throw(
            "Director's Fees cannot be a "
            "statistical earning."
        )

    deductions = doc.get("deductions", [])

    if (
        len(deductions) != 1
        or deductions[0].salary_component != "PAYE"
    ):

        frappe.throw(
            "Director Fees Only structure must contain "
            "exactly one deduction: PAYE."
        )


def validate_director_salary_structure_assignment(
    doc,
    method=None,
):

    if not doc.company:
        return

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    if not doc.employee or not doc.salary_structure:
        return

    employee = frappe.db.get_value(
        "Employee",
        doc.employee,
        [
            "company",
            "custom_mauritius_paye_remuneration_type",
            "custom_mauritius_director_capacity",
            "custom_mauritius_director_employment_status",
        ],
        as_dict=True,
    )

    if not employee or employee.company != doc.company:

        frappe.throw(
            "Employee company does not match "
            "Salary Structure Assignment company."
        )

    structure = frappe.get_doc(
        "Salary Structure",
        doc.salary_structure,
    )

    if structure.company != doc.company:

        frappe.throw(
            "Salary Structure company does not match "
            "assignment company."
        )

    structure_type = get_structure_type(structure)

    try:

        context = validate_director_classification(
            employee.custom_mauritius_paye_remuneration_type,
            employee.custom_mauritius_director_capacity,
        )

        validate_director_employment_relationship(
            context,
            employee.custom_mauritius_director_employment_status,
        )

    except ValueError as error:

        frappe.throw(str(error))

    if context["fees_only"]:

        if structure_type != DIRECTOR_STRUCTURE:

            frappe.throw(
                "Fee-only directors require a "
                "Director Fees Only Salary Structure."
            )

        if flt(doc.base) < 0:

            frappe.throw(
                "Director fee assignment base "
                "cannot be negative."
            )

        validate_director_salary_structure(structure)

        if flt(doc.get("leave_encashment_amount_per_day")):

            frappe.throw(
                "Fee-only director assignments cannot "
                "contain an employment leave encashment rate."
            )

    elif structure_type == DIRECTOR_STRUCTURE:

        frappe.throw(
            "Director Fees Only Salary Structure "
            "cannot be assigned to an employee "
            "receiving employment remuneration."
        )

    if context["remuneration_type"] == STANDARD_EMPLOYEE:

        if any(
            row.salary_component == DIRECTOR_FEES
            for row in structure.get("earnings", [])
        ):

            frappe.throw(
                "Standard Employee Salary Structure "
                "cannot contain Director's Fees."
            )
