"""Financial preparation for the MRA PACO return.

Consumes existing payroll evidence.
Does not calculate statutory liabilities.
Does not authorise production exports.
"""

from decimal import Decimal, InvalidOperation
from datetime import date


def issue(code, field, message):

    return {
        "code": code,
        "field": field,
        "message": message,
        "severity": "Blocking",
    }


def recorded_amount(row, field, issues):

    raw = row.get(field)

    if raw is None or raw == "":

        issues.append(
            issue(
                "RECORDED_AMOUNT_MISSING",
                field,
                "Recorded payroll amount is unavailable.",
            )
        )

        return None

    try:

        amount = Decimal(str(raw))

    except (InvalidOperation, ValueError, TypeError):

        amount = None

    if (
        amount is None
        or not amount.is_finite()
        or amount < 0
    ):

        issues.append(
            issue(
                "RECORDED_AMOUNT_INVALID",
                field,
                "Recorded amount requires review.",
            )
        )

        return None

    return amount


def combined_amount(
    row,
    employee_field,
    employer_field,
    issues,
):

    employee_amount = recorded_amount(
        row, employee_field, issues
    )

    employer_amount = recorded_amount(
        row, employer_field, issues
    )

    if (
        employee_amount is None
        or employer_amount is None
    ):

        return None

    return employee_amount + employer_amount


