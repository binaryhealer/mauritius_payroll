"""Read-only monthly statutory reporting regression."""

import json
from decimal import Decimal

import frappe
from frappe.utils import get_first_day, get_last_day

from mauritius_payroll.payroll.statutory_reporting_api import (
    get_reporting_preview,
)


RETURN_WIDTHS = {
    "PACO": 19,
    "PAYE": 8,
    "CONT": 14,
    "PRGF": 12,
}


def run_monthly_regression(company, months):

    passed = 0
    failures = []
    records_tested = 0

    def check(label, actual, expected):
        nonlocal passed

        if actual == expected:
            passed += 1
        else:
            failures.append({
                "test": label,
                "actual": str(actual),
                "expected": str(expected),
            })

    def amount(value):
        return Decimal(str(value))

    for month in months:

        print("Testing month:", month)

        start = get_first_day(month)
        end = get_last_day(month)

        expected_slips = set(
            frappe.get_all(
                "Salary Slip",
                filters={
                    "company": company,
                    "docstatus": 1,
                    "start_date": ["<=", end],
                    "end_date": [">=", start],
                },
                pluck="name",
            )
        )

        reports = {}

        for kind, width in RETURN_WIDTHS.items():

            report = get_reporting_preview(
                company=company,
                month=month,
                return_type=kind,
            )

            reports[kind] = report

            rows = report["rows"]
            columns = report["columns"]
            summary = report["summary"]

            records_tested += len(rows)

            label = f"{month} {kind}"

            check(
                label + " column count",
                len(columns),
                width,
            )

            check(
                label + " unique columns",
                len(set(columns)),
                width,
            )

            check(
                label + " record count",
                len(rows),
                len(expected_slips),
            )

            check(
                label + " source coverage",
                {r["source_name"] for r in rows},
                expected_slips,
            )

            check(
                label + " summary count",
                summary["employee_count"],
                len(rows),
            )

            check(
                label + " review count",
                summary["review_rows"],
                sum(bool(r.get("issues")) for r in rows),
            )

            check(
                label + " export disabled",
                report.get("export_ready"),
                False,
            )

            for row in rows:

                row_label = label + " " + row["source_name"]

                check(
                    row_label + " fields",
                    set(row["values"]),
                    set(columns),
                )

                check(
                    row_label + " export disabled",
                    row.get("export_ready"),
                    False,
                )

                check(
                    row_label + " issue count",
                    row.get("review_issue_count"),
                    len(row.get("issues", [])),
                )

            for field, total in report["totals"].items():

                known = [
                    amount(row["values"][field])
                    for row in rows
                    if row["values"].get(field) is not None
                ]

                subtotal = sum(known, Decimal("0"))
                missing = len(rows) - len(known)

                field_label = label + " " + field

                check(
                    field_label + " known records",
                    total["known_rows"],
                    len(known),
                )

                check(
                    field_label + " missing records",
                    total["missing_rows"],
                    missing,
                )

                check(
                    field_label + " subtotal",
                    amount(total["known_subtotal"]),
                    subtotal,
                )

                expected_total = (
                    subtotal
                    if missing == 0 and rows
                    else None
                )

                actual_total = (
                    amount(total["complete_total"])
                    if total["complete_total"] is not None
                    else None
                )

                check(
                    field_label + " complete total",
                    actual_total,
                    expected_total,
                )

            # Confirm that the API response is serialisable.
            json.dumps(report)

        paco_rows = {
            row["source_name"]: row["values"]
            for row in reports["PACO"]["rows"]
        }

        for kind in ["PAYE", "CONT"]:

            for row in reports[kind]["rows"]:

                source = row["source_name"]

                for field, value in row["values"].items():

                    check(
                        f"{month} {kind} {source} {field}",
                        value,
                        paco_rows[source].get(field),
                    )

    result = {
        "company": company,
        "months_tested": len(months),
        "returns_tested": len(months) * len(RETURN_WIDTHS),
        "records_tested": records_tested,
        "passed": passed,
        "failed": len(failures),
        "failures": failures,
    }

    print(json.dumps(result, indent=2))

    if failures:
        raise AssertionError(
            f"{len(failures)} statutory reporting checks failed"
        )

    return result
