import frappe

from frappe.model.document import Document
from frappe.utils import flt

from mauritius_payroll.payroll.historical_annual_verification import (
    collect_historical_source,
)

from mauritius_payroll.payroll.roe_financials import (
    COLUMN_FIELDS,
)


from mauritius_payroll.payroll.historical_annual_reconciliation import (
    reconcile_historical_annual,
)


from mauritius_payroll.payroll.historical_annual_evidence import (
    resolve_historical_evidence,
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
)


from mauritius_payroll.payroll.historical_annual_submission import (
    submit_historical_annual_verification,
    protect_approved_annual_verification,
)


SOURCE_FIELDS = (
    "source_type",
    "salary_slip",
    "payroll_opening",
    "payroll_month",
)


EVIDENCE_FIELDS = (
    "opening_detail",
    "employee",
    "employee_name",
    "company",
    "currency",
    "payroll_month",
    "income_year",
    "recorded_gross_cash",
    "recorded_fringe_benefits",
    "recorded_taxable_emoluments",
    "recorded_paye",
    "recorded_fsc",
)


FINANCIAL_FIELDS = tuple(
    COLUMN_FIELDS.values()
) + (
    "exempt_emoluments",
    "verified_recorded_paye",
)


SUPPORTING_FIELDS = (
    "actual_payment_date",
    "payment_evidence_type",
    "payment_reference",
    "payment_supporting_document",
    "supporting_document",
    "verification_notes",
)


