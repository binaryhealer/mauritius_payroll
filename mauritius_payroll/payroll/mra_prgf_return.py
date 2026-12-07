"""Monthly MRA PRGF reporting.

Consumes recorded payroll evidence.
Development preview only.
"""

import csv
import io
import re

from datetime import date, datetime
from decimal import Decimal
from collections import Counter

from mauritius_payroll.payroll import (
    mra_paco_schema as schema,
    mra_paco_csv as pc,
    mra_paco_financials as pf,
)


COLUMN_COUNT = 12

FIELDS = (
    "employee_id",
    "surname",
    "other_names",
    "pension_scheme",
    "full_time_employment",
    "employment_start_date",
    "basic_salary",
    "allowances",
    "commission",
    "total_remuneration",
    "prgf_contribution",
    "no_remuneration_reason",
)

HEADERS = (
    "Employee ID",
    "Surname of Employee",
    "Other Names of Employee",
    "Pension Scheme",
    "Full Time Employment",
    "Start Date of Employment",
    "Monthly basic wage or salary (MUR)",
    "Allowances (MUR)",
    "Commission (MUR)",
    "Total Remuneration on which PRGF contribution amount is calculated (MUR) (MUR)",
    "PRGF Contribution Amount (MUR)",
    "Reason for no remuneration",
)

FINANCIAL_FIELDS = FIELDS[6:11]

ALLOWANCE_COMPONENTS = {
    "Overtime",
    "Productivity Bonus",
    "Attendance Bonus",
}

COMMISSION_COMPONENTS = {
    "Sales Commission",
    "Commission",
}

PENSION_EXEMPTIONS = {
    "FSC Approved Private Pension Scheme",
    "Statutory Bodies / Sugar Industry Pension Fund",
}


def issue(code, field, message):

    return schema.issue(code, field, message)


def validate_employer(values):

    # Reuse common employer validation without
    # imposing the PACO-specific date or BRN limit.

    common = dict(values)
    common["tax_period"] = "2412"
    common["brn"] = ""

    issues = schema.validate_employer(common)

    brn = schema.as_text(values.get("brn"))

    if brn and not re.fullmatch(
        r"[A-Z0-9]{1,10}", brn
    ):

        issues.append(
            issue(
                "PRGF_INVALID_BRN",
                "brn",
                "Invalid PRGF business registration number.",
            )
        )

    period = schema.as_text(
        values.get("tax_period")
    )

    if not re.fullmatch(
        r"[0-9]{2}(0[1-9]|1[0-2])",
        period,
    ):

        issues.append(
            issue(
                "PRGF_INVALID_PERIOD",
                "tax_period",
                "Tax period must use YYMM.",
            )
        )

    return issues


def validate_employee(values):

    issues = []

    schema.validate_text(
        values,
        "employee_id",
        14,
        issues,
        pattern=r"[A-Z0-9]{1,14}",
    )

    for field in ("surname", "other_names"):

        schema.validate_text(
            values, field, 80, issues
        )

    for field in (
        "pension_scheme",
        "full_time_employment",
    ):

        if schema.as_text(
            values.get(field)
        ) not in ("Y", "N"):

            issues.append(
                issue(
                    "PRGF_INVALID_INDICATOR",
                    field,
                    "Value must be Y or N.",
                )
            )

    joining = schema.as_text(
        values.get("employment_start_date")
    )

    try:

        if not re.fullmatch(
            r"[0-9]{8}", joining
        ):

            raise ValueError()

        datetime.strptime(joining, "%Y%m%d")

    except ValueError:

        issues.append(
            issue(
                "PRGF_INVALID_START_DATE",
                "employment_start_date",
                "Employment date must use YYYYMMDD.",
            )
        )

    amounts = {
        field: schema.validate_whole_rupees(
            values, field, 10, issues
        )
        for field in FINANCIAL_FIELDS
    }

    reason = schema.as_text(
        values.get("no_remuneration_reason")
    )

    if reason not in ("", "L", "U", "D"):

        issues.append(
            issue(
                "PRGF_INVALID_REASON",
                "no_remuneration_reason",
                "Invalid no-remuneration reason.",
            )
        )

    total = amounts["total_remuneration"]
    commission = amounts["commission"]
    contribution = amounts["prgf_contribution"]

    if (
        total == 0
        and commission == 0
        and values.get("pension_scheme") == "N"
        and not reason
    ):

        issues.append(
            issue(
                "PRGF_REASON_REQUIRED",
                "no_remuneration_reason",
                "A verified reason is required.",
            )
        )

    if reason and (
        any(
            amounts[field] is not None
            and amounts[field] > 0
            for field in FINANCIAL_FIELDS
        )
    ):

        issues.append(
            issue(
                "PRGF_REASON_AMOUNT_CONFLICT",
                "no_remuneration_reason",
                "Positive amounts conflict with "
                "a no-remuneration reason.",
            )
        )

    if (
        total == 0
        and contribution not in (None, 0)
    ):

        issues.append(
            issue(
                "PRGF_ZERO_BASE_CONFLICT",
                "prgf_contribution",
                "Positive contribution with zero base.",
            )
        )

    if (
        values.get("pension_scheme") == "Y"
        and contribution not in (None, 0)
    ):

        issues.append(
            issue(
                "PRGF_PENSION_CONFLICT",
                "prgf_contribution",
                "Pension exemption and contribution conflict.",
            )
        )

    return issues


