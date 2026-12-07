"""Controlled historical annual reporting submission."""

import frappe

from frappe.utils import cint

from mauritius_payroll.payroll.historical_annual_approval import (
    DOCTYPE,
    APPROVAL_FIELDS,
    normalise_approval_value,
    prepare_annual_verification_approval,
)

from mauritius_payroll.payroll.historical_annual_snapshot import (
    build_historical_annual_snapshot,
    encode_historical_annual_snapshot,
)

from mauritius_payroll.payroll.historical_annual_file_security import (
    protect_annual_supporting_files,
)


def submit_historical_annual_verification(doc):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    # Temporary development release gate.
    # Remove only after production acceptance testing.

    if frappe.local.site != "payroll-final-test.local":

        frappe.throw(
            "Historical annual verification submission "
            "is currently restricted to the payroll test site."
        )

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid annual verification document."
        )

    if cint(doc.docstatus) != 1:

        frappe.throw(
            "Annual verification requires submission."
        )

    doc.check_permission("submit")

    prepared = prepare_annual_verification_approval(
        doc
    )

    # Verify that the source identity remains consistent.

    source = prepared["original_source"]

    for fieldname in (
        "employee",
        "company",
        "currency",
        "source_type",
        "payroll_month",
        "income_year",
        "salary_slip",
        "payroll_opening",
        "opening_detail",
    ):

        expected = normalise_approval_value(
            doc,
            fieldname,
            source.get(fieldname),
        )

        actual = normalise_approval_value(
            doc,
            fieldname,
            doc.get(fieldname),
        )

        if expected != actual:

            frappe.throw(
                "Original payroll source identity changed: "
                + fieldname
            )

    # Compare the recorded original amounts again.
    # Frappe Currency fields may represent unknown
    # original amounts as zero. The source dictionary
    # retains the authoritative missing-value distinction.

    for fieldname in (
        "recorded_gross_cash",
        "recorded_fringe_benefits",
        "recorded_taxable_emoluments",
        "recorded_paye",
        "recorded_fsc",
    ):

        original = normalise_approval_value(
            doc,
            fieldname,
            source.get(fieldname),
        )

        displayed = normalise_approval_value(
            doc,
            fieldname,
            doc.get(fieldname),
        )

        if original is None:

            if displayed not in (None, 0):

                frappe.throw(
                    "Unknown original amount was altered: "
                    + fieldname
                )

        elif original != displayed:

            frappe.throw(
                "Original payroll amount changed: "
                + fieldname
            )

    snapshot = build_historical_annual_snapshot(
        doc,
        prepared,
    )

    # Lock the supporting File records before protection.

    reference_names = sorted({
        name
        for evidence in prepared["supporting_files"].values()
        for name in evidence["references"]
    })

    for name in reference_names:

        locked = frappe.db.get_value(
            "File",
            name,
            "name",
            for_update=True,
        )

        if locked != name:

            frappe.throw(
                "Supporting file no longer exists."
            )

    protected = protect_annual_supporting_files(
        doc,
        prepared["supporting_files"],
        additional_evidence_required=(
            prepared["historical_evidence"][
                "additional_evidence_required"
            ]
        ),
        payment_evidence_required=True,
    )

    if protected != prepared["supporting_files"]:

        frappe.throw(
            "Supporting evidence changed during approval."
        )

    snapshot["supporting_files"] = protected

    snapshot["approved"] = True

    snapshot["supporting_files_protected"] = True

    snapshot["historical_evidence"][
        "supporting_file_verified"
    ] = True

    # Payroll approval does not establish independent
    # bank confirmation or statutory remittance.

    snapshot["independent_bank_verification"] = False
    snapshot["mra_remittance_verified"] = False
    snapshot["export_ready"] = False

    doc.verified_by = snapshot["verified_by"]
    doc.verified_on = snapshot["verified_on"]

    doc.annual_reporting_snapshot = (
        encode_historical_annual_snapshot(snapshot)
    )

    doc.reconciliation_status = "Reconciled"

    # No explicit commit.
    # Frappe must commit the approval and file
    # protection together as one transaction.

    return snapshot


def protect_approved_annual_verification(
    doc,
    method=None,
):

    if doc.is_new():
        return

    previous = frappe.db.get_value(
        DOCTYPE,
        doc.name,
        [
            "docstatus",
            "annual_reporting_snapshot",
        ],
        as_dict=True,
        for_update=True,
    )

    if not previous:
        return

    if cint(previous.docstatus) == 1:

        frappe.throw(
            "Approved historical annual reporting "
            "verifications are immutable. "
            "A formal reporting correction is required."
        )
