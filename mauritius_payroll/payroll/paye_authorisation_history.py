import hashlib
import json

import frappe

from frappe.utils import cint, getdate

from mauritius_payroll.payroll.historical_verification import (
    validate_supporting_evidence,
)

from mauritius_payroll.payroll.paye_authorisation import (
    resolve_paye_authorisation,
)


DOCTYPE = "Mauritius PAYE Authorisation"


def get_effective_paye_instruction(
    employee,
    company,
    calculation_date,
):

    if not employee or not company or not calculation_date:
        frappe.throw(
            "Employee, company and calculation date are required."
        )

    records = frappe.get_all(
        DOCTYPE,
        filters={
            "employee": employee,
            "company": company,
            "docstatus": 1,
            "effective_date": [
                "<=", getdate(calculation_date)
            ],
        },
        fields=[
            "name",
            "effective_date",
        ],
        order_by="effective_date desc, name desc",
        limit_page_length=2,
    )

    if not records:
        return None

    if (
        len(records) > 1
        and records[0].effective_date
        == records[1].effective_date
    ):

        frappe.throw(
            "Multiple PAYE instructions have "
            "the same effective date."
        )

    return frappe.get_doc(
        DOCTYPE, records[0].name
    )


def verify_submitted_paye_instruction(doc):

    if doc.doctype != DOCTYPE or doc.docstatus != 1:

        frappe.throw(
            "Only submitted PAYE instructions "
            "can enter payroll."
        )

    if (
        not doc.verified_by
        or not doc.verified_on
        or not cint(doc.instruction_confirmed)
        or not doc.evidence_snapshot
    ):

        frappe.throw(
            "Submitted PAYE instruction evidence "
            "is incomplete."
        )

    try:

        snapshot = json.loads(
            doc.evidence_snapshot
        )

    except (ValueError, TypeError):

        frappe.throw(
            "Invalid PAYE instruction snapshot."
        )

    if not isinstance(snapshot, dict):

        frappe.throw(
            "Invalid PAYE instruction snapshot structure."
        )

    expected = {
        "snapshot_version": 1,
        "instruction": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "instruction_type": doc.instruction_type,
        "effective_date": str(
            getdate(doc.effective_date)
        ),
        "section_a": cint(doc.section_a),
        "section_b": cint(doc.section_b),
        "section_c": doc.section_c or "",
        "previous_instruction":
            doc.previous_instruction or None,
        "instruction_confirmed": True,
        "verification_notes":
            doc.verification_notes or "",
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
    }

    for key, value in expected.items():

        if snapshot.get(key) != value:

            frappe.throw(
                "PAYE instruction evidence mismatch: "
                + key
            )

    evidence = snapshot.get("supporting_file")

    if not isinstance(evidence, dict):

        frappe.throw(
            "PAYE supporting file evidence is missing."
        )

    selected = validate_supporting_evidence(doc)

    references = (
        selected.flags.get(
            "payroll_evidence_references"
        )
        or [selected.name]
    )

    if evidence.get("file") not in references:

        frappe.throw(
            "Original PAYE supporting file reference "
            "is missing."
        )

    file_doc = frappe.get_doc(
        "File", evidence["file"]
    )

    if (
        file_doc.file_url != evidence.get("file_url")
        or file_doc.file_url != doc.supporting_document
        or not file_doc.is_private
        or not file_doc.custom_mauritius_payroll_import_file
    ):

        frappe.throw(
            "PAYE supporting file protection "
            "or identity has changed."
        )

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if (
        not content
        or hashlib.sha256(content).hexdigest()
        != evidence.get("sha256")
    ):

        frappe.throw(
            "PAYE supporting document content has changed."
        )

    return snapshot


def resolve_historical_paye_authorisation(
    employee,
    company,
    calculation_date,
    monthly_taxable,
    threshold,
    fees_only=False,
    edf_present=False,
):

    doc = get_effective_paye_instruction(
        employee,
        company,
        calculation_date,
    )

    if not doc:

        return {
            "history_found": False,
            "instruction": None,
            "rate": 0,
            "section": None,
            "status": "No Applicable Historical Instruction",
        }

    snapshot = verify_submitted_paye_instruction(doc)

    if doc.instruction_type == "Revocation":

        result = {
            "rate": 0,
            "section": None,
            "status": "Revoked",
        }

    elif doc.instruction_type == "Authorisation":

        try:

            result = resolve_paye_authorisation(
                payment_date=calculation_date,
                monthly_taxable=monthly_taxable,
                threshold=threshold,
                fees_only=fees_only,
                section_a=bool(cint(doc.section_a)),
                section_b=bool(cint(doc.section_b)),
                section_c=doc.section_c or 0,
                effective_date=doc.effective_date,
                evidence_verified=True,
                edf_present=edf_present,
            )

        except ValueError as error:

            frappe.throw(str(error))

    else:

        frappe.throw(
            "Invalid historical PAYE instruction type."
        )

    result.update({
        "history_found": True,
        "instruction": doc.name,
        "instruction_type": doc.instruction_type,
        "effective_date": str(
            getdate(doc.effective_date)
        ),
        "verified_by": doc.verified_by,
        "verified_on": str(doc.verified_on),
        "evidence_sha256": (
            snapshot["supporting_file"]["sha256"]
        ),
        "evidence_verified": True,
        "employee": employee,
        "company": company,
    })

    return result
