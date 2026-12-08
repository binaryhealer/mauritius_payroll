"""SOE financial allocation from frozen annual evidence."""

from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.soe_classification import (
    SOE_FIELDS,
    SOE_DETAIL_REQUIRED,
    get_soe_financial_field,
)

from mauritius_payroll.payroll.annual_reporting_snapshot import (
    get_soe_classification_issues,
)


ZERO = Decimal("0")


FRINGE_TYPES = (
    "Company Car",
    "Employer-Owned Housing",
    "Employer-Rented Housing",
    "Hotel Full Board & Lodging",
    "Hotel Accommodation",
)


def allocate_soe_financials(snapshot):

    totals = {
        field: ZERO
        for field in SOE_FIELDS
    }

    details = {
        field: []
        for field in SOE_DETAIL_REQUIRED
    }

    issues = []

    allocated = ZERO
    unallocated = ZERO

    combined_fringe = ZERO
    fringe_components = 0
    fringe_total = ZERO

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
            "allocated_amount": allocated,
            "unallocated_amount": unallocated,
            "fringe_breakdown_total": fringe_total,
            "total_emoluments": (
                sum(totals.values(), ZERO)
                if complete else None
            ),
            "issues": issues,
            "classification_complete": complete,
            "issue_ready": False,
            "export_ready": False,
        }

    if not snapshot:

        issue(
            "SOE_SNAPSHOT_MISSING",
            "Annual reporting evidence is missing.",
        )

        return result()

    if snapshot.get("snapshot_version") != 2:

        issue(
            "SOE_LEGACY_SNAPSHOT",
            "Additional SOE evidence is required.",
        )

        return result()

    earnings = snapshot.get("earnings")

    if not isinstance(earnings, list):

        issue(
            "SOE_EARNINGS_INVALID",
            "Invalid frozen earnings evidence.",
        )

        return result()

    try:

        expected_issues = (
            get_soe_classification_issues(earnings)
        )

    except (KeyError, TypeError, ValueError, ArithmeticError):

        issue(
            "SOE_EVIDENCE_INVALID",
            "Invalid frozen SOE evidence.",
        )

        return result()

    issues.extend(expected_issues)

    if (
        snapshot.get("soe_issues") != expected_issues
        or snapshot.get(
            "soe_classification_complete"
        ) is not (not expected_issues)
    ):

        issue(
            "SOE_CLASSIFICATION_EVIDENCE_MISMATCH",
            "Frozen classification evidence is inconsistent.",
        )

    blocked_components = {
        item.get("salary_component")
        for item in expected_issues
    }

    def add_detail(field, description, value, source):

        if field not in details:
            return

        details[field].append({
            "description": description,
            "amount": value,
            "source": source,
        })

    for row in earnings:

        if row.get("statistical_component"):
            continue

        name = row.get("salary_component")

        classification = row.get("soe_classification")

        value = amount(row.get("amount"))

        if value is None:

            issue(
                "SOE_INVALID_EARNING_AMOUNT",
                "Invalid or missing earning amount.",
                salary_component=name,
            )

            continue

        if name in blocked_components:

            unallocated += value
            continue

        if classification == "Fringe Benefit Breakdown":

            combined_fringe += value
            fringe_components += 1
            continue

        field = get_soe_financial_field(
            classification
        )

        if field is None:

            unallocated += value

            issue(
                "SOE_EARNING_UNALLOCATED",
                "Earning requires additional classification.",
                salary_component=name,
            )

            continue

        totals[field] += value
        allocated += value

        add_detail(
            field,
            name,
            value,
            "Frozen Salary Slip Earning",
        )

    fringe_details = []

    fringe_valid = True

    for row in snapshot.get("fringe_benefits", []):

        benefit_type = row.get("benefit_type")

        value = amount(row.get("taxable_value"))

        if (
            benefit_type not in FRINGE_TYPES
            or value is None
        ):

            fringe_valid = False

            issue(
                "SOE_FRINGE_DETAIL_INVALID",
                "Unknown or invalid fringe benefit.",
            )

            continue

        fringe_total += value

        fringe_details.append({
            "description": benefit_type,
            "amount": value,
            "source": "Frozen Fringe Benefit",
        })

    loan_references = set()

    for row in snapshot.get("loan_benefits", []):

        reference = row.get("loan_reference")

        value = amount(
            row.get("taxable_loan_benefit")
        )

        if (
            value is None
            or not reference
            or reference in loan_references
        ):

            fringe_valid = False

            issue(
                "SOE_LOAN_BENEFIT_INVALID",
                "Invalid or duplicate loan benefit evidence.",
            )

            continue

        loan_references.add(reference)

        fringe_total += value

        fringe_details.append({
            "description": "Loan Fringe Benefit",
            "amount": value,
            "source": "Frozen Loan Benefit",
        })

    recorded_fringe = amount(
        snapshot.get("fringe_benefit_total")
    )

    if (
        fringe_components > 1
        or recorded_fringe != combined_fringe
        or fringe_total != combined_fringe
    ):

        fringe_valid = False

        issue(
            "SOE_FRINGE_RECONCILIATION_FAILED",
            "Detailed fringe benefits do not reconcile.",
        )

    if fringe_valid:

        totals["fringe_benefits"] += fringe_total

        allocated += fringe_total

        details["fringe_benefits"].extend(
            fringe_details
        )

    else:

        unallocated += combined_fringe

    if unallocated:

        issue(
            "SOE_UNALLOCATED_BALANCE",
            "Some emoluments remain unallocated.",
        )

    # Independently reconcile all non-statistical
    # earnings against the financial allocation.
    expected_total = ZERO
    amounts_valid = True

    for row in earnings:

        if row.get("statistical_component"):
            continue

        value = amount(row.get("amount"))

        if value is None:
            amounts_valid = False
            continue

        expected_total += value

    if (
        not amounts_valid
        or allocated + unallocated != expected_total
        or sum(totals.values(), ZERO) != allocated
    ):

        issue(
            "SOE_FINANCIAL_RECONCILIATION_FAILED",
            "SOE allocation does not reconcile with earnings.",
        )

    for field, rows in details.items():

        detail_total = sum(
            (row["amount"] for row in rows),
            ZERO,
        )

        if detail_total != totals[field]:

            issue(
                "SOE_DETAIL_RECONCILIATION_FAILED",
                "SOE detail does not reconcile: " + field,
            )

    return result()
