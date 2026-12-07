"""
Mauritius statutory reporting data collection.

Read-only reporting foundation.

Recorded payroll amounts are not recalculated.
Incomplete historical evidence is reported explicitly.
This module does not generate submission-ready MRA files.
"""

import json

from decimal import Decimal, InvalidOperation

import frappe

from frappe.utils import getdate, get_first_day, get_last_day

from mauritius_payroll.payroll.statutory_snapshot import (
    get_submitted_statutory_snapshot,
)

from mauritius_payroll.payroll.paye_snapshot import (
    get_actual_paye_snapshot_comparison,
)

from mauritius_payroll.payroll.historical_verification import (
    get_submitted_historical_verification,
)

from mauritius_payroll.payroll.payment_evidence_reader import (
    read_salary_payment_evidence,
)

from mauritius_payroll.payroll.mra_reporting_snapshot import (
    get_submitted_mra_reporting_snapshot,
)


DEDUCTION_COMPONENTS = {
    "paye": "PAYE",
    "fsc": "Fair Share Contribution",
    "csg_employee": "CSG Employee",
    "csg_employee_eoy": "CSG Employee - EOY Bonus",
    "csg_employee_arrear": "CSG Employee - Arrear",
    "nsf_employee": "NSF Employee",
    "nsf_employee_arrear": "NSF Employee - Arrear",
}


EMPLOYER_COMPONENTS = {
    "csg_employer": "CSG Employer",
    "csg_employer_eoy": "CSG Employer - EOY Bonus",
    "csg_employer_arrear": "CSG Employer - Arrear",
    "nsf_employer": "NSF Employer",
    "nsf_employer_arrear": "NSF Employer - Arrear",
    "hrdc": "HRDC Training Levy",
    "hrdc_arrear": "HRDC Training Levy - Arrear",
    "prgf": "PRGF Employer",
    "prgf_arrear": "PRGF Employer - Arrear",
}


def money(value):

    if value is None or value == "":
        return None

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        frappe.throw("Invalid recorded payroll amount.")

    if not amount.is_finite():
        frappe.throw("Non-finite recorded payroll amount.")

    return amount


def reporting_issue(code, message):

    return {
        "code": code,
        "message": message,
        "severity": "Blocking",
    }


def validate_reporting_access(company):

    if not set(frappe.get_roles()).intersection(
        {"System Manager", "HR Manager"}
    ):
        frappe.throw(
            "Statutory payroll reporting access denied.",
            frappe.PermissionError,
        )

    doc = frappe.get_doc("Company", company)

    doc.check_permission("read")

    if doc.country != "Mauritius":
        frappe.throw(
            "Mauritius statutory reporting requires "
            "a Mauritius company."
        )

    return doc


def get_reporting_month(month):

    date = getdate(month)

    return (
        getdate(get_first_day(date)),
        getdate(get_last_day(date)),
    )


def get_recorded_component(
    slip,
    table,
    component,
    issues,
):

    matches = [
        row for row in slip.get(table, [])
        if row.salary_component == component
    ]

    if not matches:
        return None

    if len(matches) > 1:

        issues.append(
            reporting_issue(
                "DUPLICATE_COMPONENT",
                "Duplicate recorded component: " + component,
            )
        )

    total = Decimal("0")

    for row in matches:

        amount = money(row.amount)

        if amount is None:

            issues.append(
                reporting_issue(
                    "MISSING_COMPONENT_AMOUNT",
                    "Missing amount: " + component,
                )
            )

            return None

        if amount < 0:

            issues.append(
                reporting_issue(
                    "NEGATIVE_COMPONENT_AMOUNT",
                    "Negative amount requires review: "
                    + component,
                )
            )

        total += amount

    return float(total)


