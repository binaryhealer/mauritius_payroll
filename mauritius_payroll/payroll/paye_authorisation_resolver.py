import frappe

from frappe.utils import cint

from mauritius_payroll.payroll.paye_employee_authorisation import (
    resolve_employee_paye_authorisation,
    get_employee_paye_remuneration_type,
    FEES_ONLY,
)

from mauritius_payroll.payroll.paye_authorisation_history import (
    resolve_historical_paye_authorisation,
)


DOCTYPE = "Mauritius PAYE Authorisation"


def resolve_applicable_paye_authorisation(
    employee,
    company,
    payment_date,
    monthly_taxable,
    threshold,
    edf_present=False,
):

    employee_company = frappe.db.get_value(
        "Employee", employee, "company"
    )

    if not employee_company or employee_company != company:

        frappe.throw(
            "Employee company does not match payroll company."
        )

    remuneration_type = (
        get_employee_paye_remuneration_type(employee)
    )

    fees_only = remuneration_type == FEES_ONLY

    history_exists = bool(
        frappe.db.exists(
            DOCTYPE,
            {
                "employee": employee,
                "company": company,
                "docstatus": 1,
            },
        )
    )

    if not history_exists:

        result = resolve_employee_paye_authorisation(
            employee=employee,
            company=company,
            payment_date=payment_date,
            monthly_taxable=monthly_taxable,
            threshold=threshold,
            edf_present=edf_present,
        )

        result.update({
            "instruction_source": "Employee Legacy Configuration",
            "instruction": None,
            "history_found": False,
        })

        return result

    legacy = frappe.db.get_value(
        "Employee",
        employee,
        [
            "custom_mauritius_no_edf_paye_rate",
            "custom_mauritius_paye_authorisation_a",
            "custom_mauritius_paye_authorisation_b",
            "custom_mauritius_paye_authorisation_c",
            "custom_mauritius_paye_authorisation_date",
            "custom_mauritius_paye_revocation_date",
            "custom_mauritius_paye_authorisation_verified",
            "custom_mauritius_paye_authorisation_file",
        ],
        as_dict=True,
    )

    if any(legacy.values()):

        frappe.throw(
            "Historical PAYE instructions and legacy Employee "
            "authorisation configuration coexist. "
            "Complete the controlled authorisation migration "
            "before processing payroll."
        )

    result = resolve_historical_paye_authorisation(
        employee=employee,
        company=company,
        calculation_date=payment_date,
        monthly_taxable=monthly_taxable,
        threshold=threshold,
        fees_only=fees_only,
        edf_present=edf_present,
    )

    result.update({
        "instruction_source": "Historical PAYE Authorisation",
        "employee": employee,
        "company": company,
        "remuneration_type": remuneration_type,
        "fees_only": fees_only,
        "evidence_verified": bool(
            result.get("evidence_verified")
        ),
        "authorisation_effective_date": (
            result.get("effective_date")
        ),
        "authorisation_revocation_date": (
            result.get("effective_date")
            if result.get("instruction_type") == "Revocation"
            else None
        ),
    })

    if edf_present:

        if fees_only:
            frappe.throw(
                "Fee-only director with EDF requires manual review."
            )

        result["rate"] = 0
        result["section"] = None
        result["status"] = "EDF Applicable"

    return result