def prepare_earning_columns(row, values, issues):
    """
    Prepare provisional financial columns using
    verified payroll and frozen reporting evidence.

    Exceptional cases remain blocked.
    """

    if (
        row.get("mra_reporting_snapshot_available") is not True
        or row.get(
            "mra_reporting_classification_complete"
        ) is not True
        or row.get(
            "regular_contributions_verified"
        ) is not True
    ):

        return

    earnings = row.get("mra_frozen_earnings")

    if not isinstance(earnings, list) or not earnings:

        issues.append(
            issue(
                "PACO_EARNINGS_EVIDENCE_MISSING",
                "total_wage_bill",
                "Frozen earnings evidence is unavailable.",
            )
        )

        return

    totals = {
        "wage_before_relativity": Decimal(0),
        "relativity": Decimal(0),
        "emoluments": Decimal(0),
        "taxable_emoluments": Decimal(0),
        "cash_earnings": Decimal(0),
    }

    exceptional = False

    supported = {
        "Ordinary Earnings",
        "Travelling Allowance",
        "Fringe Benefit",
    }

    classified_transport = Decimal(0)
    classified_fringe = Decimal(0)

    for earning in earnings:

        if not isinstance(earning, dict):

            issues.append(
                issue(
                    "PACO_INVALID_EARNING_RECORD",
                    "total_wage_bill",
                    "Invalid frozen earning record.",
                )
            )

            exceptional = True
            continue

        statistical = earning.get(
            "statistical_component"
        )

        if statistical is True:
            continue

        if statistical is not False:

            issues.append(
                issue(
                    "PACO_INVALID_EARNING_FLAGS",
                    "total_wage_bill",
                    "Statistical component status is unknown.",
                )
            )

            exceptional = True
            continue

        classification = earning.get(
            "reporting_classification"
        )

        name = earning.get(
            "salary_component"
        ) or "Unknown earning"

        amount = recorded_amount(
            earning, "amount", issues
        )

        if amount is None:

            exceptional = True
            continue

        if earning.get("reporting_reviewed") is not True:

            issues.append(
                issue(
                    "PACO_EARNING_APPROVAL_REQUIRED",
                    "total_wage_bill",
                    "Reporting approval required for " + name,
                )
            )

            exceptional = True
            continue

        if classification not in supported:

            issues.append(
                issue(
                    "PACO_EXCEPTIONAL_EARNING_REVIEW",
                    "total_wage_bill",
                    "Separate financial mapping required for "
                    + name + " (" + str(classification) + ").",
                )
            )

            exceptional = True
            continue

        flags = (
            "is_tax_applicable",
            "exempted_from_income_tax",
            "do_not_include_in_total",
            "do_not_include_in_accounts",
        )

        if any(
            type(earning.get(flag)) is not bool
            for flag in flags
        ):

            issues.append(
                issue(
                    "PACO_INVALID_EARNING_FLAGS",
                    "total_wage_bill",
                    "Missing or invalid flags for " + name,
                )
            )

            exceptional = True
            continue

        statutory = earning.get(
            "statutory_classification"
        )

        if classification == "Travelling Allowance":

            if (
                not isinstance(statutory, dict)
                or statutory.get("transport_treatment") not in (
                    "Private Car Transport Allowance",
                    "Bus / Public Transport Fare",
                )
                or statutory.get("csg_treatment") != ""
                or earning["do_not_include_in_total"]
                or earning["do_not_include_in_accounts"]
            ):

                exceptional = True

                issues.append(
                    issue(
                        "PACO_TRANSPORT_CLASSIFICATION_CONFLICT",
                        "emoluments_excluding_travelling",
                        "Invalid frozen travelling allowance: "
                        + name,
                    )
                )

                continue

            classified_transport += amount
            totals["cash_earnings"] += amount

            continue

        if classification == "Fringe Benefit":

            if (
                not isinstance(statutory, dict)
                or statutory.get("csg_treatment") != ""
                or statutory.get("transport_treatment") != ""
                or not earning["do_not_include_in_total"]
                or not earning["do_not_include_in_accounts"]
                or not earning["is_tax_applicable"]
                or earning["exempted_from_income_tax"]
            ):

                exceptional = True

                issues.append(
                    issue(
                        "PACO_FRINGE_CLASSIFICATION_CONFLICT",
                        "emoluments_excluding_exemptions",
                        "Invalid non-cash fringe benefit: "
                        + name,
                    )
                )

                continue

            classified_fringe += amount

            totals["emoluments"] += amount
            totals["taxable_emoluments"] += amount

            continue

        if (
            earning["do_not_include_in_total"]
            or earning["do_not_include_in_accounts"]
            or not earning["is_tax_applicable"]
            or earning["exempted_from_income_tax"]
        ):

            issues.append(
                issue(
                    "PACO_ORDINARY_EARNING_REVIEW",
                    "total_wage_bill",
                    "Exceptional ordinary earning treatment: "
                    + name,
                )
            )

            exceptional = True
            continue

        statutory = earning.get(
            "statutory_classification"
        )

        if not isinstance(statutory, dict):

            exceptional = True

            issues.append(
                issue(
                    "PACO_STATUTORY_CLASSIFICATION_MISSING",
                    "total_wage_bill",
                    "Statutory classification missing for " + name,
                )
            )

            continue

        csg_treatment = statutory.get(
            "csg_treatment"
        )

        if (
            csg_treatment not in (
                "", "Regular Remuneration"
            )
            or statutory.get("transport_treatment") != ""
        ):

            exceptional = True

            issues.append(
                issue(
                    "PACO_STATUTORY_CLASSIFICATION_CONFLICT",
                    "total_wage_bill",
                    "Conflicting statutory treatment for " + name,
                )
            )

            continue

        totals["cash_earnings"] += amount
        totals["emoluments"] += amount
        totals["taxable_emoluments"] += amount

        if csg_treatment == "Regular Remuneration":

            totals["wage_before_relativity"] += amount

    if exceptional:
        return

    # This first implementation supports ordinary
    # remuneration only. Do not infer transport,
    # fringe benefit or EOY amounts from missing data.

    transport = row.get("mra_frozen_transport")
    eoy = row.get("mra_frozen_eoy_information")

    if (
        not isinstance(transport, dict)
        or not isinstance(eoy, dict)
    ):

        issues.append(
            issue(
                "PACO_AUXILIARY_EVIDENCE_MISSING",
                "total_wage_bill",
                "Transport or EOY evidence is missing.",
            )
        )

        return

    transport_amounts = {
        field: recorded_amount(
            transport, field, issues
        )
        for field in (
            "total",
            "exempt",
            "taxable",
        )
    }

    if any(
        amount is None
        for amount in transport_amounts.values()
    ):

        return

    if (
        transport_amounts["total"]
        != classified_transport
        or transport_amounts["total"]
        != (
            transport_amounts["exempt"]
            + transport_amounts["taxable"]
        )
    ):

        issues.append(
            issue(
                "PACO_TRANSPORT_RECONCILIATION_FAILED",
                "emoluments_excluding_travelling",
                "Transport earnings and exemption "
                "amounts do not reconcile.",
            )
        )

        return

    # Column 13 excludes travelling completely.
    # Column 19 includes the non-exempt portion.

    totals["taxable_emoluments"] += (
        transport_amounts["taxable"]
    )

    fringe = recorded_amount(
        row,
        "mra_frozen_fringe_benefit_total",
        issues,
    )

    if fringe != classified_fringe:

        issues.append(
            issue(
                "PACO_FRINGE_RECONCILIATION_FAILED",
                "emoluments_excluding_exemptions",
                "Frozen fringe benefit amounts "
                "do not reconcile.",
            )
        )

        return

    bonus_base = recorded_amount(
        eoy,
        "csg_qualifying_amount",
        issues,
    )

    if bonus_base != Decimal(0):

        issues.append(
            issue(
                "PACO_EOY_EVIDENCE_REVIEW",
                "eoy_qualifying_bonus",
                "Positive EOY bonus requires separate review.",
            )
        )

        return

    cash = recorded_amount(
        row,
        "mra_frozen_gross_cash_earnings",
        issues,
    )

    if cash != totals["cash_earnings"]:

        issues.append(
            issue(
                "PACO_CASH_EARNINGS_MISMATCH",
                "total_wage_bill",
                "Frozen earnings do not reconcile with gross cash.",
            )
        )

        return

    bases = row.get("contribution_bases")

    if not isinstance(bases, dict):

        issues.append(
            issue(
                "PACO_CONTRIBUTION_BASE_MISSING",
                "total_wage_bill",
                "Verified contribution bases are unavailable.",
            )
        )

        return

    csg_base = recorded_amount(
        bases, "csg", issues
    )

    wage_bill = totals["wage_before_relativity"]

    if csg_base != wage_bill:

        issues.append(
            issue(
                "PACO_WAGE_BILL_BASE_MISMATCH",
                "total_wage_bill",
                "Classified wages do not reconcile with "
                "the verified regular CSG base.",
            )
        )

        return

    if wage_bill <= 0:

        issues.append(
            issue(
                "PACO_ZERO_WAGE_REVIEW",
                "total_wage_bill",
                "Zero wage bill requires separate review.",
            )
        )

        return

    values.update({
        "wage_bill_before_relativity":
            totals["wage_before_relativity"],
        "wage_relativity_adjustment":
            totals["relativity"],
        "total_wage_bill":
            wage_bill,
        "emoluments_excluding_travelling":
            totals["emoluments"],
        "emoluments_excluding_exemptions":
            totals["taxable_emoluments"],
    })