def read_reporting_paye_snapshot(
    slip,
    recorded_paye,
):

    raw = slip.get(
        "custom_mauritius_paye_snapshot"
    )

    if not raw:
        return None

    try:

        snapshot = json.loads(raw)

        get_actual_paye_snapshot_comparison(
            snapshot
        )

    except (ValueError, TypeError, KeyError):
        frappe.throw(
            "Invalid historical PAYE snapshot."
        )

    identity = {
        "employee": slip.employee,
        "company": slip.company,
        "currency": slip.currency,
        "start_date": str(getdate(slip.start_date)),
        "end_date": str(getdate(slip.end_date)),
    }

    for key, expected in identity.items():

        if snapshot.get(key) != expected:
            frappe.throw(
                "PAYE snapshot identity mismatch: "
                + key
            )

    actual = snapshot.get("actual_calculation")

    if not isinstance(actual, dict):
        frappe.throw(
            "Missing actual PAYE calculation evidence."
        )

    if actual.get("reconciled") is not True:
        frappe.throw(
            "Historical PAYE snapshot is not reconciled."
        )

    taxable = money(actual.get("current_taxable"))
    paye = money(actual.get("current_paye"))

    if taxable is None or paye is None:
        frappe.throw(
            "Historical PAYE amounts are incomplete."
        )

    if taxable < 0 or paye < 0:
        frappe.throw(
            "Negative historical PAYE amount."
        )

    if recorded_paye is None:
        frappe.throw(
            "Recorded PAYE deduction is missing."
        )

    if abs(
        paye - money(recorded_paye)
    ) > Decimal("0.005"):

        frappe.throw(
            "PAYE snapshot does not match recorded PAYE."
        )

    return {
        "taxable_emoluments": float(taxable),
        "paye": float(paye),
        "snapshot_version": snapshot["snapshot_version"],
    }


def apply_historical_contribution_evidence(slip, row):
    """
    Read approved historical contribution evidence.

    Never reconstruct historical bases using current settings.
    Never replace an existing original statutory snapshot.
    """

    if slip.get("custom_mauritius_statutory_snapshot"):
        return False

    try:

        evidence = get_submitted_historical_verification(
            slip
        )

        if evidence is None:
            return False

        contractual = money(
            evidence["contractual_salary"]["contractual_basic"]
        )

        if contractual is None or contractual < 0:
            frappe.throw(
                "Invalid verified contractual basic salary."
            )

        bases = evidence["contribution_bases"]

        eligibility = evidence["eligibility"]

        for key in ("csg", "nsf", "hrdc", "prgf"):

            amount = money(bases[key])

            if amount is None or amount < 0:
                frappe.throw(
                    "Invalid verified contribution base."
                )

            if not isinstance(eligibility[key], bool):
                frappe.throw(
                    "Invalid historical eligibility."
                )

        if not evidence["reconciliation"]["amounts_match"]:
            frappe.throw(
                "Historical contributions do not reconcile."
            )

        verified_values = {
            "contractual_basic": float(contractual),
            "contribution_bases": bases,
            "statutory_eligibility": eligibility,
            "historical_verification":
                evidence["verification_document"],
            "statutory_evidence_source":
                "Verified Historical Salary Slip",
            "regular_contributions_verified": True,
        }

    except (
        frappe.ValidationError,
        KeyError,
        TypeError,
        ValueError,
    ):

        row["issues"].append(
            reporting_issue(
                "HISTORICAL_VERIFICATION_INVALID",
                "Historical contribution evidence requires review.",
            )
        )

        return False

    row.update(verified_values)

    return True


