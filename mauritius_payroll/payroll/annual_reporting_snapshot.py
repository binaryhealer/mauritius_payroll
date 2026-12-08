"""Frozen annual reporting evidence for Mauritius ROE and SOE."""

import json

from collections import Counter
from decimal import Decimal, InvalidOperation

import frappe

from frappe import _
from frappe.utils import cint, now_datetime

from mauritius_payroll.payroll.roe_classification import (
    CLASSIFICATION_FIELD,
    REVIEW_FIELD,
    ROE_CLASSIFICATIONS,
)

from mauritius_payroll.payroll.mra_reporting_snapshot import (
    get_snapshot_identity,
    get_financial_evidence,
    get_transport_evidence,
    get_eoy_evidence,
    get_salary_detail_evidence,
    earning_signature,
    normalise_amount,
)


SNAPSHOT_FIELD = (
    "custom_mauritius_annual_reporting_snapshot"
)

from mauritius_payroll.payroll.soe_classification import (
    CLASSIFICATION_FIELD as SOE_CLASSIFICATION_FIELD,
    REVIEW_FIELD as SOE_REVIEW_FIELD,
    SOE_CLASSIFICATIONS,
    ROE_COMPATIBILITY,
)

SNAPSHOT_VERSION = 2

SUPPORTED_SNAPSHOT_VERSIONS = (1, 2)


def is_mauritius_payroll(doc):

    return (
        frappe.get_cached_value(
            "Company", doc.company, "country"
        ) == "Mauritius"
    )


def get_annual_earning_evidence(doc):

    earnings = []

    for row in doc.get("earnings", []):

        component = frappe.get_cached_doc(
            "Salary Component",
            row.salary_component,
        )

        evidence = get_salary_detail_evidence(row)

        evidence.update({
            "roe_classification": (
                component.get(CLASSIFICATION_FIELD)
                or ""
            ).strip(),
            "roe_reviewed": bool(
                cint(component.get(REVIEW_FIELD))
            ),
            "statutory_reviewed": bool(
                cint(component.get(
                    "custom_mauritius_classification_reviewed"
                ))
            ),
            "transport_treatment": (
                component.get(
                    "custom_mauritius_transport_treatment"
                ) or ""
            ),
        })

        evidence.update({
            "soe_classification": (
                component.get(SOE_CLASSIFICATION_FIELD)
                or ""
            ).strip(),
            "soe_reviewed": bool(
                cint(component.get(SOE_REVIEW_FIELD))
            ),
            "csg_treatment": (
                component.get(
                    "custom_mauritius_csg_treatment"
                ) or ""
            ).strip(),
        })

        earnings.append(evidence)

    return earnings


def get_fringe_evidence(doc):

    rows = []

    for row in doc.get(
        "custom_mauritius_fringe_benefit_snapshot"
    ) or []:

        rows.append({
            "source_row": row.name,
            "benefit_type": row.benefit_type,
            "description": row.description,
            "statutory_value": normalise_amount(
                row.statutory_value
            ),
            "employee_contribution": normalise_amount(
                row.employee_contribution
            ),
            "taxable_value": normalise_amount(
                row.taxable_value
            ),
            "calculation_basis": row.calculation_basis,
            "source_assignment": row.source_assignment,
            "source_assignment_row":
                row.source_assignment_row,
        })

    return rows


def get_loan_evidence(doc):

    rows = []

    for row in doc.get(
        "custom_mauritius_loan_fringe_benefits"
    ) or []:

        rows.append({
            "source_row": row.name,
            "loan_reference": row.loan_reference,
            "interest_calculation_balance":
                normalise_amount(
                    row.interest_calculation_balance
                ),
            "interest_paid_by_employee":
                normalise_amount(
                    row.interest_paid_by_employee
                ),
            "reference_rate_effective_from": (
                str(row.reference_rate_effective_from)
                if row.reference_rate_effective_from
                else None
            ),
            "reference_rate_percent":
                normalise_amount(
                    row.reference_rate_percent
                ),
            "statutory_rate_percent":
                normalise_amount(
                    row.statutory_rate_percent
                ),
            "statutory_interest_for_month":
                normalise_amount(
                    row.statutory_interest_for_month
                ),
            "taxable_loan_benefit":
                normalise_amount(
                    row.taxable_loan_benefit
                ),
        })

    return rows