def prepare_remaining_columns(row, values, issues):

    # HRDC applicability must come from verified
    # eligibility, not from the amount deducted.

    if row.get(
        "regular_contributions_verified"
    ) is True:

        eligibility = row.get(
            "statutory_eligibility"
        )

        if (
            isinstance(eligibility, dict)
            and type(eligibility.get("hrdc")) is bool
        ):

            values["levy_applicable"] = (
                "Y" if eligibility["hrdc"] else "N"
            )

        else:

            issues.append(
                issue(
                    "PACO_HRDC_ELIGIBILITY_MISSING",
                    "levy_applicable",
                    "Verified HRDC eligibility is missing.",
                )
            )

    # The PACO schema implemented by this application
    # applies from December 2024.

    start_date = row.get("start_date")

    if start_date:

        try:

            period = date.fromisoformat(
                str(start_date)
            )

        except (ValueError, TypeError):

            period = None

        if (
            period is not None
            and period >= date(2024, 12, 1)
        ):

            values["solidarity_levy"] = Decimal(0)

    if values["solidarity_levy"] is None:

        issues.append(
            issue(
                "PACO_PERIOD_REVIEW_REQUIRED",
                "solidarity_levy",
                "Applicable reporting period must be verified.",
            )
        )

    if (
        row.get("mra_reporting_snapshot_available")
        is not True
        or row.get(
            "mra_reporting_classification_complete"
        ) is not True
        or row.get(
            "regular_contributions_verified"
        ) is not True
    ):

        return

    earnings = row.get("mra_frozen_earnings")

    if not isinstance(earnings, list) or not earnings:
        return

    if any(
        not isinstance(earning, dict)
        for earning in earnings
    ):

        return

    bonus_rows = [
        earning
        for earning in earnings
        if (
            earning.get("reporting_classification")
            == "Prescribed EOY Bonus"
            or earning.get("salary_component")
            == "Statutory EOY Bonus"
        )
    ]

    eoy = row.get("mra_frozen_eoy_information")

    if not isinstance(eoy, dict):
        return

    base = recorded_amount(
        eoy,
        "csg_qualifying_amount",
        issues,
    )

    if base is None:
        return

    employee_csg = row.get("csg_employee_eoy")
    employer_csg = row.get("csg_employer_eoy")

    def absent_or_zero(value):

        if value is None:
            return True

        try:

            amount = Decimal(str(value))

            return (
                amount.is_finite()
                and amount == 0
            )

        except (
            InvalidOperation,
            ValueError,
            TypeError,
        ):

            return False

    # Zero EOY values can only be prepared when the
    # frozen evidence confirms no qualifying bonus,
    # no EOY earning and no recorded EOY contribution.

    if (
        not bonus_rows
        and base == 0
        and absent_or_zero(employee_csg)
        and absent_or_zero(employer_csg)
        and absent_or_zero(
            row.get("recorded_eoy_bonus")
        )
    ):

        values["eoy_qualifying_bonus"] = Decimal(0)
        values["eoy_csg"] = Decimal(0)

        return

    # Retain positive EOY cases for dedicated
    # entitlement and tax exemption reconciliation.

    issues.append(
        issue(
            "PACO_POSITIVE_EOY_REVIEW_REQUIRED",
            "eoy_qualifying_bonus",
            "Positive EOY bonus requires verified "
            "basic-salary entitlement and contribution evidence.",
        )
    )


