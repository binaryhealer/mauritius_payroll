"""Annual exempt emoluments reporting evidence."""

from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)


ZERO = Decimal("0")

TRANSPORT_TREATMENTS = (
    "Private Car Transport Allowance",
    "Bus / Public Transport Fare",
)


def collect_exemption_evidence(snapshot):

    result = {
        "recorded_transport_total": None,
        "recorded_transport_exempt": None,
        "recorded_transport_taxable": None,
        "reconciled_transport_exemption": None,
        "other_exemption_candidates": [],
        "recorded_exempt_subtotal": None,
        "verified_roe_exempt_emoluments": None,
        "evidence_complete": False,
        "issues": [],
        "export_ready": False,
    }

    issues = result["issues"]

    if not snapshot:

        issues.append(make_issue(
            "ROE_EXEMPTION_SNAPSHOT_MISSING",
            "Annual exemption evidence is missing.",
        ))

        return result

    transport = snapshot.get("transport")

    if not isinstance(transport, dict):

        issues.append(make_issue(
            "ROE_TRANSPORT_EVIDENCE_MISSING",
            "Transport evidence is missing.",
        ))

        return result

    total = amount(transport.get("total"))
    exempt = amount(transport.get("exempt"))
    taxable = amount(transport.get("taxable"))

    result.update({
        "recorded_transport_total": total,
        "recorded_transport_exempt": exempt,
        "recorded_transport_taxable": taxable,
    })

    if any(
        value is None
        for value in (total, exempt, taxable)
    ):

        issues.append(make_issue(
            "ROE_TRANSPORT_AMOUNT_INVALID",
            "Transport amounts are incomplete or invalid.",
        ))

        return result

    transport_valid = True

    if total != exempt + taxable:

        transport_valid = False

        issues.append(make_issue(
            "ROE_TRANSPORT_SPLIT_MISMATCH",
            "Exempt and taxable transport do not reconcile.",
        ))

    transport_earnings = ZERO
    transport_types = set()

    earnings = snapshot.get("earnings")

    if not isinstance(earnings, list):

        issues.append(make_issue(
            "ROE_EXEMPTION_EARNINGS_MISSING",
            "Earning evidence is missing.",
        ))

        return result

    for row in earnings:

        if row.get("statistical_component"):
            continue

        name = row.get("salary_component")

        value = amount(row.get("amount"))

        if value is None:

            issues.append(make_issue(
                "ROE_EXEMPTION_EARNING_INVALID",
                "Earning amount is invalid.",
                salary_component=name,
            ))

            transport_valid = False
            continue

        treatment = row.get("transport_treatment") or ""

        if treatment:

            if treatment not in TRANSPORT_TREATMENTS:

                transport_valid = False

                issues.append(make_issue(
                    "ROE_UNKNOWN_TRANSPORT_TREATMENT",
                    "Unsupported transport treatment.",
                    salary_component=name,
                ))

                continue

            if value > ZERO:
                transport_types.add(treatment)

            transport_earnings += value

            if (
                row.get("statutory_reviewed") is not True
                or row.get("roe_reviewed") is not True
                or row.get("roe_classification")
                    != "Transport / Travelling"
            ):

                issues.append(make_issue(
                    "ROE_TRANSPORT_REVIEW_REQUIRED",
                    "Transport classification requires approval.",
                    salary_component=name,
                ))

            if (
                row.get("is_tax_applicable") is not True
                or row.get("exempted_from_income_tax")
            ):

                transport_valid = False

                issues.append(make_issue(
                    "ROE_TRANSPORT_TAX_FLAG_REVIEW",
                    "Transport tax flags require review.",
                    salary_component=name,
                ))

            continue

        if name in ("Bus Fare", "Transport Allowance"):

            transport_valid = False

            issues.append(make_issue(
                "ROE_TRANSPORT_TREATMENT_MISSING",
                "Standard transport component lacks treatment.",
                salary_component=name,
            ))

            continue

        if (
            row.get("is_tax_applicable") is not True
            or row.get("exempted_from_income_tax")
        ):

            if value > ZERO:

                result["other_exemption_candidates"].append({
                    "salary_component": name,
                    "amount": value,
                    "roe_classification":
                        row.get("roe_classification"),
                })

                issues.append(make_issue(
                    "ROE_OTHER_EXEMPTION_REVIEW",
                    "Confirm statutory exemption eligibility.",
                    salary_component=name,
                ))

    if transport_earnings != total:

        transport_valid = False

        issues.append(make_issue(
            "ROE_TRANSPORT_EARNINGS_MISMATCH",
            "Transport earnings do not reconcile "
            "with recorded transport evidence.",
        ))

    if len(transport_types) > 1:

        transport_valid = False

        issues.append(make_issue(
            "ROE_MIXED_TRANSPORT_REVIEW",
            "Multiple transport arrangements require review.",
        ))

    if (
        transport_types == {"Bus / Public Transport Fare"}
        and taxable != ZERO
    ):

        transport_valid = False

        issues.append(make_issue(
            "ROE_BUS_FARE_TREATMENT_MISMATCH",
            "Recorded bus fare exemption requires review.",
        ))

    if transport_valid:

        result["reconciled_transport_exemption"] = exempt

        result["recorded_exempt_subtotal"] = exempt

    if snapshot.get("classification_complete") is not True:

        issues.append(make_issue(
            "ROE_EXEMPTION_CLASSIFICATION_INCOMPLETE",
            "Annual earnings classification is incomplete.",
        ))

    result["evidence_complete"] = not issues

    # Recorded or reconciled amounts are not automatically
    # verified statutory declaration amounts.
    #
    # Payment attribution, statutory eligibility and historical
    # approval are handled by the annual reporting review layer.

    return result
