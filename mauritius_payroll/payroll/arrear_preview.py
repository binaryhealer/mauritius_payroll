"""
Read-only retrospective arrear calculation preview.
"""

import frappe

from frappe import _
from frappe.utils import getdate, flt

from mauritius_payroll.payroll import arrear_history as ah

from mauritius_payroll.payroll.arrear_calculation import (
    calculate_monthly_contributions,
    calculate_contribution_adjustments,
    money,
)

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)

from mauritius_payroll.payroll.arrears import (
    is_mauritius_arrear,
    validate_arrear_details,
    validate_monthly_arrear_breakdown,
)


def assess_previous_arrears(doc):

    from mauritius_payroll.payroll.historical_arrear_verification import (
        get_submitted_historical_arrear_verification,
    )

    previous = frappe.get_all(
        "Additional Salary",
        filters={
            "employee": doc.employee,
            "company": doc.company,
            "salary_component": "Arrear",
            "docstatus": 1,
            "name": ["!=", doc.name],
        },
        fields=[
            "name",
            "amount",
            "payroll_date",
            "custom_mauritius_arrear_type",
            "custom_mauritius_arrear_from",
            "custom_mauritius_arrear_to",
        ],
    )

    issues = []
    warnings = []
    verified_history = []

    current_start = getdate(
        doc.custom_mauritius_arrear_from
    )

    current_end = getdate(
        doc.custom_mauritius_arrear_to
    )

    for row in previous:

        start = row.custom_mauritius_arrear_from
        end = row.custom_mauritius_arrear_to

        snapshot = None

        if not start or not end:

            try:

                snapshot = (
                    get_submitted_historical_arrear_verification(
                        row.name
                    )
                )

            except (
                frappe.ValidationError,
                frappe.PermissionError,
            ):

                frappe.clear_messages()

                issues.append({
                    "document": row.name,
                    "amount": row.amount,
                    "reason":
                        "Previous arrear verification could not be validated",
                })

                continue

            if not snapshot:

                issues.append({
                    "document": row.name,
                    "amount": row.amount,
                    "reason":
                        "Previous arrear has no original period",
                })

                continue

            start = snapshot["inputs"]["original_period_from"]
            end = snapshot["inputs"]["original_period_to"]

        start = getdate(start)
        end = getdate(end)

        if start > end:

            issues.append({
                "document": row.name,
                "amount": row.amount,
                "reason": "Previous arrear period is invalid",
            })

            continue

        # Compare payroll months, not only individual dates.

        overlaps = (
            start.replace(day=1)
            <= current_end.replace(day=1)
            and end.replace(day=1)
            >= current_start.replace(day=1)
        )

        if snapshot:

            history = {
                "document": row.name,
                "amount": row.amount,
                "verification":
                    snapshot["verification_document"],
                "original_period_from": str(start),
                "original_period_to": str(end),
                "overlaps": overlaps,
                "calculation_fingerprint":
                    snapshot["calculation_fingerprint"],
                "reconciliation_status":
                    snapshot["reconciliation_status"],
                "outstanding_employee_adjustment":
                    snapshot["outstanding_employee_adjustment"],
                "outstanding_employer_adjustment":
                    snapshot["outstanding_employer_adjustment"],
            }

            verified_history.append(history)

            if (
                snapshot["reconciliation_status"]
                == "Outstanding Adjustments"
            ):

                warnings.append({
                    **history,
                    "reason":
                        "Previous arrear has outstanding statutory adjustments",
                })

        if overlaps:

            issues.append({
                "document": row.name,
                "amount": row.amount,
                "original_period_from": str(start),
                "original_period_to": str(end),
                "reason":
                    "Previous arrear overlaps original period",
            })

    return {
        "issues": issues,
        "warnings": warnings,
        "verified_history": verified_history,
    }


def get_previous_arrear_issues(doc):

    return assess_previous_arrears(doc)["issues"]