def prepare_financial_columns(row):

    issues = []

    values = {
        "wage_bill_before_relativity": None,
        "wage_relativity_adjustment": None,
        "total_wage_bill": None,
        "regular_csg": None,
        "nsf": None,
        "levy_applicable": None,
        "emoluments_excluding_travelling": None,
        "paye": None,
        "solidarity_levy": None,
        "eoy_qualifying_bonus": None,
        "eoy_csg": None,
        "emoluments_excluding_exemptions": None,
    }

    if row.get(
        "regular_contributions_verified"
    ) is True:

        values["regular_csg"] = combined_amount(
            row,
            "csg_employee",
            "csg_employer",
            issues,
        )

        values["nsf"] = combined_amount(
            row,
            "nsf_employee",
            "nsf_employer",
            issues,
        )

    else:

        issues.append(
            issue(
                "PACO_CONTRIBUTION_EVIDENCE_REQUIRED",
                "regular_csg",
                "Verified regular contribution evidence "
                "is required.",
            )
        )

    if row.get("paye_snapshot_available") is True:

        values["paye"] = recorded_amount(
            row, "paye", issues
        )

    else:

        issues.append(
            issue(
                "PACO_PAYE_EVIDENCE_REQUIRED",
                "paye",
                "Verified PAYE evidence is required.",
            )
        )

    if row.get(
        "mra_reporting_snapshot_available"
    ) is not True:

        issues.append(
            issue(
                "PACO_REPORTING_EVIDENCE_REQUIRED",
                "total_wage_bill",
                "Frozen reporting classification "
                "evidence is required.",
            )
        )

    elif row.get(
        "mra_reporting_classification_complete"
    ) is not True:

        issues.append(
            issue(
                "PACO_CLASSIFICATION_REVIEW_REQUIRED",
                "total_wage_bill",
                "Reporting classification requires review.",
            )
        )

    if row.get(
        "production_payment_verified"
    ) is not True:

        issues.append(
            issue(
                "PACO_PAYMENT_REVIEW_REQUIRED",
                "paye",
                "Payment evidence requires verification.",
            )
        )

    # Explicitly withhold columns whose financial
    # mapping has not yet been implemented.

    prepare_earning_columns(row, values, issues)
    prepare_remaining_columns(row, values, issues)

    pending_fields = [
        field
        for field, value in values.items()
        if value is None
    ]

    if pending_fields:

        issues.append(
            issue(
                "PACO_FINANCIAL_MAPPING_INCOMPLETE",
                "total_wage_bill",
                "Some financial columns require further evidence.",
            )
        )

    return {
        "values": values,
        "issues": issues,
        "pending_fields": pending_fields,
        "financial_columns_complete": not pending_fields,
        "export_ready": False,
    }
