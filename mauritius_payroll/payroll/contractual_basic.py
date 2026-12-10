"""
Contractual Basic salary safeguards for Mauritius payroll.

Employment payroll uses the Salary Structure Assignment
base as the contractual monthly Basic salary.

Director Fees Only structures retain their own validation.
"""

import frappe

from frappe import _
from frappe.utils import cint

from mauritius_payroll.payroll.director_salary_structure import (
    get_structure_type,
    validate_director_salary_structure,
    EMPLOYMENT_STRUCTURE,
    DIRECTOR_STRUCTURE,
)


def get_contractual_basic_structure_issues(structure):

    issues = []

    basic_rows = [
        row
        for row in structure.get("earnings", [])
        if row.salary_component == "Basic"
    ]

    if len(basic_rows) != 1:

        issues.append(
            "Exactly one Basic earning row is required"
        )

        return issues

    basic = basic_rows[0]

    if not cint(basic.amount_based_on_formula):

        issues.append(
            "Basic must be calculated using a formula"
        )

    formula = "".join(
        (basic.formula or "").split()
    )

    if formula not in (
        "base",
        "base*1",
        "1*base",
    ):

        issues.append(
            "Basic must use the Salary Structure Assignment "
            "base formula"
        )

    if not cint(basic.depends_on_payment_days):

        issues.append(
            "Basic must depend on payment days"
        )

    if cint(basic.statistical_component):

        issues.append(
            "Basic cannot be a statistical component"
        )

    if (basic.condition or "").strip():

        issues.append(
            "Basic cannot have a conditional formula"
        )

    return issues


def validate_contractual_basic_structure(structure):

    country = frappe.get_cached_value(
        "Company",
        structure.company,
        "country",
    )

    if country != "Mauritius":
        return

    structure_type = get_structure_type(structure)

    if structure_type == DIRECTOR_STRUCTURE:

        validate_director_salary_structure(structure)

        return

    if structure_type != EMPLOYMENT_STRUCTURE:

        frappe.throw(
            _("Invalid Mauritius payroll structure type.")
        )

    issues = get_contractual_basic_structure_issues(
        structure
    )

    if issues:

        frappe.throw(
            _(
                "Unsupported Mauritius contractual Basic "
                "salary configuration in Salary Structure {0}: {1}"
            ).format(
                structure.name or _("New Salary Structure"),
                "; ".join(issues),
            ),
            title=_("Invalid Contractual Basic Salary"),
        )



def validate_historical_assignment_basic(
    assignment,
    company,
):
    """
    Validate the contractual salary basis without
    changing historical documents or effective dates.
    """

    if not assignment.salary_structure:

        frappe.throw(
            _("Historical Salary Structure is missing.")
        )

    structure = frappe.get_doc(
        "Salary Structure",
        assignment.salary_structure,
    )

    if structure.company != company:

        frappe.throw(
            _("Historical Salary Structure belongs "
              "to another company.")
        )

    if get_structure_type(structure) == DIRECTOR_STRUCTURE:

        frappe.throw(
            _("Director Fees Only is not an employment "
              "contractual Basic salary. Manual review "
              "is required.")
        )

    validate_contractual_basic_structure(structure)
