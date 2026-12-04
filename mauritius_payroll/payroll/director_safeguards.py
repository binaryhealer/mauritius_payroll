import frappe

from frappe.utils import cint, flt

from mauritius_payroll.payroll.director_remuneration import (
    STANDARD_EMPLOYEE,
    DIRECTOR_FEES,
    validate_director_classification,
    validate_director_employment_relationship,
    get_director_remuneration_context,
    validate_director_fee_recognition,
)

from mauritius_payroll.payroll.director_salary_structure import (
    get_structure_type,
    validate_director_salary_structure,
    DIRECTOR_STRUCTURE,
)


CLASSIFICATION_FIELDS = {
    "custom_mauritius_paye_remuneration_type":
        STANDARD_EMPLOYEE,
    "custom_mauritius_director_capacity":
        "Not Applicable",
    "custom_mauritius_director_employment_status":
        "Not Confirmed",
}


def validate_employee_director_classification(
    doc,
    method=None,
):

    if not doc.company:
        return

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    previous = doc.get_doc_before_save()

    changed = [
        fieldname
        for fieldname, default in
        CLASSIFICATION_FIELDS.items()
        if (
            (doc.get(fieldname) or default)
            != (
                previous.get(fieldname) or default
                if previous else default
            )
        )
    ]

    if not changed:
        return

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    try:

        context = validate_director_classification(
            doc.get(
                "custom_mauritius_paye_remuneration_type"
            ),
            doc.get(
                "custom_mauritius_director_capacity"
            ),
        )

        validate_director_employment_relationship(
            context,
            doc.get(
                "custom_mauritius_director_employment_status"
            ),
        )

    except ValueError as error:

        frappe.throw(str(error))

    if not previous:
        return

    frappe.db.get_value(
        "Employee",
        doc.name,
        "name",
        for_update=True,
    )

    if frappe.db.exists(
        "Salary Slip",
        {
            "employee": doc.name,
            "docstatus": 1,
        },
    ):

        frappe.throw(
            "Director classification cannot be changed "
            "directly after submitted payroll exists. "
            "An effective-dated classification review "
            "is required."
        )

    from mauritius_payroll.payroll.payroll_opening import (
        get_payroll_opening_rows,
    )

    if get_payroll_opening_rows(
        doc.name,
        previous.company,
        for_update=True,
    ):

        frappe.throw(
            "Director classification cannot be changed "
            "directly when payroll opening history exists. "
            "Historical classification review is required."
        )

    if frappe.db.exists(
        "Mauritius PAYE Authorisation",
        {
            "employee": doc.name,
            "docstatus": 1,
        },
    ):

        frappe.throw(
            "Director classification changes with existing "
            "PAYE instructions require manual review."
        )


def validate_final_director_payroll(
    doc,
    method=None,
):

    if not doc.company:
        return

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    context = get_director_remuneration_context(doc)

    has_fee_rows = any(
        row.salary_component == DIRECTOR_FEES
        for row in doc.get("earnings", [])
    )

    if (
        context["remuneration_type"] == STANDARD_EMPLOYEE
        and has_fee_rows
    ):

        frappe.throw(
            "Standard Employee payroll cannot contain "
            "Director's Fees earning rows."
        )

    if (
        context["remuneration_type"] == STANDARD_EMPLOYEE
    ):
        return

    if doc.payroll_frequency != "Monthly":

        frappe.throw(
            "Director fees require monthly payroll."
        )

    if cint(doc.get("salary_slip_based_on_timesheet")):

        frappe.throw(
            "Director fee payroll cannot use timesheets."
        )

    if not cint(
        frappe.conf.get(
            "mauritius_director_payroll_enabled", 0
        )
    ):

        frappe.throw(
            "Director fee payroll is not enabled "
            "for this site."
        )

    from mauritius_payroll.payroll.salary_slip import (
        has_submitted_mauritius_edf,
        get_income_tax_row,
    )

    if has_submitted_mauritius_edf(doc):

        frappe.throw(
            "Director fee payroll with EDF "
            "requires manual review."
        )

    if not doc.salary_structure:

        frappe.throw(
            "Director payroll requires a Salary Structure."
        )

    structure = frappe.get_doc(
        "Salary Structure",
        doc.salary_structure,
    )

    if (
        structure.company != doc.company
        or structure.docstatus != 1
    ):

        frappe.throw(
            "Director payroll requires a submitted "
            "Salary Structure for the same company."
        )

    if (
        context["fees_only"]
        != (
            get_structure_type(structure)
            == DIRECTOR_STRUCTURE
        )
    ):

        frappe.throw(
            "Director remuneration and Salary Structure "
            "classification do not match."
        )

    if context["fees_only"]:

        validate_director_salary_structure(structure)

    validate_director_fee_recognition(
        doc,
        context,
    )

    if context["director_fees"] > 0:

        validate_director_account_mapping(
            doc.company
        )

    if not get_income_tax_row(doc):

        frappe.throw(
            "Director payroll requires a PAYE deduction."
        )

    for row in doc.get("earnings", []):

        if row.salary_component != DIRECTOR_FEES:
            continue

        if not flt(row.amount):
            continue

        if (
            not cint(row.is_tax_applicable)
            or cint(row.get("statistical_component"))
            or cint(row.get("do_not_include_in_total"))
            or cint(row.get("do_not_include_in_accounts"))
            or cint(row.get("depends_on_payment_days"))
        ):

            frappe.throw(
                "Director fees must be taxable cash earnings "
                "without payment-day proration."
            )



def validate_director_account_mapping(company):

    component = frappe.get_doc(
        "Salary Component",
        DIRECTOR_FEES,
    )

    mappings = [
        row for row in component.accounts
        if row.company == company
    ]

    if len(mappings) != 1:

        frappe.throw(
            "Director's Fees requires exactly one "
            "company account mapping."
        )

    mapping = mappings[0]

    if not mapping.account:

        frappe.throw(
            "Director's Fees Expense Account is missing."
        )

    account = frappe.db.get_value(
        "Account",
        mapping.account,
        [
            "company",
            "root_type",
            "is_group",
            "disabled",
        ],
        as_dict=True,
    )

    if (
        not account
        or account.company != company
        or account.root_type != "Expense"
        or account.is_group
        or account.disabled
    ):

        frappe.throw(
            "Director's Fees requires a valid active "
            "expense ledger for the payroll company."
        )

    payroll_payable = frappe.db.get_value(
        "Company",
        company,
        "default_payroll_payable_account",
    )

    if (
        not payroll_payable
        or mapping.get("liability_account")
        != payroll_payable
    ):

        frappe.throw(
            "Director's Fees liability mapping must "
            "match the company Payroll Payable Account."
        )

    return {
        "expense_account": mapping.account,
        "liability_account": payroll_payable,
    }
