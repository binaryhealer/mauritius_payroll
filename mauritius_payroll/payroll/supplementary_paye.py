from decimal import Decimal, ROUND_FLOOR

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)

from mauritius_payroll.payroll.paye_no_edf import (
    calculate_no_edf_payment,
)


def calculate_supplementary_no_edf_paye(
    current_taxable,
    history,
    threshold=38462,
    default_rate=15,
    election_rate=0,
):
    """
    Calculate current no-EDF withholding using earlier
    payments within the same calendar month.

    History must be verified by the calling service.
    This function does not recognise or post payments.
    """

    if history.get("verified") is not True:

        raise ValueError(
            "Verified payment history is required."
        )

    result = calculate_no_edf_payment(
        current_taxable=current_taxable,
        previous_month_taxable=history[
            "same_month_taxable"
        ],
        previous_month_paye=history[
            "same_month_paye"
        ],
        threshold=threshold,
        default_rate=default_rate,
        election_rate=election_rate,
    )

    result["method"] = "No EDF Flat Withholding"

    return result


def calculate_supplementary_edf_paye(
    current_taxable,
    history,
    cumulative_relief,
    tax_band_period,
    cumulative_tax_calculator,
):
    """
    Calculate PAYE for an additional remuneration payment
    using cumulative income-year earnings and PAYE.

    The caller supplies the applicable cumulative relief,
    statutory period and effective tax calculation method.

    No additional EDF period is allocated automatically.
    """

    if history.get("verified") is not True:

        raise ValueError(
            "Verified payment history is required."
        )

    current = as_amount(current_taxable)

    previous_taxable = as_amount(
        history["previous_taxable"]
    )

    previous_paye = as_amount(
        history["previous_paye"]
    )

    relief = as_amount(cumulative_relief)

    if min(
        current,
        previous_taxable,
        previous_paye,
        relief,
    ) < 0:

        raise ValueError(
            "Negative PAYE inputs require manual review."
        )

    if (
        type(tax_band_period) is not int
        or not 1 <= tax_band_period <= 13
    ):

        raise ValueError(
            "Invalid cumulative PAYE period."
        )

    cumulative_taxable = (
        previous_taxable + current
    )

    chargeable = max(
        Decimal(0),
        cumulative_taxable - relief,
    )

    cumulative_tax = as_amount(
        cumulative_tax_calculator(
            chargeable,
            tax_band_period,
        )
    )

    if cumulative_tax < 0:

        raise ValueError(
            "Cumulative tax cannot be negative."
        )

    current_paye = max(
        Decimal(0),
        cumulative_tax - previous_paye,
    ).to_integral_value(
        rounding=ROUND_FLOOR
    )

    return {
        "method": "Cumulative EDF PAYE",
        "current_taxable": current,
        "previous_taxable": previous_taxable,
        "cumulative_taxable": cumulative_taxable,
        "cumulative_edf_relief": relief,
        "cumulative_chargeable": chargeable,
        "tax_band_period": tax_band_period,
        "cumulative_tax": cumulative_tax,
        "previous_paye": previous_paye,
        "current_paye": current_paye,
        "excess_previous_paye": max(
            Decimal(0),
            previous_paye - cumulative_tax,
        ),
    }
