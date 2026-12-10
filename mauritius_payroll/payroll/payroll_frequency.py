"""
Mauritius Phase 1 payroll frequency safeguards.

Monthly payroll is supported.
Other payroll frequencies require a future implementation.

These controls apply only to Mauritius companies.
"""

import frappe
from frappe import _


SUPPORTED_FREQUENCY = "Monthly"


def is_mauritius_company(company):

    if not company:
        return False

    return frappe.get_cached_value(
        "Company",
        company,
        "country",
    ) == "Mauritius"


def require_monthly_payroll(
    company,
    frequency,
    context="Payroll",
):

    if not is_mauritius_company(company):
        return

    if frequency != SUPPORTED_FREQUENCY:

        frappe.throw(
            _(
                "Mauritius Payroll currently supports monthly "
                "payroll only. {0} uses payroll frequency: {1}. "
                "Please use a Monthly Salary Structure. "
                "Other payroll frequencies are not yet supported."
            ).format(
                context,
                frequency or _("Not set"),
            ),
            title=_("Unsupported Payroll Frequency"),
        )


def validate_salary_structure(doc, method=None):

    require_monthly_payroll(
        doc.company,
        doc.payroll_frequency,
        "Salary Structure",
    )

    if is_mauritius_company(doc.company):

        from mauritius_payroll.payroll.contractual_basic import (
            validate_contractual_basic_structure,
        )

        validate_contractual_basic_structure(doc)


def validate_linked_salary_structure(doc):

    if not is_mauritius_company(doc.company):
        return

    if not doc.salary_structure:
        return

    structure = frappe.db.get_value(
        "Salary Structure",
        doc.salary_structure,
        ["company", "payroll_frequency"],
        as_dict=True,
    )

    if not structure:
        frappe.throw(
            _("The selected Salary Structure does not exist.")
        )

    if structure.company != doc.company:
        frappe.throw(
            _(
                "The Salary Structure must belong to "
                "the same company as the payroll document."
            )
        )

    require_monthly_payroll(
        doc.company,
        structure.payroll_frequency,
        "Linked Salary Structure",
    )

    from mauritius_payroll.payroll.contractual_basic import (
        validate_contractual_basic_structure,
    )

    validate_contractual_basic_structure(
        frappe.get_doc(
            "Salary Structure",
            doc.salary_structure,
        )
    )

    return structure


def validate_salary_structure_assignment(
    doc,
    method=None,
):

    validate_linked_salary_structure(doc)


def validate_payroll_entry(doc, method=None):

    require_monthly_payroll(
        doc.company,
        doc.payroll_frequency,
        "Payroll Entry",
    )


def prepare_salary_slip_frequency(doc, method=None):
    """
    Early validation before native HRMS calculation.

    A missing frequency may be resolved from an explicitly
    linked monthly structure. If the structure has not yet
    been loaded, native HRMS may complete initialization.
    Final calculation and submission remain strictly guarded.
    """

    if not is_mauritius_company(doc.company):
        return

    structure = validate_linked_salary_structure(doc)

    if not doc.payroll_frequency and structure:
        doc.payroll_frequency = structure.payroll_frequency

    if doc.payroll_frequency:
        require_monthly_payroll(
            doc.company,
            doc.payroll_frequency,
            "Salary Slip",
        )


def validate_salary_slip_frequency(doc, method=None):

    if not is_mauritius_company(doc.company):
        return

    require_monthly_payroll(
        doc.company,
        doc.payroll_frequency,
        "Salary Slip",
    )

    validate_linked_salary_structure(doc)
