import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class MauritiusStatutoryRuleSet(Document):
    def validate(self):
        self.validate_effective_dates()
        self.validate_fsc_applicability()
        self.validate_fsc_thresholds()
        self.validate_active_overlap()
        self.validate_paye_tax_bands()
        self.validate_fringe_reference_rates()

    def validate_effective_dates(self):
        if (
            self.effective_from
            and self.effective_to
            and getdate(self.effective_to) < getdate(self.effective_from)
        ):
            frappe.throw(
                _("Effective To cannot be earlier than Effective From.")
            )

    def validate_fsc_applicability(self):
        rate = float(self.fsc_rate or 0)

        if rate < 0:
            frappe.throw(
                _("FSC rate cannot be negative.")
            )

        if not rate:
            return

        if not self.effective_from or not self.effective_to:
            frappe.throw(
                _("Effective dates are required when FSC applies.")
            )

        start = getdate(self.effective_from)
        end = getdate(self.effective_to)

        if (
            start < getdate("2025-07-01")
            or end >= getdate("2026-07-01")
        ):
            frappe.throw(
                _(
                    "Individual Fair Share Contribution "
                    "applies only from 1 July 2025 to "
                    "30 June 2026 under the Finance Act 2026."
                )
            )

    def validate_fsc_thresholds(self):
        periods = []

        for row in self.fsc_thresholds or []:
            period = int(row.period_number or 0)

            if period < 1 or period > 13:
                frappe.throw(
                    _("FSC Period Number must be between 1 and 13.")
                )

            if period in periods:
                frappe.throw(
                    _("FSC Period {0} is entered more than once.").format(period)
                )

            if (row.threshold_amount or 0) < 0:
                frappe.throw(
                    _("FSC threshold cannot be negative.")
                )

            periods.append(period)

        if (
            self.status == "Active"
            and float(self.fsc_rate or 0) > 0
        ):
            expected = set(range(1, 14))
            actual = set(periods)

            if actual != expected:
                missing = sorted(expected - actual)

                frappe.throw(
                    _(
                        "An Active Mauritius Statutory Rule Set must contain "
                        "all 13 FSC periods. Missing periods: {0}"
                    ).format(
                        ", ".join(str(period) for period in missing)
                        if missing
                        else "None"
                    )
                )

    def validate_active_overlap(self):
        if (
            self.status != "Active"
            or not self.effective_from
            or not self.effective_to
        ):
            return

        overlapping = frappe.get_all(
            "Mauritius Statutory Rule Set",
            filters=[
                ["name", "!=", self.name or ""],
                ["status", "=", "Active"],
                ["effective_from", "<=", self.effective_to],
                ["effective_to", ">=", self.effective_from],
            ],
            pluck="name",
            limit=1,
        )

        if overlapping:
            frappe.throw(
                _(
                    "This effective period overlaps Active rule set {0}."
                ).format(overlapping[0])
            )



    def validate_paye_tax_bands(self):

        from mauritius_payroll.payroll.paye_tax_bands import (
            validate_tax_bands,
        )

        rows = self.get("paye_tax_bands") or []

        if not rows:

            if self.status == "Active":
                frappe.throw(
                    _("An Active statutory rule set must "
                      "contain PAYE tax bands.")
                )

            return

        try:
            validate_tax_bands(rows)

        except ValueError as error:
            frappe.throw(str(error))


    def validate_fringe_reference_rates(self):
        from frappe.utils import flt

        dates = set()

        for row in self.get("fringe_loan_reference_rates") or []:

            if not row.effective_from:
                frappe.throw(
                    _("Loan reference rate effective date is required.")
                )

            effective_from = getdate(row.effective_from)

            if effective_from in dates:
                frappe.throw(
                    _(
                        "Duplicate loan reference rate for {0}."
                    ).format(effective_from)
                )

            if flt(row.reference_rate_percent) < 0:
                frappe.throw(
                    _("Loan reference rate cannot be negative.")
                )

            dates.add(effective_from)
