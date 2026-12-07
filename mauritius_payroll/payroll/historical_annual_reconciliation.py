"""Historical annual reporting financial reconciliation."""

from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)


ZERO = Decimal("0")


CASH_FIELDS = (
    "salary_wages_allowances_bonus",
    "entertainment_allowance",
    "transport_travelling",
    "other_expense_reimbursement",
    "lump_sum",
    "retirement_pension_annuity",
)


BENEFIT_FIELDS = (
    "car_benefit",
    "house_benefit",
    "tax_benefit",
    "other_benefit",
)


def reconcile_historical_annual(
    source,
    financials,
    categories_confirmed=False,
):

    issues = []

    result = {
        "classified_cash": None,
        "classified_benefits": None,
        "classified_total": None,
        "cash_difference": None,
        "benefit_difference": None,
        "total_difference": None,
        "paye_difference": None,
        "missing_categories": [],
        "financials_reconciled": False,
        "issues": issues,
        "export_ready": False,
    }

    values = {}

    for fieldname in (
        CASH_FIELDS
        + BENEFIT_FIELDS
        + (
            "exempt_emoluments",
            "verified_recorded_paye",
        )
    ):

        raw = financials.get(fieldname)
        value = amount(raw)

        if value is None:

            if raw is None or raw == "":

                result["missing_categories"].append(
                    fieldname
                )

                if categories_confirmed is True:
                    value = ZERO

            else:

                issues.append(make_issue(
                    "HISTORICAL_INVALID_AMOUNT",
                    "Invalid financial amount.",
                    fieldname=fieldname,
                ))

        values[fieldname] = value

    if categories_confirmed is not True:

        issues.append(make_issue(
            "HISTORICAL_CATEGORIES_UNCONFIRMED",
            "Confirm all financial categories "
            "and intentional zero amounts.",
        ))

    if any(
        value is None
        for value in values.values()
    ):

        issues.append(make_issue(
            "HISTORICAL_FINANCIALS_INCOMPLETE",
            "Financial breakdown is incomplete.",
        ))

    for fields, key in (
        (CASH_FIELDS, "classified_cash"),
        (BENEFIT_FIELDS, "classified_benefits"),
    ):

        if all(
            values[fieldname] is not None
            for fieldname in fields
        ):

            result[key] = sum(
                (
                    values[fieldname]
                    for fieldname in fields
                ),
                ZERO,
            )

    cash = result["classified_cash"]
    benefits = result["classified_benefits"]

    if cash is not None and benefits is not None:

        result["classified_total"] = cash + benefits

    original_cash = amount(
        source.get("recorded_gross_cash")
    )

    original_benefits = amount(
        source.get("recorded_fringe_benefits")
    )

    original_paye = amount(
        source.get("recorded_paye")
    )

    for original, classified, key, code in (
        (
            original_cash,
            cash,
            "cash_difference",
            "HISTORICAL_CASH_MISMATCH",
        ),
        (
            original_benefits,
            benefits,
            "benefit_difference",
            "HISTORICAL_BENEFIT_MISMATCH",
        ),
        (
            original_paye,
            values["verified_recorded_paye"],
            "paye_difference",
            "HISTORICAL_PAYE_MISMATCH",
        ),
    ):

        if original is None:

            issues.append(make_issue(
                "HISTORICAL_ORIGINAL_AMOUNT_UNKNOWN",
                "Original financial evidence is missing.",
                reconciliation_field=key,
            ))

            continue

        if classified is None:
            continue

        difference = classified - original

        result[key] = difference

        if difference != ZERO:

            issues.append(make_issue(
                code,
                "Classified amount differs from "
                "the original recorded amount.",
                difference=str(difference),
            ))

    if (
        result["cash_difference"] is not None
        and result["benefit_difference"] is not None
    ):

        result["total_difference"] = (
            result["cash_difference"]
            + result["benefit_difference"]
        )

    exempt = values["exempt_emoluments"]
    total = result["classified_total"]

    if (
        exempt is not None
        and total is not None
        and exempt > total
    ):

        issues.append(make_issue(
            "HISTORICAL_EXEMPT_AMOUNT_EXCESS",
            "Exempt emoluments exceed "
            "total classified emoluments.",
        ))

    for issue in source.get("issues", []):

        if issue["code"] == "HISTORICAL_OPENING_GROSS_REVIEW":

            issues.append(issue)

    result["financials_reconciled"] = not issues

    return result
