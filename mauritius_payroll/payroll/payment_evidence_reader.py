import hashlib
import json

import frappe

from frappe.utils import cint, getdate, nowdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


def read_salary_payment_evidence(slip):

    result = {
        "salary_slip": slip.name,
        "verified": False,
        "actual_payment_date": None,
        "payment_reference": None,
        "review_reasons": [],
    }

    def reject(reason):

        result["review_reasons"].append(reason)

        return result

    if slip.docstatus != 1:

        return reject(
            "Salary Slip is not submitted."
        )

    if not cint(
        slip.get("custom_mauritius_payment_verified")
    ):

        return reject(
            "Salary Slip payment is not confirmed."
        )

    raw_snapshot = slip.get(
        "custom_mauritius_payment_verification_snapshot"
    )

    if not raw_snapshot:

        return reject(
            "Payment verification snapshot is missing."
        )

    try:

        snapshot = json.loads(raw_snapshot)

        if not isinstance(snapshot, dict):

            raise ValueError("Invalid snapshot.")

    except (ValueError, TypeError):

        return reject(
            "Payment verification snapshot is invalid."
        )

    expected = {
        "snapshot_version": 1,
        "source": "Authorised Manual Payment Confirmation",
        "salary_slip": slip.name,
        "employee": slip.employee,
        "company": slip.company,
        "currency": slip.currency,
        "payroll_start": str(slip.start_date),
        "payroll_end": str(slip.end_date),
        "evidence_type": slip.get(
            "custom_mauritius_payment_evidence_type"
        ),
        "payment_reference": slip.get(
            "custom_mauritius_payment_reference"
        ),
        "evidence_url": slip.get(
            "custom_mauritius_payment_evidence"
        ),
        "verified_by": slip.get(
            "custom_mauritius_payment_verified_by"
        ),
    }

    for key, value in expected.items():

        if snapshot.get(key) != value:

            return reject(
                "Payment evidence mismatch: " + key
            )

    try:

        if (
            as_amount(snapshot["gross_pay"])
            != as_amount(slip.gross_pay)
            or as_amount(snapshot["net_pay"])
            != as_amount(slip.net_pay)
        ):

            return reject(
                "Salary Slip financial amounts have changed."
            )

        actual_date = slip.get(
            "custom_mauritius_actual_payment_date"
        )

        if not actual_date:

            return reject(
                "Actual Payment Date is missing."
            )

        actual_date = getdate(actual_date)

        if str(actual_date) != snapshot.get(
            "actual_payment_date"
        ):

            return reject(
                "Actual Payment Date does not match snapshot."
            )

        if (
            actual_date < getdate(slip.start_date)
            or actual_date > getdate(nowdate())
        ):

            return reject(
                "Actual Payment Date is invalid."
            )

    except (ValueError, TypeError, KeyError):

        return reject(
            "Payment snapshot financial data is invalid."
        )

    if not snapshot.get("verified_by"):

        return reject(
            "Payment verifier is missing."
        )

    if not slip.get(
        "custom_mauritius_payment_verified_on"
    ):

        return reject(
            "Payment verification timestamp is missing."
        )

    if not snapshot.get("payment_reference"):

        return reject(
            "Payment reference is missing."
        )

    if snapshot.get("evidence_type") not in (
        "External Bank Payment",
        "Cash Payment",
    ):

        return reject(
            "Unsupported evidence type."
        )

    file_name = snapshot.get("evidence_file")

    if (
        not file_name
        or not frappe.db.exists("File", file_name)
    ):

        return reject(
            "Supporting payment attachment is missing."
        )

    try:

        file_doc = frappe.get_doc(
            "File",
            file_name,
        )

        if (
            not file_doc.is_private
            or file_doc.attached_to_doctype != "Salary Slip"
            or file_doc.attached_to_name != slip.name
            or file_doc.file_url != snapshot["evidence_url"]
        ):

            return reject(
                "Payment attachment identity is invalid."
            )

        content = file_doc.get_content()

        if isinstance(content, str):

            content = content.encode("utf-8")

        if not content:

            return reject(
                "Payment attachment is empty."
            )

        fingerprint = hashlib.sha256(
            content
        ).hexdigest()

        if fingerprint != snapshot.get(
            "evidence_sha256"
        ):

            return reject(
                "Payment attachment fingerprint has changed."
            )

    except Exception:

        return reject(
            "Supporting payment attachment cannot be validated."
        )

    # Development confirmations must never become
    # production payment evidence automatically.

    if snapshot.get("development_only") is not True:

        return reject(
            "Unsupported payment confirmation version."
        )

    if (
        frappe.local.site != "payroll-final-test.local"
        or not cint(
            frappe.conf.get(
                "mauritius_payment_confirmation_enabled", 0
            )
        )
    ):

        return reject(
            "Development payment confirmation is not active."
        )

    result.update({
        "verified": True,
        "actual_payment_date": str(actual_date),
        "payment_reference": snapshot["payment_reference"],
        "evidence_sha256": fingerprint,
        "verified_by": snapshot["verified_by"],
        "manual_confirmation": True,
        "bank_settlement_independently_verified": False,
        "development_only": True,
    })

    return result
