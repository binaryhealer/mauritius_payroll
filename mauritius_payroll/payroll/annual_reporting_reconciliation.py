"""Employer-level annual reporting reconciliation."""

from collections import Counter
from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.annual_reporting_allocation import (
    FINANCIAL_FIELDS,
)

from mauritius_payroll.payroll.annual_reporting_tax import (
    build_annual_tax_evidence,
)


ZERO = Decimal("0")


def reconcile_employer_totals(report):

    rows = report["rows"]
    checks = []
    issues = []

    def compare(label, actual, expected):

        matched = actual == expected

        checks.append({
            "label": label,
            "actual": actual,
            "expected": expected,
            "matched": matched,
        })

        if not matched:

            issues.append(make_issue(
                "ROE_EMPLOYER_RECONCILIATION_FAILED",
                label + " does not reconcile.",
                actual=actual,
                expected=expected,
            ))

    compare(
        "Employee count",
        len(rows),
        report["employee_count"],
    )

    employees = [
        row["employee"]
        for row in rows
    ]

    compare(
        "Unique employees",
        len(set(employees)),
        len(employees),
    )

    records = [
        record
        for row in rows
        for record in row["source_records"]
    ]

    compare(
        "Payroll source count",
        len(records),
        report["source_record_count"],
    )

    identities = [
        (
            record["source"],
            record["source_name"],
            record.get("source_detail"),
        )
        for record in records
    ]

    compare(
        "Unique payroll source records",
        len(set(identities)),
        len(identities),
    )

    compare(
        "Employee source count",
        sum(
            row["source_record_count"]
            for row in rows
        ),
        len(records),
    )

    compare(
        "Payroll evidence count",
        report["evidence_available_count"]
        + report["unverified_source_count"],
        len(records),
    )

    compare(
        "Financial allocation count",
        report["allocated_source_count"]
        + report["unallocated_source_count"],
        len(records),
    )

    for fieldname in FINANCIAL_FIELDS:

        subtotal = sum(
            (
                row["financial_category_totals"][
                    fieldname
                ]["classified_subtotal"]
                for row in rows
            ),
            ZERO,
        )

        compare(
            fieldname,
            subtotal,
            report["financial_category_totals"][
                fieldname
            ]["classified_subtotal"],
        )

    category_total = sum(
        (
            report["financial_category_totals"][
                fieldname
            ]["classified_subtotal"]
            for fieldname in FINANCIAL_FIELDS
        ),
        ZERO,
    )

    compare(
        "Total classified emoluments",
        category_total,
        report["classified_subtotal"],
    )

    compare(
        "Employee classified emoluments",
        sum(
            (
                row["classified_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        report["classified_subtotal"],
    )

    # Independently aggregate the original recorded PAYE.
    # Unknown deductions must not be converted into zero.

    known_paye = [
        amount(record.get("paye"))
        for record in records
    ]

    known_paye = [
        value
        for value in known_paye
        if value is not None
    ]

    recorded_paye = sum(known_paye, ZERO)

    compare(
        "Original recorded PAYE",
        recorded_paye,
        report["paye_totals"][
            "recorded_paye_subtotal"
        ],
    )

    compare(
        "Recorded PAYE known count",
        len(known_paye),
        report["paye_totals"][
            "recorded_paye_known_count"
        ],
    )

    compare(
        "Recorded PAYE missing count",
        len(records) - len(known_paye),
        report["paye_totals"][
            "recorded_paye_missing_count"
        ],
    )

    compare(
        "Employee PAYE subtotals",
        sum(
            (
                row["paye_totals"][
                    "recorded_paye_subtotal"
                ]
                for row in rows
            ),
            ZERO,
        ),
        recorded_paye,
    )

    for row in rows:

        compare(
            row["employee"] + " source ownership",
            all(
                record.get("employee") == row["employee"]
                and record.get("company") == report["company"]
                for record in row["source_records"]
            ),
            True,
        )

        original = [
            amount(record.get("paye"))
            for record in row["source_records"]
        ]

        actual = [
            amount(record.get("recorded_paye"))
            for record in row["paye_records"]
        ]

        compare(
            row["employee"] + " PAYE record amounts",
            actual,
            original,
        )

    opening_paye = sum(
        (
            amount(record.get("paye"))
            for record in records
            if record["source"] == "Mauritius Payroll Opening"
            and amount(record.get("paye")) is not None
        ),
        ZERO,
    )

    compare(
        "Historical opening PAYE",
        opening_paye,
        report["paye_totals"]["opening_paye_subtotal"],
    )

    known_edf = [
        amount(row.get("recorded_edf_amount"))
        for row in rows
    ]

    known_edf = [
        value
        for value in known_edf
        if value is not None
    ]

    compare(
        "Recorded EDF subtotal",
        sum(known_edf, ZERO),
        report["edf_totals"]["known_subtotal"],
    )

    compare(
        "Known employee EDF count",
        len(known_edf),
        report["edf_totals"]["known_records"],
    )

    compare(
        "Missing employee EDF count",
        len(rows) - len(known_edf),
        report["edf_totals"]["missing_records"],
    )

    compare(
        "Reviewed exemption subtotal",
        sum(
            (
                row["exemption_totals"]["known_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        report["exemption_totals"]["known_subtotal"],
    )

    compare(
        "Historically reviewed PAYE subtotal",
        sum(
            (
                row["historical_paye_totals"]["known_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        report["historical_paye_totals"]["known_subtotal"],
    )

    return {
        "checks": checks,
        "check_count": len(checks),
        "passed_checks": sum(
            check["matched"]
            for check in checks
        ),
        "failed_checks": sum(
            not check["matched"]
            for check in checks
        ),
        "internal_totals_reconciled": not issues,
        "recorded_gross_subtotal": sum(
            (
                row["recorded_gross_subtotal"]
                for row in rows
            ),
            ZERO,
        ),
        "recorded_paye_subtotal": recorded_paye,
        "opening_paye_subtotal": opening_paye,
        "salary_slip_paye_subtotal":
            recorded_paye - opening_paye,
        "issues": issues,
        "bank_reconciled": False,
        "gl_reconciled": False,
        "mra_remittance_reconciled": False,
        "export_ready": False,
    }


def summarise_reporting_issues(rows):

    counts = Counter()
    employees_by_issue = {}
    blocking_employees = set()

    for row in rows:

        for issue in row.get("issues", []):

            code = issue.get("code") or "UNKNOWN_ISSUE"

            counts[code] += 1

            employees_by_issue.setdefault(
                code, set()
            ).add(row["employee"])

            if issue.get("severity") != "Warning":

                blocking_employees.add(
                    row["employee"]
                )

    return {
        "issue_occurrence_count": sum(counts.values()),
        "distinct_issue_count": len(counts),
        "employees_with_blocking_issues":
            len(blocking_employees),
        "issue_summary": [
            {
                "code": code,
                "occurrences": count,
                "affected_employees": len(
                    employees_by_issue[code]
                ),
            }
            for code, count in sorted(counts.items())
        ],
    }


def build_annual_employer_reconciliation(
    company,
    income_year,
    as_of_date=None,
):

    report = build_annual_tax_evidence(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    reconciliation = reconcile_employer_totals(
        report
    )

    issue_summary = summarise_reporting_issues(
        report["rows"]
    )

    employer_issues = list(
        reconciliation["issues"]
    )

    employer_issues.extend([
        make_issue(
            "ROE_EMPLOYER_GL_REVIEW",
            "PAYE accounting entries require reconciliation.",
        ),
        make_issue(
            "ROE_EMPLOYER_BANK_REVIEW",
            "Actual salary payments require reconciliation.",
        ),
        make_issue(
            "ROE_EMPLOYER_MRA_REMITTANCE_REVIEW",
            "MRA remittances require independent verification.",
        ),
        make_issue(
            "ROE_STATUTORY_RELEASE_REVIEW",
            "Annual statutory filing requirements "
            "have not been fully validated.",
        ),
    ])

    if not report["year_complete"]:

        employer_issues.append(make_issue(
            "ROE_EMPLOYER_YEAR_INCOMPLETE",
            "The reporting income year is incomplete.",
        ))

    if not report["employee_count"]:

        employer_issues.append(make_issue(
            "ROE_EMPLOYER_NO_EMPLOYEES",
            "No reportable employees were identified.",
        ))

    return {
        **report,
        "employer_reconciliation": reconciliation,
        **issue_summary,
        "employer_issues": employer_issues,
        "filing_status": "Blocked",
        "verified_annual_paye": None,
        "export_ready": False,
    }
