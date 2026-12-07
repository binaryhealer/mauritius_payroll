"""Approval preparation for historical annual reporting."""

import frappe

from frappe.utils import getdate, today, cint

from mauritius_payroll.payroll.historical_annual_duplicates import (
    lock_and_validate_annual_source,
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

from mauritius_payroll.payroll.roe_financials import (
    COLUMN_FIELDS,
)


DOCTYPE = (
    "Mauritius Historical Annual Reporting Verification"
)


PAYMENT_EVIDENCE_TYPES = (
    "Bank Statement",
    "Bank Payment Confirmation",
    "Signed Payroll Payment Record",
    "Other Supporting Evidence",
)


FINANCIAL_FIELDS = tuple(
    COLUMN_FIELDS.values()
) + (
    "exempt_emoluments",
    "verified_recorded_paye",
)


ADDITIONAL_EVIDENCE_FIELDS = (
    "provide_historical_gross_cash",
    "confirmed_historical_gross_cash",
    "provide_historical_fringe_benefits",
    "confirmed_historical_fringe_benefits",
    "provide_historical_taxable_emoluments",
    "confirmed_historical_taxable_emoluments",
    "historical_evidence_document",
    "historical_evidence_notes",
    "historical_evidence_confirmed",
)


def validate_annual_payment_evidence(doc, source):

    if not doc.actual_payment_date:

        frappe.throw(
            "Actual payment date is required."
        )

    payment_date = getdate(
        doc.actual_payment_date
    )

    if payment_date > getdate(today()):

        frappe.throw(
            "Actual payment date cannot be in the future."
        )

    if (
        doc.payment_evidence_type
        not in PAYMENT_EVIDENCE_TYPES
    ):

        frappe.throw(
            "Valid payment evidence type is required."
        )

    reference = str(
        doc.payment_reference or ""
    ).strip()

    if not reference:

        frappe.throw(
            "Payment evidence reference is required."
        )

    if not doc.payment_supporting_document:

        frappe.throw(
            "Payment Supporting Document is required."
        )

    payroll_month = getdate(
        source["payroll_month"]
    )

    payment_income_year = (
        payment_date.year + 1
        if payment_date.month >= 7
        else payment_date.year
    )

    payroll_income_year = int(
        source["income_year"]
    )

    if payment_income_year != payroll_income_year:

        frappe.throw(
            "Payment and payroll fall in different "
            "income years. Manual reporting review "
            "is required."
        )

    if payment_date < payroll_month:

        frappe.throw(
            "Payment predates the payroll month. "
            "Manual reporting review is required."
        )

    return {
        "actual_payment_date": str(payment_date),
        "payment_evidence_type":
            doc.payment_evidence_type,
        "payment_reference": reference,
        "payment_supporting_document":
            doc.payment_supporting_document,
        "payment_income_year": payment_income_year,
        "payroll_income_year": payroll_income_year,
        "documentary_evidence_available": True,
        "independent_bank_verification": False,
        "mra_remittance_verified": False,
    }


APPROVAL_IDENTITY_FIELDS = (
    "source_type",
    "salary_slip",
    "payroll_opening",
    "opening_detail",
    "payroll_month",
    "income_year",
    "employee",
    "employee_name",
    "company",
    "currency",
)


APPROVAL_CONFIRMATION_FIELDS = (
    "financial_breakdown_confirmed",
    "history_confirmed",
    "historical_evidence_confirmed",
)


APPROVAL_SUPPORTING_FIELDS = (
    "supporting_document",
    "verification_notes",
    "actual_payment_date",
    "payment_evidence_type",
    "payment_reference",
    "payment_supporting_document",
)


APPROVAL_ORIGINAL_AMOUNT_FIELDS = (
    "recorded_gross_cash",
    "recorded_fringe_benefits",
    "recorded_taxable_emoluments",
    "recorded_paye",
    "recorded_fsc",
)


APPROVAL_FIELDS = tuple(dict.fromkeys(
    APPROVAL_IDENTITY_FIELDS
    + APPROVAL_CONFIRMATION_FIELDS
    + APPROVAL_SUPPORTING_FIELDS
    + APPROVAL_ORIGINAL_AMOUNT_FIELDS
    + FINANCIAL_FIELDS
    + ADDITIONAL_EVIDENCE_FIELDS
))


def normalise_approval_value(doc, fieldname, value):

    from decimal import Decimal, InvalidOperation

    field = doc.meta.get_field(fieldname)

    if field.fieldtype == "Check":
        return cint(value)

    if field.fieldtype in (
        "Currency", "Float", "Int"
    ):

        if value is None or value == "":
            return None

        try:

            result = Decimal(str(value))

        except (InvalidOperation, ValueError):

            frappe.throw(
                "Invalid approval amount: "
                + fieldname
            )

        if not result.is_finite():

            frappe.throw(
                "Invalid approval amount: "
                + fieldname
            )

        return result

    if value is None:
        return ""

    return str(value)


def validate_persisted_approval_state(doc):

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid annual verification document."
        )

    if doc.is_new():

        frappe.throw(
            "Save the verification before approval."
        )

    doc.check_permission("submit")

    previous = frappe.db.get_value(
        DOCTYPE,
        doc.name,
        ["docstatus"] + list(APPROVAL_FIELDS),
        as_dict=True,
        for_update=True,
    )

    if not previous or cint(previous.docstatus) != 0:

        frappe.throw(
            "Only a saved draft verification "
            "can be approved."
        )

    for fieldname in APPROVAL_FIELDS:

        current = normalise_approval_value(
            doc,
            fieldname,
            doc.get(fieldname),
        )

        persisted = normalise_approval_value(
            doc,
            fieldname,
            previous.get(fieldname),
        )

        if current != persisted:

            frappe.throw(
                "Approval information has unsaved changes: "
                + doc.meta.get_label(fieldname)
                + ". Save and review before approval."
            )

    if not cint(
        previous.financial_breakdown_confirmed
    ):

        frappe.throw(
            "Saved financial confirmation is required."
        )

    if not cint(previous.history_confirmed):

        frappe.throw(
            "Saved historical confirmation is required."
        )

    return previous


