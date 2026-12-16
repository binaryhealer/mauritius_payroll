import frappe
from frappe import _
from frappe.utils import flt
from frappe.model.document import Document

from mauritius_payroll.setup import (
    DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027,
)


class MauritiusPayrollCompanySetup(Document):

    def _get_authorized_saved_setup(self, permission):

        from frappe.permissions import has_permission

        if not self.name or not frappe.db.exists(
            self.doctype, self.name
        ):

            frappe.throw(
                _("Save Company Setup before running this action.")
            )

        saved = frappe.get_doc(
            self.doctype, self.name
        )

        if not has_permission(
            saved.doctype,
            ptype=permission,
            doc=saved,
        ):

            frappe.throw_permission_error()

        if not has_permission(
            "Company",
            ptype="read",
            doc=frappe.get_doc("Company", saved.company),
        ):

            frappe.throw_permission_error()

        if permission == "write":

            if (
                frappe.session.user != "Administrator"
                and "System Manager" not in frappe.get_roles()
            ):

                frappe.throw_permission_error()

        if self.company != saved.company:

            frappe.throw(
                _("Company Setup company differs from "
                  "the saved document."),
                frappe.PermissionError,
            )

        saved_values = saved.get_valid_dict()
        supplied_values = self.get_valid_dict()

        for df in saved.meta.fields:

            field = df.fieldname

            if field not in saved_values:
                continue

            expected = saved_values.get(field)
            supplied = supplied_values.get(field)

            if df.fieldtype == "Check":

                from frappe.utils import cint

                matches = cint(expected) == cint(supplied)

            else:

                matches = str(expected or "") == str(
                    supplied or ""
                )

            if not matches:

                frappe.throw(
                    _("Company Setup has unsaved changes. "
                      "Save and reload before running this action.")
                )

        return saved

    def _can_review_company_employees(self):

        if frappe.session.user == "Administrator":
            return True

        scopes = (
            (
                "Employee",
                {"company": self.company},
            ),
            (
                "Salary Structure Assignment",
                {
                    "company": self.company,
                    "docstatus": 1,
                },
            ),
        )

        for doctype, filters in scopes:

            try:

                permitted = set(
                    frappe.get_list(
                        doctype,
                        filters=filters,
                        pluck="name",
                        limit_page_length=0,
                    )
                )

                required = set(
                    frappe.get_all(
                        doctype,
                        filters=filters,
                        pluck="name",
                        limit_page_length=0,
                    )
                )

                if permitted != required:
                    return False

                from frappe.permissions import has_permission

                for name in permitted:

                    if not has_permission(
                        doctype,
                        ptype="read",
                        doc=frappe.get_doc(doctype, name),
                    ):

                        return False

            except frappe.PermissionError:

                return False

        return True

    def validate(self):

        if self.name and not self.is_new():

            saved_company = frappe.db.get_value(
                self.doctype,
                self.name,
                "company",
            )

            if saved_company and saved_company != self.company:

                frappe.throw(
                    _("The company of an existing Payroll "
                      "Company Setup cannot be changed.")
                )

        self.validate_company_accounts()

        if self.get("default_payroll_salary_structure"):
            self.get_existing_mauritius_salary_structure()

    def validate_company_accounts(self):

        company = frappe.db.get_value(
            "Company",
            self.company,
            ["country", "default_currency"],
            as_dict=True,
        )

        if not company:
            frappe.throw(_("Company does not exist."))

        if company.country != "Mauritius":
            frappe.throw(
                _("Mauritius Payroll Company Setup requires a Mauritius company.")
            )

        if company.default_currency != "MUR":
            frappe.throw(
                _("Mauritius Payroll currently requires MUR company currency.")
            )

        liability_fields = (
            "payroll_payable_account",
            "paye_payable_account",
            "csg_payable_account",
            "nsf_payable_account",
            "fsc_payable_account",
            "hrdc_payable_account",
            "prgf_payable_account",
        )

        expense_fields = (
            "salary_expense_account",
            "employer_csg_expense_account",
            "employer_nsf_expense_account",
            "hrdc_expense_account",
            "prgf_expense_account",
            "eoy_bonus_expense_account",
            "transport_expense_account",
            "overtime_expense_account",
            "director_fees_expense_account",
        )

        for root_type, fields in (
            ("Liability", liability_fields),
            ("Expense", expense_fields),
        ):

            for fieldname in fields:

                account = self.get(fieldname)
                label = self.meta.get_label(fieldname)

                if not account:

                    if self.meta.get_field(fieldname).reqd:
                        frappe.throw(
                            _("{0} is required.").format(label)
                        )

                    continue

                details = frappe.db.get_value(
                    "Account",
                    account,
                    [
                        "company",
                        "root_type",
                        "is_group",
                        "disabled",
                        "account_currency",
                        "account_type",
                    ],
                    as_dict=True,
                )

                if not details:
                    frappe.throw(
                        _("{0}: account does not exist.").format(label)
                    )

                if details.company != self.company:
                    frappe.throw(
                        _("{0} must belong to company {1}.").format(
                            label, self.company
                        )
                    )

                if details.root_type != root_type:
                    frappe.throw(
                        _("{0} must be a {1} account.").format(
                            label, root_type
                        )
                    )

                if details.account_currency != "MUR":
                    frappe.throw(
                        _("{0} must use MUR account currency.").format(
                            label
                        )
                    )

                if (
                    fieldname == "payroll_payable_account"
                    and details.account_type != "Payable"
                ):
                    frappe.throw(
                        _(
                            "{0}: Account {1} must have "
                            "Account Type set to Payable "
                            "before payroll can be processed."
                        ).format(label, account)
                    )

                if details.is_group or details.disabled:
                    frappe.throw(
                        _("{0} must be an active ledger account.").format(
                            label
                        )
                    )

        if not self.cost_center:
            frappe.throw(_("Payroll Cost Center is required."))

        cost_center = frappe.db.get_value(
            "Cost Center",
            self.cost_center,
            ["company", "is_group", "disabled"],
            as_dict=True,
        )

        if (
            not cost_center
            or cost_center.company != self.company
            or cost_center.is_group
            or cost_center.disabled
        ):
            frappe.throw(
                _(
                    "Payroll Cost Center must be an active "
                    "ledger cost center belonging to company {0}."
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

        matching_rows = [
            row for row in doc.accounts
            if row.company == self.company
        ]

        if len(matching_rows) > 1:
            frappe.throw(
                _(
                    "Salary Component {0} has duplicate "
                    "account mappings for company {1}."
                ).format(component_name, self.company)
            )

        if matching_rows:
            row = matching_rows[0]

            if (
                (row.account or "") == (account or "")
                and
                (row.liability_account or "")
                == (liability_account or "")
            ):
                return False

        else:
            row = doc.append(
                "accounts",
                {
                    "company": self.company,
                },
            )

        row.account = account
        row.liability_account = liability_account

        doc.save(ignore_permissions=True)

        return True

    @frappe.whitelist(methods=["POST"])
    def apply_account_mappings(self):

        saved = self._get_authorized_saved_setup("write")

        return saved._apply_account_mappings()

    def _apply_account_mappings(self):
        self.check_permission("write")
        self.validate_company_accounts()

        # Company-level payroll defaults.
        company = frappe.get_doc(
            "Company",
            self.company,
        )

        original_payroll_payable = company.default_payroll_payable_account
        original_cost_center = company.get("cost_center")


        company.default_payroll_payable_account = (
            self.payroll_payable_account
        )

        if company.meta.get_field("cost_center"):
            company.cost_center = self.cost_center

        if (
            company.default_payroll_payable_account
            != original_payroll_payable
            or company.get("cost_center") != original_cost_center
        ):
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

        employee_deductions.update({
            "CSG Employee - Arrear":
                self.csg_payable_account,

            "NSF Employee - Arrear":
                self.nsf_payable_account,
        })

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

        employer_contributions.update({

            "CSG Employer - Arrear":
                employer_contributions["CSG Employer"],

            "NSF Employer - Arrear":
                employer_contributions["NSF Employer"],

            "HRDC Training Levy - Arrear":
                employer_contributions["HRDC Training Levy"],

            "PRGF Employer - Arrear":
                employer_contributions["PRGF Employer"],
        })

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
            "Arrear": self.salary_expense_account,
            "Statutory EOY Bonus": self.eoy_bonus_expense_account,
            "Transport Allowance": self.transport_expense_account,
            "Bus Fare": self.transport_expense_account,
            "Leave Encashment": self.salary_expense_account,
            "Overtime": self.overtime_expense_account,
        }

        if self.director_fees_expense_account:

            cash_earnings["Director's Fees"] = (
                self.director_fees_expense_account
            )

        for component_name, expense_account in cash_earnings.items():
            self.set_salary_component_account(
                component_name,
                account=expense_account,
                liability_account=self.payroll_payable_account,
            )

        # Fringe Benefit is taxable but non-cash.
        # Its statutory flags are seeded by setup.py and it intentionally
        # has no company account mapping. The readiness checker validates
        # those flags separately.

        return {
            "company": self.company,
            "status": "Account mappings applied",
        }

    @frappe.whitelist(methods=["POST"])
    def ensure_company_income_tax_slab(self):

        saved = self._get_authorized_saved_setup("write")

        return saved._ensure_company_income_tax_slab()

    def _ensure_company_income_tax_slab(self):
        """
        Provision the company Income Tax Slab from
        the applicable Mauritius Statutory Rule Set.
        """

        from frappe.utils import getdate, nowdate

        from mauritius_payroll.payroll.paye_tax_slab import (
            ensure_company_tax_slab,
        )

        self.check_permission("write")

        return ensure_company_tax_slab(
            self.company,
            getdate(self.readiness_date or nowdate()),
        )


    def get_active_mauritius_rule_set(self, check_date):
        """Return the active Mauritius statutory rule set for a date."""
        return frappe.db.get_value(
            "Mauritius Statutory Rule Set",
            {
                "status": "Active",
                "effective_from": ["<=", check_date],
                "effective_to": [">=", check_date],
            },
            [
                "name",
                "effective_from",
                "effective_to",
            ],
            as_dict=True,
            order_by="effective_from desc",
        )

    def ensure_company_payroll_period(
        self,
        check_date,
        rule_set,
    ):
        """Ensure a company Payroll Period covers the readiness date."""
        existing = frappe.db.get_value(
            "Payroll Period",
            {
                "company": self.company,
                "start_date": ["<=", check_date],
                "end_date": [">=", check_date],
            },
            "name",
            order_by="start_date desc",
        )

        if existing:
            return {
                "payroll_period": existing,
                "created": False,
            }

        company_abbr = frappe.db.get_value(
            "Company",
            self.company,
            "abbr",
        )

        start_date = rule_set.effective_from
        end_date = rule_set.effective_to

        period_name = (
            f"Payroll Period "
            f"{start_date.year}-{end_date.year} - {company_abbr}"
        )

        doc = frappe.get_doc({
            "doctype": "Payroll Period",
            "name": period_name,
            "company": self.company,
            "start_date": start_date,
            "end_date": end_date,
        })

        doc.insert(ignore_permissions=True)

        return {
            "payroll_period": doc.name,
            "created": True,
        }

    def get_existing_mauritius_salary_structure(self):
        """
        Select an existing monthly structure without silently
        choosing between multiple company configurations.
        """

        selected = self.get(
            "default_payroll_salary_structure"
        )

        if selected:

            if not frappe.db.exists(
                "Salary Structure", selected
            ):

                frappe.throw(
                    "Selected default Salary Structure "
                    "does not exist."
                )

            structure = frappe.get_doc(
                "Salary Structure", selected
            )

            structure.check_permission("read")

            issues = (
                self.get_salary_structure_validation_issues(
                    structure
                )
            )

            if issues:

                frappe.throw(
                    "Selected default Salary Structure "
                    "requires review: "
                    + "; ".join(issues)
                )

            return structure.name

        candidates = frappe.get_all(
            "Salary Structure",
            filters={
                "company": self.company,
                "payroll_frequency": "Monthly",
                "docstatus": ["!=", 2],
                "is_active": "Yes",
            },
            pluck="name",
            order_by="name asc",
        )

        if len(candidates) > 1:
            frappe.throw(
                "Multiple active monthly Salary Structures "
                "exist for this company: "
                + ", ".join(candidates)
                + ". Select a Default Payroll Salary Structure "
                  "in Company Setup before automatic provisioning."
            )

        return candidates[0] if candidates else None

    def ensure_leave_encashment_setup(self):
        """
        Validate shared Leave Encashment configuration without
        modifying existing Salary Components or Leave Types.
        """

        from mauritius_payroll.setup import (
            validate_shared_component_defaults,
        )

        component_name = "Leave Encashment"

        if not frappe.db.exists(
            "Salary Component",
            component_name,
        ):
            frappe.throw(
                _(
                    "Standard Salary Component {0} does not exist. "
                    "Complete HRMS master setup first."
                ).format(component_name)
            )

        component = frappe.get_doc(
            "Salary Component",
            component_name,
        )

        expected = {
            "type": "Earning",
            "is_tax_applicable": 1,
            "depends_on_payment_days": 0,
            "do_not_include_in_total": 0,
            "do_not_include_in_accounts": 0,
            "statistical_component": 0,
            "custom_mauritius_csg_treatment": "",
            "custom_mauritius_nsf_base": 0,
            "custom_mauritius_hrdc_levy_base": 0,
            "custom_mauritius_prgf_base": 0,
            "custom_mauritius_eoy_bonus_qualifying_earning": 0,
        }

        validate_shared_component_defaults(
            component,
            expected,
        )

        leave_types = frappe.get_all(
            "Leave Type",
            filters={"allow_encashment": 1},
            fields=["name", "earning_component"],
            order_by="name",
        )

        requires_review = [
            row.name
            for row in leave_types
            if not row.earning_component
        ]

        return {
            "salary_component": component_name,
            "leave_types_updated": [],
            "leave_types_requiring_review": requires_review,
        }

    def get_leave_encashment_assignments_requiring_review(self):
        """
        Identify submitted assignments with missing encashment rates.

        Company Setup must not modify submitted employee assignments.
        """

        if not self._can_review_company_employees():
            return []

        assignments = frappe.get_all(
            "Salary Structure Assignment",
            filters={
                "company": self.company,
                "docstatus": 1,
            },
            fields=[
                "name",
                "employee",
                "leave_encashment_amount_per_day",
            ],
            order_by="name",
        )

        return [
            {
                "salary_structure_assignment": row.name,
                "employee": row.employee,
                "rate": flt(
                    row.leave_encashment_amount_per_day
                ),
            }
            for row in assignments
            if flt(
                row.leave_encashment_amount_per_day
            ) <= 0
        ]

    def get_salary_structure_validation_issues(self, structure):
        issues = []

        if structure.company != self.company:
            issues.append("Incorrect company")

        if structure.docstatus != 1:
            issues.append("Structure is not submitted")

        if structure.is_active != "Yes":
            issues.append("Structure is not active")

        if structure.currency != "MUR":
            issues.append("Currency must be MUR")

        if structure.payroll_frequency != "Monthly":
            issues.append("Payroll frequency must be Monthly")

        basic_rows = [
            row
            for row in structure.earnings
            if row.salary_component == "Basic"
        ]

        if len(basic_rows) != 1:

            issues.append(
                "Exactly one Basic earning row is required"
            )

        else:

            basic = basic_rows[0]

            if not basic.amount_based_on_formula:
                issues.append(
                    "Basic must be calculated using a formula"
                )

            normalized_formula = "".join(
                (basic.formula or "").split()
            )

            if normalized_formula not in (
                "base",
                "base*1",
                "1*base",
            ):

                issues.append(
                    "Basic formula differs from the "
                    "standard base formula"
                )

            if not basic.depends_on_payment_days:
                issues.append(
                    "Basic must depend on payment days"
                )

            if basic.statistical_component:
                issues.append(
                    "Basic cannot be a statistical component"
                )

            if (basic.condition or "").strip():
                issues.append(
                    "Basic has a conditional formula"
                )

        bus_fare_rows = [
            row
            for row in structure.earnings
            if row.salary_component == "Bus Fare"
        ]

        if len(bus_fare_rows) != 1:
            issues.append(
                "Exactly one Bus Fare earning row is required"
            )

        paye_rows = [
            row
            for row in structure.deductions
            if row.salary_component == "PAYE"
        ]

        if len(paye_rows) != 1:
            issues.append(
                "Exactly one PAYE deduction row is required"
            )


        return issues

    def ensure_company_salary_structure(
        self,
        rule_set,
    ):
        """Ensure the standard Mauritius monthly Salary Structure exists."""
        existing = (
            self.get_existing_mauritius_salary_structure()
        )

        if existing:

            structure = frappe.get_doc(
                "Salary Structure",
                existing,
            )

            issues = self.get_salary_structure_validation_issues(structure)

            if issues:

                frappe.throw(
                    "Existing Salary Structure requires review: "
                    + structure.name
                    + ". "
                    + "; ".join(issues)
                    + ". Company Setup will not modify "
                      "a submitted Salary Structure automatically."
                )

            return {
                "salary_structure": existing,
                "created": False,
            }

        company_abbr = frappe.db.get_value(
            "Company",
            self.company,
            "abbr",
        )

        structure_name = (
            f"Mauritius Monthly "
            f"{rule_set.effective_from.year}-"
            f"{rule_set.effective_to.year} - "
            f"{company_abbr}"
        )

        if frappe.db.exists(
            "Salary Structure",
            structure_name,
        ):
            frappe.throw(
                _(
                    "Salary Structure {0} already exists but is not "
                    "a usable submitted Mauritius monthly structure."
                ).format(structure_name)
            )

        doc = frappe.get_doc({
            "doctype": "Salary Structure",
            "name": structure_name,
            "company": self.company,
            "currency": "MUR",
            "payroll_frequency": "Monthly",
            "is_active": "Yes",
            "salary_slip_based_on_timesheet": 0,
        })

        doc.append(
            "earnings",
            {
                "salary_component": "Basic",
                "amount": 0,
                "formula": "base * 1",
                "amount_based_on_formula": 1,
                "statistical_component": 0,
                "depends_on_payment_days": 1,
                "condition": "",
            },
        )

        doc.append(
            "earnings",
            {
                "salary_component": "Bus Fare",
                "amount": 0,
                "formula": "",
                "amount_based_on_formula": 0,
                "statistical_component": 0,
                "depends_on_payment_days": 0,
                "condition": "",
            },
        )

        doc.append(
            "deductions",
            {
                "salary_component": "PAYE",
                "amount": 0,
                "formula": "",
                "amount_based_on_formula": 0,
                "statistical_component": 0,
                "depends_on_payment_days": 1,
                "condition": "",
            },
        )

        doc.insert(ignore_permissions=True)
        doc.submit()

        return {
            "salary_structure": doc.name,
            "created": True,
        }

    @frappe.whitelist(methods=["POST"])
    def ensure_core_payroll_setup(self):

        saved = self._get_authorized_saved_setup("write")

        return saved._ensure_core_payroll_setup()

    def _ensure_core_payroll_setup(self):
        """
        Ensure the reusable company-level Mauritius payroll configuration.

        This intentionally does not create employee-specific Holiday List
        Assignments or Salary Structure Assignments.
        """
        from frappe.utils import getdate

        self.check_permission("write")
        self.validate_company_accounts()

        check_date = getdate(self.readiness_date)

        rule_set = self.get_active_mauritius_rule_set(
            check_date
        )

        if not rule_set:
            frappe.throw(
                _(
                    "No active Mauritius Statutory Rule Set covers {0}."
                ).format(check_date)
            )

        payroll_period_result = (
            self.ensure_company_payroll_period(
                check_date,
                rule_set,
            )
        )

        slab_result = (
            self._ensure_company_income_tax_slab()
        )

        leave_encashment_result = (
            self.ensure_leave_encashment_setup()
        )

        leave_encashment_rates_updated = []

        leave_encashment_assignments_requiring_review = (
            self.get_leave_encashment_assignments_requiring_review()
        )

        # Standard ERPNext Salary Components such as Basic may be
        # created only after mauritius_payroll is installed.
        # Re-apply Mauritius statutory classification defaults here
        # so fresh-company setup does not depend on installation order.
        from mauritius_payroll.setup import (
            ensure_standard_salary_component_defaults,
            ensure_standard_basic_formula,
            ensure_statutory_salary_components,
        )

        ensure_statutory_salary_components(preserve_existing=True)
        ensure_standard_salary_component_defaults(preserve_existing=True)
        ensure_standard_basic_formula()

        from mauritius_payroll.payroll.edf import (
            ensure_mauritius_edf_setup,
        )

        ensure_mauritius_edf_setup(preserve_existing=True)

        salary_structure_result = (
            self.ensure_company_salary_structure(
                rule_set
            )
        )

        return {
            "company": self.company,
            "rule_set": rule_set.name,
            "payroll_period": (
                payroll_period_result["payroll_period"]
            ),
            "payroll_period_created": (
                payroll_period_result["created"]
            ),
            "income_tax_slab": (
                slab_result["income_tax_slab"]
            ),
            "income_tax_slab_created": (
                slab_result["created"]
            ),
            "leave_encashment_component": (
                leave_encashment_result[
                    "salary_component"
                ]
            ),
            "leave_types_updated": (
                leave_encashment_result[
                    "leave_types_updated"
                ]
            ),
            "leave_encashment_rates_updated": (
                leave_encashment_rates_updated
            ),
            "leave_types_requiring_review": (
                leave_encashment_result[
                    "leave_types_requiring_review"
                ]
            ),
            "leave_encashment_assignments_requiring_review": (
                leave_encashment_assignments_requiring_review
            ),
            "salary_structure": (
                salary_structure_result["salary_structure"]
            ),
            "salary_structure_created": (
                salary_structure_result["created"]
            ),
            "status": "Mauritius payroll core setup ready",
        }


    @frappe.whitelist(methods=["GET", "POST"])
    def validate_payroll_setup(self):

        saved = self._get_authorized_saved_setup("read")

        return saved._validate_payroll_setup()

    def _validate_payroll_setup(self):
        self.check_permission("read")
        from frappe.utils import getdate

        check_date = getdate(self.readiness_date)
        checks = []

        def add_check(key, label, passed, detail):
            checks.append({
                "key": key,
                "label": label,
                "passed": bool(passed),
                "detail": detail,
            })

        company = frappe.get_doc(
            "Company",
            self.company,
        )

        account_error = None

        try:
            self.validate_company_accounts()
        except frappe.ValidationError as error:
            account_error = str(error)
            frappe.clear_messages()

        add_check(
            "company_account_validation",
            "Company Account Configuration",
            not account_error,
            account_error or "Company ledger accounts and cost center are valid",
        )

        # 1. Payroll Payable
        add_check(
            "payroll_payable",
            "Payroll Payable Account",
            (
                company.default_payroll_payable_account
                == self.payroll_payable_account
            ),
            (
                company.default_payroll_payable_account
                or "Not configured"
            ),
        )

        # 2. Cost Center
        add_check(
            "cost_center",
            "Payroll Cost Center",
            company.cost_center == self.cost_center,
            company.cost_center or "Not configured",
        )

        # 3. Fiscal Year
        fiscal_year = None

        try:
            from erpnext.accounts.utils import get_fiscal_year

            fiscal_year_data = get_fiscal_year(
                check_date,
                company=self.company,
            )

            if fiscal_year_data:
                fiscal_year = fiscal_year_data[0]

        except Exception:
            fiscal_year = None

        add_check(
            "fiscal_year",
            "Fiscal Year",
            bool(fiscal_year),
            fiscal_year or (
                f"No Fiscal Year covers {check_date}"
            ),
        )

        # 4. Payroll Period
        payroll_period = frappe.db.get_value(
            "Payroll Period",
            {
                "company": self.company,
                "start_date": ["<=", check_date],
                "end_date": [">=", check_date],
            },
            "name",
        )

        add_check(
            "payroll_period",
            "Payroll Period",
            bool(payroll_period),
            payroll_period or (
                f"No Payroll Period covers {check_date}"
            ),
        )

        # 5. Mauritius Statutory Rule Set
        rule_set = frappe.db.get_value(
            "Mauritius Statutory Rule Set",
            {
                "status": "Active",
                "effective_from": ["<=", check_date],
                "effective_to": [">=", check_date],
            },
            "name",
        )

        add_check(
            "statutory_rule_set",
            "Mauritius Statutory Rule Set",
            bool(rule_set),
            rule_set or (
                f"No active rule set covers {check_date}"
            ),
        )

        # 6. Company-specific Mauritius Income Tax Slab

        from mauritius_payroll.payroll.paye_tax_slab import (
            validate_existing_tax_slab,
        )
        from mauritius_payroll.payroll.statutory_rules import (
            get_mauritius_statutory_rule_set,
        )

        slab = None
        slab_errors = []
        rules = None

        if rule_set:

            try:
                rules = get_mauritius_statutory_rule_set(
                    check_date
                )

            except frappe.ValidationError as error:

                slab_errors.append(str(error))
                frappe.clear_messages()

                for row in checks:

                    if row["key"] == "statutory_rule_set":

                        row["passed"] = False
                        row["detail"] = str(error)

        if not rules:

            slab_errors.append(
                "No applicable Mauritius statutory rules"
            )

        else:

            candidates = frappe.get_all(
                "Income Tax Slab",
                filters={
                    "company": self.company,
                    "currency": "MUR",
                    "docstatus": 1,
                    "disabled": 0,
                    "effective_from": [
                        "between",
                        [
                            rules.effective_from,
                            rules.effective_to,
                        ],
                    ],
                },
                pluck="name",
            )

            if len(candidates) != 1:

                slab_errors.append(
                    "Expected exactly one enabled submitted "
                    "Income Tax Slab for the statutory period; "
                    f"found {len(candidates)}"
                )

            else:

                slab = candidates[0]

                slab_errors.extend(
                    validate_existing_tax_slab(
                        frappe.get_doc("Income Tax Slab", slab),
                        rules,
                        self.company,
                    )
                )

        add_check(
            "income_tax_slab",
            "Income Tax Slab",
            not slab_errors,
            "; ".join(slab_errors) if slab_errors else slab,
        )

        structure_errors = []
        structure_name = None

        try:

            structure_name = (
                self.get_existing_mauritius_salary_structure()
            )

            if not structure_name:

                structure_errors.append(
                    "No active monthly Salary Structure configured"
                )

            else:

                structure_errors.extend(
                    self.get_salary_structure_validation_issues(
                        frappe.get_doc(
                            "Salary Structure",
                            structure_name,
                        )
                    )
                )

        except frappe.ValidationError as error:

            structure_errors.append(str(error))
            frappe.clear_messages()

        add_check(
            "core_salary_structure",
            "Core Salary Structure",
            not structure_errors,
            "; ".join(structure_errors)
            if structure_errors else structure_name,
        )

        # 7. Salary Component account mappings
        expected_mappings = {
            "Basic": (
                self.salary_expense_account,
                self.payroll_payable_account,
            ),
            "PAYE": (
                self.paye_payable_account,
                self.paye_payable_account,
            ),
            "CSG Employee": (
                self.csg_payable_account,
                self.csg_payable_account,
            ),
            "CSG Employee - EOY Bonus": (
                self.csg_payable_account,
                self.csg_payable_account,
            ),
            "NSF Employee": (
                self.nsf_payable_account,
                self.nsf_payable_account,
            ),
            "Fair Share Contribution": (
                self.fsc_payable_account,
                self.fsc_payable_account,
            ),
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
            "Arrear": (
                self.salary_expense_account,
                self.payroll_payable_account,
            ),
            "Statutory EOY Bonus": (
                self.eoy_bonus_expense_account,
                self.payroll_payable_account,
            ),
            "Transport Allowance": (
                self.transport_expense_account,
                self.payroll_payable_account,
            ),
            "Overtime": (
                self.overtime_expense_account,
                self.payroll_payable_account,
            ),
            "Bus Fare": (
                self.transport_expense_account,
                self.payroll_payable_account,
            ),
            "Leave Encashment": (
                self.salary_expense_account,
                self.payroll_payable_account,
            ),
        }

        for regular_component in (

            "CSG Employee",
            "CSG Employer",
            "NSF Employee",
            "NSF Employer",
            "HRDC Training Levy",
            "PRGF Employer",

        ):

            expected_mappings[
                regular_component + " - Arrear"
            ] = expected_mappings[regular_component]

        if self.director_fees_expense_account:

            expected_mappings["Director's Fees"] = (
                self.director_fees_expense_account,
                self.payroll_payable_account,
            )

        mapping_errors = []

        for component_name, expected in expected_mappings.items():
            if not frappe.db.exists(
                "Salary Component",
                component_name,
            ):
                mapping_errors.append(
                    f"{component_name}: component missing"
                )
                continue

            component = frappe.get_doc(
                "Salary Component",
                component_name,
            )

            matching_rows = [
                account_row
                for account_row in component.accounts
                if account_row.company == self.company
            ]

            if len(matching_rows) > 1:

                mapping_errors.append(
                    f"{component_name}: duplicate company mappings"
                )

                continue

            row = matching_rows[0] if matching_rows else None

            if not row:
                mapping_errors.append(
                    f"{component_name}: company mapping missing"
                )
                continue

            expected_account, expected_liability = expected

            if row.account != expected_account:
                mapping_errors.append(
                    f"{component_name}: account={row.account}"
                )

            if row.liability_account != expected_liability:
                mapping_errors.append(
                    f"{component_name}: liability={row.liability_account}"
                )

        add_check(
            "salary_component_accounts",
            "Salary Component Account Mappings",
            not mapping_errors,
            (
                "All statutory mappings are correct"
                if not mapping_errors
                else "; ".join(mapping_errors)
            ),
        )

        # 8. Employee payroll prerequisites
        employee_scope = self._can_review_company_employees()

        active_employees = frappe.get_all(
            "Employee",
            filters={
                "company": self.company,
                "status": "Active",
                "date_of_joining": ["<=", check_date],
            },
            fields=[
                "name",
                "employee_name",
                "date_of_joining",
                "relieving_date",
            ],
            order_by="name",
        ) if employee_scope else []

        payroll_employees = [
            employee
            for employee in active_employees
            if (
                not employee.relieving_date
                or getdate(employee.relieving_date) >= check_date
            )
        ]

        add_check(
            "payroll_employees",
            "Payroll Employees",
            bool(payroll_employees),
            (
                f"{len(payroll_employees)} eligible employee(s)"
                if payroll_employees
                else "No eligible payroll employees configured"
            ),
        )

        # Holiday List Assignment
        holiday_errors = []

        for employee in payroll_employees:
            assignment = frappe.db.get_value(
                "Holiday List Assignment",
                {
                    "docstatus": 1,
                    "applicable_for": "Employee",
                    "assigned_to": employee.name,
                    "from_date": ["<=", check_date],
                },
                [
                    "name",
                    "holiday_list",
                    "from_date",
                ],
                as_dict=True,
                order_by="from_date desc",
            )

            # Accept a company-level Holiday List Assignment too.
            if not assignment:
                assignment = frappe.db.get_value(
                    "Holiday List Assignment",
                    {
                        "docstatus": 1,
                        "applicable_for": "Company",
                        "assigned_to": self.company,
                        "from_date": ["<=", check_date],
                    },
                    [
                        "name",
                        "holiday_list",
                        "from_date",
                    ],
                    as_dict=True,
                    order_by="from_date desc",
                )

            if not assignment:
                holiday_errors.append(
                    f"{employee.name}: no Holiday List Assignment"
                )
                continue

            holiday_list = frappe.get_doc(
                "Holiday List",
                assignment.holiday_list,
            )

            if (
                holiday_list.from_date
                and getdate(holiday_list.from_date) > check_date
            ):
                holiday_errors.append(
                    f"{employee.name}: Holiday List starts after readiness date"
                )
                continue

            if (
                holiday_list.to_date
                and getdate(holiday_list.to_date) < check_date
            ):
                holiday_errors.append(
                    f"{employee.name}: Holiday List ended before readiness date"
                )

        add_check(
            "employee_holiday_lists",
            "Employee Holiday List Assignments",
            not holiday_errors,
            (
                f"{len(payroll_employees)} payroll employee(s) covered"
                if not holiday_errors
                else "; ".join(holiday_errors)
            ),
        )

        # Salary Structure Assignment
        salary_structure_errors = []

        for employee in payroll_employees:
            assignment = frappe.db.get_value(
                "Salary Structure Assignment",
                {
                    "docstatus": 1,
                    "employee": employee.name,
                    "company": self.company,
                    "from_date": ["<=", check_date],
                },
                [
                    "name",
                    "salary_structure",
                    "income_tax_slab",
                    "from_date",
                ],
                as_dict=True,
                order_by="from_date desc",
            )

            if not assignment:
                salary_structure_errors.append(
                    f"{employee.name}: no Salary Structure Assignment"
                )
                continue

            structure = frappe.db.get_value(
                "Salary Structure",
                assignment.salary_structure,
                [
                    "docstatus",
                    "company",
                    "currency",
                    "payroll_frequency",
                    "is_active",
                ],
                as_dict=True,
            )

            if not structure:
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure "
                    f"{assignment.salary_structure} does not exist"
                )
                continue

            if structure.docstatus != 1:
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure "
                    f"{assignment.salary_structure} is not submitted"
                )

            if structure.company != self.company:
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure company is "
                    f"{structure.company or 'Not set'}"
                )

            if structure.currency != "MUR":
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure currency is "
                    f"{structure.currency or 'Not set'}, expected MUR"
                )

            if structure.payroll_frequency != "Monthly":
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure payroll frequency is "
                    f"{structure.payroll_frequency or 'Not set'}, "
                    "expected Monthly"
                )

            if structure.is_active != "Yes":
                salary_structure_errors.append(
                    f"{employee.name}: Salary Structure "
                    f"{assignment.salary_structure} is not active"
                )

            if not assignment.income_tax_slab:
                salary_structure_errors.append(
                    f"{employee.name}: no Income Tax Slab selected "
                    "on Salary Structure Assignment"
                )
                continue

            employee_slab = frappe.db.get_value(
                "Income Tax Slab",
                assignment.income_tax_slab,
                [
                    "docstatus",
                    "company",
                    "currency",
                    "effective_from",
                    "disabled",
                ],
                as_dict=True,
            )

            if not employee_slab:
                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab "
                    f"{assignment.income_tax_slab} does not exist"
                )
                continue

            if employee_slab.disabled:

                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab "
                    f"{assignment.income_tax_slab} is disabled"
                )

            if not slab_errors and slab and assignment.income_tax_slab != slab:

                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab does not match "
                    "the applicable company statutory slab"
                )

            if employee_slab.docstatus != 1:
                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab "
                    f"{assignment.income_tax_slab} is not submitted"
                )

            if employee_slab.company != self.company:
                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab company is "
                    f"{employee_slab.company or 'Not set'}"
                )

            if employee_slab.currency != "MUR":
                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab currency is "
                    f"{employee_slab.currency or 'Not set'}, expected MUR"
                )

            if (
                employee_slab.effective_from
                and getdate(employee_slab.effective_from) > check_date
            ):
                salary_structure_errors.append(
                    f"{employee.name}: Income Tax Slab "
                    f"{assignment.income_tax_slab} is not yet effective "
                    f"on {check_date}"
                )

        add_check(
            "employee_salary_structures",
            "Employee Salary Structure Assignments",
            not salary_structure_errors,
            (
                f"{len(payroll_employees)} payroll employee(s) covered"
                if not salary_structure_errors
                else "; ".join(salary_structure_errors)
            ),
        )


        # 8. Fringe Benefit
        fringe = frappe.get_doc(
            "Salary Component",
            "Fringe Benefit",
        )

        fringe_ok = bool(
            fringe.is_tax_applicable
            and fringe.do_not_include_in_total
            and fringe.do_not_include_in_accounts
        )

        add_check(
            "fringe_benefit",
            "Fringe Benefit Accounting",
            fringe_ok,
            (
                "Taxable non-cash earning correctly excluded "
                "from payroll accounting"
                if fringe_ok
                else "Fringe Benefit flags need correction"
            ),
        )

        leave_issues = []
        leave_warnings = []

        try:

            leave_result = (
                self.ensure_leave_encashment_setup()
            )

            for name in leave_result[
                "leave_types_requiring_review"
            ]:

                leave_warnings.append(
                    f"Leave Type {name}: earning component missing"
                )

        except frappe.ValidationError as error:

            leave_issues.append(str(error))
            frappe.clear_messages()

        add_check(
            "leave_encashment_component",
            "Leave Encashment Component",
            not leave_issues,
            (
                "; ".join(leave_issues)
                if leave_issues
                else "Standard component configuration valid"
            ),
        )

        for row in (
            self.get_leave_encashment_assignments_requiring_review()
        ):

            leave_warnings.append(
                f"{row['employee']}: assignment "
                f"{row['salary_structure_assignment']} "
                "has no positive leave encashment rate"
            )

        passed_count = sum(
            1 for row in checks
            if row["passed"]
        )

        from mauritius_payroll.payroll import (
            mra_roe_schema,
            mra_paco_schema,
        )

        from mauritius_payroll.payroll.mra_roe_master_data import (
            EMPLOYER_FIELD_MAPPING,
        )

        employer_values = {
            field: self.get(source_field)
            for field, source_field
            in EMPLOYER_FIELD_MAPPING.items()
        }

        employer_values["employer_name"] = (
            company.company_name
        )

        income_year = (
            check_date.year + 1
            if check_date.month >= 7
            else check_date.year
        )

        roe_values = {
            **employer_values,
            "income_year": str(income_year),
            "total_paye": None,
        }

        paco_values = {
            **employer_values,
            "tax_period": check_date.strftime("%y%m"),
        }

        roe_issues = [
            issue
            for issue in mra_roe_schema.validate_employer(
                roe_values
            )
            if issue.get("field") != "total_paye"
        ]

        paco_issues = list(
            mra_paco_schema.validate_employer(paco_values)
        )

        reporting = {
            "ready": not roe_issues and not paco_issues,
            "roe_ready": not roe_issues,
            "paco_ready": not paco_issues,
            "roe_issues": roe_issues,
            "paco_issues": paco_issues,
            "identity_independently_verified": False,
            "export_ready": False,
        }

        employee_keys = {
            "payroll_employees",
            "employee_holiday_lists",
            "employee_salary_structures",
        }

        def summarize(rows):

            count = sum(
                bool(row["passed"])
                for row in rows
            )

            return {
                "ready": bool(rows) and count == len(rows),
                "passed": count,
                "total": len(rows),
                "checks": rows,
            }

        core = summarize([
            row for row in checks
            if row["key"] not in employee_keys
        ])

        employees = summarize([
            row for row in checks
            if row["key"] in employee_keys
        ])

        if not employee_scope:

            for row in employees["checks"]:

                row["passed"] = False
                row["detail"] = (
                    "Full company employee review requires "
                    "additional employee access permissions."
                )

            employees["ready"] = False
            employees["passed"] = 0
            employees["employee_count"] = None
            employees["restricted"] = True

            passed_count = sum(
                bool(row["passed"])
                for row in checks
            )

        else:

            employees["employee_count"] = len(payroll_employees)
            employees["restricted"] = False

        return {
            "company": self.company,
            "readiness_date": str(check_date),
            "core_readiness": core,
            "employee_readiness": employees,
            "reporting_readiness": reporting,
            "leave_encashment_warnings": leave_warnings,
            "payroll_processing_ready": (
                core["ready"] and employees["ready"]
            ),
            "statutory_export_ready": False,
            "ready": passed_count == len(checks),
            "passed": passed_count,
            "total": len(checks),
            "checks": checks,
        }

