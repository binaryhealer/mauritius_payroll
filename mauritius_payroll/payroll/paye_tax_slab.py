import frappe

from frappe.utils import cint, flt, getdate

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)

from mauritius_payroll.payroll.paye_tax_bands import (
    get_native_income_tax_bands,
)


def validate_existing_tax_slab(slab, rules, company):

    issues = []

    if slab.company != company:
        issues.append("Incorrect company")

    if slab.currency != "MUR":
        issues.append("Incorrect currency")

    if cint(slab.docstatus) != 1:
        issues.append("Tax slab is not submitted")

    if cint(slab.disabled):
        issues.append("Tax slab is disabled")

    if getdate(slab.effective_from) != getdate(
        rules.effective_from
    ):
        issues.append("Incorrect effective date")

    if not cint(slab.allow_tax_exemption):
        issues.append("Tax exemption must be enabled")

    if flt(slab.standard_tax_exemption_amount) != 0:
        issues.append("Unexpected standard tax exemption")

    expected = get_native_income_tax_bands(
        rules.get("paye_tax_bands")
    )

    actual = [
        {
            "from_amount": flt(row.from_amount),
            "to_amount": flt(row.to_amount),
            "percent_deduction": flt(
                row.percent_deduction
            ),
        }
        for row in slab.slabs
    ]

    if actual != expected:
        issues.append(
            "Tax bands differ from the Statutory Rule Set"
        )

    return issues


def ensure_company_tax_slab(company, readiness_date):

    readiness_date = getdate(readiness_date)

    rules = get_mauritius_statutory_rule_set(
        readiness_date
    )

    try:

        bands = get_native_income_tax_bands(
            rules.get("paye_tax_bands")
        )

    except ValueError as error:

        frappe.throw(str(error))

    # Serialise provisioning requests for the same company.
    companies = frappe.db.sql(
        """
        SELECT name, country, abbr
        FROM `tabCompany`
        WHERE name = %s
        FOR UPDATE
        """,
        (company,),
        as_dict=True,
    )

    if not companies:
        frappe.throw("Company does not exist.")

    company_doc = companies[0]

    if company_doc.country != "Mauritius":
        frappe.throw(
            "Mauritius payroll tax slabs can only "
            "be provisioned for Mauritius companies."
        )

    if not company_doc.abbr:
        frappe.throw(
            "Company abbreviation is required."
        )

    start = getdate(rules.effective_from)
    end = getdate(rules.effective_to)

    existing = frappe.db.sql(
        """
        SELECT name, disabled, docstatus
        FROM `tabIncome Tax Slab`
        WHERE company = %s
          AND currency = 'MUR'
          AND effective_from >= %s
          AND effective_from <= %s
          AND docstatus != 2
        ORDER BY effective_from, name
        FOR UPDATE
        """,
        (company, start, end),
        as_dict=True,
    )

    active = [
        row for row in existing
        if cint(row.docstatus) == 1
        and not cint(row.disabled)
    ]

    if len(active) > 1:

        frappe.throw(
            "Multiple enabled Income Tax Slabs exist "
            "for this company and statutory period: "
            + ", ".join(row.name for row in active)
        )

    if active:

        slab = frappe.get_doc(
            "Income Tax Slab",
            active[0].name,
        )

        issues = validate_existing_tax_slab(
            slab, rules, company
        )

        if issues:

            frappe.throw(
                "Existing Income Tax Slab requires review: "
                + slab.name
                + ". "
                + "; ".join(issues)
            )

        return {
            "company": company,
            "income_tax_slab": slab.name,
            "rule_set": rules.name,
            "status": "Existing company Income Tax Slab reused",
            "created": False,
        }

    if existing:

        frappe.throw(
            "A draft or disabled Income Tax Slab "
            "already exists for this statutory period. "
            "Review it before provisioning another slab."
        )

    slab_name = (
        f"Mauritius Income Tax "
        f"{start.year}-{end.year} "
        f"- {company_doc.abbr}"
    )

    if start.month != 7 or start.day != 1:
        slab_name += f" - {start.isoformat()}"

    if frappe.db.exists(
        "Income Tax Slab", slab_name
    ):
        frappe.throw(
            "Income Tax Slab name already exists: "
            + slab_name
            + ". Manual review is required."
        )

    slab = frappe.get_doc({
        "doctype": "Income Tax Slab",
        "name": slab_name,
        "company": company,
        "currency": "MUR",
        "effective_from": start,
        "allow_tax_exemption": 1,
        "standard_tax_exemption_amount": 0,
        "disabled": 0,
    })

    for band in bands:
        slab.append("slabs", band)

    slab.insert(ignore_permissions=True)
    slab.submit()

    issues = validate_existing_tax_slab(
        slab, rules, company
    )

    if issues:
        frappe.throw(
            "New Income Tax Slab failed validation: "
            + "; ".join(issues)
        )

    return {
        "company": company,
        "income_tax_slab": slab.name,
        "rule_set": rules.name,
        "status": "Company Income Tax Slab created",
        "created": True,
    }
