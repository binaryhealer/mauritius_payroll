import frappe
from math import ceil


class MauritiusSalarySlipExtension:

    def check_sal_struct(self):

        from mauritius_payroll.payroll.payroll_frequency import (
            is_mauritius_company,
        )

        if not is_mauritius_company(self.company):
            return super().check_sal_struct()

        from mauritius_payroll.payroll.assignment_resolver import (
            resolve_current_assignment,
        )

        assignment = resolve_current_assignment(self)

        self.salary_structure = assignment.salary_structure

        return self.salary_structure

    def set_salary_structure_assignment(self):

        from mauritius_payroll.payroll.payroll_frequency import (
            is_mauritius_company,
        )

        if not is_mauritius_company(self.company):
            return super().set_salary_structure_assignment()

        from mauritius_payroll.payroll.assignment_resolver import (
            resolve_current_assignment,
        )

        assignment = resolve_current_assignment(self)

        if self.salary_structure != assignment.salary_structure:

            frappe.throw(
                "Salary Slip structure does not match "
                "the effective Salary Structure Assignment."
            )

        previous = getattr(
            self,
            "_salary_structure_assignment",
            None,
        )

        if not previous or previous != assignment:

            self._ssa_doc = None

            self.__dict__.pop(
                "_evaluated_components",
                None,
            )

        self._salary_structure_assignment = assignment


    def check_existing(self):

        super().check_existing()

        self.validate_mauritius_monthly_uniqueness()

    def validate_mauritius_monthly_uniqueness(self):

        from frappe.utils import (
            getdate,
            get_first_day,
            get_last_day,
        )

        if self.payroll_frequency != "Monthly":
            return

        if not (
            self.employee
            and self.company
            and self.start_date
            and self.end_date
        ):
            return

        country = frappe.get_cached_value(
            "Company", self.company, "country"
        )

        if country != "Mauritius":
            return

        from mauritius_payroll.payroll.payroll_opening import (
            lock_payroll_employee,
        )

        lock_payroll_employee(self.employee)

        month_start = getdate(
            get_first_day(self.start_date)
        )

        month_end = getdate(
            get_last_day(self.end_date)
        )

        existing = frappe.db.sql(
            """
            SELECT name, start_date, end_date, docstatus
            FROM `tabSalary Slip`
            WHERE employee = %s
              AND company = %s
              AND docstatus != 2
              AND name != %s
              AND start_date <= %s
              AND end_date >= %s
            ORDER BY start_date, name
            FOR UPDATE
            """,
            (
                self.employee,
                self.company,
                self.name or "",
                month_end,
                month_start,
            ),
            as_dict=True,
        )

        if existing:

            frappe.throw(
                "Mauritius monthly payroll already exists "
                "for this employee and payroll month: "
                + ", ".join(
                    row.name for row in existing
                )
                + ". Use the approved additional payment "
                  "workflow instead of duplicating payroll."
            )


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
