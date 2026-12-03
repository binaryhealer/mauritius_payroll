import frappe

from frappe.model.document import Document


class MauritiusHistoricalPayrollVerification(Document):

    def validate(self):

        from mauritius_payroll.payroll.historical_verification import (
            validate_historical_verification,
        )

        if self.docstatus == 0:
            validate_historical_verification(self)

    def before_submit(self):

        from mauritius_payroll.payroll.historical_verification import (
            submit_historical_verification,
        )

        submit_historical_verification(self)

    def before_cancel(self):

        frappe.throw(
            "Cancellation of historical verification is not yet enabled."
        )
