import frappe

from decimal import Decimal
from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


def reconcile_supplementary_accounting(
    doc,
    accrual_name,
    settlement_name,
    accounting_preview,
):
    """
    Development-only accounting reconciliation.

    Validates accounting records against an expected
    financial preview without recognising actual payment.

    Does not modify documents or General Ledger entries.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw(
            "Settlement reconciliation is restricted "
            "to development testing."
        )

    if doc.doctype != "Mauritius Supplementary Payroll":
        frappe.throw("Invalid supplementary payroll document.")

    doc.check_permission("read")

    if not accrual_name or not settlement_name:
        frappe.throw(
            "Both accounting references are required."
        )

    if accrual_name == settlement_name:
        frappe.throw(
            "Accrual and settlement must be separate entries."
        )

    if (
        accounting_preview.get("employee") != doc.employee
        or accounting_preview.get("company") != doc.company
        or accounting_preview.get("supplementary_payroll")
        != doc.name
    ):
        frappe.throw(
            "Accounting preview identity mismatch."
        )

    validate_accounting_reference_ownership(
        doc,
        accrual_name,
        settlement_name,
    )

    accrual = frappe.get_doc(
        "Journal Entry",
        accrual_name,
    )

    settlement = frappe.get_doc(
        "Journal Entry",
        settlement_name,
    )

    for entry in (accrual, settlement):

        entry.check_permission("read")

        if entry.docstatus != 1:
            frappe.throw(
                "Both Journal Entries must be submitted."
            )

        if entry.company != doc.company:
            frappe.throw(
                "Journal Entry company mismatch."
            )

    if getdate(settlement.posting_date) < getdate(
        accrual.posting_date
    ):
        frappe.throw(
            "Settlement cannot precede accrual."
        )

    net = as_amount(
        accounting_preview["estimated_net_payable"]
    )

    if net <= 0:
        frappe.throw(
            "Positive net settlement is required."
        )

    def aggregate(rows, debit_field, credit_field):

        amounts = {}

        for row in rows:

            key = (
                row.get("account"),
                row.get("party_type") or "",
                row.get("party") or "",
            )

            debit, credit = amounts.get(
                key,
                (Decimal(0), Decimal(0)),
            )

            amounts[key] = (
                debit + as_amount(row.get(debit_field)),
                credit + as_amount(row.get(credit_field)),
            )

        return amounts

    def verify_entry(entry, expected_rows):

        expected = aggregate(
            expected_rows,
            "debit_in_account_currency",
            "credit_in_account_currency",
        )

        journal = aggregate(
            entry.accounts,
            "debit_in_account_currency",
            "credit_in_account_currency",
        )

        if journal != expected:
            frappe.throw(
                "Journal Entry amounts or accounts "
                "do not match expected accounting."
            )

        gl_rows = frappe.get_all(
            "GL Entry",
            filters={
                "voucher_type": "Journal Entry",
                "voucher_no": entry.name,
                "is_cancelled": 0,
            },
            fields=[
                "account",
                "party_type",
                "party",
                "debit",
                "credit",
            ],
        )

        if not gl_rows:
            frappe.throw(
                "Active General Ledger entries are missing."
            )

        actual = aggregate(
            gl_rows,
            "debit",
            "credit",
        )

        if actual != expected:
            frappe.throw(
                "General Ledger entries do not reconcile."
            )

        return actual

    accrual_gl = verify_entry(
        accrual,
        accounting_preview["accrual_accounts"],
    )

    settlement_gl = verify_entry(
        settlement,
        accounting_preview["settlement_accounts"],
    )

    employee_rows = [
        row for row in settlement.accounts
        if row.party_type == "Employee"
        and row.party == doc.employee
    ]

    if len(employee_rows) != 1:
        frappe.throw(
            "Exactly one employee settlement row is required."
        )

    employee_row = employee_rows[0]

    if (
        employee_row.reference_type != "Journal Entry"
        or employee_row.reference_name != accrual.name
    ):
        frappe.throw(
            "Settlement does not reference the correct accrual."
        )

    if as_amount(
        employee_row.debit_in_account_currency
    ) != net:
        frappe.throw(
            "Employee settlement amount does not reconcile."
        )

    payable_key = (
        employee_row.account,
        "Employee",
        doc.employee,
    )

    accrual_debit, accrual_credit = accrual_gl.get(
        payable_key,
        (Decimal(0), Decimal(0)),
    )

    settlement_debit, settlement_credit = settlement_gl.get(
        payable_key,
        (Decimal(0), Decimal(0)),
    )

    balance = (
        accrual_credit
        - accrual_debit
        + settlement_credit
        - settlement_debit
    )

    if balance != 0:
        frappe.throw(
            "Employee payroll payable is not fully cleared."
        )

    return {
        "employee": doc.employee,
        "company": doc.company,
        "supplementary_payroll": doc.name,
        "accrual_journal_entry": accrual.name,
        "settlement_journal_entry": settlement.name,
        "settlement_posting_date": str(
            settlement.posting_date
        ),
        "settled_accounting_amount": net,
        "employee_payable_balance": balance,
        "accounting_reconciled": True,
        "actual_payment_verified": False,
        "financial_history_verified": False,
        "payment_recognised": False,
        "authorised_for_payment": False,
        "development_only": True,
        "review_reasons": [
            "Accounting entries reconciled.",
            "Actual payment evidence remains required.",
            "Accounting preview is not an authorised liability.",
            "Statutory compliance remains subject to verification.",
        ],
    }


def validate_accounting_reference_ownership(
    doc,
    accrual_name,
    settlement_name,
):
    """
    Check whether either Journal Entry is already associated
    with another supplementary payroll record.

    Read-only development safeguard. Does not reserve,
    assign or recognise accounting references.
    """

    if frappe.local.site != "payroll-final-test.local":
        frappe.throw("Restricted to development testing.")

    doc.check_permission("read")

    if not accrual_name or not settlement_name:
        frappe.throw("Both accounting references are required.")

    if accrual_name == settlement_name:
        frappe.throw("Accounting references must be different.")

    references = (accrual_name, settlement_name)

    matches = frappe.db.sql(
        """
        SELECT
            name,
            journal_entry,
            settlement_journal_entry
        FROM `tabMauritius Supplementary Payroll`
        WHERE name != %s
          AND (
              journal_entry IN (%s, %s)
              OR settlement_journal_entry IN (%s, %s)
          )
        """,
        (
            doc.name or "",
            *references,
            *references,
        ),
        as_dict=True,
    )

    if matches:
        frappe.throw(
            "Accounting reference already assigned to "
            "another Supplementary Payroll record."
        )

    return True