def apply_reporting_payment_evidence(slip, row):
    """
    Validate recorded payment evidence without changing payroll.

    Development payment confirmations are not production
    settlement evidence.
    """

    row.update({
        "payroll_month": str(
            getdate(slip.start_date).replace(day=1)
        ),
        "posting_date": (
            str(slip.posting_date)
            if slip.posting_date else None
        ),
        "payment_evidence_validated": False,
        "verified_payment_date": None,
        "verified_payment_month": None,
        "payment_development_only": False,
        "bank_settlement_independently_verified": False,
        "production_payment_verified": False,
        "payment_reporting_status": "Not Verified",
        "payment_review_reasons": [],
    })

    evidence = read_salary_payment_evidence(slip)

    if not evidence.get("verified"):

        row["payment_review_reasons"] = (
            evidence.get("review_reasons") or []
        )

        code = (
            "PAYMENT_EVIDENCE_INVALID"
            if row["payment_verified_flag"]
            else "PAYMENT_NOT_VERIFIED"
        )

        row["issues"].append(
            reporting_issue(
                code,
                "Actual payment evidence requires verification.",
            )
        )

        return

    if evidence.get("salary_slip") != slip.name:

        row["issues"].append(
            reporting_issue(
                "PAYMENT_EVIDENCE_INVALID",
                "Payment evidence Salary Slip mismatch.",
            )
        )

        return

    actual_date = evidence.get("actual_payment_date")

    if (
        not actual_date
        or not row["payment_verified_flag"]
        or actual_date != row["recorded_payment_date"]
    ):

        row["issues"].append(
            reporting_issue(
                "PAYMENT_EVIDENCE_INVALID",
                "Validated payment date or confirmation mismatch.",
            )
        )

        return

    payment_month = str(
        getdate(actual_date).replace(day=1)
    )

    row.update({
        "payment_evidence_validated": True,
        "verified_payment_date": actual_date,
        "verified_payment_month": payment_month,
        "payment_development_only": bool(
            evidence.get("development_only")
        ),
        "bank_settlement_independently_verified": bool(
            evidence.get(
                "bank_settlement_independently_verified"
            )
        ),
    })

    if row["payment_development_only"]:

        row["payment_reporting_status"] = (
            "Development Confirmation"
        )

        row["issues"].append(
            reporting_issue(
                "PAYMENT_DEVELOPMENT_ONLY",
                "Development payment confirmation cannot "
                "be used for production statutory filing.",
            )
        )

    else:

        row["payment_reporting_status"] = (
            "Production Verification Required"
        )

        row["issues"].append(
            reporting_issue(
                "PAYMENT_PRODUCTION_REVIEW",
                "Production payment recognition is not yet enabled.",
            )
        )

    if payment_month != row["payroll_month"]:

        row["issues"].append(
            reporting_issue(
                "PAYMENT_MONTH_DIFFERENCE",
                "Payment month differs from payroll month. "
                "Return-specific attribution requires review.",
            )
        )

    # Production recognition deliberately disabled.
    row["production_payment_verified"] = False


def apply_mra_reporting_snapshot(slip, row):
    """
    Consume frozen reporting evidence from submitted payroll.

    Never reconstruct historical reporting classifications
    from current Salary Component configuration.
    """

    row.update({
        "mra_reporting_snapshot_available": False,
        "mra_reporting_snapshot_version": None,
        "mra_reporting_evidence_source": None,
        "mra_reporting_classification_complete": False,
        "mra_reporting_status": "Historical Review",
        "mra_frozen_earnings": None,
        "mra_frozen_transport": None,
        "mra_frozen_eoy_information": None,
        "mra_frozen_gross_cash_earnings": None,
        "mra_frozen_fringe_benefit_total": None,
        "mra_classification_issues": [],
        "mra_export_ready": False,
    })

    try:

        snapshot = get_submitted_mra_reporting_snapshot(
            slip
        )

    except (
        frappe.ValidationError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        InvalidOperation,
    ):

        row["mra_reporting_status"] = "Invalid Evidence"

        row["issues"].append(
            reporting_issue(
                "MRA_REPORTING_SNAPSHOT_INVALID",
                "Frozen MRA reporting evidence is invalid.",
            )
        )

        return

    if snapshot is None:

        row["issues"].append(
            reporting_issue(
                "MRA_REPORTING_SNAPSHOT_MISSING",
                "Historical MRA reporting classification "
                "requires independent verification.",
            )
        )

        return

    classification_complete = (
        snapshot["classification_complete"] is True
    )

    row.update({
        "mra_reporting_snapshot_available": True,
        "mra_reporting_snapshot_version":
            snapshot["snapshot_version"],
        "mra_reporting_evidence_source":
            "Submitted MRA Reporting Snapshot",
        "mra_reporting_classification_complete":
            classification_complete,
        "mra_reporting_status": (
            "Classification Complete"
            if classification_complete
            else "Classification Review Required"
        ),
        "mra_frozen_earnings":
            snapshot["earnings"],
        "mra_frozen_transport":
            snapshot["transport"],
        "mra_frozen_eoy_information":
            snapshot["eoy_information"],
        "mra_frozen_gross_cash_earnings":
            snapshot["gross_cash_earnings"],
        "mra_frozen_fringe_benefit_total":
            snapshot["fringe_benefit_total"],
        "mra_classification_issues":
            snapshot["issues"],
    })

    for issue in snapshot["issues"]:

        row["issues"].append(
            reporting_issue(
                issue["code"],
                "MRA reporting review required for: "
                + issue["salary_component"],
            )
        )

    # Reporting classification completeness does not
    # establish financial or statutory filing readiness.

    row["mra_export_ready"] = False


