import frappe
from frappe import _
from frappe.model.document import Document


class MauritiusPayrollCompanySetup(Document):
    def validate(self):
        self.validate_company_accounts()

    def validate_company_accounts(self):
        account_fields = [
            "payroll_payable_account",
            "paye_payable_account",
            "csg_payable_account",
            "nsf_payable_account",
            "fsc_payable_account",
            "hrdc_payable_account",
            "prgf_payable_account",
            "salary_expense_account",
            "employer_csg_expense_account",
            "employer_nsf_expense_account",
            "hrdc_expense_account",
            "prgf_expense_account",
            "eoy_bonus_expense_account",
            "transport_expense_account",
            "overtime_expense_account",
        ]

        for fieldname in account_fields:
            account = self.get(fieldname)

            if not account:
                continue

            account_company = frappe.db.get_value(
                "Account",
                account,
                "company",
            )

            if account_company != self.company:
                frappe.throw(
                    _("{0} must belong to company {1}.").format(
                        self.meta.get_label(fieldname),
                        self.company,
                    )
                )

        if self.cost_center:
            cost_center_company = frappe.db.get_value(
                "Cost Center",
                self.cost_center,
                "company",
            )

            if cost_center_company != self.company:
                frappe.throw(
                    _(
                        "Payroll Cost Center must belong to company {0}."
                    ).format(self.company)
                )

    def set_salary_component_account(
        self,
        component_name,
        account=None,
        liability_account=None,
    ):
        if not frappe.db.exists(
            "Salary Component",
            component_name,
        ):
            frappe.throw(
                _("Salary Component {0} does not exist.").format(
                    component_name
                )
            )

        doc = frappe.get_doc(
            "Salary Component",
            component_name,
        )

        row = None

        for account_row in doc.accounts:
            if account_row.company == self.company:
                row = account_row
                break

        if not row:
            row = doc.append(
                "accounts",
                {
                    "company": self.company,
                },
            )

        row.account = account
        row.liability_account = liability_account

        doc.save(ignore_permissions=True)

    @frappe.whitelist()
    def apply_account_mappings(self):
        self.validate_company_accounts()

        # Company-level payroll defaults.
        company = frappe.get_doc(
            "Company",
            self.company,
        )

        company.default_payroll_payable_account = (
            self.payroll_payable_account
        )

        if company.meta.get_field("cost_center"):
            company.cost_center = self.cost_center

        company.save(ignore_permissions=True)

        # Standard cash earning.
        self.set_salary_component_account(
            "Basic",
            account=self.salary_expense_account,
            liability_account=self.payroll_payable_account,
        )

        # Employee deductions:
        # HRMS payroll accounting reads the `account` field for these.
        employee_deductions = {
            "PAYE": self.paye_payable_account,
            "CSG Employee": self.csg_payable_account,
            "CSG Employee - EOY Bonus": self.csg_payable_account,
            "NSF Employee": self.nsf_payable_account,
            "Fair Share Contribution": self.fsc_payable_account,
        }

        for component_name, payable_account in (
            employee_deductions.items()
        ):
            self.set_salary_component_account(
                component_name,
                account=payable_account,
                liability_account=payable_account,
            )

        # Employer contributions require both expense and liability.
        employer_contributions = {
            "CSG Employer": (
                self.employer_csg_expense_account,
                self.csg_payable_account,
            ),
            "CSG Employer - EOY Bonus": (
                self.employer_csg_expense_account,
                self.csg_payable_account,
            ),
            "NSF Employer": (
                self.employer_nsf_expense_account,
                self.nsf_payable_account,
            ),
            "HRDC Training Levy": (
                self.hrdc_expense_account,
                self.hrdc_payable_account,
            ),
            "PRGF Employer": (
                self.prgf_expense_account,
                self.prgf_payable_account,
            ),
        }

        for component_name, accounts in (
            employer_contributions.items()
        ):
            expense_account, liability_account = accounts

            self.set_salary_component_account(
                component_name,
                account=expense_account,
                liability_account=liability_account,
            )

        # Other cash earnings.
        cash_earnings = {
            "Statutory EOY Bonus": self.eoy_bonus_expense_account,
            "Transport Allowance": self.transport_expense_account,
            "Overtime": self.overtime_expense_account,
        }

        for component_name, expense_account in cash_earnings.items():
            self.set_salary_component_account(
                component_name,
                account=expense_account,
                liability_account=self.payroll_payable_account,
            )

        # Fringe Benefit is taxable but non-cash and must not post
        # separately to payroll accounting.
        fringe = frappe.get_doc(
            "Salary Component",
            "Fringe Benefit",
        )
        fringe.do_not_include_in_total = 1
        fringe.do_not_include_in_accounts = 1
        fringe.is_tax_applicable = 1
        fringe.save(ignore_permissions=True)

        frappe.db.commit()

        return {
            "company": self.company,
            "status": "Account mappings applied",
        }
