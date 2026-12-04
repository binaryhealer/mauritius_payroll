import frappe

from frappe.utils import getdate, get_first_day, get_last_day

from mauritius_payroll.payroll.supplementary_classification import (
    classify_supplementary_earning,
)

from mauritius_payroll.payroll.supplementary_history import (
    preview_supplementary_payment_history,
)

from mauritius_payroll.payroll.supplementary_paye_preview import (
    simulate_supplementary_no_edf_paye,
    simulate_supplementary_edf_paye,
)

from mauritius_payroll.payroll import salary_slip as ss


def preview_supplementary_calculation(doc):

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Supplementary financial preview is restricted "
            "to development testing."
        )

    doc.check_permission("read")

    employee = frappe.get_doc("Employee", doc.employee)
    employee.check_permission("read")

    if employee.company != doc.company:
        frappe.throw("Employee and Company do not match.")

    classification = classify_supplementary_earning(
        doc.salary_component,
        doc.gross_amount,
    )

    history = preview_supplementary_payment_history(doc)

    reasons = list(history["review_reasons"])

    result = {
        "employee": doc.employee,
        "company": doc.company,
        "payment_date": str(doc.payment_date),
        "salary_component": doc.salary_component,
        "gross_amount": doc.gross_amount,
        "classification": classification,
        "history": history,
        "estimated_paye": None,
        "paye_calculation": None,
        "reference_salary_slip": None,
        "review_reasons": reasons,
        "calculation_status": "Manual Review Required",
        "verified": False,
        "preview_only": True,
        "financial_calculation_complete": False,
        "contributions_calculated": False,
        "authorised_for_payment": False,
        "payment_recognised": False,
    }

    if not classification["standard_preview_supported"]:

        reasons.extend(classification["review_reasons"])

        return result

    taxable = classification[
        "calculation_bases"
    ]["taxable_amount"]

    result["estimated_taxable_amount"] = taxable

    date = getdate(doc.payment_date)

    slips = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": doc.employee,
            "company": doc.company,
            "docstatus": 1,
            "start_date": [">=", get_first_day(date)],
            "end_date": ["<=", get_last_day(date)],
            "posting_date": ["<=", date],
        },
        fields=["name"],
        order_by="posting_date desc",
        limit=2,
    )

    if len(slips) != 1:

        reasons.append(
            "Exactly one earlier submitted regular Salary Slip "
            "in the intended payment month is required "
            "for this initial financial preview."
        )

        return result

    slip = frappe.get_doc("Salary Slip", slips[0].name)

    slip.check_permission("read")

    if slip.payroll_frequency != "Monthly":

        reasons.append("Only monthly payroll is supported.")

        return result

    result["reference_salary_slip"] = slip.name

    periods = frappe.get_all(
        "Payroll Period",
        filters={
            "company": doc.company,
            "start_date": ["<=", date],
            "end_date": [">=", date],
        },
        fields=["name"],
    )

    if len(periods) != 1:

        reasons.append(
            "Exactly one applicable Payroll Period is required."
        )

        return result

    # Resolve the existing read-only Payroll Period.
    resolved_period = slip.payroll_period

    resolved_name = (
        resolved_period
        if isinstance(resolved_period, str)
        else getattr(resolved_period, "name", None)
    )

    if resolved_name != periods[0].name:

        reasons.append(
            "Salary Slip Payroll Period could not be reconciled."
        )

        return result

    declaration = ss.get_effective_mauritius_edf(slip)

    has_edf = ss.has_submitted_mauritius_edf(slip)

    if has_edf and declaration is None:

        reasons.append(
            "Temporary EDF carry-forward requires "
            "separate review."
        )

        return result

    if has_edf:

        calculation = simulate_supplementary_edf_paye(
            salary_slip_name=slip.name,
            payment_date=date,
            current_taxable=taxable,
            history=history,
        )

    else:

        calculation = simulate_supplementary_no_edf_paye(
            employee=doc.employee,
            company=doc.company,
            payment_date=date,
            current_taxable=taxable,
            history=history,
        )

    result["estimated_paye"] = calculation["current_paye"]
    result["paye_calculation"] = calculation

    reasons.extend(calculation["review_reasons"])

    from mauritius_payroll.payroll.supplementary_contributions import (
        preview_supplementary_contributions,
    )

    from mauritius_payroll.payroll.paye_payment_history import (
        as_amount,
    )

    contribution_preview = preview_supplementary_contributions(
        slip.name,
        classification,
    )

    result["contribution_preview"] = contribution_preview
    result["estimated_net_payable"] = None
    result["estimated_employer_cost"] = None

    reasons.extend(
        contribution_preview["review_reasons"]
    )

    if contribution_preview["estimated_contributions_available"]:

        gross = as_amount(doc.gross_amount)

        paye = as_amount(
            result["estimated_paye"]
        )

        employee_contributions = as_amount(
            contribution_preview[
                "estimated_employee_contributions"
            ]
        )

        employer_contributions = as_amount(
            contribution_preview[
                "estimated_employer_contributions"
            ]
        )

        net = gross - paye - employee_contributions

        if net < 0:

            reasons.append(
                "Estimated deductions exceed gross remuneration."
            )

        else:

            result["estimated_net_payable"] = net

        result["estimated_employer_cost"] = (
            gross + employer_contributions
        )

    reasons.append(
        "All financial estimates remain subject to manual review."
    )

    result["review_reasons"] = sorted(set(reasons))

    return result
