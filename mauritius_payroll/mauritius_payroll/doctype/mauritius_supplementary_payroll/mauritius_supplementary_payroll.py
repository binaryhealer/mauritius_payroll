import frappe

from frappe.model.document import Document
from frappe.utils import flt


class MauritiusSupplementaryPayroll(Document):

    def validate(self):

        employee = frappe.db.get_value(
            "Employee",
            self.employee,
            ["company", "status", "date_of_joining"],
            as_dict=True,
        )

        if not employee:
            frappe.throw("A valid Employee is required.")

        self.company = employee.company

        if employee.status != "Active":
            frappe.throw("Employee must be active.")

        company = frappe.db.get_value(
            "Company",
            self.company,
            ["country", "default_currency"],
            as_dict=True,
        )

        if (
            not company
            or company.country != "Mauritius"
            or company.default_currency != "MUR"
        ):
            frappe.throw(
                "Supplementary payroll requires a "
                "Mauritius company using MUR."
            )

        self.currency = "MUR"

        if flt(self.gross_amount) <= 0:
            frappe.throw("Gross Amount must be positive.")

        if not self.payment_date:
            frappe.throw("Payment Date is required.")

        if (
            employee.date_of_joining
            and frappe.utils.getdate(self.payment_date)
                < frappe.utils.getdate(employee.date_of_joining)
        ):
            frappe.throw(
                "Payment Date cannot precede employment."
            )

        component = frappe.db.get_value(
            "Salary Component",
            self.salary_component,
            ["type", "disabled", "statistical_component"],
            as_dict=True,
        )

        if (
            not component
            or component.type != "Earning"
            or component.disabled
            or component.statistical_component
        ):
            frappe.throw(
                "Select an active remuneration "
                "earning component."
            )

        from mauritius_payroll.payroll.supplementary_source import (
            validate_supplementary_source,
        )

        validate_supplementary_source(self)

        self.calculation_status = "Draft"
        self.calculation_snapshot = None
        self.review_reason = None

        self.journal_entry = None
        self.payment_reference = None
        self.payment_status = "Not Processed"

        for fieldname in (
            "taxable_amount",
            "previous_month_taxable",
            "previous_month_paye",
            "previous_year_taxable",
            "previous_year_paye",
            "paye",
            "csg_employee",
            "nsf_employee",
            "fsc",
            "total_deductions",
            "net_payable",
            "csg_employer",
            "nsf_employer",
            "hrdc",
            "prgf",
            "total_employer_contributions",
            "total_employer_cost",
        ):
            self.set(fieldname, 0)

        # Payment lifecycle values must not be supplied
        # manually through ordinary draft document saves.

        self.settlement_journal_entry = None
        self.settled_amount = 0
        self.actual_payment_date = None
        self.payment_evidence = None
        self.accounting_reconciled = 0
        self.payment_verified = 0
        self.payment_verified_by = None
        self.payment_verified_on = None
        self.settlement_snapshot = None

        self.populate_payment_history_preview()
        self.populate_financial_preview()

    def populate_financial_preview(self):

        import json

        self.estimated_taxable_amount = 0
        self.estimated_paye = 0
        self.estimated_employee_contributions = 0
        self.estimated_employer_contributions = 0
        self.estimated_net_payable = 0
        self.estimated_employer_cost = 0
        self.financial_preview_status = "Not Calculated"

        if frappe.local.site != "payroll-final-test.local":
            return

        from mauritius_payroll.payroll.supplementary_calculation import (
            preview_supplementary_calculation,
        )

        result = preview_supplementary_calculation(self)

        contribution = result.get(
            "contribution_preview"
        ) or {}

        if contribution.get(
            "estimated_contributions_available"
        ):

            self.estimated_employee_contributions = flt(
                contribution[
                    "estimated_employee_contributions"
                ]
            )

            self.estimated_employer_contributions = flt(
                contribution[
                    "estimated_employer_contributions"
                ]
            )

            self.estimated_net_payable = flt(
                result.get("estimated_net_payable") or 0
            )

            self.estimated_employer_cost = flt(
                result.get("estimated_employer_cost") or 0
            )

        self.estimated_taxable_amount = flt(
            result.get("estimated_taxable_amount") or 0
        )

        if result["estimated_paye"] is not None:

            self.estimated_paye = flt(
                result["estimated_paye"]
            )

            self.financial_preview_status = (
                "Estimated - Manual Review Required"
            )

        else:

            self.financial_preview_status = (
                "Not Calculated - Manual Review Required"
            )

        self.calculation_status = "Manual Review Required"

        snapshot = json.loads(
            self.calculation_snapshot
        )

        snapshot["financial_preview"] = result

        self.calculation_snapshot = json.dumps(
            snapshot,
            default=str,
            sort_keys=True,
        )

        self.review_reason = chr(10).join(
            sorted(set(result["review_reasons"]))
        )

    def populate_payment_history_preview(self):

        import json

        from mauritius_payroll.payroll.supplementary_history import (
            preview_supplementary_payment_history,
        )

        history = preview_supplementary_payment_history(
            self
        )

        self.previous_month_taxable = flt(
            history["same_month_taxable"]
        )

        self.previous_month_paye = flt(
            history["same_month_paye"]
        )

        self.previous_year_taxable = flt(
            history["previous_taxable"]
        )

        self.previous_year_paye = flt(
            history["previous_paye"]
        )

        self.calculation_status = "Manual Review Required"

        self.review_reason = "\\n".join(
            history["review_reasons"]
        )

        snapshot = {
            "snapshot_version": 1,
            "source": "Supplementary Payroll History Preview",
            "employee": self.employee,
            "company": self.company,
            "payment_date": str(self.payment_date),
            "salary_component": self.salary_component,
            "additional_salary": self.additional_salary,
            "gross_amount": self.gross_amount,
            "verified": False,
            "preview_only": True,
            "financial_calculation_complete": False,
            "payment_recognised": False,
            "history": history,
        }

        self.calculation_snapshot = json.dumps(
            snapshot,
            default=str,
            sort_keys=True,
        )

    def before_submit(self):

        frappe.throw(
            "Supplementary Payroll is currently "
            "restricted to draft development. "
            "Calculation, duplicate prevention and "
            "accounting integration must be completed "
            "before submission."
        )
