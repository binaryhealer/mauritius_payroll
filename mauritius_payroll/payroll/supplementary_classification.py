import frappe

from decimal import Decimal
from frappe.utils import cint

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


STANDARD_PREVIEW_COMPONENTS = {
    "Overtime",
    "Sales Commission",
}


SPECIAL_COMPONENTS = {
    "Basic": "Basic salary requires regular payroll reconciliation.",
    "Arrear": "Use the dedicated Mauritius arrears engine.",
    "Fringe Benefit": "Use the dedicated fringe benefit engine.",
    "Leave Encashment": "Use the dedicated leave encashment workflow.",
    "Director's Fees": "Director remuneration requires separate review.",
    "Statutory EOY Bonus": "Prescribed bonus requires special processing.",
}


def classify_supplementary_earning(
    salary_component,
    gross_amount,
):
    """
    Development-only supplementary earning classification.

    Returns configured contribution bases, not actual
    statutory contribution liabilities.

    Does not recognise earnings or authorise payments.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Supplementary classification is restricted "
            "to development testing."
        )

    amount = as_amount(gross_amount)

    if amount <= 0:
        frappe.throw(
            "Supplementary gross amount must be positive."
        )

    component = frappe.get_doc(
        "Salary Component",
        salary_component,
    )

    component.check_permission("read")

    if (
        component.type != "Earning"
        or cint(component.disabled)
        or cint(component.statistical_component)
    ):
        frappe.throw(
            "An active non-statistical earning component "
            "is required."
        )

    csg_treatment = (
        component.custom_mauritius_csg_treatment or ""
    )

    transport_treatment = (
        component.custom_mauritius_transport_treatment or ""
    )

    zero = Decimal("0")

    reasons = []

    if component.name in SPECIAL_COMPONENTS:
        reasons.append(
            SPECIAL_COMPONENTS[component.name]
        )

    if transport_treatment:
        reasons.append(
            "Transport exemption requires the dedicated "
            "Mauritius transport calculation."
        )

    if csg_treatment == "Prescribed EOY Bonus":
        reasons.append(
            "Prescribed bonus requires separate processing."
        )

    if csg_treatment not in (
        "",
        "Regular Remuneration",
        "Prescribed EOY Bonus",
    ):
        reasons.append(
            "Unknown CSG treatment."
        )

    if component.name not in STANDARD_PREVIEW_COMPONENTS:
        reasons.append(
            "Component is not enabled for standard "
            "supplementary calculation previews."
        )

    supported = not reasons

    configured_bases = {
        "taxable_amount": (
            amount
            if cint(component.is_tax_applicable)
            else zero
        ),
        "csg_regular_base": (
            amount
            if csg_treatment == "Regular Remuneration"
            else zero
        ),
        "csg_prescribed_bonus_base": (
            amount
            if csg_treatment == "Prescribed EOY Bonus"
            else zero
        ),
        "nsf_base": (
            amount
            if cint(component.custom_mauritius_nsf_base)
            else zero
        ),
        "hrdc_base": (
            amount
            if cint(component.custom_mauritius_hrdc_levy_base)
            else zero
        ),
        "prgf_base": (
            amount
            if cint(component.custom_mauritius_prgf_base)
            else zero
        ),
        "eoy_qualifying_earnings": (
            amount
            if cint(
                component.custom_mauritius_eoy_bonus_qualifying_earning
            )
            else zero
        ),
    }

    return {
        "salary_component": component.name,
        "gross_amount": amount,
        "is_tax_applicable": bool(
            cint(component.is_tax_applicable)
        ),
        "csg_treatment": csg_treatment,
        "transport_treatment": transport_treatment,
        "configured_bases": configured_bases,
        "standard_preview_supported": supported,
        "calculation_bases": (
            dict(configured_bases)
            if supported
            else None
        ),
        "classification_status": (
            "Standard Preview"
            if supported
            else "Manual Review Required"
        ),
        "review_reasons": reasons,
        "statutory_compliance_verified": False,
        "contributions_calculated": False,
        "preview_only": True,
        "development_only": True,
        "authorised_for_payment": False,
        "payment_recognised": False,
    }
