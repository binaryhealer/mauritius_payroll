import frappe

from frappe.utils import getdate, flt


DOCTYPE = "Employee Tax Exemption Declaration"

EFFECTIVE_FIELD = "custom_mauritius_edf_effective_from"


def is_mauritius_declaration(doc):

    return (
        frappe.get_cached_value(
            "Company", doc.company, "country"
        ) == "Mauritius"
    )


def validate_edf_identity(doc, method=None):

    if not is_mauritius_declaration(doc):
        return

    employee_company = frappe.db.get_value(
        "Employee",
        doc.employee,
        "company",
    )

    if employee_company != doc.company:

        frappe.throw(
            "EDF employee and company do not match."
        )

    period = frappe.db.get_value(
        "Payroll Period",
        doc.payroll_period,
        ["company", "start_date", "end_date"],
        as_dict=True,
    )

    if not period or period.company != doc.company:

        frappe.throw(
            "EDF Payroll Period company mismatch."
        )

    start = getdate(period.start_date)
    end = getdate(period.end_date)

    if (
        start.month != 7
        or start.day != 1
        or end.month != 6
        or end.day != 30
        or end.year != start.year + 1
    ):

        frappe.throw(
            "Mauritius EDF requires a July to June "
            "income-year Payroll Period."
        )

    if flt(doc.total_exemption_amount) < 0:

        frappe.throw(
            "EDF annual relief cannot be negative."
        )

    if flt(doc.get("monthly_house_rent")):

        frappe.throw(
            "Native HRA exemption is not supported "
            "for Mauritius EDF declarations."
        )


def validate_edf_submission(doc, method=None):

    if not is_mauritius_declaration(doc):
        return

    validate_edf_identity(doc)

    frappe.db.get_value(
        "Employee",
        doc.employee,
        "name",
        for_update=True,
    )

    records = frappe.db.sql(
        """
        SELECT
            name,
            docstatus,
            amended_from,
            custom_mauritius_edf_effective_from
        FROM `tabEmployee Tax Exemption Declaration`
        WHERE employee = %s
          AND company = %s
          AND payroll_period = %s
          AND name != %s
          AND docstatus IN (1, 2)
        FOR UPDATE
        """,
        (
            doc.employee,
            doc.company,
            doc.payroll_period,
            doc.name,
        ),
        as_dict=True,
    )

    if any(row.docstatus == 1 for row in records):

        frappe.throw(
            "Another submitted EDF already exists."
        )

    previous = doc.get("amended_from")

    if not previous:

        if records:

            frappe.throw(
                "Historical EDF declarations already exist. "
                "Use the amendment workflow."
            )

        return

    history = {
        row.name: row for row in records
    }

    if previous not in history:

        frappe.throw(
            "EDF amendment predecessor identity mismatch "
            "or missing historical declaration."
        )

    effective = getdate(doc.get(EFFECTIVE_FIELD))

    seen = set()
    successor_date = effective
    current = previous

    while current:

        if current in seen:

            frappe.throw(
                "Circular EDF amendment chain detected."
            )

        seen.add(current)

        row = history.get(current)

        if not row or row.docstatus != 2:

            frappe.throw(
                "Invalid EDF amendment predecessor."
            )

        if not row.get(EFFECTIVE_FIELD):

            frappe.throw(
                "Historical EDF effective date is missing."
            )

        historical_date = getdate(
            row.get(EFFECTIVE_FIELD)
        )

        if historical_date >= successor_date:

            frappe.throw(
                "EDF amendment dates must be "
                "strictly chronological."
            )

        successor_date = historical_date
        current = row.amended_from

    if seen != set(history):

        frappe.throw(
            "Unresolved or branching EDF history exists. "
            "Manual review is required."
        )

    submitted = frappe.db.sql(
        """
        SELECT name
        FROM `tabSalary Slip`
        WHERE employee = %s
          AND company = %s
          AND docstatus = 1
          AND end_date >= %s
          AND start_date <= %s
        LIMIT 1
        FOR UPDATE
        """,
        (
            doc.employee,
            doc.company,
            effective,
            frappe.db.get_value(
                "Payroll Period",
                doc.payroll_period,
                "end_date",
            ),
        ),
        as_dict=True,
    )

    if submitted:

        frappe.throw(
            "EDF amendment affects already submitted "
            "payroll: " + submitted[0].name
            + ". Manual review is required."
        )


def lock_edf_cancellation(doc, method=None):

    if not is_mauritius_declaration(doc):
        return

    frappe.db.get_value(
        "Employee",
        doc.employee,
        "name",
        for_update=True,
    )


def protect_submitted_edf(doc, method=None):

    if not is_mauritius_declaration(doc):
        return

    frappe.throw(
        "Submitted Mauritius EDF declarations cannot "
        "be modified directly. Use the amendment workflow."
    )


def protect_historical_edf_deletion(doc, method=None):

    if not is_mauritius_declaration(doc):
        return

    if doc.docstatus != 0:

        frappe.throw(
            "Historical Mauritius EDF declarations "
            "must be retained for payroll auditing."
        )
