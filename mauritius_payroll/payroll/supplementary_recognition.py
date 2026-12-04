import frappe

from frappe.utils import getdate

from mauritius_payroll.payroll.paye_payment_history import (
    get_income_year_bounds,
)


def get_supplementary_recognition_status(
    employee,
    company,
    payment_date,
    for_update=False,
):
    """
    Identify submitted supplementary payroll records
    requiring financial recognition and reconciliation.

    Draft and cancelled records are excluded.

    Until settlement integration is complete, no submitted
    supplementary record is recognised automatically.
    """

    payment_date = getdate(payment_date)

    year_start, year_end = get_income_year_bounds(
        payment_date
    )

    query = """
        SELECT
            name,
            employee,
            company,
            payment_date,
            salary_component,
            additional_salary,
            gross_amount,
            taxable_amount,
            paye,
            payment_status,
            journal_entry,
            payment_reference
        FROM `tabMauritius Supplementary Payroll`
        WHERE employee = %s
          AND company = %s
          AND docstatus = 1
        ORDER BY payment_date, name
    """

    if for_update:
        query += " FOR UPDATE"

    records = frappe.db.sql(
        query,
        (employee, company),
        as_dict=True,
    )

    unresolved = []

    for row in records:

        intended_date = getdate(row.payment_date)

        unresolved.append({
            "reference": row.name,
            "intended_payment_date": str(intended_date),
            "payment_status": row.payment_status,
            "within_income_year": (
                year_start <= intended_date <= year_end
            ),
            "later_intended_payment": (
                intended_date > payment_date
            ),
            "reason": (
                "Supplementary financial recognition "
                "and settlement reconciliation are incomplete."
            ),
        })

    return {
        "employee": employee,
        "company": company,
        "payment_date": str(payment_date),
        "submitted_record_count": len(records),
        "unresolved_records": unresolved,
        "requires_reconciliation": bool(unresolved),
        "recognised_events": [],
        "recognised_taxable": 0,
        "recognised_paye": 0,
        "recognised_eoy_qualifying_earnings": 0,
        "recognition_enabled": False,
    }


def protect_unreconciled_supplementary_history(
    doc,
    method=None,
):

    if frappe.get_cached_value(
        "Company", doc.company, "country"
    ) != "Mauritius":
        return

    if not frappe.db.exists(
        "DocType",
        "Mauritius Supplementary Payroll",
    ):
        return

    frappe.db.get_value(
        "Employee",
        doc.employee,
        "name",
        for_update=True,
    )

    result = get_supplementary_recognition_status(
        employee=doc.employee,
        company=doc.company,
        payment_date=doc.posting_date or doc.end_date,
        for_update=True,
    )

    if result["requires_reconciliation"]:

        references = ", ".join(
            row["reference"]
            for row in result["unresolved_records"]
        )

        frappe.throw(
            "Unreconciled supplementary payroll exists: "
            + references
            + ". Complete supplementary payroll "
              "recognition before submitting regular payroll."
        )
