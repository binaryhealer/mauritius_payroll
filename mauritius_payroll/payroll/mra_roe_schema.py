"""MRA Annual Return of Employees structural validation.

Reference: SpecificationAnnualROE_2025IT.pdf
Structural validation does not authorise statutory filing.
"""

from decimal import Decimal

from mauritius_payroll.payroll.mra_paco_schema import (
    issue,
    validate_text,
    validate_whole_rupees,
)

from mauritius_payroll.payroll.roe_financials import (
    COLUMN_FIELDS,
)


SOURCE = "MRA"
STATEMENT_TYPE = "ROEA"
FORMAT_VERSION = "V1.0"

SOURCE_URL = (
    "https://www.mra.mu/download/"
    "SpecificationAnnualROE_2025IT.pdf"
)

SPECIFICATION_SHA256 = (
    "1d0f196e9e67323ad51a97a590515d6d60"
    "fd0dd633c90075689c3aeae34794ea"
)

TEMPLATE_SHA256 = (
    "559647e9fb053538ea5e97b2a017008fc"
    "d5a6380032812c07295e3d530784d94"
)

EMPLOYER_COLUMN_COUNT = 17
EMPLOYEE_COLUMN_COUNT = 16

EMPLOYER_FIELDS = (
    "ern",
    "brn",
    "employer_name",
    "income_year",
    "total_paye",
    "telephone",
    "mobile",
    "declarant",
    "email",
)

FINANCIAL_FIELDS = (
    *COLUMN_FIELDS.values(),
    "exempt_emoluments",
    "edf_deductions",
    "paye",
)

EMPLOYEE_FIELDS = (
    "employee_id",
    "surname",
    "other_names",
    *FINANCIAL_FIELDS,
)

EMPLOYER_HEADERS = (
    "Employer Registration Number (ERN)",
    "Business Registration Number (BRN)",
    "Employer Name",
    "Income Year",
    "Total PAYE Withheld (MUR)",
    "Telephone Number",
    "Mobile Number",
    "Name of Declarant",
    "Email Address",
)

EMPLOYEE_HEADERS = (
    "Employee ID",
    "Surname of employee",
    "Other Names of employee",
    "Salary/Wages/Allowances/Bonus/Special Allowance 2024 (MUR)",
    "Entertainment Allowance (MUR)",
    "Transport/Travelling Allowance/ Reimbursement or Travelling Expenses (MUR)",
    "Reimbursement of Other Expenses (MUR)",
    "Car Benefit (MUR)",
    "House Benefit (MUR)",
    "Tax Benefit (MUR)",
    "Other Benefit (MUR)",
    "Lump sum (MUR)",
    "Retirement Pension/ Annuity (MUR)",
    "Exempt Emoluments (MUR)",
    "Total deductions claimed in EDF (MUR)",
    "PAYE for Income Tax (MUR)",
)


def validate_character_set(values, fields, issues):

    # Conservative development policy based on the
    # published sample. Do not transliterate names.

    for field in fields:

        value = values.get(field)

        if value is None:
            continue

        if not str(value).isascii():

            issues.append(issue(
                "ROE_CHARACTER_SET_REVIEW",
                field,
                "Non-ASCII characters require filing review.",
            ))


def validate_employer(values):

    issues = []

    validate_text(
        values, "ern", 8, issues,
        pattern=r"[0-9]{1,8}",
    )

    validate_text(
        values, "brn", 9, issues,
        required=False,
        pattern=r"[A-Z0-9]{1,9}",
    )

    validate_text(
        values, "employer_name", 80, issues
    )

    year = validate_text(
        values, "income_year", 4, issues,
        pattern=r"[0-9]{4}",
    )

    if (
        year.isascii()
        and year.isdigit()
        and len(year) == 4
        and int(year) < 2025
    ):

        issues.append(issue(
            "ROE_UNSUPPORTED_INCOME_YEAR",
            "income_year",
            "This schema supports 2025 onwards.",
        ))

    validate_whole_rupees(
        values, "total_paye", 20, issues
    )

    telephone = validate_text(
        values, "telephone", 7, issues,
        required=False,
        pattern=r"[0-9]{7}",
    )

    mobile = validate_text(
        values, "mobile", 8, issues,
        required=False,
        pattern=r"5[0-9]{7}",
    )

    if not telephone and not mobile:

        issues.append(issue(
            "CONTACT_NUMBER_REQUIRED",
            "telephone",
            "Telephone or mobile number is required.",
        ))

    validate_text(
        values, "declarant", 80, issues
    )

    validate_text(
        values, "email", 20, issues,
        pattern=r"[^@\s]+@[^@\s]+\.[^@\s]+",
    )

    validate_character_set(
        values, EMPLOYER_FIELDS, issues
    )

    return issues


def validate_employee(values):

    issues = []

    validate_text(
        values, "employee_id", 14, issues,
        pattern=r"[A-Z0-9]{1,14}",
    )

    name_pattern = r"[A-Za-z0-9 '\-]+"

    validate_text(
        values, "surname", 50, issues,
        pattern=name_pattern,
    )

    validate_text(
        values, "other_names", 40, issues,
        pattern=name_pattern,
    )

    amounts = {
        field: validate_whole_rupees(
            values, field, 16, issues
        )
        for field in FINANCIAL_FIELDS
    }

    salary = amounts[
        "salary_wages_allowances_bonus"
    ]

    pension = amounts[
        "retirement_pension_annuity"
    ]

    if salary == 0 and pension == 0:

        issues.append(issue(
            "ROE_ZERO_SALARY_PENSION_REVIEW",
            "salary_wages_allowances_bonus",
            "Zero salary and pension require review.",
        ))

    validate_character_set(
        values, EMPLOYEE_FIELDS, issues
    )

    return issues


def validate_return(employer, employees):

    issues = [
        {**item, "section": "Employer"}
        for item in validate_employer(employer)
    ]

    seen = set()
    employee_paye = []

    if not employees:

        issues.append(issue(
            "ROE_NO_EMPLOYEES",
            "employees",
            "At least one employee record is required.",
        ))

    for index, employee in enumerate(employees, 1):

        issues.extend([
            {
                **item,
                "section": "Employee",
                "row": index,
            }
            for item in validate_employee(employee)
        ])

        employee_id = str(
            employee.get("employee_id") or ""
        ).strip()

        if employee_id:

            if employee_id in seen:

                issues.append({
                    **issue(
                        "ROE_DUPLICATE_EMPLOYEE_ID",
                        "employee_id",
                        "Duplicate employee identification.",
                    ),
                    "row": index,
                })

            seen.add(employee_id)

        local_issues = []

        paye = validate_whole_rupees(
            employee,
            "paye",
            16,
            local_issues,
        )

        if not local_issues:

            employee_paye.append(paye)

    local_issues = []

    employer_paye = validate_whole_rupees(
        employer,
        "total_paye",
        20,
        local_issues,
    )

    complete = (
        employer_paye is not None
        and len(employee_paye) == len(employees)
    )

    subtotal = sum(
        employee_paye,
        Decimal("0"),
    )

    reconciled = (
        complete
        and employer_paye == subtotal
    )

    if not reconciled:

        issues.append(issue(
            "ROE_PAYE_TOTAL_MISMATCH",
            "total_paye",
            "Employer and employee PAYE must reconcile.",
        ))

    return {
        "issues": issues,
        "employee_count": len(employees),
        "employee_paye_subtotal": subtotal,
        "employer_paye": employer_paye,
        "paye_totals_reconciled": reconciled,
        "structure_valid": not issues,
        "export_ready": False,
    }