def preview_basic_salary_arrear_month(doc, row, eligibility):

    from mauritius_payroll.payroll.statutory_snapshot import (
        get_rule_parameters,
    )

    month = getdate(row.payroll_month)

    ss = ah.get_historical_salary_slip(
        doc.employee, doc.company, month
    )

    if ss:

        history = ah.get_historical_statutory_information(ss)

    else:

        from mauritius_payroll.payroll.payroll_opening_statutory import (
            get_opening_statutory_history,
        )

        history = get_opening_statutory_history(
            doc.employee, doc.company, month
        )

        if not history:
            frappe.throw(
                _("No historical payroll information for {0}.")
                .format(month)
            )

        if history["manual_historical_verification_required"]:
            frappe.throw(
                _("Payroll Opening {0} requires statutory "
                  "history verification for {1}.")
                .format(history["payroll_opening"], month)
            )

    if history["source"] in (
        "Submitted Statutory Snapshot",
        "Verified Historical Salary Slip",
        "Payroll Opening",
    ):

        assignment = frappe._dict({
            "name": history["contractual_salary"]["salary_assignment"],
            "base": history["contractual_salary"]["contractual_basic"],
        })

        rules = frappe._dict(history["rule_parameters"])
        rules.name = history["rule_set"]

        eligibility = history["eligibility"].copy()
        precision = history["calculation_precision"]

    else:

        assignment = ah.get_historical_salary_assignment(
            doc.employee, doc.company, month
        )

        if not assignment:
            frappe.throw(
                _("Historical Salary Structure Assignment missing.")
            )

        rules = get_mauritius_statutory_rule_set(month)

        if eligibility is None:
            frappe.throw(
                _("Legacy payroll requires historical eligibility review.")
            )

        eligibility = eligibility.copy()

        precision = (
            frappe.get_precision("Salary Detail", "amount") or 2
        )

    bases = {
        key: history["bases"][key]
        for key in ("csg", "nsf", "hrdc", "prgf")
    }

    recorded = history["recorded_contributions"]

    for key, value in eligibility.items():

        if value is None:
            frappe.throw(
                _("Historical eligibility requires review: {0}, {1}")
                .format(month, key)
            )

    calculated = calculate_monthly_contributions(
        bases, rules, eligibility,
        precision=precision,
    )

    reconciliation = ah.reconcile_historical_contributions(
        recorded, calculated
    )

    amount = money(row.arrear_amount)

    revised_bases = {
        key: float(money(value) + amount)
        for key, value in bases.items()
    }

    revised_eligibility = eligibility.copy()

    revised_basic = money(assignment.base) + amount

    if revised_basic > money(rules.prgf_monthly_basic_ceiling):
        revised_eligibility["prgf"] = False

    adjustments = calculate_contribution_adjustments(
        bases,
        revised_bases,
        rules,
        eligibility,
        revised_eligibility,
        precision=precision,
    )

    return {
        "payroll_month": str(month),
        "salary_slip": ss.name if ss else None,
        "payroll_opening": history.get("payroll_opening"),
        "payroll_opening_detail": history.get(
            "payroll_opening_detail"
        ),
        "salary_assignment": assignment.name,
        "rule_set": rules.name,
        "rule_parameters": (
            history["rule_parameters"]
            if history["source"] in (
                "Submitted Statutory Snapshot",
                "Verified Historical Salary Slip",
                "Payroll Opening",
            )
            else get_rule_parameters(rules)
        ),
        "original_eligibility": eligibility.copy(),
        "revised_eligibility": revised_eligibility.copy(),
        "original_basic": assignment.base,
        "revised_basic": float(revised_basic),
        "arrear_amount": float(amount),
        "original_bases": bases,
        "revised_bases": revised_bases,
        "recorded_contributions": recorded,
        "reconciliation": reconciliation,
        "adjustments": adjustments,
        "historical_information_verified": (
            not history["manual_historical_verification_required"]
            and reconciliation["amounts_match"]
            and (
                history.get("contractual_salary") or {}
            ).get("mid_month_change") is False
        ),
        "historical_source": history["source"],
        "historical_verification": history.get(
            "historical_verification"
        ),
        "calculation_precision": precision,
    }


