"""Supplementary historical SOE verification."""

import frappe

from frappe.model.document import Document
from frappe.utils import cint

from mauritius_payroll.payroll.historical_annual_reader import (
    read_approved_annual_verification,
)

from mauritius_payroll.payroll.soe_historical import (
    reconcile_historical_soe,
)

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
)

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)


DOCTYPE = "Mauritius Historical SOE Verification"


def get_breakdown(doc):

    return [
        {
            "soe_field": row.get("soe_field"),
            "roe_field": row.get("roe_field"),
            "description": str(
                row.get("description") or ""
            ).strip(),
            "amount": amount(row.get("amount")),
        }
        for row in doc.get("financial_breakdown", [])
    ]


def get_confirmation_signature(doc):

    return (
        doc.get("annual_verification"),
        get_breakdown(doc),
        doc.get("supporting_document") or "",
        str(doc.get("verification_notes") or "").strip(),
    )


def get_approved_roe_reference(name):

    if not name:

        frappe.throw(
            "Select an approved Historical Annual "
            "Reporting Verification."
        )

    reference = frappe.get_doc(
        "Mauritius Historical Annual Reporting Verification",
        name,
    )

    reference.check_permission("read")

    validate_reporting_access(reference.company)

    evidence = read_approved_annual_verification(name)

    for key in (
        "integrity_verified",
        "financials_verified",
        "supporting_files_verified",
    ):

        if evidence.get(key) is not True:

            frappe.throw(
                "Original annual reporting evidence "
                "could not be verified."
            )

    return evidence


class MauritiusHistoricalSOEVerification(Document):

    def validate(self):

        if self.docstatus != 0:
            return

        previous = self.get_doc_before_save()

        if (
            previous
            and previous.annual_verification
                != self.annual_verification
        ):

            frappe.throw(
                "The approved ROE reference of a saved "
                "SOE verification cannot be changed."
            )

        evidence = get_approved_roe_reference(
            self.annual_verification
        )

        self.populate_reference(evidence)

        locked = frappe.db.get_value(
            "Mauritius Historical Annual Reporting Verification",
            self.annual_verification,
            "name",
            for_update=True,
        )

        if locked != self.annual_verification:

            frappe.throw(
                "Original ROE reference no longer exists."
            )

        self.validate_duplicate_reference()

        self.reset_confirmation(previous)

        self.apply_reconciliation(evidence)

        self.verified_by = None
        self.verified_on = None
        self.soe_snapshot = None

    def populate_reference(self, evidence):

        snapshot = evidence["snapshot"]

        self.employee = evidence["employee"]
        self.company = evidence["company"]
        self.payroll_month = evidence["payroll_month"]
        self.income_year = evidence["income_year"]
        self.currency = snapshot["currency"]

        self.approved_roe_total = amount(
            snapshot["financial_reconciliation"][
                "classified_total"
            ]
        )

        if self.approved_roe_total is None:

            frappe.throw(
                "Approved ROE financial total is unavailable."
            )

    def validate_duplicate_reference(self):

        filters = {
            "annual_verification": self.annual_verification,
            "docstatus": ["!=", 2],
        }

        if self.name:

            filters["name"] = ["!=", self.name]

        existing = frappe.db.exists(
            DOCTYPE, filters
        )

        if existing:

            frappe.throw(
                "A historical SOE verification already "
                "exists for this approved ROE reference."
            )

    def reset_confirmation(self, previous):

        if not previous:

            self.categories_confirmed = 0

            return

        if (
            get_confirmation_signature(previous)
            != get_confirmation_signature(self)
        ):

            self.categories_confirmed = 0

    def apply_reconciliation(self, evidence):

        result = reconcile_historical_soe(
            evidence["snapshot"],
            get_breakdown(self),
            categories_confirmed=bool(
                cint(self.categories_confirmed)
            ),
        )

        self.total_soe_emoluments = sum(
            result["known_subtotals"].values()
        )

        if result["financials_reconciled"]:

            self.reconciliation_status = "Reconciled"

        elif any(
            "MISMATCH" in issue["code"]
            or "INVALID" in issue["code"]
            or "DUPLICATE" in issue["code"]
            for issue in result["issues"]
        ):

            self.reconciliation_status = "Mismatch"

        else:

            self.reconciliation_status = "Incomplete"

        self.reconciliation_messages = "\n".join(
            issue["message"]
            for issue in result["issues"]
        )

        return result

    def before_submit(self):

        from mauritius_payroll.payroll.soe_historical_approval import (
            submit_historical_soe_verification,
        )

        submit_historical_soe_verification(self)

    def before_cancel(self):

        frappe.throw(
            "Historical SOE cancellation is not enabled."
        )

    def before_update_after_submit(self):

        frappe.throw(
            "Approved historical SOE evidence is immutable."
        )

    def on_trash(self):

        if cint(self.docstatus) == 1:

            frappe.throw(
                "Approved historical SOE evidence "
                "cannot be deleted."
            )