def prepare_annual_verification_approval(doc):

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    if doc.doctype != DOCTYPE:

        frappe.throw(
            "Invalid annual reporting verification."
        )

    if doc.is_new():

        frappe.throw(
            "Save the verification before approval."
        )

    doc.check_permission("submit")

    if not cint(doc.financial_breakdown_confirmed):

        frappe.throw(
            "Confirm the financial breakdown first."
        )

    if not cint(doc.history_confirmed):

        frappe.throw(
            "Confirm the historical payroll information."
        )

    if not str(
        doc.verification_notes or ""
    ).strip():

        frappe.throw(
            "Verification notes are required."
        )

    source = lock_and_validate_annual_source(doc)

    validate_persisted_approval_state(doc)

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
            "Additional historical evidence is incomplete."
        )

    financials = {
        fieldname: doc.get(fieldname)
        for fieldname in FINANCIAL_FIELDS
    }

    reconciliation = reconcile_historical_annual(
        evidence["effective_source"],
        financials,
        categories_confirmed=True,
    )

    if not reconciliation["financials_reconciled"]:

        frappe.throw(
            "Financial reconciliation must be completed "
            "before approval."
        )

    payment = validate_annual_payment_evidence(
        doc,
        source,
    )

    files = validate_annual_supporting_files(
        doc,
        additional_evidence_required=(
            evidence["additional_evidence_required"]
        ),
        payment_evidence_required=True,
    )

    return {
        "verification_document": doc.name,
        "original_source": source,
        "historical_evidence": evidence,
        "financial_breakdown": financials,
        "financial_reconciliation": reconciliation,
        "payment_evidence": payment,
        "supporting_files": files,
        "approval_prepared": True,
        "approved": False,
        "export_ready": False,
    }
