import frappe

from frappe import _
from frappe.utils import cint


CONTRIBUTION_FLAGS = {
    "custom_mauritius_nsf_base": "NSF Base",
    "custom_mauritius_hrdc_levy_base": "HRDC Levy Base",
    "custom_mauritius_prgf_base": "PRGF Base",
    "custom_mauritius_eoy_bonus_qualifying_earning":
        "EOY Bonus Qualifying Earning",
}


VALID_CSG_TREATMENTS = {
    "",
    "Regular Remuneration",
    "Prescribed EOY Bonus",
}


VALID_TRANSPORT_TREATMENTS = {
    "",
    "Private Car Transport Allowance",
    "Bus / Public Transport Fare",
}


def validate_mauritius_salary_component(doc, method=None):
    """Validate structural Mauritius payroll classifications."""

    csg_treatment = (
        doc.get("custom_mauritius_csg_treatment") or ""
    ).strip()

    transport_treatment = (
        doc.get("custom_mauritius_transport_treatment") or ""
    ).strip()

    if csg_treatment not in VALID_CSG_TREATMENTS:
        frappe.throw(
            _("Invalid Mauritius CSG Treatment.")
        )

    if transport_treatment not in VALID_TRANSPORT_TREATMENTS:
        frappe.throw(
            _("Invalid Mauritius Transport Treatment.")
        )

    selected_flags = [
        label
        for fieldname, label in CONTRIBUTION_FLAGS.items()
        if cint(doc.get(fieldname))
    ]

    if csg_treatment:
        selected_flags.append("CSG Treatment")

    if transport_treatment:
        selected_flags.append("Transport Treatment")

    if doc.get("type") != "Earning" and selected_flags:
        frappe.throw(
            _(
                "Mauritius earnings classifications cannot "
                "be applied to a non-earning Salary Component: {0}"
            ).format(", ".join(selected_flags))
        )

    if cint(doc.get("statistical_component")) and selected_flags:
        frappe.throw(
            _(
                "Mauritius earnings classifications cannot "
                "be applied to a statistical Salary Component: {0}"
            ).format(", ".join(selected_flags))
        )

    if (
        csg_treatment == "Prescribed EOY Bonus"
        and transport_treatment
    ):
        frappe.throw(
            _(
                "A prescribed EOY bonus cannot also be "
                "classified as a transport allowance."
            )
        )

    reset_classification_review_if_changed(doc)

    validate_mra_reporting_classification(doc)

    from mauritius_payroll.payroll.roe_classification import (
        validate_roe_classification,
    )

    validate_roe_classification(doc)

    from mauritius_payroll.payroll.soe_classification import (
        validate_soe_classification,
    )

    validate_soe_classification(doc)


REVIEW_FIELD = "custom_mauritius_classification_reviewed"

REVIEW_CHECK_FIELDS = (
    "is_tax_applicable",
    "statistical_component",
    "do_not_include_in_total",
    "do_not_include_in_accounts",
    "exempted_from_income_tax",
    "is_flexible_benefit",
    "depends_on_payment_days",
    "custom_mauritius_nsf_base",
    "custom_mauritius_hrdc_levy_base",
    "custom_mauritius_prgf_base",
    "custom_mauritius_eoy_bonus_qualifying_earning",
)

REVIEW_TEXT_FIELDS = (
    "type",
    "custom_mauritius_csg_treatment",
    "custom_mauritius_transport_treatment",
)


def get_classification_signature(doc):

    return (
        tuple(
            cint(doc.get(field))
            for field in REVIEW_CHECK_FIELDS
        ),
        tuple(
            (doc.get(field) or "").strip()
            for field in REVIEW_TEXT_FIELDS
        ),
    )


def reset_classification_review_if_changed(doc):

    if not doc.meta.has_field(REVIEW_FIELD):
        return

    if (
        doc.get("type") != "Earning"
        or cint(doc.get("statistical_component"))
    ):
        doc.set(REVIEW_FIELD, 0)
        return

    # Every new earning requires its own explicit review.
    # Never inherit approval from a copied or imported document.
    if doc.is_new():
        doc.set(REVIEW_FIELD, 0)
        return

    previous = doc.get_doc_before_save()

    if previous and (
        get_classification_signature(previous)
        != get_classification_signature(doc)
    ):
        doc.set(REVIEW_FIELD, 0)

        frappe.msgprint(
            _(
                "Mauritius statutory classification has changed. "
                "Review the updated treatment and confirm "
                "the review before using this component in payroll."
            ),
            indicator="orange",
        )


