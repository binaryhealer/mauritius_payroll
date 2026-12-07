import json

from collections import Counter
from decimal import Decimal, InvalidOperation

import frappe

from frappe import _
from frappe.utils import cint, now_datetime

from mauritius_payroll.payroll.salary_component import (
    MRA_REPORTING_CLASSIFICATION_FIELD,
    MRA_REPORTING_REVIEW_FIELD,
    MRA_REPORTING_CLASSIFICATIONS,
)


SNAPSHOT_FIELD = "custom_mauritius_mra_reporting_snapshot"
SNAPSHOT_VERSION = 1


FINANCIAL_FIELDS = {
    "gross_pay": "gross_pay",
    "net_pay": "net_pay",
    "gross_cash_earnings":
        "custom_mauritius_gross_cash_earnings",
    "fringe_benefit_total":
        "custom_mauritius_fringe_benefit_total",
}


TRANSPORT_FIELDS = {
    "total": "custom_mauritius_transport_allowance_total",
    "exempt": "custom_mauritius_transport_exempt_amount",
    "taxable": "custom_mauritius_transport_taxable_amount",
}


def is_mauritius_payroll(doc):

    return (
        frappe.get_cached_value(
            "Company", doc.company, "country"
        ) == "Mauritius"
        and doc.payroll_frequency == "Monthly"
    )


def normalise_amount(value):

    if value is None or value == "":
        return None

    amount = Decimal(str(value))

    if not amount.is_finite():
        raise ValueError("Non-finite reporting amount")

    return str(amount.normalize())


def get_snapshot_identity(doc):

    return {
        "salary_slip": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "start_date": str(doc.start_date),
        "end_date": str(doc.end_date),
        "payroll_frequency": doc.payroll_frequency,
    }


def get_financial_evidence(doc):

    return {
        key: normalise_amount(doc.get(fieldname))
        for key, fieldname in FINANCIAL_FIELDS.items()
    }


def get_transport_evidence(doc):

    return {
        key: normalise_amount(doc.get(fieldname))
        for key, fieldname in TRANSPORT_FIELDS.items()
    }


def get_eoy_evidence(doc):

    return {
        "csg_qualifying_amount": normalise_amount(
            doc.get("custom_mauritius_eoy_csg_base")
        ),
        "csg_base_verified": bool(
            cint(
                doc.get(
                    "custom_mauritius_eoy_csg_base_verified"
                )
            )
        ),
    }


def get_salary_detail_evidence(row):

    return {
        "salary_component": row.get("salary_component"),
        "salary_detail": row.get("salary_detail") or row.get("name"),
        "amount": normalise_amount(row.get("amount")),
        "additional_salary": (
            row.get("additional_salary") or None
        ),
        "is_recurring_additional_salary": bool(
            cint(row.get("is_recurring_additional_salary"))
        ),
        "statistical_component": bool(
            cint(row.get("statistical_component"))
        ),
        "is_tax_applicable": bool(
            cint(row.get("is_tax_applicable"))
        ),
        "exempted_from_income_tax": bool(
            cint(row.get("exempted_from_income_tax"))
        ),
        "do_not_include_in_total": bool(
            cint(row.get("do_not_include_in_total"))
        ),
        "do_not_include_in_accounts": bool(
            cint(row.get("do_not_include_in_accounts"))
        ),
    }


