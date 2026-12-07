"""Frozen historical annual reporting evidence."""

import json
import hashlib

from datetime import date, datetime
from decimal import Decimal

import frappe

from frappe.utils import now_datetime

from mauritius_payroll.payroll.historical_annual_approval import (
    APPROVAL_FIELDS,
    DOCTYPE,
    normalise_approval_value,
)


SNAPSHOT_VERSION = 1

SNAPSHOT_SOURCE = (
    "Verified Historical Annual Payroll"
)


def normalise_snapshot_value(value):

    if isinstance(value, Decimal):

        if not value.is_finite():

            frappe.throw(
                "Invalid financial snapshot amount."
            )

        return format(value, "f")

    if isinstance(value, (date, datetime)):

        return str(value)

    if isinstance(value, dict):

        return {
            key: normalise_snapshot_value(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):

        return [
            normalise_snapshot_value(item)
            for item in value
        ]

    return value


def canonical_snapshot_json(value):

    return json.dumps(
        normalise_snapshot_value(value),
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def calculate_snapshot_hash(snapshot):

    return hashlib.sha256(
        canonical_snapshot_json(
            snapshot
        ).encode("utf-8")
    ).hexdigest()


def build_historical_annual_snapshot(
    doc,
    prepared,
):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid annual verification document."
        )

    doc.check_permission("submit")

    if prepared.get("approval_prepared") is not True:

        frappe.throw(
            "Annual approval preparation is incomplete."
        )

    if prepared.get("verification_document") != doc.name:

        frappe.throw(
            "Approval preparation document mismatch."
        )

    if prepared.get("approved") is not False:

        frappe.throw(
            "Unexpected approval preparation status."
        )

    source = prepared["original_source"]

    if (
        source["employee"] != doc.employee
        or source["company"] != doc.company
        or source["currency"] != doc.currency
        or source["source_type"] != doc.source_type
        or str(source["payroll_month"])
        != str(doc.payroll_month)
        or int(source["income_year"])
        != int(doc.income_year)
    ):

        frappe.throw(
            "Annual snapshot source identity mismatch."
        )

    if doc.source_type == "Salary Slip":

        if source["salary_slip"] != doc.salary_slip:

            frappe.throw(
                "Annual snapshot Salary Slip mismatch."
            )

    elif doc.source_type == "Payroll Opening":

        if (
            source["payroll_opening"] != doc.payroll_opening
            or source["opening_detail"] != doc.opening_detail
        ):

            frappe.throw(
                "Annual snapshot Payroll Opening mismatch."
            )

    else:

        frappe.throw(
            "Unsupported annual snapshot source."
        )

    if not prepared["historical_evidence"][
        "evidence_complete"
    ]:

        frappe.throw(
            "Historical evidence is incomplete."
        )

    if not prepared["financial_reconciliation"][
        "financials_reconciled"
    ]:

        frappe.throw(
            "Financial reconciliation is incomplete."
        )

    snapshot = {
        "snapshot_version": SNAPSHOT_VERSION,
        "source": SNAPSHOT_SOURCE,
        "verification_document": doc.name,
        "verified_by": frappe.session.user,
        "verified_on": str(now_datetime()),
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "income_year": int(doc.income_year),
        "payroll_month": str(doc.payroll_month),
        "confirmed_document_fields": {
            fieldname: normalise_approval_value(
                doc,
                fieldname,
                doc.get(fieldname),
            )
            for fieldname in APPROVAL_FIELDS
        },
        "original_source": source,
        "historical_evidence":
            prepared["historical_evidence"],
        "financial_breakdown":
            prepared["financial_breakdown"],
        "financial_reconciliation":
            prepared["financial_reconciliation"],
        "payment_evidence":
            prepared["payment_evidence"],
        "supporting_files":
            prepared["supporting_files"],
        "approval_prepared": True,
        "approved": False,
        "supporting_files_protected": False,
        "independent_bank_verification": False,
        "mra_remittance_verified": False,
        "export_ready": False,
    }

    return normalise_snapshot_value(snapshot)


def encode_historical_annual_snapshot(snapshot):

    envelope = {
        "snapshot": snapshot,
        "sha256": calculate_snapshot_hash(snapshot),
    }

    return canonical_snapshot_json(envelope)


def decode_historical_annual_snapshot(raw):

    if not raw:

        frappe.throw(
            "Historical annual snapshot is missing."
        )

    try:

        envelope = json.loads(raw)

    except (TypeError, ValueError):

        frappe.throw(
            "Invalid historical annual snapshot."
        )

    if not isinstance(envelope, dict):

        frappe.throw(
            "Invalid annual snapshot structure."
        )

    snapshot = envelope.get("snapshot")

    if not isinstance(snapshot, dict):

        frappe.throw(
            "Invalid annual snapshot evidence."
        )

    if (
        snapshot.get("snapshot_version")
        != SNAPSHOT_VERSION
    ):

        frappe.throw(
            "Unsupported annual snapshot version."
        )

    if snapshot.get("source") != SNAPSHOT_SOURCE:

        frappe.throw(
            "Invalid annual snapshot source."
        )

    if envelope.get("sha256") != calculate_snapshot_hash(
        snapshot
    ):

        frappe.throw(
            "Historical annual snapshot integrity "
            "verification failed."
        )

    return snapshot
