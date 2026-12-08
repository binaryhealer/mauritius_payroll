"""Controlled supplementary historical SOE approval."""

import json
import hashlib

import frappe

from frappe.utils import cint, now_datetime

from mauritius_payroll.payroll.historical_verification import (
    validate_supporting_evidence,
    protect_verification_evidence,
)

from mauritius_payroll.payroll.historical_annual_snapshot import (
    canonical_snapshot_json,
    calculate_snapshot_hash,
    normalise_snapshot_value,
)

from mauritius_payroll.payroll.soe_historical import (
    reconcile_historical_soe,
)


DOCTYPE = "Mauritius Historical SOE Verification"

REFERENCE_DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)

SNAPSHOT_VERSION = 1

PROTECTION_FIELD = (
    "custom_mauritius_payroll_import_file"
)


def controller_functions():

    from mauritius_payroll.mauritius_payroll.doctype.mauritius_historical_soe_verification.mauritius_historical_soe_verification import (
        get_breakdown,
        get_confirmation_signature,
        get_approved_roe_reference,
    )

    return (
        get_breakdown,
        get_confirmation_signature,
        get_approved_roe_reference,
    )


def validate_soe_supporting_file(doc):

    doc.check_permission("read")

    file_doc = validate_supporting_evidence(doc)

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if not content:

        frappe.throw(
            "Supporting SOE evidence is empty."
        )

    return {
        "file": file_doc.name,
        "file_url": file_doc.file_url,
        "sha256": hashlib.sha256(content).hexdigest(),
        "references": sorted(
            file_doc.flags.get(
                "payroll_evidence_references"
            ) or [file_doc.name]
        ),
    }


def protect_soe_supporting_file(doc, expected):

    for name in expected["references"]:

        locked = frappe.db.get_value(
            "File",
            name,
            "name",
            for_update=True,
        )

        if locked != name:

            frappe.throw(
                "Supporting SOE evidence no longer exists."
            )

    current = validate_soe_supporting_file(doc)

    if current != expected:

        frappe.throw(
            "Supporting SOE evidence changed during approval."
        )

    file_doc = validate_supporting_evidence(doc)

    protect_verification_evidence(file_doc)

    final = validate_soe_supporting_file(doc)

    if final != expected:

        frappe.throw(
            "Supporting SOE evidence changed during protection."
        )

    validate_file_protection(final)

    return final


def validate_file_protection(evidence):

    for name in evidence["references"]:

        if not cint(
            frappe.db.get_value(
                "File", name, PROTECTION_FIELD
            )
        ):

            frappe.throw(
                "Supporting SOE file protection is missing."
            )


def validate_reference_identity(doc, evidence):

    snapshot = evidence["snapshot"]

    expected = {
        "annual_verification":
            evidence["verification_document"],
        "employee": evidence["employee"],
        "company": evidence["company"],
        "payroll_month": evidence["payroll_month"],
        "income_year": evidence["income_year"],
        "currency": snapshot["currency"],
    }

    for field, value in expected.items():

        if str(doc.get(field)) != str(value):

            frappe.throw(
                "Historical SOE reference mismatch: "
                + field
            )


def validate_unique_reference(doc):

    matches = frappe.get_all(
        DOCTYPE,
        filters={
            "annual_verification":
                doc.annual_verification,
            "docstatus": ["!=", 2],
            "name": ["!=", doc.name],
        },
        pluck="name",
    )

    if matches:

        frappe.throw(
            "Duplicate historical SOE verification."
        )


def validate_saved_confirmation(doc):

    (
        _,
        get_signature,
        _,
    ) = controller_functions()

    if doc.is_new():

        frappe.throw(
            "Save the SOE verification before approval."
        )

    previous = frappe.get_doc(
        DOCTYPE,
        doc.name,
        for_update=True,
    )

    if cint(previous.docstatus) != 0:

        frappe.throw(
            "Only a saved draft SOE verification "
            "can be approved."
        )

    if not (
        cint(previous.categories_confirmed)
        and cint(doc.categories_confirmed)
    ):

        frappe.throw(
            "Save the financial category confirmation "
            "before approval."
        )

    if get_signature(previous) != get_signature(doc):

        frappe.throw(
            "SOE approval information has unsaved changes. "
            "Save and review before approval."
        )

    return previous


def get_reconciled_financials(doc, evidence):

    get_breakdown, _, _ = controller_functions()

    breakdown = get_breakdown(doc)

    result = reconcile_historical_soe(
        evidence["snapshot"],
        breakdown,
        categories_confirmed=bool(
            cint(doc.categories_confirmed)
        ),
    )

    if not result["financials_reconciled"]:

        frappe.throw(
            "Historical SOE financial reconciliation "
            "must be completed before approval."
        )

    return breakdown, result


