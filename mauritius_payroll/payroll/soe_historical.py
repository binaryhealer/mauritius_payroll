"""Historical SOE breakdown reconciliation."""

from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.roe_financials import (
    COLUMN_FIELDS,
)

from mauritius_payroll.payroll.soe_classification import (
    SOE_FIELDS,
    SOE_DETAIL_REQUIRED,
)


ZERO = Decimal("0")

ROE_FIELDS = tuple(COLUMN_FIELDS.values())


# Conservative reporting mappings.
# Exceptional classifications require manual review.

ALLOWED_ROE_FIELDS = {
    "salary_wages_remuneration": (
        "salary_wages_allowances_bonus",
    ),
    "bonuses": (
        "salary_wages_allowances_bonus",
    ),
    "housing_allowance": (
        "salary_wages_allowances_bonus",
    ),
    "entertainment_allowance": (
        "entertainment_allowance",
    ),
    "transport_allowance": (
        "transport_travelling",
    ),
    "travelling_expense_reimbursement": (
        "transport_travelling",
    ),
    "other_allowances": (
        "salary_wages_allowances_bonus",
    ),
    "personal_expense_reimbursement": (
        "other_expense_reimbursement",
    ),
    "overseas_passage_benefit": (
        "other_benefit",
        "other_expense_reimbursement",
    ),
    "fringe_benefits": (
        "car_benefit",
        "house_benefit",
        "tax_benefit",
        "other_benefit",
    ),
    "lump_sum": (
        "lump_sum",
    ),
    "retirement_pension_annuity": (
        "retirement_pension_annuity",
    ),
}


def reconcile_historical_soe(
    roe_snapshot,
    breakdown,
    categories_confirmed=False,
):

    totals = {
        field: ZERO
        for field in SOE_FIELDS
    }

    roe_totals = {
        field: ZERO
        for field in ROE_FIELDS
    }

    details = {
        field: []
        for field in SOE_DETAIL_REQUIRED
    }

    issues = []
    differences = {}

    def issue(code, message, **kwargs):

        issues.append(
            make_issue(code, message, **kwargs)
        )

    def result():

        complete = not issues

        return {
            "values": {
                field: value if complete else None
                for field, value in totals.items()
            },
            "known_subtotals": dict(totals),
            "details": details,
            "roe_category_totals": roe_totals,
            "roe_category_differences": differences,
            "total_emoluments": (
                sum(totals.values(), ZERO)
                if complete else None
            ),
            "financials_reconciled": complete,
            "issues": issues,
            "approval_verified": False,
            "issue_ready": False,
            "export_ready": False,
        }

    if not isinstance(roe_snapshot, dict):

        issue(
            "SOE_HISTORICAL_ROE_MISSING",
            "Historical ROE evidence is required.",
        )

        return result()

    if (
        roe_snapshot.get("approved") is not True
        or roe_snapshot.get(
            "supporting_files_protected"
        ) is not True
        or roe_snapshot.get(
            "financial_reconciliation", {}
        ).get("financials_reconciled") is not True
    ):

        issue(
            "SOE_HISTORICAL_ROE_UNAPPROVED",
            "Historical ROE evidence is not approved.",
        )

        return result()

    if categories_confirmed is not True:

        issue(
            "SOE_HISTORICAL_CATEGORIES_UNCONFIRMED",
            "Confirm all SOE categories, including intentional zeros.",
        )

    original = roe_snapshot.get(
        "financial_breakdown"
    )

    if not isinstance(original, dict):

        issue(
            "SOE_HISTORICAL_ROE_BREAKDOWN_MISSING",
            "Approved ROE breakdown is unavailable.",
        )

        return result()

    expected = {}

    for field in ROE_FIELDS:

        raw = original.get(field)
        value = amount(raw)

        if value is None:

            issue(
                "SOE_HISTORICAL_ROE_AMOUNT_UNKNOWN",
                "Approved ROE category amount is unavailable.",
                fieldname=field,
            )

        expected[field] = value

    if not isinstance(breakdown, list):

        issue(
            "SOE_HISTORICAL_BREAKDOWN_INVALID",
            "SOE breakdown must contain financial rows.",
        )

        return result()

    seen = set()

    for index, row in enumerate(breakdown, 1):

        if not isinstance(row, dict):

            issue(
                "SOE_HISTORICAL_ROW_INVALID",
                "Invalid historical SOE financial row.",
            )

            continue

        field = row.get("soe_field")

        roe_field = row.get("roe_field")

        description = str(
            row.get("description") or ""
        ).strip()

        value = amount(row.get("amount"))

        if field not in SOE_FIELDS:

            issue(
                "SOE_HISTORICAL_CATEGORY_INVALID",
                "Invalid SOE category.",
                row=index,
            )

            continue

        if roe_field not in ALLOWED_ROE_FIELDS[field]:

            issue(
                "SOE_HISTORICAL_MAPPING_INVALID",
                "SOE category conflicts with its ROE category.",
                row=index,
            )

            continue

        if value is None:

            issue(
                "SOE_HISTORICAL_AMOUNT_INVALID",
                "Missing or invalid SOE amount.",
                row=index,
            )

            continue

        if (
            field in SOE_DETAIL_REQUIRED
            and value > ZERO
            and not description
        ):

            issue(
                "SOE_HISTORICAL_DESCRIPTION_REQUIRED",
                "Detailed disclosure requires a description.",
                row=index,
            )

            continue

        identity = (
            field,
            roe_field,
            description.casefold(),
        )

        if identity in seen:

            issue(
                "SOE_HISTORICAL_DUPLICATE_ROW",
                "Duplicate financial disclosure. Consolidate the amount.",
                row=index,
            )

            continue

        seen.add(identity)

        totals[field] += value

        roe_totals[roe_field] += value

        if field in details and value > ZERO:

            details[field].append({
                "description": description,
                "amount": value,
                "source": "Historical SOE Breakdown",
                "roe_field": roe_field,
            })

    for field in ROE_FIELDS:

        original_amount = expected[field]

        if original_amount is None:

            differences[field] = None
            continue

        difference = (
            roe_totals[field] - original_amount
        )

        differences[field] = difference

        if difference != ZERO:

            issue(
                "SOE_HISTORICAL_ROE_CATEGORY_MISMATCH",
                "SOE amount differs from approved ROE category.",
                fieldname=field,
                difference=str(difference),
            )

    if all(
        value is not None
        for value in expected.values()
    ):

        expected_total = sum(
            expected.values(), ZERO
        )

        if sum(totals.values(), ZERO) != expected_total:

            issue(
                "SOE_HISTORICAL_TOTAL_MISMATCH",
                "Historical SOE and ROE totals differ.",
            )

        reconciliation = roe_snapshot[
            "financial_reconciliation"
        ]

        original_total = amount(
            reconciliation.get("classified_total")
        )

        if original_total != expected_total:

            issue(
                "SOE_HISTORICAL_APPROVED_TOTAL_MISMATCH",
                "Approved historical financial total is inconsistent.",
            )

    for field, rows in details.items():

        detail_total = sum(
            (row["amount"] for row in rows),
            ZERO,
        )

        if detail_total != totals[field]:

            issue(
                "SOE_HISTORICAL_DETAIL_MISMATCH",
                "Detailed disclosure does not reconcile.",
                fieldname=field,
            )

    return result()
