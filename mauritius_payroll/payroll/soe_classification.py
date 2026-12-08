"""Mauritius Statement of Emoluments classification."""

CLASSIFICATION_FIELD = "custom_mauritius_soe_classification"

REVIEW_FIELD = "custom_mauritius_soe_reviewed"


SOE_FIELDS = (
    "salary_wages_remuneration",
    "bonuses",
    "housing_allowance",
    "entertainment_allowance",
    "transport_allowance",
    "travelling_expense_reimbursement",
    "other_allowances",
    "personal_expense_reimbursement",
    "overseas_passage_benefit",
    "fringe_benefits",
    "lump_sum",
    "retirement_pension_annuity",
)


SOE_CLASSIFICATION_MAPPING = {
    "Salary / Wages / Remuneration":
        "salary_wages_remuneration",

    "Bonus":
        "bonuses",

    "Rent / Housing Allowance":
        "housing_allowance",

    "Entertainment Allowance":
        "entertainment_allowance",

    "Transport / Travelling Allowance":
        "transport_allowance",

    "Travelling Expense Reimbursement":
        "travelling_expense_reimbursement",

    "Other Allowances":
        "other_allowances",

    "Personal / Private Expense Reimbursement":
        "personal_expense_reimbursement",

    "Overseas Passage Benefit":
        "overseas_passage_benefit",

    "Fringe Benefit":
        "fringe_benefits",

    "Lump Sum":
        "lump_sum",

    "Retirement Pension / Annuity":
        "retirement_pension_annuity",
}


SOE_SPECIAL_CLASSIFICATIONS = (
    "Fringe Benefit Breakdown",
    "Arrear Breakdown",
    "Manual Review",
)


SOE_CLASSIFICATIONS = (
    tuple(SOE_CLASSIFICATION_MAPPING)
    + SOE_SPECIAL_CLASSIFICATIONS
)


SOE_DETAIL_REQUIRED = (
    "transport_allowance",
    "other_allowances",
    "personal_expense_reimbursement",
    "overseas_passage_benefit",
    "fringe_benefits",
    "retirement_pension_annuity",
)


STANDARD_COMPONENT_SUGGESTIONS = {
    "Basic":
        "Salary / Wages / Remuneration",

    "Overtime":
        "Salary / Wages / Remuneration",

    "Sales Commission":
        "Salary / Wages / Remuneration",

    "Leave Encashment":
        "Salary / Wages / Remuneration",

    "Statutory EOY Bonus":
        "Bonus",

    "Bus Fare":
        "Transport / Travelling Allowance",

    "Transport Allowance":
        "Transport / Travelling Allowance",

    "Fringe Benefit":
        "Fringe Benefit Breakdown",

    "Arrear":
        "Arrear Breakdown",

    "Director's Fees":
        "Manual Review",
}


def suggest_soe_classification(component_name):

    return {
        "classification": STANDARD_COMPONENT_SUGGESTIONS.get(
            component_name,
            "Manual Review",
        ),
        "reviewed": False,
        "review_required": True,
    }


def get_soe_financial_field(classification):

    return SOE_CLASSIFICATION_MAPPING.get(
        classification
    )


def requires_soe_details(classification):

    return (
        get_soe_financial_field(classification)
        in SOE_DETAIL_REQUIRED
        or classification == "Fringe Benefit Breakdown"
    )



# Compatibility with reviewed ROE classifications.
# These mappings are reporting safeguards, not tax rules.

ROE_COMPATIBILITY = {
    "Salary / Wages / Remuneration": (
        "Salary / Wages / Allowances / Bonus",
    ),
    "Bonus": (
        "Salary / Wages / Allowances / Bonus",
    ),
    "Rent / Housing Allowance": (
        "Salary / Wages / Allowances / Bonus",
    ),
    "Entertainment Allowance": (
        "Entertainment Allowance",
    ),
    "Transport / Travelling Allowance": (
        "Transport / Travelling",
    ),
    "Travelling Expense Reimbursement": (
        "Transport / Travelling",
    ),
    "Other Allowances": (
        "Salary / Wages / Allowances / Bonus",
    ),
    "Personal / Private Expense Reimbursement": (
        "Other Expense Reimbursement",
    ),
    "Overseas Passage Benefit": (
        "Other Benefit",
        "Other Expense Reimbursement",
    ),
    "Fringe Benefit": (
        "Car Benefit",
        "House Benefit",
        "Tax Benefit",
        "Other Benefit",
    ),
    "Fringe Benefit Breakdown": (
        "Fringe Benefit Breakdown",
    ),
    "Arrear Breakdown": (
        "Arrear Breakdown",
    ),
    "Lump Sum": (
        "Lump Sum",
    ),
    "Retirement Pension / Annuity": (
        "Retirement Pension / Annuity",
    ),
}