def submit_historical_soe_verification(doc):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    if frappe.local.site != "payroll-final-test.local":

        frappe.throw(
            "Historical SOE approval is restricted "
            "to the payroll test site."
        )

    if (
        doc.doctype != DOCTYPE
        or cint(doc.docstatus) != 1
    ):

        frappe.throw(
            "Invalid historical SOE submission."
        )

    doc.check_permission("submit")

    if not doc.annual_verification:

        frappe.throw(
            "Approved ROE reference is required."
        )

    # Serialize approval attempts against the same
    # original ROE verification.

    reference = frappe.db.get_value(
        REFERENCE_DOCTYPE,
        doc.annual_verification,
        "name",
        for_update=True,
    )

    if reference != doc.annual_verification:

        frappe.throw(
            "Original ROE verification no longer exists."
        )

    validate_saved_confirmation(doc)

    validate_unique_reference(doc)

    _, _, get_reference = controller_functions()

    evidence = get_reference(
        doc.annual_verification
    )

    validate_reference_identity(doc, evidence)

    if not str(
        doc.verification_notes or ""
    ).strip():

        frappe.throw(
            "SOE verification notes are required."
        )

    breakdown, financials = (
        get_reconciled_financials(doc, evidence)
    )

    file_evidence = validate_soe_supporting_file(doc)

    protected_file = protect_soe_supporting_file(
        doc,
        file_evidence,
    )

    snapshot = normalise_snapshot_value({
        "snapshot_version": SNAPSHOT_VERSION,
        "source": "Verified Historical SOE",
        "verification_document": doc.name,
        "annual_verification":
            doc.annual_verification,
        "original_roe_sha256":
            calculate_snapshot_hash(
                evidence["snapshot"]
            ),
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "payroll_month": str(doc.payroll_month),
        "income_year": int(doc.income_year),
        "verified_by": frappe.session.user,
        "verified_on": str(now_datetime()),
        "verification_notes": str(
            doc.verification_notes
        ).strip(),
        "categories_confirmed": True,
        "financial_breakdown": breakdown,
        "financial_reconciliation": financials,
        "supporting_file": protected_file,
        "approved": True,
        "supporting_files_protected": True,
        "independent_bank_verification": False,
        "mra_remittance_verified": False,
        "issue_ready": False,
        "export_ready": False,
    })

    doc.verified_by = snapshot["verified_by"]
    doc.verified_on = snapshot["verified_on"]

    doc.total_soe_emoluments = (
        financials["total_emoluments"]
    )

    doc.reconciliation_status = "Reconciled"
    doc.reconciliation_messages = ""

    doc.soe_snapshot = canonical_snapshot_json({
        "snapshot": snapshot,
        "sha256": calculate_snapshot_hash(snapshot),
    })

    # No explicit commit. The approval, snapshot and
    # File protection must commit as one transaction.

    return snapshot


def read_approved_soe_verification(name):

    doc = frappe.get_doc(DOCTYPE, name)

    doc.check_permission("read")

    if cint(doc.docstatus) != 1:

        frappe.throw(
            "Historical SOE verification must be submitted."
        )

    try:

        envelope = json.loads(doc.soe_snapshot or "")

        snapshot = envelope["snapshot"]

        if not isinstance(snapshot, dict):
            raise ValueError("Invalid SOE snapshot structure")

        if (
            type(snapshot["snapshot_version"]) is not int
            or snapshot["snapshot_version"] != SNAPSHOT_VERSION
        ):

            raise ValueError("Unsupported SOE snapshot version")

        if snapshot["source"] != "Verified Historical SOE":

            raise ValueError("Invalid SOE snapshot source")

        if envelope["sha256"] != calculate_snapshot_hash(
            snapshot
        ):

            raise ValueError("SOE snapshot integrity mismatch")

    except (
        ValueError, TypeError, KeyError, AttributeError
    ) as error:

        frappe.throw(
            "Invalid historical SOE snapshot: " + str(error)
        )

    for field, expected in {
        "approved": True,
        "categories_confirmed": True,
        "supporting_files_protected": True,
        "independent_bank_verification": False,
        "mra_remittance_verified": False,
        "issue_ready": False,
        "export_ready": False,
    }.items():

        if snapshot.get(field) is not expected:

            frappe.throw(
                "Invalid historical SOE approval status."
            )

    if not (
        doc.verified_by
        and doc.verified_on
        and cint(doc.categories_confirmed)
    ):

        frappe.throw(
            "Historical SOE approval is incomplete."
        )

    _, _, get_reference = controller_functions()

    evidence = get_reference(
        doc.annual_verification
    )

    validate_reference_identity(doc, evidence)

    validate_unique_reference(doc)

    expected_identity = {
        "verification_document": doc.name,
        "annual_verification": doc.annual_verification,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "income_year": int(doc.income_year),
        "payroll_month": str(doc.payroll_month),
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "verification_notes": str(
            doc.verification_notes or ""
        ).strip(),
        "original_roe_sha256":
            calculate_snapshot_hash(
                evidence["snapshot"]
            ),
    }

    for field, expected in expected_identity.items():

        if snapshot.get(field) != expected:

            frappe.throw(
                "Approved SOE evidence mismatch: " + field
            )

    breakdown, financials = (
        get_reconciled_financials(doc, evidence)
    )

    for field, expected in (
        ("financial_breakdown", breakdown),
        ("financial_reconciliation", financials),
    ):

        if snapshot.get(field) != normalise_snapshot_value(
            expected
        ):

            frappe.throw(
                "Approved SOE evidence changed: " + field
            )

    file_evidence = validate_soe_supporting_file(doc)

    if snapshot["supporting_file"] != file_evidence:

        frappe.throw(
            "Approved SOE supporting file has changed."
        )

    validate_file_protection(file_evidence)

    return {
        "verification_document": doc.name,
        "annual_verification":
            doc.annual_verification,
        "employee": doc.employee,
        "company": doc.company,
        "payroll_month": str(doc.payroll_month),
        "income_year": int(doc.income_year),
        "snapshot": snapshot,
        "integrity_verified": True,
        "financials_verified": True,
        "supporting_files_verified": True,
        "issue_ready": False,
        "export_ready": False,
    }


def get_approved_historical_soe(annual_verification):

    _, _, get_reference = controller_functions()

    get_reference(annual_verification)

    names = frappe.get_all(
        DOCTYPE,
        filters={
            "annual_verification": annual_verification,
            "docstatus": 1,
        },
        pluck="name",
    )

    if len(names) > 1:

        frappe.throw(
            "Conflicting approved historical SOE evidence."
        )

    if not names:

        return None

    return read_approved_soe_verification(names[0])
