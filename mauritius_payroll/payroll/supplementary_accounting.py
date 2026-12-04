import frappe

from decimal import Decimal

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)

from mauritius_payroll.payroll.supplementary_calculation import (
    preview_supplementary_calculation,
)


def validate_account(
    account,
    company,
    root_type=None,
    account_types=None,
):

    if not account:
        frappe.throw("Required payroll account is missing.")

    details = frappe.db.get_value(
        "Account",
        account,
        [
            "company",
            "root_type",
            "account_type",
            "account_currency",
            "is_group",
            "disabled",
        ],
        as_dict=True,
    )

    if not details:
        frappe.throw("Account does not exist: " + account)

    if (
        details.company != company
        or details.is_group
        or details.disabled
        or details.account_currency != "MUR"
    ):
        frappe.throw(
            "Invalid payroll account: " + account
        )

    if root_type and details.root_type != root_type:
        frappe.throw(
            "Incorrect account root type: " + account
        )

    if (
        account_types
        and details.account_type not in account_types
    ):
        frappe.throw(
            "Incorrect account type: " + account
        )

    return details


def preview_supplementary_accounting(
    doc,
    bank_account,
    cost_center=None,
):
    """
    Development-only accounting preview.

    Creates no Journal Entry or General Ledger record.
    Financial estimates are not authorised liabilities.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Accounting preview is restricted "
            "to development testing."
        )

    doc.check_permission("read")

    if doc.doctype != "Mauritius Supplementary Payroll":
        frappe.throw("Invalid supplementary document.")

    if doc.docstatus != 0:
        frappe.throw("A draft supplementary document is required.")

    result = preview_supplementary_calculation(doc)

    contribution = result.get("contribution_preview") or {}

    if (
        result["estimated_paye"] is None
        or result.get("estimated_net_payable") is None
        or not contribution.get(
            "estimated_contributions_available"
        )
    ):
        frappe.throw(
            "Complete financial estimates are required "
            "before accounting preview."
        )

    company = doc.company

    setups = frappe.get_all(
        "Mauritius Payroll Company Setup",
        filters={"company": company},
        fields=["name"],
        limit=2,
    )

    if len(setups) != 1:
        frappe.throw(
            "Exactly one Payroll Company Setup is required."
        )

    setup = frappe.get_doc(
        "Mauritius Payroll Company Setup",
        setups[0].name,
    )

    setup.check_permission("read")

    if not cost_center:
        cost_center = frappe.db.get_value(
            "Company", company, "cost_center"
        )

    cc = frappe.db.get_value(
        "Cost Center",
        cost_center,
        ["company", "is_group", "disabled"],
        as_dict=True,
    )

    if (
        not cc
        or cc.company != company
        or cc.is_group
        or cc.disabled
    ):
        frappe.throw("A valid company Cost Center is required.")

    component = frappe.get_doc(
        "Salary Component",
        doc.salary_component,
    )

    component.check_permission("read")

    expense_accounts = [
        row.account
        for row in component.get("accounts", [])
        if row.company == company and row.account
    ]

    if len(expense_accounts) != 1:
        frappe.throw(
            "Exactly one Salary Component expense "
            "account is required."
        )

    expense_account = expense_accounts[0]

    validate_account(
        expense_account,
        company,
        root_type="Expense",
    )

    validate_account(
        setup.payroll_payable_account,
        company,
        root_type="Liability",
        account_types=("Payable",),
    )

    validate_account(
        bank_account,
        company,
        root_type="Asset",
        account_types=("Bank", "Cash"),
    )

    accrual = []
    settlement = []

    def add_row(
        target,
        account,
        amount,
        direction,
        root_type,
        employee_party=False,
    ):

        amount = as_amount(amount)

        if amount < 0:
            frappe.throw(
                "Negative accounting amounts require review."
            )

        if amount == 0:
            return

        validate_account(
            account,
            company,
            root_type=root_type,
        )

        row = {
            "account": account,
            "exchange_rate": 1,
            "cost_center": cost_center,
            "debit_in_account_currency": (
                float(amount)
                if direction == "debit" else 0
            ),
            "credit_in_account_currency": (
                float(amount)
                if direction == "credit" else 0
            ),
        }

        if employee_party:
            row.update({
                "party_type": "Employee",
                "party": doc.employee,
            })

        target.append(row)

    amounts = contribution["estimated_contributions"]

    gross = as_amount(doc.gross_amount)
    paye = as_amount(result["estimated_paye"])
    net = as_amount(result["estimated_net_payable"])

    add_row(
        accrual,
        expense_account,
        gross,
        "debit",
        "Expense",
    )

    add_row(
        accrual,
        setup.paye_payable_account,
        paye,
        "credit",
        "Liability",
    )

    schemes = [
        (
            "CSG Employee",
            "CSG Employer",
            setup.csg_payable_account,
            setup.employer_csg_expense_account,
        ),
        (
            "NSF Employee",
            "NSF Employer",
            setup.nsf_payable_account,
            setup.employer_nsf_expense_account,
        ),
        (
            None,
            "HRDC Training Levy",
            setup.hrdc_payable_account,
            setup.hrdc_expense_account,
        ),
        (
            None,
            "PRGF Employer",
            setup.prgf_payable_account,
            setup.prgf_expense_account,
        ),
    ]

    for employee_key, employer_key, payable, expense in schemes:

        employee_amount = as_amount(
            amounts.get(employee_key, 0)
        )

        employer_amount = as_amount(
            amounts.get(employer_key, 0)
        )

        add_row(
            accrual,
            expense,
            employer_amount,
            "debit",
            "Expense",
        )

        add_row(
            accrual,
            payable,
            employee_amount + employer_amount,
            "credit",
            "Liability",
        )

    add_row(
        accrual,
        setup.payroll_payable_account,
        net,
        "credit",
        "Liability",
        employee_party=True,
    )

    add_row(
        settlement,
        setup.payroll_payable_account,
        net,
        "debit",
        "Liability",
        employee_party=True,
    )

    add_row(
        settlement,
        bank_account,
        net,
        "credit",
        "Asset",
    )

    def totals(rows):

        debit = sum(
            (
                as_amount(row["debit_in_account_currency"])
                for row in rows
            ),
            Decimal(0),
        )

        credit = sum(
            (
                as_amount(row["credit_in_account_currency"])
                for row in rows
            ),
            Decimal(0),
        )

        if debit != credit:
            frappe.throw(
                "Supplementary accounting preview is unbalanced."
            )

        return {
            "debit": debit,
            "credit": credit,
            "balanced": True,
        }

    return {
        "employee": doc.employee,
        "company": company,
        "supplementary_payroll": doc.name,
        "salary_component": doc.salary_component,
        "intended_payment_date": str(doc.payment_date),
        "accrual_accounts": accrual,
        "settlement_accounts": settlement,
        "accrual_totals": totals(accrual),
        "settlement_totals": totals(settlement),
        "estimated_net_payable": net,
        "estimated_employer_cost": (
            result["estimated_employer_cost"]
        ),
        "review_reasons": result["review_reasons"],
        "verified": False,
        "preview_only": True,
        "authorised_for_posting": False,
        "authorised_for_payment": False,
    }