def preview_basic_salary_arrear(doc, eligibility=None):

    if not is_mauritius_arrear(doc):
        frappe.throw(_("Invalid Mauritius arrear."))

    if doc.docstatus != 0:
        frappe.throw(_("Only draft arrears can be previewed."))

    if doc.custom_mauritius_arrear_type != "Basic Salary Adjustment":
        frappe.throw(_("Unsupported arrear type."))

    validate_arrear_details(doc, complete=True)
    validate_monthly_arrear_breakdown(doc, complete=True)

    previous_assessment = assess_previous_arrears(doc)

    issues = previous_assessment["issues"]

    details = []

    for row in doc.custom_mauritius_arrear_details:

        if money(row.arrear_amount) == 0:
            continue

        result = preview_basic_salary_arrear_month(
            doc, row, eligibility
        )

        details.append(result)

    previous_assessment = apply_successive_arrear_history(
        doc,
        details,
        previous_assessment,
    )

    issues = previous_assessment["issues"]

    employee_total = money(0)
    employer_total = money(0)

    for detail in details:

        for component, values in detail["adjustments"].items():

            amount = money(values["adjustment"])

            if component in ("CSG Employee", "NSF Employee"):
                employee_total += amount
            else:
                employer_total += amount

    return {
        "document": doc.name,
        "employee": doc.employee,
        "arrear_amount": doc.amount,
        "months": details,
        "employee_adjustment": float(employee_total),
        "employer_adjustment": float(employer_total),
        "previous_arrear_issues": issues,
        "previous_arrear_warnings":
            previous_assessment["warnings"],
        "verified_previous_arrears":
            previous_assessment["verified_history"],
        "successive_arrears_reconciled":
            previous_assessment.get(
                "successive_arrears_reconciled", False
            ),
        "all_amounts_match": all(
            d["reconciliation"]["amounts_match"]
            for d in details
        ),
        "review_status": "Manual Review Required",
        "ready_for_submission": False,
    }


def get_arrear_historical_requirements(doc):

    from mauritius_payroll.payroll.payroll_opening_statutory import (
        get_opening_statutory_history,
    )

    requirements = []

    for row in doc.custom_mauritius_arrear_details:

        if money(row.arrear_amount) == 0:
            continue

        month = getdate(row.payroll_month)

        ss = ah.get_historical_salary_slip(
            doc.employee,
            doc.company,
            month,
        )

        if ss:

            ss.check_permission("read")

            history = ah.get_historical_statutory_information(ss)

            if history["manual_historical_verification_required"]:

                requirements.append({
                    "payroll_month": str(month),
                    "salary_slip": ss.name,
                    "source": history["source"],
                    "action": (
                        "Create and submit a Mauritius "
                        "Historical Payroll Verification."
                    ),
                })

                continue

        else:

            history = get_opening_statutory_history(
                doc.employee,
                doc.company,
                month,
            )

            if not history:

                requirements.append({
                    "payroll_month": str(month),
                    "source": "Missing Historical Payroll",
                    "action": (
                        "Provide historical payroll information "
                        "through Mauritius Payroll Opening."
                    ),
                })

                continue

            if history["manual_historical_verification_required"]:

                requirements.append({
                    "payroll_month": str(month),
                    "source": "Payroll Opening",
                    "payroll_opening": history.get(
                        "payroll_opening"
                    ),
                    "action": (
                        "Complete the statutory history "
                        "verification in Mauritius Payroll Opening."
                    ),
                })

                continue

        if not history.get("regular_contributions_reconciled"):

            requirements.append({
                "payroll_month": str(month),
                "source": history["source"],
                "action": (
                    "Review and reconcile the original "
                    "statutory contributions."
                ),
            })

            continue

        if any(
            history.get("eligibility", {}).get(key)
            not in (True, False)
            for key in ("csg", "nsf", "hrdc", "prgf")
        ):

            requirements.append({
                "payroll_month": str(month),
                "source": history["source"],
                "action": (
                    "Confirm the historical statutory eligibility."
                ),
            })

            continue

        if (
            history.get("contractual_salary") or {}
        ).get("mid_month_change") is not False:

            requirements.append({
                "payroll_month": str(month),
                "source": history["source"],
                "action": (
                    "Review the historical contractual salary "
                    "and any salary change during the month."
                ),
            })

    return requirements


