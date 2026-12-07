"""ROE financial allocation from frozen annual evidence."""

from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.roe_classification import (
    ROE_COLUMN_MAPPING,
)


COLUMN_FIELDS = {
    4: "salary_wages_allowances_bonus",
    5: "entertainment_allowance",
    6: "transport_travelling",
    7: "other_expense_reimbursement",
    8: "car_benefit",
    9: "house_benefit",
    10: "tax_benefit",
    11: "other_benefit",
    12: "lump_sum",
    13: "retirement_pension_annuity",
}


FRINGE_TYPE_MAPPING = {
    "Company Car": "car_benefit",
    "Employer-Owned Housing": "house_benefit",
    "Employer-Rented Housing": "house_benefit",
    "Hotel Full Board & Lodging": "other_benefit",
    "Hotel Accommodation": "other_benefit",
}


def allocate_roe_financials(snapshot):

    totals = {
        field: Decimal("0")
        for field in COLUMN_FIELDS.values()
    }

    issues = []

    allocated = Decimal("0")
    unallocated = Decimal("0")

    combined_fringe = Decimal("0")
    fringe_components = 0

    if not snapshot:

        return {
            "values": {
                field: None
                for field in totals
            },
            "known_subtotals": totals,
            "issues": [
                make_issue(
                    "ROE_SNAPSHOT_MISSING",
                    "Annual reporting evidence is missing.",
                )
            ],
            "classification_complete": False,
            "export_ready": False,
        }

    for issue in snapshot.get("issues", []):

        issues.append(dict(issue))

    if snapshot.get("classification_complete") is not True:

        issues.append(make_issue(
            "ROE_CLASSIFICATION_INCOMPLETE",
            "Annual classification review is incomplete.",
        ))

    for row in snapshot.get("earnings", []):

        if row.get("statistical_component"):
            continue

        name = row.get("salary_component")
        classification = row.get("roe_classification")

        value = amount(row.get("amount"))

        if value is None:

            issues.append(make_issue(
                "ROE_INVALID_EARNING_AMOUNT",
                "Earning amount is missing or invalid.",
                salary_component=name,
            ))

            continue

        if (
            row.get("roe_reviewed") is not True
            or row.get("statutory_reviewed") is not True
        ):

            unallocated += value

            issues.append(make_issue(
                "ROE_UNREVIEWED_EARNING",
                "Earning classification is not approved.",
                salary_component=name,
            ))

            continue

        if (
            classification == "Arrear Breakdown"
            or name in ("Arrear", "Director's Fees")
        ):

            unallocated += value

            issues.append(make_issue(
                "ROE_EXCEPTIONAL_EARNING_REVIEW",
                "Exceptional earning requires review.",
                salary_component=name,
            ))

            continue

        if (
            name == "Fringe Benefit"
            or classification == "Fringe Benefit Breakdown"
        ):

            if (
                name != "Fringe Benefit"
                or classification != "Fringe Benefit Breakdown"
            ):

                unallocated += value

                issues.append(make_issue(
                    "ROE_FRINGE_CLASSIFICATION_INVALID",
                    "Combined fringe benefit classification mismatch.",
                    salary_component=name,
                ))

                continue

            combined_fringe += value
            fringe_components += 1
            continue

        column = ROE_COLUMN_MAPPING.get(classification)

        if column is None:

            unallocated += value

            issues.append(make_issue(
                "ROE_EARNING_UNALLOCATED",
                "Earning cannot be assigned to an ROE column.",
                salary_component=name,
            ))

            continue

        if (
            row.get("transport_treatment")
            and classification != "Transport / Travelling"
        ):

            unallocated += value

            issues.append(make_issue(
                "ROE_TRANSPORT_CLASSIFICATION_INVALID",
                "Transport classification mismatch.",
                salary_component=name,
            ))

            continue

        field = COLUMN_FIELDS[column]

        totals[field] += value
        allocated += value

    fringe_parts = {
        "car_benefit": Decimal("0"),
        "house_benefit": Decimal("0"),
        "other_benefit": Decimal("0"),
    }

    fringe_valid = True

    for row in snapshot.get("fringe_benefits", []):

        field = FRINGE_TYPE_MAPPING.get(
            row.get("benefit_type")
        )

        value = amount(row.get("taxable_value"))

        if field is None or value is None:

            fringe_valid = False

            issues.append(make_issue(
                "ROE_FRINGE_DETAIL_REVIEW",
                "Unknown or invalid fringe benefit.",
            ))

            continue

        fringe_parts[field] += value

    for row in snapshot.get("loan_benefits", []):

        value = amount(
            row.get("taxable_loan_benefit")
        )

        if value is None:

            fringe_valid = False

            issues.append(make_issue(
                "ROE_LOAN_BENEFIT_REVIEW",
                "Invalid loan fringe benefit amount.",
            ))

            continue

        fringe_parts["other_benefit"] += value

    breakdown_total = sum(
        fringe_parts.values(),
        Decimal("0"),
    )

    recorded_fringe = amount(
        snapshot.get("fringe_benefit_total")
    )

    if (
        fringe_components > 1
        or breakdown_total != combined_fringe
        or recorded_fringe != combined_fringe
    ):

        fringe_valid = False

        issues.append(make_issue(
            "ROE_FRINGE_RECONCILIATION_FAILED",
            "Fringe benefit breakdown does not reconcile "
            "with recorded earnings.",
        ))

    if fringe_valid:

        for field, value in fringe_parts.items():
            totals[field] += value

        allocated += breakdown_total

    else:

        unallocated += combined_fringe

    if unallocated:

        issues.append(make_issue(
            "ROE_UNALLOCATED_BALANCE",
            "Some earnings remain unallocated.",
        ))

    complete = not issues

    return {
        "values": (
            dict(totals)
            if complete
            else {
                field: None
                for field in totals
            }
        ),
        "known_subtotals": totals,
        "allocated_amount": allocated,
        "unallocated_amount": unallocated,
        "fringe_breakdown_total": breakdown_total,
        "issues": issues,
        "classification_complete": complete,
        "export_ready": False,
    }