def get_earning_evidence(doc):

    earnings = []

    for row in doc.get("earnings", []):

        component = frappe.get_cached_doc(
            "Salary Component",
            row.salary_component,
        )

        evidence = get_salary_detail_evidence(row)

        evidence.update({
            "reporting_classification": (
                component.get(
                    MRA_REPORTING_CLASSIFICATION_FIELD
                ) or ""
            ).strip(),
            "reporting_reviewed": bool(
                cint(
                    component.get(
                        MRA_REPORTING_REVIEW_FIELD
                    )
                )
            ),
            "statutory_classification": {
                "csg_treatment": (
                    component.get(
                        "custom_mauritius_csg_treatment"
                    ) or ""
                ),
                "transport_treatment": (
                    component.get(
                        "custom_mauritius_transport_treatment"
                    ) or ""
                ),
                "nsf_base": bool(
                    cint(
                        component.get(
                            "custom_mauritius_nsf_base"
                        )
                    )
                ),
                "hrdc_base": bool(
                    cint(
                        component.get(
                            "custom_mauritius_hrdc_levy_base"
                        )
                    )
                ),
                "prgf_base": bool(
                    cint(
                        component.get(
                            "custom_mauritius_prgf_base"
                        )
                    )
                ),
                "eoy_qualifying_earning": bool(
                    cint(
                        component.get(
                            "custom_mauritius_eoy_bonus_qualifying_earning"
                        )
                    )
                ),
            },
        })

        earnings.append(evidence)

    return earnings


def get_classification_issues(earnings):

    issues = []

    for row in earnings:

        if row["statistical_component"]:
            continue

        classification = row["reporting_classification"]

        def issue(code):

            issues.append({
                "code": code,
                "salary_component": row["salary_component"],
            })

        if (
            classification not in MRA_REPORTING_CLASSIFICATIONS
            or classification == "Manual Review"
            or row["reporting_reviewed"] is not True
        ):

            issue("MRA_CLASSIFICATION_REVIEW_REQUIRED")

        statutory = row["statutory_classification"]

        if bool(statutory["transport_treatment"]) != (
            classification == "Travelling Allowance"
        ):

            issue("MRA_TRANSPORT_CLASSIFICATION_REVIEW")

        if (
            statutory["csg_treatment"] == "Prescribed EOY Bonus"
        ) != (
            classification == "Prescribed EOY Bonus"
        ):

            issue("MRA_EOY_CLASSIFICATION_REVIEW")

        if (
            classification == "Arrear"
            or row["salary_component"] == "Arrear"
        ):

            issue("MRA_ARREAR_REVIEW_REQUIRED")

        if (
            classification == "Director's Fees"
            or row["salary_component"] == "Director's Fees"
        ):

            issue("MRA_DIRECTOR_REVIEW_REQUIRED")

        if (
            classification == "Special Allowance 2024"
            or classification == "Wage Relativity Adjustment"
        ):

            issue("MRA_SPECIAL_EARNING_REVIEW_REQUIRED")

        if (
            row["salary_component"] == "Fringe Benefit"
            and classification != "Fringe Benefit"
        ):

            issue("MRA_FRINGE_CLASSIFICATION_REVIEW")

        if row["amount"] is None:

            issue("MRA_EARNING_AMOUNT_MISSING")

        elif Decimal(row["amount"]) < 0:

            issue("MRA_NEGATIVE_EARNING_REVIEW")

    return issues


def build_mra_reporting_snapshot(doc):

    earnings = get_earning_evidence(doc)

    issues = get_classification_issues(earnings)

    return {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Submitted Salary Slip",
        "captured_at": str(now_datetime()),
        **get_snapshot_identity(doc),
        **get_financial_evidence(doc),
        "transport": get_transport_evidence(doc),
        "eoy_information": get_eoy_evidence(doc),
        "earnings": earnings,
        "issues": issues,
        "classification_complete": not issues,
        "export_ready": False,
    }


def capture_mra_reporting_snapshot(doc, method=None):

    if not is_mauritius_payroll(doc):
        return

    if not doc.meta.has_field(SNAPSHOT_FIELD):

        frappe.throw(
            _("MRA reporting snapshot field is not installed.")
        )

    if doc.docstatus != 1:

        frappe.throw(
            _("Reporting snapshot requires Salary Slip submission.")
        )

    existing = frappe.db.get_value(
        "Salary Slip",
        doc.name,
        SNAPSHOT_FIELD,
        for_update=True,
    )

    if existing or doc.get(SNAPSHOT_FIELD):

        frappe.throw(
            _("An existing reporting snapshot cannot be replaced.")
        )

    snapshot = build_mra_reporting_snapshot(doc)

    doc.set(
        SNAPSHOT_FIELD,
        json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ),
    )


