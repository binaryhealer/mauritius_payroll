"""Read and validate approved historical annual evidence."""

from decimal import Decimal

import frappe

from frappe.utils import cint, getdate

from mauritius_payroll.payroll.historical_annual_approval import (
    DOCTYPE,
    APPROVAL_FIELDS,
    FINANCIAL_FIELDS,
    ADDITIONAL_EVIDENCE_FIELDS,
    normalise_approval_value,
    validate_annual_payment_evidence,
)

from mauritius_payroll.payroll.historical_annual_snapshot import (
    decode_historical_annual_snapshot,
    normalise_snapshot_value,
)

from mauritius_payroll.payroll.historical_annual_verification import (
    collect_historical_source,
)

from mauritius_payroll.payroll.historical_annual_duplicates import (
    find_verification_conflicts,
)

from mauritius_payroll.payroll.historical_annual_evidence import (
    resolve_historical_evidence,
)

from mauritius_payroll.payroll.historical_annual_reconciliation import (
    reconcile_historical_annual,
)

from mauritius_payroll.payroll.historical_annual_file_security import (
    validate_annual_supporting_files,
)


FILE_PROTECTION_FIELD = (
    "custom_mauritius_payroll_import_file"
)


def require_match(label, actual, expected):

    if (
        normalise_snapshot_value(actual)
        != normalise_snapshot_value(expected)
    ):

        frappe.throw(
            "Approved annual evidence mismatch: "
            + label
        )


def read_approved_annual_verification(name):

    doc = frappe.get_doc(DOCTYPE, name)

    doc.check_permission("read")

    if cint(doc.docstatus) != 1:

        frappe.throw(
            "Historical annual verification "
            "must be submitted."
        )

    if (
        not doc.verified_by
        or not doc.verified_on
        or not cint(doc.history_confirmed)
        or not cint(doc.financial_breakdown_confirmed)
    ):

        frappe.throw(
            "Historical annual approval is incomplete."
        )

    snapshot = decode_historical_annual_snapshot(
        doc.annual_reporting_snapshot
    )

    required_flags = {
        "approval_prepared": True,
        "approved": True,
        "supporting_files_protected": True,
        "independent_bank_verification": False,
        "mra_remittance_verified": False,
        "export_ready": False,
    }

    for fieldname, expected in required_flags.items():

        if snapshot.get(fieldname) is not expected:

            frappe.throw(
                "Invalid approved snapshot status: "
                + fieldname
            )

    identity = {
        "verification_document": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "income_year": int(doc.income_year),
        "payroll_month": str(doc.payroll_month),
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
    }

    for fieldname, expected in identity.items():

        require_match(
            fieldname,
            snapshot.get(fieldname),
            expected,
        )

    current_fields = {
        fieldname: normalise_approval_value(
            doc,
            fieldname,
            doc.get(fieldname),
        )
        for fieldname in APPROVAL_FIELDS
    }

    require_match(
        "Confirmed document fields",
        snapshot.get("confirmed_document_fields"),
        current_fields,
    )

    source = collect_historical_source(
        source_type=doc.source_type,
        salary_slip=doc.salary_slip,
        payroll_opening=doc.payroll_opening,
        payroll_month=doc.payroll_month,
    )

    require_match(
        "Original payroll source",
        snapshot.get("original_source"),
        source,
    )

    conflicts = find_verification_conflicts(
        source,
        exclude=doc.name,
        docstatus=1,
    )

    if conflicts["has_conflict"]:

        frappe.throw(
            "Conflicting approved annual "
            "verifications exist."
        )

    supplied = {
        fieldname: doc.get(fieldname)
        for fieldname in ADDITIONAL_EVIDENCE_FIELDS
    }

    evidence = resolve_historical_evidence(
        source,
        supplied,
    )

    if not evidence["evidence_complete"]:

        frappe.throw(
            "Approved historical evidence is incomplete."
        )

    # The evidence file is checked independently below.

    evidence["supporting_file_verified"] = True

    require_match(
        "Historical financial evidence",
        snapshot.get("historical_evidence"),
        evidence,
    )

    financials = {
        fieldname: doc.get(fieldname)
        for fieldname in FINANCIAL_FIELDS
    }

    require_match(
        "Financial breakdown",
        snapshot.get("financial_breakdown"),
        financials,
    )

    reconciliation = reconcile_historical_annual(
        evidence["effective_source"],
        financials,
        categories_confirmed=True,
    )

    if not reconciliation["financials_reconciled"]:

        frappe.throw(
            "Approved financial reconciliation failed."
        )

    require_match(
        "Financial reconciliation",
        snapshot.get("financial_reconciliation"),
        reconciliation,
    )

    payment = validate_annual_payment_evidence(
        doc,
        source,
    )

    require_match(
        "Payment evidence",
        snapshot.get("payment_evidence"),
        payment,
    )

    files = validate_annual_supporting_files(
        doc,
        additional_evidence_required=(
            evidence["additional_evidence_required"]
        ),
        payment_evidence_required=True,
    )

    require_match(
        "Supporting file fingerprints",
        snapshot.get("supporting_files"),
        files,
    )

    for file_evidence in files.values():

        for file_name in file_evidence["references"]:

            protected = frappe.db.get_value(
                "File",
                file_name,
                FILE_PROTECTION_FIELD,
            )

            if not cint(protected):

                frappe.throw(
                    "Approved supporting file "
                    "protection is missing."
                )

    return {
        "verification_document": doc.name,
        "source_type": doc.source_type,
        "employee": doc.employee,
        "company": doc.company,
        "income_year": int(doc.income_year),
        "payroll_month": str(doc.payroll_month),
        "snapshot": snapshot,
        "integrity_verified": True,
        "financials_verified": True,
        "supporting_files_verified": True,
        "export_ready": False,
    }


def get_approved_historical_annual_source(
    source_type,
    salary_slip=None,
    payroll_opening=None,
    payroll_month=None,
):

    source = collect_historical_source(
        source_type=source_type,
        salary_slip=salary_slip,
        payroll_opening=payroll_opening,
        payroll_month=payroll_month,
    )

    result = find_verification_conflicts(
        source,
        docstatus=1,
    )

    exact = result["exact_source_conflicts"]

    if (
        len(exact) > 1
        or result["monthly_source_conflicts"]
    ):

        frappe.throw(
            "Conflicting approved annual "
            "verification records exist."
        )

    if not exact:
        return None

    return read_approved_annual_verification(
        exact[0]
    )
