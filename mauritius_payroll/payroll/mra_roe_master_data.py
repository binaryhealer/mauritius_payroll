"""Employer and employee identity evidence for annual ROE."""

import frappe

from mauritius_payroll.payroll.statutory_reporting import (
    validate_reporting_access,
)

from mauritius_payroll.payroll.annual_reporting import (
    get_income_year_dates,
)

from mauritius_payroll.payroll.annual_reporting_financials import (
    make_issue,
)

from mauritius_payroll.payroll import mra_roe_schema as schema


SETUP_DOCTYPE = "Mauritius Payroll Company Setup"

EMPLOYER_FIELD_MAPPING = {
    "ern": "mra_ern",
    "brn": "mra_brn",
    "telephone": "mra_reporting_phone",
    "mobile": "mra_reporting_mobile",
    "declarant": "mra_declarant_name",
    "email": "mra_reporting_email",
}

SUPPORTED_ID_TYPES = (
    "National Identity Card (NIC)",
    "Non-Citizen Identification (NCID)",
    "MRA Issued Identification",
)


def collect_roe_employer_identity(company, income_year):

    validate_reporting_access(company)

    get_income_year_dates(income_year)

    company_doc = frappe.get_doc("Company", company)
    company_doc.check_permission("read")

    values = {
        fieldname: None
        for fieldname in schema.EMPLOYER_FIELDS
    }

    values.update({
        "employer_name": company_doc.company_name,
        "income_year": str(income_year),
        "total_paye": None,
    })

    issues = []

    names = frappe.get_all(
        SETUP_DOCTYPE,
        filters={"company": company},
        pluck="name",
    )

    setup_name = None

    if len(names) != 1:

        issues.append(make_issue(
            "ROE_COMPANY_SETUP_REVIEW",
            "Exactly one Mauritius Payroll Company Setup "
            "record is required.",
        ))

    else:

        setup = frappe.get_doc(
            SETUP_DOCTYPE, names[0]
        )

        setup.check_permission("read")

        if setup.company != company:

            frappe.throw(
                "ROE Company Setup identity mismatch."
            )

        setup_name = setup.name

        for fieldname, source_field in (
            EMPLOYER_FIELD_MAPPING.items()
        ):

            values[fieldname] = setup.get(
                source_field
            )

    for item in schema.validate_employer(values):

        # Financial reconciliation is handled separately.

        if item.get("field") == "total_paye":
            continue

        issues.append({
            **item,
            "section": "Employer",
            "source_doctype": SETUP_DOCTYPE,
            "source_name": setup_name,
            "source_field": EMPLOYER_FIELD_MAPPING.get(
                item.get("field")
            ),
        })

    return {
        "company": company,
        "income_year": int(income_year),
        "company_setup": setup_name,
        "values": values,
        "issues": issues,
        "identity_complete": not issues,
        "identity_independently_verified": False,
        "export_ready": False,
    }


def collect_roe_employee_identity(company, employee):

    validate_reporting_access(company)

    doc = frappe.get_doc("Employee", employee)
    doc.check_permission("read")

    if doc.company != company:

        frappe.throw(
            "Employee does not belong to the reporting company."
        )

    id_type = doc.get(
        "custom_mauritius_mra_id_type"
    )

    identifier = doc.get(
        "custom_mauritius_mra_employee_id"
    )

    other_names = " ".join(
        str(value).strip()
        for value in (
            doc.first_name,
            doc.middle_name,
        )
        if value and str(value).strip()
    )

    values = {
        "employee_id": identifier,
        "surname": doc.last_name,
        "other_names": other_names,
    }

    issues = []

    if id_type not in SUPPORTED_ID_TYPES:

        issues.append(make_issue(
            "ROE_EMPLOYEE_ID_TYPE_REQUIRED",
            "Select a supported MRA identification type.",
            field="custom_mauritius_mra_id_type",
        ))

    # Reuse structural validation without treating
    # unverified financial amounts as identity errors.

    for item in schema.validate_employee(values):

        if item.get("field") not in values:
            continue

        issues.append({
            **item,
            "section": "Employee",
        })

    source_fields = {
        "employee_id":
            "custom_mauritius_mra_employee_id",
        "surname": "last_name",
        "other_names": "first_name",
    }

    for item in issues:

        item["source_doctype"] = "Employee"
        item["source_name"] = employee

        item["source_field"] = source_fields.get(
            item.get("field"),
            item.get("field"),
        )

    return {
        "employee": employee,
        "company": company,
        "id_type": id_type,
        "values": values,
        "issues": issues,
        "identity_complete": not issues,
        "identity_independently_verified": False,
        "export_ready": False,
    }


def collect_roe_master_data(company, income_year, employees):

    validate_reporting_access(company)

    employees = list(employees)

    if len(employees) != len(set(employees)):

        frappe.throw(
            "Duplicate employee references in annual reporting."
        )

    employer = collect_roe_employer_identity(
        company, income_year
    )

    rows = [
        collect_roe_employee_identity(
            company, employee
        )
        for employee in employees
    ]

    identifiers = {}

    for row in rows:

        identifier = str(
            row["values"].get("employee_id") or ""
        ).strip().upper()

        if identifier:

            identifiers.setdefault(
                identifier, []
            ).append(row)

    for duplicates in identifiers.values():

        if len(duplicates) < 2:
            continue

        for row in duplicates:

            row["issues"].append(make_issue(
                "ROE_DUPLICATE_EMPLOYEE_ID",
                "MRA employee identification is duplicated.",
                field="employee_id",
                source_doctype="Employee",
                source_name=row["employee"],
                source_field=(
                    "custom_mauritius_mra_employee_id"
                ),
            ))

            row["identity_complete"] = False

    complete = sum(
        bool(row["identity_complete"])
        for row in rows
    )

    return {
        "company": company,
        "income_year": int(income_year),
        "employer": employer,
        "employees": rows,
        "employee_count": len(rows),
        "complete_employee_count": complete,
        "incomplete_employee_count":
            len(rows) - complete,
        "master_data_complete": (
            employer["identity_complete"]
            and bool(rows)
            and complete == len(rows)
        ),
        "identity_independently_verified": False,
        "export_ready": False,
    }
