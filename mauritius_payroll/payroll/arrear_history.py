"""
Historical payroll retrieval for Mauritius arrears.

All retrieval operations are read-only.
Historical submitted payroll documents must not be modified.
"""

import frappe

from frappe import _
from frappe.utils import getdate, get_last_day, flt

from mauritius_payroll.payroll import salary_slip as mss


def get_historical_salary_slip(employee, company, month):

    month = getdate(month).replace(day=1)
    month_end = get_last_day(month)

    matches = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "start_date": ["<=", month_end],
            "end_date": [">=", month],
        },
        fields=["name", "start_date", "end_date"],
        limit_page_length=0,
    )

    if not matches:
        return None

    if len(matches) != 1:
        frappe.throw(
            _("Multiple historical Salary Slips found for {0}.")
            .format(month)
        )

    match = matches[0]

    if (
        getdate(match.start_date) != month
        or getdate(match.end_date) != month_end
    ):
        frappe.throw(
            _("Historical payroll does not cover the complete month {0}.")
            .format(month)
        )

    return frappe.get_doc("Salary Slip", match.name)


def get_historical_salary_assignment(employee, company, month):

    month = getdate(month).replace(day=1)
    month_end = get_last_day(month)

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "from_date": ["<=", month_end],
        },
        fields=[
            "name",
            "from_date",
            "base",
            "salary_structure",
        ],
        order_by="from_date desc",
        limit_page_length=2,
    )

    if not assignments:
        return None

    assignment = assignments[0]

    if (
        len(assignments) > 1
        and assignment.from_date == assignments[1].from_date
    ):
        frappe.throw(
            _("Conflicting historical Salary Structure Assignments.")
        )

    if getdate(assignment.from_date) > month:
        frappe.throw(
            _("Salary changed during the month {0}. Manual review required.")
            .format(month)
        )

    from mauritius_payroll.payroll.contractual_basic import (
        validate_historical_assignment_basic,
    )

    validate_historical_assignment_basic(
        assignment,
        company,
    )

    return assignment


def reconstruct_historical_contribution_bases(salary_slip):

    return {
        "csg": mss.get_mauritius_csg_base(
            salary_slip, "Regular Remuneration"
        ),
        "nsf": mss.get_mauritius_nsf_base(salary_slip),
        "hrdc": mss.get_mauritius_hrdc_base(salary_slip),
        "prgf": mss.get_mauritius_prgf_base(salary_slip),
    }


def get_recorded_historical_contributions(salary_slip):

    components = {
        "CSG Employee": "deductions",
        "NSF Employee": "deductions",
        "CSG Employer": "employer_contributions",
        "NSF Employer": "employer_contributions",
        "HRDC Training Levy": "employer_contributions",
        "PRGF Employer": "employer_contributions",
    }

    result = {}

    for component, table in components.items():

        matches = [
            row for row in salary_slip.get(table, [])
            if row.salary_component == component
        ]

        if len(matches) > 1:
            frappe.throw(
                _("Duplicate historical contribution: {0}")
                .format(component)
            )

        result[component] = (
            flt(matches[0].amount) if matches else None
        )

    return result


def reconcile_historical_contributions(recorded, calculated):

    from mauritius_payroll.payroll.arrear_calculation import (
        CONTRIBUTION_COMPONENTS,
        money,
    )

    issues = []

    for component in CONTRIBUTION_COMPONENTS:

        actual = recorded.get(component)
        expected = calculated.get(component)

        if actual is None or expected is None:
            issues.append({
                "component": component,
                "recorded": actual,
                "calculated": expected,
                "reason": "Missing contribution information",
            })
            continue

        difference = money(actual) - money(expected)

        if difference != 0:
            issues.append({
                "component": component,
                "recorded": actual,
                "calculated": expected,
                "difference": float(difference),
                "reason": "Historical contribution mismatch",
            })

    return {
        "amounts_match": not issues,
        "issues": issues,
    }


def get_historical_statutory_information(salary_slip):

    from mauritius_payroll.payroll.statutory_snapshot import (
        get_submitted_statutory_snapshot,
    )

    snapshot = get_submitted_statutory_snapshot(
        salary_slip
    )

    if snapshot is not None:

        return {
            "source": "Submitted Statutory Snapshot",
            "salary_slip": salary_slip.name,
            "bases": snapshot["contribution_bases"],
            "eligibility": snapshot["eligibility"],
            "contractual_salary": snapshot["contractual_salary"],
            "rule_set": snapshot["rule_set"],
            "rule_parameters": snapshot["rule_parameters"],
            "calculation_precision": snapshot["calculation_precision"],
            "recorded_contributions": snapshot[
                "reconciliation"
            ]["normalized_recorded"],
            "regular_contributions_reconciled": True,
            "manual_historical_verification_required": False,
            "snapshot": snapshot,
        }

    from mauritius_payroll.payroll.historical_verification import (
        get_submitted_historical_verification,
    )

    verified = get_submitted_historical_verification(
        salary_slip
    )

    if verified is not None:

        return {
            "source": "Verified Historical Salary Slip",
            "salary_slip": salary_slip.name,
            "historical_verification": verified[
                "verification_document"
            ],
            "bases": verified["contribution_bases"],
            "eligibility": verified["eligibility"],
            "contractual_salary": verified["contractual_salary"],
            "rule_set": verified["rule_set"],
            "rule_parameters": verified["rule_parameters"],
            "calculation_precision": verified[
                "calculation_precision"
            ],
            "recorded_contributions": verified[
                "reconciliation"
            ]["normalized_recorded"],
            "regular_contributions_reconciled": True,
            "manual_historical_verification_required": False,
            "snapshot": verified,
        }

    return {
        "source": "Historical Salary Slip Reconstruction",
        "salary_slip": salary_slip.name,
        "bases": reconstruct_historical_contribution_bases(
            salary_slip
        ),
        "recorded_contributions": (
            get_recorded_historical_contributions(
                salary_slip
            )
        ),
        "regular_contributions_reconciled": False,
        "manual_historical_verification_required": True,
        "snapshot": None,
    }