def collect_salary_slip_reporting_data(slip):

    slip.check_permission("read")

    if slip.docstatus != 1:
        frappe.throw(
            "Reporting requires a submitted Salary Slip."
        )

    issues = []

    row = {
        "source": "Salary Slip",
        "source_name": slip.name,
        "employee": slip.employee,
        "employee_name": slip.employee_name,
        "company": slip.company,
        "currency": slip.currency,
        "start_date": str(slip.start_date),
        "end_date": str(slip.end_date),
        "payroll_frequency": slip.payroll_frequency,
        "gross_pay": slip.gross_pay,
        "net_pay": slip.net_pay,
        "recorded_basic": None,
        "gross_cash_earnings": None,
        "taxable_emoluments": None,
        "contractual_basic": None,
        "contribution_bases": None,
        "statutory_eligibility": None,
        "eoy_information": None,
        "statutory_snapshot_available": False,
        "statutory_evidence_source": None,
        "historical_verification": None,
        "regular_contributions_verified": False,
        "paye_snapshot_available": False,
        "issues": issues,
    }

    if slip.currency != "MUR":

        issues.append(
            reporting_issue(
                "CURRENCY_REVIEW",
                "Non-MUR payroll requires conversion review.",
            )
        )

    if slip.payroll_frequency != "Monthly":

        issues.append(
            reporting_issue(
                "FREQUENCY_REVIEW",
                "Non-monthly payroll is not supported yet.",
            )
        )

    row["recorded_basic"] = get_recorded_component(
        slip, "earnings", "Basic", issues
    )

    row["recorded_eoy_bonus"] = get_recorded_component(
        slip, "earnings", "Statutory EOY Bonus", issues
    )

    row["recorded_fringe_benefit"] = get_recorded_component(
        slip, "earnings", "Fringe Benefit", issues
    )

    for key, component in DEDUCTION_COMPONENTS.items():

        row[key] = get_recorded_component(
            slip, "deductions", component, issues
        )

    for key, component in EMPLOYER_COMPONENTS.items():

        row[key] = get_recorded_component(
            slip,
            "employer_contributions",
            component,
            issues,
        )

    try:

        snapshot = get_submitted_statutory_snapshot(
            slip
        )

        if snapshot is None:

            verified = apply_historical_contribution_evidence(
                slip, row
            )

            if not verified:

                issues.append(
                    reporting_issue(
                        "STATUTORY_SNAPSHOT_MISSING",
                        "Historical statutory verification required.",
                    )
                )

        else:

            row["contractual_basic"] = (
                snapshot["contractual_salary"][
                    "contractual_basic"
                ]
            )

            row["contribution_bases"] = (
                snapshot["contribution_bases"]
            )

            row["statutory_eligibility"] = (
                snapshot["eligibility"]
            )

            row["eoy_information"] = (
                snapshot["eoy_information"]
            )

            row["statutory_snapshot_available"] = True

            row["statutory_evidence_source"] = (
                "Submitted Statutory Snapshot"
            )

            row["regular_contributions_verified"] = True

    except (frappe.ValidationError, KeyError, TypeError, ValueError):

        issues.append(
            reporting_issue(
                "STATUTORY_SNAPSHOT_INVALID",
                "Historical statutory evidence requires review.",
            )
        )

    try:

        paye = read_reporting_paye_snapshot(
            slip, row["paye"]
        )

        if paye is None:

            issues.append(
                reporting_issue(
                    "PAYE_SNAPSHOT_MISSING",
                    "Historical PAYE verification required.",
                )
            )

        else:

            row["taxable_emoluments"] = (
                paye["taxable_emoluments"]
            )

            row["paye_snapshot_available"] = True

    except frappe.ValidationError:

        issues.append(
            reporting_issue(
                "PAYE_SNAPSHOT_INVALID",
                "Historical PAYE evidence requires review.",
            )
        )

    row["recorded_gross_cash_field"] = slip.get(
        "custom_mauritius_gross_cash_earnings"
    )

    row["recorded_transport_exemption"] = slip.get(
        "custom_mauritius_transport_exempt_amount"
    )

    row["recorded_payment_date"] = (
        str(slip.custom_mauritius_actual_payment_date)
        if slip.custom_mauritius_actual_payment_date
        else None
    )

    row["payment_verified_flag"] = bool(
        slip.custom_mauritius_payment_verified
    )

    apply_reporting_payment_evidence(slip, row)

    apply_mra_reporting_snapshot(slip, row)

    if slip.get("custom_mauritius_arrear_snapshot") or any(
        earning.salary_component == "Arrear"
        for earning in slip.get("earnings", [])
    ):

        issues.append(
            reporting_issue(
                "ARREAR_REPORTING_REVIEW",
                "Arrear reporting allocation requires review.",
            )
        )

    if (
        row["recorded_eoy_bonus"] is not None
        and row["recorded_eoy_bonus"] != 0
    ):

        issues.append(
            reporting_issue(
                "EOY_REPORTING_REVIEW",
                "EOY reporting classification and qualifying "
                "contribution base require independent validation.",
            )
        )

    row["reporting_status"] = "Review Required"

    # Export activation is deliberately disabled.
    row["export_ready"] = False

    return row