def protect_mra_reporting_snapshot(doc, method=None):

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
                "MRA reporting snapshots cannot be changed "
                "through ordinary Salary Slip operations."
            )
        )


def earning_signature(row):

    evidence = get_salary_detail_evidence(row)

    return json.dumps(
        evidence,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )


def validate_frozen_classifications(earnings):

    if not isinstance(earnings, list):
        raise ValueError("Invalid earnings structure")

    for row in earnings:

        if not isinstance(row, dict):
            raise ValueError("Invalid earning record")

        classification = row["reporting_classification"]

        if classification not in (
            "", *MRA_REPORTING_CLASSIFICATIONS
        ):

            raise ValueError("Unknown reporting classification")

        if not isinstance(row["reporting_reviewed"], bool):

            raise ValueError("Invalid reporting review status")

        statutory = row["statutory_classification"]

        if statutory["csg_treatment"] not in (
            "",
            "Regular Remuneration",
            "Prescribed EOY Bonus",
        ):

            raise ValueError("Invalid frozen CSG classification")

        if statutory["transport_treatment"] not in (
            "",
            "Private Car Transport Allowance",
            "Bus / Public Transport Fare",
        ):

            raise ValueError("Invalid frozen transport classification")

        for fieldname in (
            "nsf_base",
            "hrdc_base",
            "prgf_base",
            "eoy_qualifying_earning",
        ):

            if not isinstance(statutory[fieldname], bool):

                raise ValueError(
                    "Invalid frozen classification: " + fieldname
                )


def get_submitted_mra_reporting_snapshot(slip):

    slip.check_permission("read")

    if slip.docstatus != 1:

        frappe.throw(
            _("Salary Slip must be submitted.")
        )

    raw = slip.get(SNAPSHOT_FIELD)

    if not raw:
        return None

    try:

        snapshot = json.loads(raw)

        if not isinstance(snapshot, dict):
            raise ValueError("Invalid snapshot structure")

        if snapshot["snapshot_version"] != SNAPSHOT_VERSION:
            raise ValueError("Invalid snapshot version")

        if snapshot["source"] != "Submitted Salary Slip":
            raise ValueError("Invalid snapshot source")

        if not snapshot["captured_at"]:
            raise ValueError("Missing snapshot capture date")

        for key, expected in get_snapshot_identity(slip).items():

            if snapshot[key] != expected:

                raise ValueError(
                    "Snapshot identity mismatch: " + key
                )

        for key, expected in get_financial_evidence(slip).items():

            if snapshot[key] != expected:

                raise ValueError(
                    "Financial amount mismatch: " + key
                )

        if snapshot["transport"] != get_transport_evidence(slip):

            raise ValueError("Transport evidence mismatch")

        if snapshot["eoy_information"] != get_eoy_evidence(slip):

            raise ValueError("EOY evidence mismatch")

        validate_frozen_classifications(snapshot["earnings"])

        frozen_earnings = Counter(
            earning_signature(row)
            for row in snapshot["earnings"]
        )

        actual_earnings = Counter(
            earning_signature(row)
            for row in slip.get("earnings", [])
        )

        if frozen_earnings != actual_earnings:

            raise ValueError(
                "Submitted earnings do not match snapshot"
            )

        expected_issues = get_classification_issues(
            snapshot["earnings"]
        )

        if snapshot["issues"] != expected_issues:

            raise ValueError(
                "Reporting classification issues do not reconcile"
            )

        if snapshot["classification_complete"] is not (
            not expected_issues
        ):

            raise ValueError(
                "Classification completeness mismatch"
            )

        if snapshot["export_ready"] is not False:

            raise ValueError(
                "Unsupported reporting export activation"
            )

    except (
        ValueError,
        TypeError,
        KeyError,
        InvalidOperation,
        AttributeError,
    ) as error:

        frappe.throw(
            _("Invalid MRA reporting snapshot: {0}")
            .format(str(error))
        )

    return snapshot