def get_soe_classification_signature(doc):

    from frappe.utils import cint

    from mauritius_payroll.payroll.salary_component import (
        get_classification_signature,
    )

    return (
        get_classification_signature(doc),
        (doc.get(CLASSIFICATION_FIELD) or "").strip(),
        (
            doc.get(
                "custom_mauritius_roe_classification"
            ) or ""
        ).strip(),
        (
            doc.get(
                "custom_mauritius_mra_reporting_classification"
            ) or ""
        ).strip(),
        cint(
            doc.get(
                "custom_mauritius_classification_reviewed"
            )
        ),
        cint(
            doc.get(
                "custom_mauritius_roe_reviewed"
            )
        ),
        cint(
            doc.get(
                "custom_mauritius_mra_reporting_reviewed"
            )
        ),
    )


def validate_soe_classification(doc):

    import frappe

    from frappe import _
    from frappe.utils import cint

    if not doc.meta.has_field(CLASSIFICATION_FIELD):
        return

    if not doc.meta.has_field(REVIEW_FIELD):
        return

    classification = (
        doc.get(CLASSIFICATION_FIELD) or ""
    ).strip()

    if (
        classification
        and classification not in SOE_CLASSIFICATIONS
    ):

        frappe.throw(
            _("Invalid SOE Reporting Classification.")
        )

    is_earning = doc.get("type") == "Earning"

    is_statistical = cint(
        doc.get("statistical_component")
    )

    if not is_earning or is_statistical:

        if classification:

            frappe.throw(
                _(
                    "SOE classifications can only be "
                    "assigned to non-statistical earnings."
                )
            )

        doc.set(REVIEW_FIELD, 0)

        return

    if doc.is_new():

        doc.set(REVIEW_FIELD, 0)

        if (
            not classification
            and doc.name in STANDARD_COMPONENT_SUGGESTIONS
        ):

            classification = (
                STANDARD_COMPONENT_SUGGESTIONS[doc.name]
            )

            doc.set(
                CLASSIFICATION_FIELD,
                classification,
            )

    else:

        previous = doc.get_doc_before_save()

        if previous and (
            get_soe_classification_signature(previous)
            != get_soe_classification_signature(doc)
        ):

            doc.set(REVIEW_FIELD, 0)

            frappe.msgprint(
                _(
                    "SOE classification or related payroll "
                    "treatment has changed. Review the "
                    "SOE classification again."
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
                "classification review before approving SOE."
            )
        )

    transport = (
        doc.get(
            "custom_mauritius_transport_treatment"
        ) or ""
    ).strip()

    if (
        transport
        and classification != "Transport / Travelling Allowance"
    ):

        frappe.throw(
            _(
                "Existing statutory transport allowances "
                "must retain their SOE transport classification."
            )
        )

    csg = (
        doc.get(
            "custom_mauritius_csg_treatment"
        ) or ""
    ).strip()

    if (
        csg == "Prescribed EOY Bonus"
        and classification != "Bonus"
    ):

        frappe.throw(
            _("Prescribed EOY Bonus must be classified as Bonus.")
        )

    required = {
        "Basic": "Salary / Wages / Remuneration",
        "Overtime": "Salary / Wages / Remuneration",
        "Sales Commission": "Salary / Wages / Remuneration",
        "Statutory EOY Bonus": "Bonus",
        "Fringe Benefit": "Fringe Benefit Breakdown",
        "Arrear": "Arrear Breakdown",
    }

    expected = required.get(doc.name)

    if expected and classification != expected:

        frappe.throw(
            _(
                "The standard component {0} must use "
                "SOE classification {1}."
            ).format(doc.name, expected)
        )

    if (
        classification == "Fringe Benefit Breakdown"
        and doc.name != "Fringe Benefit"
    ):

        frappe.throw(
            _(
                "Fringe Benefit Breakdown is reserved "
                "for the combined Fringe Benefit component."
            )
        )

    if (
        classification == "Arrear Breakdown"
        and doc.name != "Arrear"
    ):

        frappe.throw(
            _(
                "Arrear Breakdown is reserved "
                "for the standard Arrear component."
            )
        )

    if doc.name == "Director's Fees":

        frappe.throw(
            _(
                "Director remuneration requires separate "
                "SOE reporting review."
            )
        )

    if cint(
        doc.get("custom_mauritius_roe_reviewed")
    ):

        roe = (
            doc.get(
                "custom_mauritius_roe_classification"
            ) or ""
        ).strip()

        compatible = ROE_COMPATIBILITY.get(
            classification, ()
        )

        if roe not in compatible:

            frappe.throw(
                _(
                    "SOE and ROE reporting classifications "
                    "are inconsistent. Review both classifications."
                )
            )
