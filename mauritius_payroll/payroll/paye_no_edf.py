from decimal import Decimal, ROUND_FLOOR

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


def calculate_no_edf_payment(
    current_taxable,
    previous_month_taxable=0,
    previous_month_paye=0,
    threshold=38462,
    default_rate=15,
    election_rate=0,
    fees_only=False,
    prescribed_bonus=0,
):

    current = as_amount(current_taxable)
    previous = as_amount(previous_month_taxable)
    previous_paye = as_amount(previous_month_paye)

    threshold = as_amount(threshold)
    default_rate = as_amount(default_rate)
    election_rate = as_amount(election_rate)

    if min(current, previous, previous_paye, threshold) < 0:
        raise ValueError(
            "Negative PAYE inputs require manual review."
        )

    if election_rate not in (
        Decimal("0"),
        Decimal("15"),
        Decimal("20"),
    ):
        raise ValueError(
            "PAYE election must be blank, 15 or 20."
        )

    if not Decimal("0") < default_rate <= Decimal("100"):
        raise ValueError("Invalid default PAYE rate.")

    bonus = as_amount(prescribed_bonus)

    if bonus < 0 or bonus > current:
        raise ValueError(
            "Invalid prescribed EOY bonus amount."
        )

    if bonus and (
        previous or previous_paye
        or fees_only or election_rate
        or current == bonus
    ):
        raise ValueError(
            "Prescribed bonus with separate payments, "
            "director fees or PAYE elections requires "
            "manual review."
        )

    cumulative_taxable = previous + current

    # A prescribed bonus is a separate PAYE period.
    # Do not use it to determine whether an ordinary
    # employee exceeds the monthly PAYE threshold.
    regular_taxable = cumulative_taxable - bonus

    if election_rate:

        rate = election_rate

    elif fees_only or regular_taxable > threshold:

        rate = default_rate

    else:

        rate = Decimal("0")

    cumulative_paye = (
        cumulative_taxable * rate / Decimal("100")
    ).to_integral_value(rounding=ROUND_FLOOR)

    current_paye = max(
        Decimal("0"),
        cumulative_paye - previous_paye,
    )

    return {
        "current_taxable": current,
        "previous_month_taxable": previous,
        "cumulative_month_taxable": cumulative_taxable,
        "threshold": threshold,
        "prescribed_bonus": bonus,
        "regular_taxable": regular_taxable,
        "prescribed_bonus_exempt_from_withholding": bool(
            bonus and not rate
        ),
        "fees_only": bool(fees_only),
        "rate": rate,
        "cumulative_month_paye": cumulative_paye,
        "previous_month_paye": previous_paye,
        "current_paye": current_paye,
        "excess_previous_paye": max(
            Decimal("0"),
            previous_paye - cumulative_paye,
        ),
    }