def prepare_financial_columns(row):

    values = {
        field: None
        for field in FINANCIAL_FIELDS
    }

    issues = []

    eligibility = row.get("statutory_eligibility")

    if (
        row.get("regular_contributions_verified")
        is not True
        or not isinstance(eligibility, dict)
        or type(eligibility.get("prgf")) is not bool
    ):

        issues.append(
            issue(
                "PRGF_VERIFIED_EVIDENCE_REQUIRED",
                "prgf_contribution",
                "Verified PRGF evidence is required.",
            )
        )

        return values, issues

    contribution = pf.recorded_amount(
        row, "prgf", issues
    )

    values["prgf_contribution"] = contribution

    if eligibility["prgf"] is not True:

        issues.append(
            issue(
                "PRGF_EXEMPTION_REVIEW",
                "total_remuneration",
                "Employee exemption and reporting "
                "coverage require review.",
            )
        )

        return values, issues

    bases = row.get("contribution_bases")

    if not isinstance(bases, dict):

        issues.append(
            issue(
                "PRGF_BASE_MISSING",
                "total_remuneration",
                "Verified PRGF base is unavailable.",
            )
        )

        return values, issues

    base = pf.recorded_amount(
        bases, "prgf", issues
    )

    if base is None:

        return values, issues

    values["total_remuneration"] = base

    if (
        row.get("mra_reporting_snapshot_available")
        is not True
        or row.get(
            "mra_reporting_classification_complete"
        ) is not True
    ):

        issues.append(
            issue(
                "PRGF_EARNING_EVIDENCE_REQUIRED",
                "basic_salary",
                "Frozen earnings evidence is required.",
            )
        )

        return values, issues

    earnings = row.get("mra_frozen_earnings")

    if not isinstance(earnings, list) or not earnings:

        issues.append(
            issue(
                "PRGF_EARNINGS_MISSING",
                "basic_salary",
                "Frozen earning breakdown is missing.",
            )
        )

        return values, issues

    basic = Decimal(0)
    allowances = Decimal(0)
    commission = Decimal(0)

    for earning in earnings:

        if not isinstance(earning, dict):

            issues.append(
                issue(
                    "PRGF_INVALID_EARNING",
                    "basic_salary",
                    "Invalid frozen earning record.",
                )
            )

            return values, issues

        if earning.get("statistical_component") is True:

            continue

        name = earning.get("salary_component")

        statutory = earning.get(
            "statutory_classification"
        )

        if (
            earning.get("statistical_component")
            is not False
            or earning.get("reporting_reviewed")
            is not True
            or not isinstance(statutory, dict)
            or type(statutory.get("prgf_base"))
            is not bool
        ):

            issues.append(
                issue(
                    "PRGF_CLASSIFICATION_REQUIRED",
                    "basic_salary",
                    "Unverified earning classification.",
                )
            )

            return values, issues

        amount = pf.recorded_amount(
            earning, "amount", issues
        )

        if amount is None:

            return values, issues

        included = statutory["prgf_base"]

        if name == "Basic":

            if not included:

                issues.append(
                    issue(
                        "PRGF_BASIC_CLASSIFICATION_CONFLICT",
                        "basic_salary",
                        "Basic salary is excluded "
                        "from the frozen PRGF base.",
                    )
                )

                return values, issues

            basic += amount

        elif name in ALLOWANCE_COMPONENTS:

            if not included:

                issues.append(
                    issue(
                        "PRGF_ALLOWANCE_REVIEW",
                        "allowances",
                        "Allowance exclusion requires review.",
                    )
                )

                return values, issues

            allowances += amount

        elif name in COMMISSION_COMPONENTS:

            commission += amount

            if amount != 0:

                issues.append(
                    issue(
                        "PRGF_COMMISSION_REVIEW",
                        "commission",
                        "Commission reporting requires "
                        "statutory confirmation.",
                    )
                )

                if included:

                    return values, issues

        elif included:

            issues.append(
                issue(
                    "PRGF_UNKNOWN_QUALIFYING_EARNING",
                    "allowances",
                    "Unmapped qualifying earning: "
                    + str(name),
                )
            )

            return values, issues

        elif earning.get(
            "reporting_classification"
        ) == "Arrear":

            issues.append(
                issue(
                    "PRGF_ARREAR_REVIEW",
                    "total_remuneration",
                    "Arrear allocation requires review.",
                )
            )

            return values, issues

    if basic + allowances != base:

        issues.append(
            issue(
                "PRGF_BASE_RECONCILIATION_FAILED",
                "total_remuneration",
                "Classified remuneration does not "
                "reconcile with the verified PRGF base.",
            )
        )

        return values, issues

    recorded_basic = pf.recorded_amount(
        row, "recorded_basic", issues
    )

    if recorded_basic != basic:

        issues.append(
            issue(
                "PRGF_BASIC_RECONCILIATION_FAILED",
                "basic_salary",
                "Frozen basic salary does not reconcile.",
            )
        )

        return values, issues

    values.update({
        "basic_salary": basic,
        "allowances": allowances,
        "commission": commission,
    })

    return values, issues


