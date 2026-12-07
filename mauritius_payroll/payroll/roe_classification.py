"""Independent annual ROE classification safeguards."""

import frappe

from frappe import _
from frappe.utils import cint

from mauritius_payroll.payroll.salary_component import (
    get_classification_signature,
)


CLASSIFICATION_FIELD = (
    "custom_mauritius_roe_classification"
)

REVIEW_FIELD = (
    "custom_mauritius_roe_reviewed"
)


ROE_CLASSIFICATIONS = (
    "Salary / Wages / Allowances / Bonus",
    "Entertainment Allowance",
    "Transport / Travelling",
    "Other Expense Reimbursement",
    "Car Benefit",
    "House Benefit",
    "Tax Benefit",
    "Other Benefit",
    "Lump Sum",
    "Retirement Pension / Annuity",
    "Fringe Benefit Breakdown",
    "Arrear Breakdown",
    "Manual Review",
)


ROE_COLUMN_MAPPING = {
    "Salary / Wages / Allowances / Bonus": 4,
    "Entertainment Allowance": 5,
    "Transport / Travelling": 6,
    "Other Expense Reimbursement": 7,
    "Car Benefit": 8,
    "House Benefit": 9,
    "Tax Benefit": 10,
    "Other Benefit": 11,
    "Lump Sum": 12,
    "Retirement Pension / Annuity": 13,
}


def get_roe_classification_signature(doc):

    return (
        get_classification_signature(doc),
        (
            doc.get(CLASSIFICATION_FIELD) or ""
        ).strip(),
        (
            doc.get(
                "custom_mauritius_mra_reporting_classification"
            ) or ""
        ).strip(),
    )


def validate_roe_classification(doc):

    if not doc.meta.has_field(CLASSIFICATION_FIELD):
        return

    if not doc.meta.has_field(REVIEW_FIELD):
        return

    classification = (
        doc.get(CLASSIFICATION_FIELD) or ""
    ).strip()

    if (
        classification
        and classification not in ROE_CLASSIFICATIONS
    ):

        frappe.throw(
            _("Invalid ROE Reporting Classification.")
        )

    is_earning = doc.get("type") == "Earning"

    is_statistical = cint(
        doc.get("statistical_component")
    )

    if not is_earning or is_statistical:

        if classification:

            frappe.throw(
                _(
                    "ROE classifications can only be "
                    "assigned to non-statistical earnings."
                )
            )

        doc.set(REVIEW_FIELD, 0)
        return

    if doc.is_new():

        doc.set(REVIEW_FIELD, 0)

    else:

        previous = doc.get_doc_before_save()

        if previous and (
            get_roe_classification_signature(previous)
            != get_roe_classification_signature(doc)
        ):

            doc.set(REVIEW_FIELD, 0)

            frappe.msgprint(
                _(
                    "Annual reporting classification or "
                    "payroll treatment has changed. "
                    "Review the ROE classification again."
                ),
                indicator="orange",
            )

    if classification in ("", "Manual Review"):

        doc.set(REVIEW_FIELD, 0)
        return

    if not cint(doc.get(REVIEW_FIELD)):
        return

    if not cint(
        doc.get("custom_mauritius_classification_reviewed")
    ):

        frappe.throw(
            _(
                "Complete the Mauritius statutory "
                "classification review before approving ROE."
            )
        )

    transport = (
        doc.get(
            "custom_mauritius_transport_treatment"
        ) or ""
    ).strip()

    if transport and classification != "Transport / Travelling":

        frappe.throw(
            _(
                "Existing Mauritius transport earnings "
                "must use the Transport / Travelling "
                "ROE classification."
            )
        )

    if (
        classification == "Transport / Travelling"
        and doc.name in (
            "Basic",
            "Statutory EOY Bonus",
            "Overtime",
            "Sales Commission",
        )
    ):

        frappe.throw(
            _(
                "This standard earning cannot be "
                "classified as travelling allowance."
            )
        )

    if (
        doc.name == "Fringe Benefit"
        and classification != "Fringe Benefit Breakdown"
    ):

        frappe.throw(
            _(
                "The standard Fringe Benefit component "
                "must retain its annual benefit breakdown."
            )
        )

    if (
        doc.name == "Arrear"
        and classification != "Arrear Breakdown"
    ):

        frappe.throw(
            _(
                "The standard Arrear component must "
                "retain its annual arrear breakdown."
            )
        )

    if (
        doc.name != "Fringe Benefit"
        and classification == "Fringe Benefit Breakdown"
    ):

        frappe.throw(
            _(
                "Fringe Benefit Breakdown is reserved "
                "for the standard combined Fringe Benefit "
                "component."
            )
        )

    if (
        doc.name != "Arrear"
        and classification == "Arrear Breakdown"
    ):

        frappe.throw(
            _(
                "Arrear Breakdown is reserved for "
                "the standard Arrear component."
            )
        )