def get_annual_classification_issues(earnings):

    issues = []

    for row in earnings:

        if row["statistical_component"]:
            continue

        classification = row["roe_classification"]
        name = row["salary_component"]

        def issue(code):

            issues.append({
                "code": code,
                "salary_component": name,
                "severity": "Blocking",
            })

        if (
            classification not in ROE_CLASSIFICATIONS
            or classification == "Manual Review"
            or row["roe_reviewed"] is not True
            or row["statutory_reviewed"] is not True
        ):

            issue("ROE_CLASSIFICATION_REVIEW_REQUIRED")

        if (
            row["transport_treatment"]
            and classification != "Transport / Travelling"
        ):

            issue("ROE_TRANSPORT_CLASSIFICATION_REVIEW")

        if (
            (name == "Fringe Benefit")
            != (classification == "Fringe Benefit Breakdown")
        ):

            issue("ROE_FRINGE_CLASSIFICATION_REVIEW")

        if (
            (name == "Arrear")
            != (classification == "Arrear Breakdown")
        ):

            issue("ROE_ARREAR_CLASSIFICATION_REVIEW")

        if (
            name == "Arrear"
            or classification == "Arrear Breakdown"
        ):

            issue("ROE_ARREAR_BREAKDOWN_REQUIRED")

        if name == "Director's Fees":

            issue("ROE_DIRECTOR_REVIEW_REQUIRED")

        if row["amount"] is None:

            issue("ROE_EARNING_AMOUNT_MISSING")

        elif Decimal(row["amount"]) < 0:

            issue("ROE_NEGATIVE_EARNING_REVIEW")

    return issues


def get_soe_classification_issues(earnings):

    issues = []

    required = {
        "Basic": "Salary / Wages / Remuneration",
        "Overtime": "Salary / Wages / Remuneration",
        "Sales Commission": "Salary / Wages / Remuneration",
        "Statutory EOY Bonus": "Bonus",
        "Fringe Benefit": "Fringe Benefit Breakdown",
        "Arrear": "Arrear Breakdown",
    }

    for row in earnings:

        if row["statistical_component"]:
            continue

        name = row["salary_component"]
        classification = row["soe_classification"]

        def issue(code):

            issues.append({
                "code": code,
                "salary_component": name,
                "severity": "Blocking",
            })

        if (
            classification not in SOE_CLASSIFICATIONS
            or classification == "Manual Review"
            or row["soe_reviewed"] is not True
            or row["statutory_reviewed"] is not True
        ):

            issue("SOE_CLASSIFICATION_REVIEW_REQUIRED")

        if (
            row["transport_treatment"]
            and classification != "Transport / Travelling Allowance"
        ):

            issue("SOE_TRANSPORT_CLASSIFICATION_REVIEW")

        if (
            row["csg_treatment"] == "Prescribed EOY Bonus"
            and classification != "Bonus"
        ):

            issue("SOE_EOY_CLASSIFICATION_REVIEW")

        if (
            name in required
            and classification != required[name]
        ):

            issue("SOE_STANDARD_COMPONENT_CLASSIFICATION")

        if (
            (name == "Fringe Benefit")
            != (classification == "Fringe Benefit Breakdown")
        ):

            issue("SOE_FRINGE_CLASSIFICATION_REVIEW")

        if (
            (name == "Arrear")
            != (classification == "Arrear Breakdown")
        ):

            issue("SOE_ARREAR_CLASSIFICATION_REVIEW")

        if (
            name == "Arrear"
            or classification == "Arrear Breakdown"
        ):

            issue("SOE_ARREAR_BREAKDOWN_REQUIRED")

        if name == "Director's Fees":

            issue("SOE_DIRECTOR_REVIEW_REQUIRED")

        if (
            row["roe_reviewed"] is True
            and classification in ROE_COMPATIBILITY
            and row["roe_classification"]
                not in ROE_COMPATIBILITY[classification]
        ):

            issue("SOE_ROE_CLASSIFICATION_MISMATCH")

        if row["amount"] is None:

            issue("SOE_EARNING_AMOUNT_MISSING")

        elif Decimal(row["amount"]) < 0:

            issue("SOE_NEGATIVE_EARNING_REVIEW")

    return issues


