import frappe


def protect_regular_payroll_sources(doc, method=None):
    """
    Prevent regular payroll from consuming an Additional
    Salary already linked to submitted Supplementary Payroll.

    Draft supplementary previews do not reserve earnings.
    """

    if not frappe.db.exists(
        "DocType",
        "Mauritius Supplementary Payroll",
    ):
        return

    if frappe.get_cached_value(
        "Company", doc.company, "country"
    ) != "Mauritius":
        return

    # Maintain consistent Employee locking order.
    frappe.db.get_value(
        "Employee",
        doc.employee,
        "name",
        for_update=True,
    )

    sources = sorted({
        row.additional_salary
        for row in doc.get("earnings", [])
        if row.get("additional_salary")
    })

    if not sources:
        return

    for source in sources:

        frappe.db.get_value(
            "Additional Salary",
            source,
            "name",
            for_update=True,
        )

        matches = frappe.db.sql(
            """
            SELECT name
            FROM `tabMauritius Supplementary Payroll`
            WHERE additional_salary = %s
              AND docstatus = 1
            FOR UPDATE
            """,
            (source,),
            as_dict=True,
        )

        if matches:
            frappe.throw(
                "Additional Salary {0} is already linked "
                "to submitted Supplementary Payroll {1}. "
                "Duplicate remuneration is not permitted."
                .format(source, matches[0].name)
            )


def protect_supplementary_source_cancellation(doc, method=None):
    """
    Protect Additional Salary records linked to submitted
    Supplementary Payroll.
    """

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

    frappe.db.get_value(
        "Additional Salary",
        doc.name,
        "name",
        for_update=True,
    )

    matches = frappe.db.sql(
        """
        SELECT name
        FROM `tabMauritius Supplementary Payroll`
        WHERE additional_salary = %s
          AND docstatus = 1
        FOR UPDATE
        """,
        (doc.name,),
        as_dict=True,
    )

    if matches:
        frappe.throw(
            "Additional Salary is linked to submitted "
            "Supplementary Payroll {0}. "
            "Reconciliation is required before cancellation "
            "or amendment.".format(matches[0].name)
        )
