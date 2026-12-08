"""Annual financial evidence for Mauritius ROE and SOE."""

from decimal import Decimal, InvalidOperation

import frappe

from mauritius_payroll.payroll.annual_reporting import (
    build_annual_coverage,
)

from mauritius_payroll.payroll.statutory_reporting import (
    collect_salary_slip_reporting_data,
    collect_monthly_payroll_openings,
)


FINANCIAL_FIELDS = (
    "recorded_basic",
    "gross_pay",
    "gross_cash_earnings",
    "taxable_emoluments",
    "recorded_eoy_bonus",
    "recorded_fringe_benefit",
    "paye",
    "fsc",
)


def amount(value):

    if value is None or value == "":
        return None

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None

    if not result.is_finite() or result < 0:
        return None

    return result


def make_issue(code, message, **details):

    return {
        "code": code,
        "message": message,
        "severity": "Blocking",
        **details,
    }


def summarise_recorded_values(records):

    totals = {}

    for field in FINANCIAL_FIELDS:

        known = []

        for record in records:

            value = amount(record.get(field))

            if value is not None:
                known.append(value)

        subtotal = sum(known, Decimal("0"))

        totals[field] = {
            "known_subtotal": subtotal,
            "known_records": len(known),
            "missing_records": len(records) - len(known),
            "recorded_complete_total": (
                subtotal
                if records and len(known) == len(records)
                else None
            ),
            "verified_annual_total": None,
        }

    return totals


def build_annual_financials(
    company,
    income_year,
    as_of_date=None,
):

    coverage = build_annual_coverage(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    opening_cache = {}
    report_rows = []

    for employee_row in coverage["rows"]:

        employee = employee_row["employee"]

        records = []
        issues = list(employee_row["issues"])
        seen = set()

        for month_row in employee_row["months"]:

            month = month_row["month"]
            sources = month_row["sources"]

            if len(sources) != 1:
                continue

            source = sources[0]

            if source.get("included_in_totals") is not True:
                continue

            source_type = source["source_type"]
            source_name = source["source_name"]

            key = (
                source_type,
                source_name,
                source.get("source_row"),
            )

            if key in seen:

                issues.append(make_issue(
                    "ANNUAL_DUPLICATE_SOURCE",
                    "Source spans multiple reporting months.",
                    source_name=source_name,
                ))

                continue

            seen.add(key)

            if source_type == "Salary Slip":

                slip = frappe.get_doc(
                    "Salary Slip", source_name
                )

                slip.check_permission("read")

                if (
                    slip.docstatus != 1
                    or slip.company != company
                    or slip.employee != employee
                ):
                    raise ValueError(
                        "Annual Salary Slip source mismatch"
                    )

                from frappe.utils import getdate

                if (
                    getdate(slip.end_date)
                    > getdate(coverage["as_of_date"])
                ):

                    issues.append(make_issue(
                        "ANNUAL_SOURCE_AFTER_CUTOFF",
                        "Salary Slip ends after reporting cutoff.",
                        source_name=source_name,
                        month=month,
                    ))

                    continue

                record = dict(
                    collect_salary_slip_reporting_data(slip)
                )

            elif source_type == "Payroll Opening":

                if month not in opening_cache:

                    opening_cache[month] = (
                        collect_monthly_payroll_openings(
                            company, month
                        )["rows"]
                    )

                matches = [
                    row
                    for row in opening_cache[month]
                    if (
                        row["source_name"] == source_name
                        and row["source_detail"]
                            == source.get("source_row")
                        and row["employee"] == employee
                        and row["company"] == company
                    )
                ]

                if len(matches) != 1:

                    issues.append(make_issue(
                        "ANNUAL_OPENING_SOURCE_MISMATCH",
                        "Historical source could not be matched.",
                        source_name=source_name,
                        month=month,
                    ))

                    continue

                record = dict(matches[0])

                cash = amount(
                    record.get("gross_cash_earnings")
                )

                taxable = amount(
                    record.get("taxable_emoluments")
                )

                if (
                    cash == Decimal("0")
                    and taxable is not None
                    and taxable > 0
                ):

                    issues.append(make_issue(
                        "ANNUAL_OPENING_GROSS_REVIEW",
                        "Zero gross cash with positive taxable "
                        "emoluments requires review.",
                        source_name=source_name,
                        month=month,
                    ))

                issues.append(make_issue(
                    "ANNUAL_OPENING_BREAKDOWN_REQUIRED",
                    "Historical ROE classification is required.",
                    source_name=source_name,
                    month=month,
                ))

            else:

                issues.append(make_issue(
                    "ANNUAL_UNKNOWN_SOURCE",
                    "Unsupported financial source.",
                    source_name=source_name,
                ))

                continue

            if record.get("currency") != "MUR":

                issues.append(make_issue(
                    "ANNUAL_CURRENCY_REVIEW",
                    "Only MUR financial evidence is supported.",
                    source_name=source_name,
                ))

                continue

            record["coverage_month"] = month

            for field in FINANCIAL_FIELDS:

                record[field] = amount(record.get(field))

            for source_issue in record.get("issues", []):

                issues.append({
                    **source_issue,
                    "source_name": source_name,
                    "month": month,
                })

            records.append(record)

        eligible_supplementary = [
            source
            for source in employee_row["supplementary_sources"]
            if source.get("included_in_totals") is True
        ]

        excluded_supplementary = [
            source
            for source in employee_row["supplementary_sources"]
            if source.get("included_in_totals") is not True
        ]

        for source in excluded_supplementary:

            issues.append(make_issue(
                "ANNUAL_SUPPLEMENTARY_AFTER_CUTOFF",
                "Supplementary payment is after the cutoff.",
                source_name=source["source_name"],
            ))

        if eligible_supplementary:

            issues.append(make_issue(
                "ANNUAL_SUPPLEMENTARY_REVIEW",
                "Supplementary financial aggregation "
                "requires independent verification.",
            ))

        if not coverage["year_complete"]:

            issues.append(make_issue(
                "ANNUAL_YEAR_INCOMPLETE",
                "Income year has not been completed.",
            ))

        issues.append(make_issue(
            "ANNUAL_PAYMENT_ATTRIBUTION_REVIEW",
            "Annual payment attribution has not been "
            "finalised.",
        ))

        totals = summarise_recorded_values(records)

        # Separate recorded gross amounts by source.
        # Do not treat historical taxable pay as gross pay.

        gross_parts = []

        for record in records:

            if record["source"] == "Salary Slip":
                value = record.get("gross_pay")

            else:
                value = record.get("gross_cash_earnings")

            if value is not None:
                gross_parts.append(value)

        report_rows.append({
            "employee": employee,
            "months": employee_row["months"],
            "source_records": records,
            "source_record_count": len(records),
            "recorded_gross_subtotal": sum(
                gross_parts, Decimal("0")
            ),
            "gross_known_records": len(gross_parts),
            "gross_missing_records": (
                len(records) - len(gross_parts)
            ),
            "financial_totals": totals,
            "supplementary_sources":
                employee_row["supplementary_sources"],
            "issues": issues,
            "export_ready": False,
        })

    return {
        "company": company,
        "income_year": coverage["income_year"],
        "start_date": coverage["start_date"],
        "end_date": coverage["end_date"],
        "as_of_date": coverage["as_of_date"],
        "year_complete": coverage["year_complete"],
        "employee_count": len(report_rows),
        "source_record_count": sum(
            row["source_record_count"]
            for row in report_rows
        ),
        "rows": report_rows,
        "export_ready": False,
    }
