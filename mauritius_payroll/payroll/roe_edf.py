"""Current-income-year EDF evidence for annual reporting."""

import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.annual_reporting import (
    get_income_year_dates,
)

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.salary_slip import (
    get_edf_declaration_history,
)


DOCTYPE = "Employee Tax Exemption Declaration"


def get_annual_edf_evidence(
    company,
    employee,
    income_year,
    as_of_date=None,
):

    validate_reporting_access(company)

    employee_doc = frappe.get_doc("Employee", employee)
    employee_doc.check_permission("read")

    start, end = get_income_year_dates(income_year)

    cutoff = min(
        getdate(as_of_date or frappe.utils.today()),
        end,
    )

    result = {
        "company": company,
        "employee": employee,
        "income_year": int(income_year),
        "as_of_date": str(cutoff),
        "declaration_status": "Unknown",
        "declaration": None,
        "effective_from": None,
        "recorded_declared_amount": None,
        "recorded_exemption_amount": None,
        "verified_roe_edf_amount": None,
        "declaration_history": [],
        "issues": [],
        "export_ready": False,
    }

    issues = result["issues"]

    periods = frappe.get_all(
        "Payroll Period",
        filters={
            "company": company,
            "start_date": start,
            "end_date": end,
        },
        pluck="name",
    )

    if len(periods) != 1:

        issues.append(make_issue(
            "ROE_EDF_PAYROLL_PERIOD_REVIEW",
            "Exactly one matching income-year "
            "Payroll Period is required.",
        ))

        return result

    period = frappe.get_doc(
        "Payroll Period", periods[0]
    )

    period.check_permission("read")

    names = frappe.get_all(
        DOCTYPE,
        filters={
            "employee": employee,
            "payroll_period": period.name,
            "docstatus": ["in", [1, 2]],
        },
        pluck="name",
    )

    # Check document permissions before reading history.
    for name in names:

        declaration = frappe.get_doc(DOCTYPE, name)
        declaration.check_permission("read")

    context = frappe._dict({
        "employee": employee,
        "company": company,
        "payroll_period": period.name,
        "start_date": start,
        "end_date": cutoff,
    })

    try:

        history = get_edf_declaration_history(
            context
        )

    except frappe.PermissionError:

        raise

    except frappe.ValidationError:

        result["declaration_status"] = "Manual Review"

        issues.append(make_issue(
            "ROE_EDF_HISTORY_INVALID",
            "EDF amendment history requires review.",
        ))

        return result

    if {row.name for row in history} != set(names):

        result["declaration_status"] = "Manual Review"

        issues.append(make_issue(
            "ROE_EDF_HISTORY_INCOMPLETE",
            "EDF history contains unresolved records.",
        ))

        return result

    if not history:

        result["declaration_status"] = (
            "No Current-Year EDF"
        )

        issues.append(make_issue(
            "ROE_EDF_ABSENCE_UNVERIFIED",
            "Confirm that no current-year EDF was filed. "
            "Previous-year carry-forward is not a new EDF.",
        ))

        return result

    applicable = None

    for row in history:

        declaration = frappe.get_doc(
            DOCTYPE, row.name
        )

        declaration.check_permission("read")

        effective = getdate(
            declaration.custom_mauritius_edf_effective_from
        )

        declared = amount(
            declaration.total_declared_amount
        )

        exemption = amount(
            declaration.total_exemption_amount
        )

        evidence = {
            "declaration": declaration.name,
            "effective_from": str(effective),
            "docstatus": declaration.docstatus,
            "declared_amount": declared,
            "exemption_amount": exemption,
        }

        result["declaration_history"].append(
            evidence
        )

        if effective <= cutoff:
            applicable = evidence

    if applicable is None:

        result["declaration_status"] = (
            "Not Yet Effective"
        )

        issues.append(make_issue(
            "ROE_EDF_NOT_YET_EFFECTIVE",
            "The declaration becomes effective after "
            "the reporting cutoff.",
        ))

        return result

    result["declaration"] = (
        applicable["declaration"]
    )

    result["effective_from"] = (
        applicable["effective_from"]
    )

    declared = applicable["declared_amount"]
    exemption = applicable["exemption_amount"]

    result["recorded_declared_amount"] = declared
    result["recorded_exemption_amount"] = exemption

    if declared is None or exemption is None:

        result["declaration_status"] = "Manual Review"

        issues.append(make_issue(
            "ROE_EDF_AMOUNT_INVALID",
            "EDF declaration amounts are invalid.",
        ))

        return result

    result["declaration_status"] = (
        "Submitted Zero EDF"
        if declared == 0
        else "Submitted EDF"
    )

    if declared != exemption:

        issues.append(make_issue(
            "ROE_EDF_AMOUNT_DIFFERENCE",
            "Declared and allowed exemption amounts differ.",
        ))

    if len(history) > 1:

        issues.append(make_issue(
            "ROE_EDF_AMENDMENT_REVIEW",
            "Confirm annual reporting treatment of "
            "revised EDF declarations.",
        ))

    if cutoff < end:

        issues.append(make_issue(
            "ROE_EDF_YEAR_INCOMPLETE",
            "The annual declaration remains provisional.",
        ))

    issues.append(make_issue(
        "ROE_EDF_MRA_VERIFICATION_REQUIRED",
        "Confirm declared deductions against "
        "the employee's filed MRA EDF.",
    ))

    return result
