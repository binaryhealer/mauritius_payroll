import frappe
from math import ceil


class MauritiusSalarySlipExtension:

    def get_future_period_non_taxable_earnings(self):

        if frappe.get_cached_value(
            "Company", self.company, "country"
        ) != "Mauritius":

            return super().get_future_period_non_taxable_earnings()

        # Preserve the HRMS projection calculation.
        # Mark only the temporary server-created document
        # so that it does not undergo actual arrear processing.

        salary_slip = frappe.copy_doc(self)

        salary_slip.flags.mauritius_tax_projection = True

        salary_slip.payment_days = (
            salary_slip.total_working_days
        )

        salary_slip.calculate_net_pay(
            skip_tax_breakup_computation=True
        )

        future_period_non_taxable_earnings = 0

        for earning in salary_slip.earnings:

            if (
                not earning.is_tax_applicable
                and not earning.additional_salary
            ):

                future_period_non_taxable_earnings += (
                    earning.amount
                )

        return (
            future_period_non_taxable_earnings
            * (ceil(self.remaining_sub_periods) - 1)
        )