def build_annual_reporting_snapshot(doc):

    earnings = get_annual_earning_evidence(doc)

    issues = get_annual_classification_issues(earnings)

    soe_issues = get_soe_classification_issues(earnings)

    return {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Submitted Salary Slip",
        "captured_at": str(now_datetime()),
        **get_snapshot_identity(doc),
        **get_financial_evidence(doc),
        "transport": get_transport_evidence(doc),
        "eoy_information": get_eoy_evidence(doc),
        "earnings": earnings,
        "fringe_benefits": get_fringe_evidence(doc),
        "loan_benefits": get_loan_evidence(doc),
        "issues": issues,
        "classification_complete": not issues,
        "soe_issues": soe_issues,
        "soe_classification_complete": not soe_issues,
        "export_ready": False,
    }


def ensure_annual_benefit_child_names(doc):

    from frappe.model.naming import set_new_name

    for fieldname in (
        "custom_mauritius_fringe_benefit_snapshot",
        "custom_mauritius_loan_fringe_benefits",
    ):

        seen = set()

        for row in doc.get(fieldname) or []:

            # Benefit rows may have been regenerated during
            # validation and may not yet have database names.
            # Assign the name before freezing annual evidence.

            if not row.name:

                set_new_name(row)

            if not row.name or row.name in seen:

                frappe.throw(
                    _("Invalid annual benefit child identity.")
                )

            seen.add(row.name)


def capture_annual_reporting_snapshot(doc, method=None):

    if not is_mauritius_payroll(doc):
        return

    if not doc.meta.has_field(SNAPSHOT_FIELD):

        frappe.throw(
            _("Annual reporting snapshot field is not installed.")
        )

    if doc.docstatus != 1:

        frappe.throw(
            _("Annual snapshot requires Salary Slip submission.")
        )

    previous = frappe.db.get_value(
        "Salary Slip",
        doc.name,
        SNAPSHOT_FIELD,
        for_update=True,
    )

    if previous or doc.get(SNAPSHOT_FIELD):

        frappe.throw(
            _("An existing annual snapshot cannot be replaced.")
        )

    ensure_annual_benefit_child_names(doc)

    doc.set(
        SNAPSHOT_FIELD,
        json.dumps(
            build_annual_reporting_snapshot(doc),
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ),
    )


def protect_annual_reporting_snapshot(doc, method=None):

    if not doc.meta.has_field(SNAPSHOT_FIELD):
        return

    previous = None

    if not doc.is_new():

        previous = frappe.db.get_value(
            "Salary Slip",
            doc.name,
            SNAPSHOT_FIELD,
            for_update=True,
        )

    if (previous or "") != (
        doc.get(SNAPSHOT_FIELD) or ""
    ):

        frappe.throw(
            _(
                "Annual reporting snapshots cannot be "
                "changed through ordinary Salary Slip operations."
            )
        )