def validate_arrear_historical_readiness(doc):

    from html import escape

    requirements = get_arrear_historical_requirements(doc)

    if not requirements:
        return

    message = (
        "<p>Before calculating this arrear, "
        "please review the following historical payroll records.</p>"
        "<ul>"
    )

    for row in requirements:

        month = getdate(
            row["payroll_month"]
        ).strftime("%B %Y")

        reference = (
            row.get("salary_slip")
            or row.get("payroll_opening")
            or ""
        )

        message += (
            "<li>"
            "<strong>" + escape(month) + "</strong>"
        )

        if reference:

            message += (
                "<br>" + escape(str(reference))
            )

        message += (
            "<br>" + escape(row["action"]) + "</li>"
        )

    message += (
        "</ul>"
        "<p>Complete the outstanding requirements "
        "and calculate the arrear again.</p>"
    )

    frappe.throw(
        message,
        title=_("Historical Payroll Verification Required"),
    )



def apply_successive_arrear_history(
    doc, details, assessment
):

    from mauritius_payroll.payroll.successive_arrears import (
        calculate_successive_arrear_month,
    )

    from mauritius_payroll.payroll.historical_arrear_verification import (
        get_submitted_historical_arrear_verification,
    )

    overlapping = [
        row
        for row in assessment["verified_history"]
        if row["overlaps"]
    ]

    if not overlapping:
        return assessment

    # Do not resolve known overlaps while other previous
    # arrears affecting this employee remain unidentified.

    overlapping_names = {
        row["document"]
        for row in overlapping
    }

    unresolved = [
        issue
        for issue in assessment["issues"]
        if (
            issue["document"] not in overlapping_names
            or issue["reason"]
            != "Previous arrear overlaps original period"
        )
    ]

    if unresolved:
        return assessment

    snapshots = []

    for row in overlapping:

        snapshot = (
            get_submitted_historical_arrear_verification(
                row["document"]
            )
        )

        if not snapshot:

            frappe.throw(
                _("Previous verified arrear is no longer available.")
            )

        if (
            snapshot["calculation_fingerprint"]
            != row["calculation_fingerprint"]
        ):

            frappe.throw(
                _("Previous verified arrear has changed.")
            )

        snapshots.append(snapshot)

    staged = []

    try:

        for detail in details:

            result = calculate_successive_arrear_month(
                detail,
                snapshots,
            )

            staged.append(result)

    except frappe.ValidationError:

        frappe.clear_messages()

        assessment["issues"].append({
            "document": doc.name,
            "reason":
                "Overlapping arrears require cumulative statutory reconciliation",
        })

        return assessment

    # Apply only after every monthly calculation succeeds.

    for detail, result in zip(details, staged):

        detail["successive_arrear_calculation"] = result

        detail["adjustments"] = result["adjustments"]

        detail["successive_arrears_reconciled"] = True

    assessment["issues"] = [
        issue
        for issue in assessment["issues"]
        if not (
            issue["document"] in overlapping_names
            and issue["reason"]
            == "Previous arrear overlaps original period"
        )
    ]

    assessment["successive_arrears_reconciled"] = True

    return assessment