def validate_salary_slip_classification_review(
    doc, method=None
):
    """Prevent payroll use of unreviewed earning components."""

    if not frappe.get_meta(
        "Salary Component"
    ).has_field(REVIEW_FIELD):
        frappe.throw(
            _(
                "Mauritius classification review fields "
                "are not installed. Complete payroll setup."
            )
        )

    pending = set()

    for row in doc.get("earnings", []):

        name = row.get("salary_component")

        if not name:
            continue

        component = frappe.get_cached_doc(
            "Salary Component", name
        )

        if component.get("type") != "Earning":
            frappe.throw(
                _(
                    "Non-earning Salary Component found "
                    "in Salary Slip earnings: {0}"
                ).format(name)
            )

        if cint(component.get("statistical_component")):
            continue

        if not cint(component.get(REVIEW_FIELD)):
            pending.add(name)

    if pending:
        frappe.throw(
            _(
                "Mauritius statutory classification review "
                "is required for: {0}. Open the Salary Component, "
                "review its statutory treatment and confirm "
                "the classification review."
            ).format(", ".join(sorted(pending))),
            title=_("Salary Component Review Required"),
        )

# -------------------------------------------------------------------
# Independent MRA reporting classification
# -------------------------------------------------------------------

MRA_REPORTING_CLASSIFICATION_FIELD = (
    "custom_mauritius_mra_reporting_classification"
)

MRA_REPORTING_REVIEW_FIELD = (
    "custom_mauritius_mra_reporting_reviewed"
)

MRA_REPORTING_CLASSIFICATIONS = (
    "Ordinary Earnings",
    "Wage Relativity Adjustment",
    "Special Allowance 2024",
    "Travelling Allowance",
    "Fringe Benefit",
    "Prescribed EOY Bonus",
    "Other Bonus",
    "Arrear",
    "Director's Fees",
    "Manual Review",
)


def get_mra_reporting_classification_signature(doc):

    return (
        get_classification_signature(doc),
        (
            doc.get(
                MRA_REPORTING_CLASSIFICATION_FIELD
            ) or ""
        ).strip(),
    )


def validate_mra_reporting_classification(doc):

    if not doc.meta.has_field(
        MRA_REPORTING_CLASSIFICATION_FIELD
    ):
        return

    if not doc.meta.has_field(
        MRA_REPORTING_REVIEW_FIELD
    ):
        return

    classification = (
        doc.get(
            MRA_REPORTING_CLASSIFICATION_FIELD
        ) or ""
    ).strip()

    reviewed = cint(
        doc.get(MRA_REPORTING_REVIEW_FIELD)
    )

    is_earning = (
        doc.get("type") == "Earning"
    )

    is_statistical = cint(
        doc.get("statistical_component")
    )

    if classification and (
        classification not in
        MRA_REPORTING_CLASSIFICATIONS
    ):

        frappe.throw(
            _("Invalid MRA Reporting Classification.")
        )

    if not is_earning or is_statistical:

        if classification:

            frappe.throw(
                _(
                    "MRA reporting classifications can "
                    "only be applied to non-statistical "
                    "earning Salary Components."
                )
            )

        doc.set(MRA_REPORTING_REVIEW_FIELD, 0)

        return

    # Reset approval when a new component is created.

    if doc.is_new():

        doc.set(MRA_REPORTING_REVIEW_FIELD, 0)

    else:

        previous = doc.get_doc_before_save()

        if previous and (
            get_mra_reporting_classification_signature(previous)
            != get_mra_reporting_classification_signature(doc)
        ):

            doc.set(MRA_REPORTING_REVIEW_FIELD, 0)

            frappe.msgprint(
                _(
                    "MRA reporting classification or statutory "
                    "treatment has changed. Review the reporting "
                    "classification again before statutory export."
                ),
                indicator="orange",
            )

    # Incomplete classifications can be saved but cannot
    # be approved for reporting.

    if classification in ("", "Manual Review"):

        doc.set(MRA_REPORTING_REVIEW_FIELD, 0)

        return

    # Check compatibility with existing payroll treatment
    # only when reporting approval is requested.
    #
    # This does not change any statutory calculation flags.

    if not cint(
        doc.get(MRA_REPORTING_REVIEW_FIELD)
    ):
        return

    transport = (
        doc.get(
            "custom_mauritius_transport_treatment"
        ) or ""
    ).strip()

    csg_treatment = (
        doc.get(
            "custom_mauritius_csg_treatment"
        ) or ""
    ).strip()

    if bool(transport) != (
        classification == "Travelling Allowance"
    ):

        frappe.throw(
            _(
                "MRA travelling allowance classification "
                "must agree with the existing Mauritius "
                "Transport Treatment."
            )
        )

    if (
        csg_treatment == "Prescribed EOY Bonus"
    ) != (
        classification == "Prescribed EOY Bonus"
    ):

        frappe.throw(
            _(
                "MRA prescribed EOY bonus classification "
                "must agree with the existing Mauritius "
                "CSG Treatment."
            )
        )

    if (
        doc.name == "Arrear"
        and classification != "Arrear"
    ):

        frappe.throw(
            _(
                "The standard Arrear component must "
                "retain its Arrear reporting classification."
            )
        )

    if (
        doc.name == "Fringe Benefit"
        and classification != "Fringe Benefit"
    ):

        frappe.throw(
            _(
                "The standard Fringe Benefit component "
                "must retain its Fringe Benefit reporting "
                "classification."
            )
        )