class MauritiusHistoricalAnnualReportingVerification(Document):

    def validate(self):

        if self.docstatus != 0:
            return

        self.populate_source_evidence()
        self.reset_previous_source_information()
        self.invalidate_additional_evidence_confirmation()
        self.invalidate_changed_confirmation()
        self.calculate_preview_totals()
        self.apply_financial_reconciliation()
        self.clear_unapproved_audit_fields()

    def populate_source_evidence(self):

        evidence = collect_historical_source(
            source_type=self.source_type,
            salary_slip=self.salary_slip,
            payroll_opening=self.payroll_opening,
            payroll_month=self.payroll_month,
        )

        for fieldname in EVIDENCE_FIELDS:

            self.set(
                fieldname,
                evidence.get(fieldname)
            )

        self.source_evidence_status = "\n".join(
            issue["message"]
            for issue in evidence["issues"]
        )

    def reset_previous_source_information(self):

        previous = self.get_doc_before_save()

        if not previous:
            return

        source_changed = any(
            str(self.get(fieldname) or "")
            != str(previous.get(fieldname) or "")
            for fieldname in SOURCE_FIELDS
        )

        if not source_changed:
            return

        frappe.throw(
            "The payroll source of a saved verification "
            "cannot be changed. Create a new verification "
            "for the new payroll source instead."
        )

    def invalidate_changed_confirmation(self):

        previous = self.get_doc_before_save()

        if not previous:

            self.financial_breakdown_confirmed = 0
            self.history_confirmed = 0
            return

        changed = any(
            str(self.get(fieldname) or "")
            != str(previous.get(fieldname) or "")
            for fieldname in (
                SOURCE_FIELDS
                + EVIDENCE_FIELDS
                + SUPPORTING_FIELDS
            )
        )

        financial_changed = any(
            flt(self.get(fieldname))
            != flt(previous.get(fieldname))
            for fieldname in FINANCIAL_FIELDS
        )

        if changed or financial_changed:

            self.financial_breakdown_confirmed = 0
            self.history_confirmed = 0

    def invalidate_additional_evidence_confirmation(self):

        previous = self.get_doc_before_save()

        if not previous:

            self.historical_evidence_confirmed = 0
            return

        source_changed = any(
            str(self.get(fieldname) or "")
            != str(previous.get(fieldname) or "")
            for fieldname in SOURCE_FIELDS
        )

        evidence_changed = any(
            str(self.get(fieldname) or "")
            != str(previous.get(fieldname) or "")
            for fieldname in ADDITIONAL_EVIDENCE_FIELDS
        )

        if source_changed:

            for suffix in (
                "gross_cash",
                "fringe_benefits",
                "taxable_emoluments",
            ):

                self.set(
                    "provide_historical_" + suffix,
                    0
                )

                self.set(
                    "confirmed_historical_" + suffix,
                    None
                )

            self.historical_evidence_document = None
            self.historical_evidence_notes = None

        if source_changed or evidence_changed:

            self.historical_evidence_confirmed = 0
            self.financial_breakdown_confirmed = 0
            self.history_confirmed = 0

        elif (
            bool(self.historical_evidence_confirmed)
            != bool(previous.historical_evidence_confirmed)
        ):

            self.financial_breakdown_confirmed = 0
            self.history_confirmed = 0

    def resolve_additional_evidence(self, source):

        supplied = {
            fieldname: self.get(fieldname)
            for fieldname in ADDITIONAL_EVIDENCE_FIELDS
        }

        supplied["historical_evidence_confirmed"] = bool(
            self.historical_evidence_confirmed
        )

        result = resolve_historical_evidence(
            source,
            supplied,
        )

        self.additional_evidence_required = int(
            result["additional_evidence_required"]
        )

        self.historical_evidence_status = (
            result["historical_evidence_status"]
        )

        return result

    def calculate_preview_totals(self):

        for fieldname in FINANCIAL_FIELDS:

            if flt(self.get(fieldname)) < 0:

                frappe.throw(
                    self.meta.get_label(fieldname)
                    + " cannot be negative."
                )

        self.total_classified_emoluments = sum(
            flt(self.get(fieldname))
            for fieldname in COLUMN_FIELDS.values()
        )

        self.reconciliation_difference = None

    def apply_financial_reconciliation(self):

        source = collect_historical_source(
            source_type=self.source_type,
            salary_slip=self.salary_slip,
            payroll_opening=self.payroll_opening,
            payroll_month=self.payroll_month,
        )

        financials = {
            fieldname: self.get(fieldname)
            for fieldname in FINANCIAL_FIELDS
        }

        evidence = self.resolve_additional_evidence(
            source
        )

        result = reconcile_historical_annual(
            evidence["effective_source"],
            financials,
            categories_confirmed=bool(
                self.financial_breakdown_confirmed
            ),
        )

        if not evidence["evidence_complete"]:

            result["financials_reconciled"] = False

            result["issues"].extend(
                evidence["issues"]
            )

        mapping = {
            "classified_cash_earnings":
                "classified_cash",
            "classified_fringe_benefits":
                "classified_benefits",
            "cash_reconciliation_difference":
                "cash_difference",
            "benefit_reconciliation_difference":
                "benefit_difference",
            "paye_reconciliation_difference":
                "paye_difference",
            "reconciliation_difference":
                "total_difference",
        }

        for fieldname, key in mapping.items():
            self.set(fieldname, result[key])

        mismatch_codes = {
            "HISTORICAL_CASH_MISMATCH",
            "HISTORICAL_BENEFIT_MISMATCH",
            "HISTORICAL_PAYE_MISMATCH",
            "HISTORICAL_INVALID_AMOUNT",
            "HISTORICAL_EXEMPT_AMOUNT_EXCESS",
        }

        if result["financials_reconciled"]:

            self.reconciliation_status = "Reconciled"

        elif any(
            issue["code"] in mismatch_codes
            for issue in result["issues"]
        ):

            self.reconciliation_status = "Mismatch"

        else:

            self.reconciliation_status = "Incomplete"

        self.reconciliation_messages = "\n".join(
            issue["message"]
            for issue in result["issues"]
        )

    def clear_unapproved_audit_fields(self):

        self.verified_by = None
        self.verified_on = None
        self.annual_reporting_snapshot = None

    def before_submit(self):

        submit_historical_annual_verification(self)

    def before_update_after_submit(self):

        protect_approved_annual_verification(self)

    def on_trash(self):

        protect_approved_annual_verification(self)

    def before_cancel(self):

        frappe.throw(
            "Cancellation of historical annual "
            "reporting verification is not yet enabled."
        )
