import frappe

from frappe import _
from frappe.model.document import Document


class MauritiusHistoricalArrearVerification(Document):

    def validate(self):

        if self.docstatus == 0:

            from mauritius_payroll.payroll.historical_arrear_verification import (
                validate_historical_arrear_verification,
                validate_historical_arrear_allocation,
                validate_historical_arrear_reconciliation,
            )

            original, usage = (
                validate_historical_arrear_verification(self)
            )

            validate_historical_arrear_allocation(
                self,
                original,
                complete=False,
            )

            validate_historical_arrear_reconciliation(
                self
            )

    def before_submit(self):

        from mauritius_payroll.payroll.historical_arrear_verification import (
            submit_historical_arrear_verification,
        )

        submit_historical_arrear_verification(self)

    def before_cancel(self):

        frappe.throw(
            _("Cancellation of historical arrear "
              "verification is not yet enabled.")
        )