def collect_monthly_salary_slips(company, month):

    validate_reporting_access(company)

    start, end = get_reporting_month(month)

    names = frappe.get_all(
        "Salary Slip",
        filters={
            "company": company,
            "docstatus": 1,
            "start_date": ["<=", end],
            "end_date": [">=", start],
        },
        pluck="name",
        order_by="employee asc, start_date asc, name asc",
    )

    rows = []
    employees = set()
    issues = []

    for name in names:

        slip = frappe.get_doc("Salary Slip", name)

        row = collect_salary_slip_reporting_data(
            slip
        )

        if (
            getdate(slip.start_date) != start
            or getdate(slip.end_date) != end
        ):

            row["issues"].append(
                reporting_issue(
                    "PAYROLL_PERIOD_REVIEW",
                    "Salary Slip does not cover the full month.",
                )
            )

        if slip.employee in employees:

            issues.append(
                reporting_issue(
                    "MULTIPLE_EMPLOYEE_SLIPS",
                    "Multiple submitted Salary Slips require review: "
                    + slip.employee,
                )
            )

        employees.add(slip.employee)
        rows.append(row)

    return {
        "company": company,
        "period_start": str(start),
        "period_end": str(end),
        "period_basis": "Payroll Month",
        "employee_count": len(employees),
        "salary_slip_count": len(rows),
        "rows": rows,
        "issues": issues,
        "export_ready": False,
    }

# -------------------------------------------------------------------
# Imported historical payroll reporting
# -------------------------------------------------------------------

