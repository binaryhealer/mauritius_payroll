import frappe

from frappe.model.document import Document


class MauritiusHistoricalEOYVerification(Document):

    def validate(self):

        from mauritius_payroll.payroll.historical_eoy_verification import (
            validate_historical_eoy_verification,
        )

        if self.docstatus == 0:
            validate_historical_eoy_verification(self)

    def before_submit(self):

        from mauritius_payroll.payroll.historical_eoy_verification import (
            submit_historical_eoy_verification,
        )

        submit_historical_eoy_verification(self)

    def before_update_after_submit(self):

        frappe.throw(
            "Approved historical EOY verification cannot be modified."
        )

    def before_cancel(self):

        frappe.throw(
            "Historical EOY cancellation requires a controlled correction workflow."
        )
