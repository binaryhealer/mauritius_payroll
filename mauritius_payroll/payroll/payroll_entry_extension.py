"""
Mauritius monthly payroll generation safeguard.

Prevent unsupported Payroll Entries from creating
or queueing Salary Slips through direct method calls.
"""

import frappe

from mauritius_payroll.payroll.payroll_frequency import (
    is_mauritius_company,
    validate_payroll_entry,
)


class MauritiusPayrollEntryExtension:

    @frappe.whitelist(methods=["POST"])
    def create_salary_slips(self):

        self.check_permission("write")

        if self.name and not self.is_new():

            stored = frappe.db.get_value(
                "Payroll Entry",
                self.name,
                ["company", "payroll_frequency"],
                as_dict=True,
            )

            if stored and (
                is_mauritius_company(stored.company)
                or is_mauritius_company(self.company)
            ):

                if (
                    stored.company != self.company
                    or stored.payroll_frequency
                    != self.payroll_frequency
                ):
                    frappe.throw(
                        "Payroll Entry company or frequency "
                        "differs from the saved document. "
                        "Save and reload the Payroll Entry "
                        "before generating Salary Slips."
                    )

        validate_payroll_entry(self)

        return super().create_salary_slips()