OPENING_AMOUNT_FIELDS = {
    "recorded_basic": "basic_salary",
    "gross_cash_earnings": "gross_cash_earnings",
    "taxable_emoluments": "taxable_emoluments",
    "paye": "paye_deducted",
    "fsc": "fsc_deducted",
    "recorded_eoy_bonus": "prescribed_eoy_bonus_paid",
    "other_eoy_bonus": "other_eoy_bonus_paid",
    "recorded_eoy_csg_base": "prescribed_eoy_bonus_csg_base",
    "eoy_qualifying_earnings": "eoy_qualifying_earnings",
    "csg_employee": "csg_employee",
    "csg_employer": "csg_employer",
    "nsf_employee": "nsf_employee",
    "nsf_employer": "nsf_employer",
    "hrdc": "hrdc_levy",
    "prgf": "prgf_employer",
}


def collect_monthly_payroll_openings(company, month):
    """
    Collect same-employer imported payroll for review.

    Opening balances are not evidence of statutory filing.
    Historical amounts are never recalculated.
    """

    validate_reporting_access(company)

    start, end = get_reporting_month(month)

    names = frappe.get_all(
        "Mauritius Payroll Opening",
        filters={
            "company": company,
            "docstatus": 1,
        },
        pluck="name",
        order_by="employee asc, name asc",
    )

    rows = []
    issues = []
    seen = set()

    for name in names:

        doc = frappe.get_doc(
            "Mauritius Payroll Opening",
            name,
        )

        doc.check_permission("read")

        for detail in doc.get("monthly_history", []):

            if not detail.payroll_month:

                issues.append(
                    reporting_issue(
                        "OPENING_MONTH_MISSING",
                        "Imported payroll month is missing: " + name,
                    )
                )

                continue

            month_date = getdate(detail.payroll_month)

            if not start <= month_date <= end:
                continue

            row_issues = []

            row = {
                "source": "Mauritius Payroll Opening",
                "source_name": doc.name,
                "source_detail": detail.name,
                "employee": doc.employee,
                "employee_name": doc.employee_name,
                "company": doc.company,
                "currency": doc.currency,
                "start_date": str(start),
                "end_date": str(end),
                "payroll_go_live_date": (
                    str(doc.payroll_go_live_date)
                    if doc.payroll_go_live_date
                    else None
                ),
                "history_confirmed": bool(
                    detail.history_confirmed
                ),
                "opening_history_verified_flag": bool(
                    doc.history_verified
                ),
                "statutory_history_verified_flag": bool(
                    detail.statutory_history_verified
                ),
                "eoy_csg_history_verified_flag": bool(
                    detail.eoy_csg_history_verified
                ),
                "regular_contributions_verified": False,
                "statutory_evidence_source":
                    "Imported Payroll History",
                "contribution_bases": None,
                "statutory_eligibility": None,
                "payment_verified_flag": False,
                "recorded_payment_date": None,
                "filing_status": "Unknown",
                "included_in_monthly_return": False,
                "reporting_status": "Historical Review",
                "export_ready": False,
                "issues": row_issues,
            }

            if month_date != start:

                row_issues.append(
                    reporting_issue(
                        "OPENING_MONTH_INVALID",
                        "Opening month is not the first day.",
                    )
                )

            if doc.currency != "MUR":

                row_issues.append(
                    reporting_issue(
                        "CURRENCY_REVIEW",
                        "Non-MUR opening requires review.",
                    )
                )

            if not row["history_confirmed"]:

                row_issues.append(
                    reporting_issue(
                        "OPENING_HISTORY_UNCONFIRMED",
                        "Imported monthly history is unconfirmed.",
                    )
                )

            if not row["opening_history_verified_flag"]:

                row_issues.append(
                    reporting_issue(
                        "OPENING_DOCUMENT_UNVERIFIED",
                        "Payroll Opening requires verification.",
                    )
                )

            if (
                not doc.payroll_go_live_date
                or end >= getdate(doc.payroll_go_live_date)
            ):

                row_issues.append(
                    reporting_issue(
                        "OPENING_GO_LIVE_CONFLICT",
                        "Imported month conflicts with go-live date.",
                    )
                )

            if (
                not doc.opening_as_at
                or end > getdate(doc.opening_as_at)
            ):

                row_issues.append(
                    reporting_issue(
                        "OPENING_CUTOFF_CONFLICT",
                        "Imported month exceeds opening cut-off.",
                    )
                )

            for target, fieldname in OPENING_AMOUNT_FIELDS.items():

                amount = money(detail.get(fieldname))

                row[target] = (
                    float(amount)
                    if amount is not None
                    else None
                )

                if amount is None:

                    row_issues.append(
                        reporting_issue(
                            "OPENING_AMOUNT_MISSING",
                            "Missing imported amount: " + fieldname,
                        )
                    )

                elif amount < 0:

                    row_issues.append(
                        reporting_issue(
                            "OPENING_NEGATIVE_AMOUNT",
                            "Negative imported amount: " + fieldname,
                        )
                    )

            if not row["statutory_history_verified_flag"]:

                row_issues.append(
                    reporting_issue(
                        "OPENING_STATUTORY_HISTORY_UNVERIFIED",
                        "Imported statutory bases require verification.",
                    )
                )

            else:

                row_issues.append(
                    reporting_issue(
                        "OPENING_STATUTORY_EVIDENCE_REVIEW",
                        "Imported statutory snapshot validation "
                        "is pending reporting integration.",
                    )
                )

            if (
                row["recorded_eoy_bonus"]
                and not row["eoy_csg_history_verified_flag"]
            ):

                row_issues.append(
                    reporting_issue(
                        "OPENING_EOY_CSG_UNVERIFIED",
                        "Imported EOY CSG qualifying portion "
                        "requires verification.",
                    )
                )

            row_issues.append(
                reporting_issue(
                    "OPENING_FILING_STATUS_UNKNOWN",
                    "Confirm whether the historical statutory "
                    "return has already been filed.",
                )
            )

            row_issues.append(
                reporting_issue(
                    "OPENING_PAYMENT_EVIDENCE_UNKNOWN",
                    "Historical payment attribution requires review.",
                )
            )

            key = (
                doc.company,
                doc.employee,
                str(start),
            )

            if key in seen:

                issues.append(
                    reporting_issue(
                        "DUPLICATE_OPENING_MONTH",
                        "Multiple imported payroll rows: "
                        + doc.employee
                        + " / "
                        + str(start),
                    )
                )

            seen.add(key)
            rows.append(row)

    return {
        "company": company,
        "period_start": str(start),
        "period_end": str(end),
        "opening_row_count": len(rows),
        "employee_count": len(seen),
        "rows": rows,
        "issues": issues,
        "export_ready": False,
    }


