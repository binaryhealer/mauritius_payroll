"""Supporting file security for historical annual reporting."""

import hashlib

import frappe

from mauritius_payroll.payroll.historical_verification import (
    validate_supporting_evidence,
    protect_verification_evidence,
)


DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)


ATTACHMENT_FIELDS = (
    "supporting_document",
    "historical_evidence_document",
    "payment_supporting_document",
)


def get_required_attachment_fields(
    additional_evidence_required=False,
    payment_evidence_required=False,
):

    required = ["supporting_document"]

    if additional_evidence_required:
        required.append("historical_evidence_document")

    if payment_evidence_required:
        required.append("payment_supporting_document")

    return required


def validate_annual_supporting_files(
    doc,
    additional_evidence_required=False,
    payment_evidence_required=False,
):

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid annual reporting verification document."
        )

    doc.check_permission("read")

    required = get_required_attachment_fields(
        additional_evidence_required,
        payment_evidence_required,
    )

    evidence = {}
    seen_urls = set()

    for fieldname in ATTACHMENT_FIELDS:

        url = doc.get(fieldname)

        if not url and fieldname not in required:
            continue

        if not url:

            frappe.throw(
                doc.meta.get_label(fieldname)
                + " is required."
            )

        if url in seen_urls:

            frappe.throw(
                "Use a separately attached supporting file "
                "for each evidence category."
            )

        seen_urls.add(url)

        file_doc = validate_supporting_evidence(
            doc,
            attachment_field=fieldname,
        )

        content = file_doc.get_content()

        if isinstance(content, str):
            content = content.encode("utf-8")

        if not content:

            frappe.throw(
                "Supporting evidence file is empty."
            )

        evidence[fieldname] = {
            "file": file_doc.name,
            "file_url": file_doc.file_url,
            "sha256": hashlib.sha256(content).hexdigest(),
            "references": sorted(
                file_doc.flags.get(
                    "payroll_evidence_references"
                ) or [file_doc.name]
            ),
        }

    return evidence


def protect_annual_supporting_files(
    doc,
    expected_evidence,
    additional_evidence_required=False,
    payment_evidence_required=False,
):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    current = validate_annual_supporting_files(
        doc,
        additional_evidence_required,
        payment_evidence_required,
    )

    if current != expected_evidence:

        frappe.throw(
            "Supporting evidence changed during verification."
        )

    for fieldname, evidence in current.items():

        file_doc = validate_supporting_evidence(
            doc,
            attachment_field=fieldname,
        )

        protect_verification_evidence(file_doc)

        for name in evidence["references"]:

            protected = frappe.db.get_value(
                "File",
                name,
                "custom_mauritius_payroll_import_file",
            )

            if not protected:

                frappe.throw(
                    "Supporting file protection failed."
                )

    final = validate_annual_supporting_files(
        doc,
        additional_evidence_required,
        payment_evidence_required,
    )

    if final != expected_evidence:

        frappe.throw(
            "Supporting evidence changed during protection."
        )

    return final