def get_submitted_annual_reporting_snapshot(slip):

    slip.check_permission("read")

    if slip.docstatus != 1:

        frappe.throw(
            _("Salary Slip must be submitted.")
        )

    raw = frappe.db.get_value(
        "Salary Slip",
        slip.name,
        SNAPSHOT_FIELD,
    )

    if (raw or "") != (slip.get(SNAPSHOT_FIELD) or ""):

        frappe.throw(
            _("Annual snapshot differs from stored evidence.")
        )

    if not raw:
        return None

    try:

        snapshot = json.loads(raw)

        if not isinstance(snapshot, dict):
            raise ValueError("Invalid snapshot structure")

        version = snapshot["snapshot_version"]

        if (
            type(version) is not int
            or version not in SUPPORTED_SNAPSHOT_VERSIONS
        ):

            raise ValueError("Unsupported snapshot version")

        if snapshot["source"] != "Submitted Salary Slip":
            raise ValueError("Invalid snapshot source")

        if not snapshot["captured_at"]:
            raise ValueError("Missing capture timestamp")

        for key, expected in get_snapshot_identity(slip).items():

            if snapshot[key] != expected:

                raise ValueError(
                    "Snapshot identity mismatch: " + key
                )

        for key, expected in get_financial_evidence(slip).items():

            if snapshot[key] != expected:

                raise ValueError(
                    "Financial evidence mismatch: " + key
                )

        if snapshot["transport"] != get_transport_evidence(slip):
            raise ValueError("Transport evidence mismatch")

        if snapshot["eoy_information"] != get_eoy_evidence(slip):
            raise ValueError("EOY evidence mismatch")

        if snapshot["fringe_benefits"] != get_fringe_evidence(slip):
            raise ValueError("Fringe benefit evidence mismatch")

        if snapshot["loan_benefits"] != get_loan_evidence(slip):
            raise ValueError("Loan benefit evidence mismatch")

        if not isinstance(snapshot["earnings"], list):
            raise ValueError("Invalid earnings structure")

        for row in snapshot["earnings"]:

            if row["roe_classification"] not in (
                "", *ROE_CLASSIFICATIONS
            ):
                raise ValueError("Invalid frozen ROE classification")

            for field in [
                "roe_reviewed",
                "statutory_reviewed",
            ]:

                if not isinstance(row[field], bool):
                    raise ValueError("Invalid review status")

            if row["transport_treatment"] not in (
                "",
                "Private Car Transport Allowance",
                "Bus / Public Transport Fare",
            ):
                raise ValueError("Invalid transport treatment")

        if version == 2:

            for row in snapshot["earnings"]:

                if row["soe_classification"] not in (
                    "", *SOE_CLASSIFICATIONS
                ):

                    raise ValueError(
                        "Invalid frozen SOE classification"
                    )

                if not isinstance(
                    row["soe_reviewed"], bool
                ):

                    raise ValueError(
                        "Invalid SOE review status"
                    )

                if row["csg_treatment"] not in (
                    "",
                    "Regular Remuneration",
                    "Prescribed EOY Bonus",
                ):

                    raise ValueError(
                        "Invalid frozen CSG treatment"
                    )

            expected_soe_issues = (
                get_soe_classification_issues(
                    snapshot["earnings"]
                )
            )

            if snapshot["soe_issues"] != expected_soe_issues:

                raise ValueError(
                    "SOE classification issues mismatch"
                )

            if snapshot["soe_classification_complete"] is not (
                not expected_soe_issues
            ):

                raise ValueError(
                    "SOE classification status mismatch"
                )

        frozen = Counter(
            earning_signature(row)
            for row in snapshot["earnings"]
        )

        actual = Counter(
            earning_signature(row)
            for row in slip.get("earnings", [])
        )

        if frozen != actual:
            raise ValueError("Submitted earnings mismatch")

        expected_issues = get_annual_classification_issues(
            snapshot["earnings"]
        )

        if snapshot["issues"] != expected_issues:
            raise ValueError("Classification issues mismatch")

        if snapshot["classification_complete"] is not (
            not expected_issues
        ):
            raise ValueError("Classification status mismatch")

        if snapshot["export_ready"] is not False:
            raise ValueError("Unsupported export activation")

    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        InvalidOperation,
    ) as error:

        frappe.throw(
            _("Invalid annual reporting snapshot: {0}")
            .format(str(error))
        )

    return snapshot