def prepare_employee_row(source):

    import frappe

    employee = frappe.get_doc(
        "Employee", source["employee"]
    )

    employee.check_permission("read")

    issues = list(
        source.get("issues") or []
    )

    exemption = (
        employee.get(
            "custom_mauritius_prgf_exemption"
        ) or ""
    ).strip()

    pension = None

    eligibility = source.get(
        "statutory_eligibility"
    )

    if exemption in PENSION_EXEMPTIONS:

        pension = "Y"

    elif (
        not exemption
        and source.get(
            "regular_contributions_verified"
        ) is True
        and isinstance(eligibility, dict)
        and eligibility.get("prgf") is True
    ):

        pension = "N"

    if employee.get(
        "custom_mauritius_mra_id_type"
    ) != "National Identity Card (NIC)":

        issues.append(
            issue(
                "PRGF_CITIZENSHIP_REVIEW",
                "employee_id",
                "Mauritian NIC and citizenship "
                "require verification.",
            )
        )

    if employee.company != source["company"]:

        issues.append(
            issue(
                "PRGF_COMPANY_MISMATCH",
                "employee_id",
                "Employee company requires review.",
            )
        )

    joining = employee.get("date_of_joining")
    employment_start = None

    if joining:

        joining = frappe.utils.getdate(joining)

        if joining <= frappe.utils.getdate(
            source["end_date"]
        ):

            employment_start = joining.strftime("%Y%m%d")

    values = {
        "employee_id": employee.get(
            "custom_mauritius_mra_employee_id"
        ),
        "surname": employee.last_name,
        "other_names": " ".join(
            str(x).strip()
            for x in (
                employee.first_name,
                employee.middle_name,
            )
            if x
        ),
        "pension_scheme": pension,
        "full_time_employment": {
            "Full Time": "Y",
            "Part Time": "N",
        }.get(
            employee.get(
                "custom_mauritius_mra_employment_type"
            )
        ),
        "employment_start_date": employment_start,
        "no_remuneration_reason": "",
    }

    financial, financial_issues = (
        prepare_financial_columns(source)
    )

    values.update(financial)

    values = {
        field: values[field]
        for field in FIELDS
    }

    issues.extend(financial_issues)
    issues.extend(validate_employee(values))

    issues.append(
        issue(
            "PRGF_MASTER_DATA_REVIEW",
            "pension_scheme",
            "Current employee information must "
            "be verified for the reporting period.",
        )
    )

    return {
        "employee": source["employee"],
        "employee_name": source["employee_name"],
        "source_name": source["source_name"],
        "values": values,
        "issues": issues,
        "financial_columns_complete": all(
            values[field] is not None
            for field in FINANCIAL_FIELDS
        ),
        "reporting_status": "Review Required",
        "export_ready": False,
    }