def collect_monthly_reporting_history(company, month):
    """
    Display submitted payroll and imported history separately.

    Do not automatically combine imported payroll into a return.
    """

    payroll = collect_monthly_salary_slips(
        company, month
    )

    opening = collect_monthly_payroll_openings(
        company, month
    )

    payroll_keys = {
        (
            row["company"],
            row["employee"],
            payroll["period_start"],
        )
        for row in payroll["rows"]
    }

    opening_keys = {
        (
            row["company"],
            row["employee"],
            opening["period_start"],
        )
        for row in opening["rows"]
    }

    overlaps = sorted(
        payroll_keys.intersection(opening_keys)
    )

    issues = (
        list(payroll["issues"])
        + list(opening["issues"])
    )

    for company_name, employee, period in overlaps:

        issues.append(
            reporting_issue(
                "OPENING_SALARY_SLIP_OVERLAP",
                "Imported and submitted payroll overlap: "
                + employee
                + " / "
                + period,
            )
        )

    return {
        "company": company,
        "period_start": payroll["period_start"],
        "period_end": payroll["period_end"],
        "period_basis": "Payroll Month",
        "salary_slip_count": payroll["salary_slip_count"],
        "opening_row_count": opening["opening_row_count"],
        "unique_employee_months": len(
            payroll_keys.union(opening_keys)
        ),
        "overlap_count": len(overlaps),
        "salary_slip_rows": payroll["rows"],
        "opening_rows": opening["rows"],
        "issues": issues,
        "export_ready": False,
    }