def prepare_monthly_prgf_return(company, month):

    from mauritius_payroll.payroll import (
        statutory_reporting as sr,
        mra_paco_return as paco,
    )

    from frappe.utils import (
        getdate, get_first_day,
    )

    sr.validate_reporting_access(company)

    month = getdate(
        get_first_day(getdate(month))
    )

    employer = paco.prepare_employer(
        company, month
    )

    employer["issues"] = validate_employer(
        employer["values"]
    ) + [
        item
        for item in employer["issues"]
        if item["code"] == "PACO_COMPANY_SETUP_REQUIRED"
    ]

    report = sr.collect_monthly_salary_slips(
        company, month
    )

    rows = [
        prepare_employee_row(row)
        for row in report["rows"]
    ]

    counts = Counter(
        schema.as_text(row["values"]["employee_id"])
        for row in rows
        if schema.as_text(row["values"]["employee_id"])
    )

    for row in rows:

        identifier = schema.as_text(
            row["values"]["employee_id"]
        )

        if identifier and counts[identifier] > 1:

            row["issues"].append(
                issue(
                    "PRGF_DUPLICATE_EMPLOYEE",
                    "employee_id",
                    "Duplicate employee identification.",
                )
            )

    totals = {}

    for field in FINANCIAL_FIELDS:

        known = [
            row["values"][field]
            for row in rows
            if row["values"][field] is not None
        ]

        subtotal = sum(known, Decimal(0))

        totals[field] = {
            "known_subtotal": subtotal,
            "known_rows": len(known),
            "missing_rows": len(rows) - len(known),
            "complete_total": (
                subtotal
                if rows and len(known) == len(rows)
                else None
            ),
        }

    issues = list(
        report.get("issues") or []
    )

    issues.extend([
        issue(
            "PRGF_PREVIEW_ONLY",
            "return",
            "Production filing is disabled.",
        ),
        issue(
            "PRGF_COVERAGE_REVIEW",
            "return",
            "First return, subsequent return, "
            "pension, exit, absence and historical "
            "coverage require reconciliation.",
        ),
    ])

    return {
        "return_type": "PRGF",
        "format_version": "V1.0",
        "company": company,
        "reporting_month": str(month),
        "tax_period": month.strftime("%y%m"),
        "employer": employer,
        "columns": list(FIELDS),
        "rows": rows,
        "employee_row_count": len(rows),
        "financially_complete_rows": sum(
            row["financial_columns_complete"]
            for row in rows
        ),
        "rows_requiring_review": len(rows),
        "totals": totals,
        "issues": issues,
        "reporting_status": "Development Preview",
        "export_ready": False,
    }


def _render_csv_bytes(employer, employees):

    if validate_employer(employer):

        raise ValueError(
            "Invalid PRGF employer information."
        )

    if not employees:

        raise ValueError(
            "Employee records are required."
        )

    def pad(record):

        record = list(record)

        if len(record) > COLUMN_COUNT:

            raise ValueError(
                "Invalid PRGF record width."
            )

        return record + [""] * (
            COLUMN_COUNT - len(record)
        )

    records = [
        pad(["MRA", "PRGF", "V1.0"]),
        pad(pc.EMPLOYER_HEADERS),
        pad([
            schema.as_text(employer.get(field))
            for field in schema.EMPLOYER_FIELDS
        ]),
        list(HEADERS),
    ]

    seen = set()

    for employee in employees:

        issues = validate_employee(employee)

        if issues:

            raise ValueError(
                "Invalid PRGF employee: "
                + str(issues)
            )

        identifier = schema.as_text(
            employee["employee_id"]
        )

        if identifier in seen:

            raise ValueError(
                "Duplicate employee identification."
            )

        seen.add(identifier)

        records.append([
            pc.format_amount(employee[field], field)
            if field in FINANCIAL_FIELDS
            else schema.as_text(employee.get(field))
            for field in FIELDS
        ])

    stream = io.StringIO(newline="")

    writer = csv.writer(
        stream,
        delimiter=",",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator=pc.FORMAT_LINE_ENDING,
    )

    writer.writerows(records)

    return stream.getvalue().encode(
        pc.FORMAT_ENCODING,
        errors="strict",
    )


def generate_production_csv(report):

    raise PermissionError(
        "Production PRGF export is not enabled."
    )
