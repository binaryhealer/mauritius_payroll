from decimal import Decimal, InvalidOperation, ROUND_FLOOR


# Income Tax Regulations 1996
# Regulation 22(4), Fourteenth Schedule
# Government Notice No. 157 of 2026
# Published cumulative band widths.

SCHEDULE_EFFECTIVE_FROM = "2026-09-09"

FIRST_BAND_WIDTHS = (
    38462,
    76924,
    115386,
    153848,
    192310,
    230772,
    269234,
    307696,
    346158,
    384620,
    423082,
    461544,
    500000,
)

THIRD_BAND_WIDTHS = (
    846154,
    1692308,
    2538462,
    3384615,
    4230769,
    5076923,
    5923077,
    6769231,
    7615385,
    8461539,
    9307692,
    10153846,
    11000000,
)


def as_decimal(value):

    try:
        amount = Decimal(str(value))

    except (InvalidOperation, ValueError, TypeError):

        raise ValueError("Invalid PAYE amount.")

    if not amount.is_finite():

        raise ValueError("PAYE amount must be finite.")

    return amount


def get_cumulative_tax_bands_2026(period_number):

    if (
        type(period_number) is not int
        or not 1 <= period_number <= 13
    ):

        raise ValueError(
            "PAYE period must be between 1 and 13."
        )

    index = period_number - 1

    first = Decimal(FIRST_BAND_WIDTHS[index])

    third = Decimal(THIRD_BAND_WIDTHS[index])

    return (
        (first, Decimal("0.00")),
        (first, Decimal("0.10")),
        (third, Decimal("0.20")),
        (None, Decimal("0.35")),
    )


def calculate_schedule_tax_2026(
    chargeable_income,
    period_number,
):

    bands = get_cumulative_tax_bands_2026(
        period_number
    )

    remaining = max(
        Decimal(0),
        as_decimal(chargeable_income),
    )

    tax = Decimal(0)

    for width, rate in bands:

        if remaining <= 0:
            break

        taxable = (
            remaining
            if width is None
            else min(remaining, width)
        )

        tax += taxable * rate

        remaining -= taxable

    return tax


def calculate_schedule_withholding_2026(
    chargeable_income,
    period_number,
    previous_paye=0,
):

    previous = as_decimal(previous_paye)

    if previous < 0:

        raise ValueError(
            "Previous PAYE cannot be negative."
        )

    cumulative_tax = calculate_schedule_tax_2026(
        chargeable_income,
        period_number,
    )

    withholding = max(
        Decimal(0),
        cumulative_tax - previous,
    )

    return withholding.to_integral_value(
        rounding=ROUND_FLOOR
    )


# Historical Fourteenth Schedule:
# GN 95 of 2025, effective 4 October 2025.
#
# Revised Fourteenth Schedule:
# GN 157 of 2026, effective 9 September 2026.
#
# Source: Income Tax Regulations 1996,
# consolidated November 2026, pages 56 and 102-103.

PREVIOUS_SCHEDULE_EFFECTIVE_FROM = "2025-10-04"


def get_effective_schedule_bands(
    period_number,
    calculation_date,
):

    from datetime import date, datetime

    if isinstance(calculation_date, datetime):
        calculation_date = calculation_date.date()

    if isinstance(calculation_date, str):
        calculation_date = date.fromisoformat(
            calculation_date
        )

    if not isinstance(calculation_date, date):
        raise ValueError(
            "A valid PAYE calculation date is required."
        )

    revised_from = date.fromisoformat(
        SCHEDULE_EFFECTIVE_FROM
    )

    previous_from = date.fromisoformat(
        PREVIOUS_SCHEDULE_EFFECTIVE_FROM
    )

    bands = get_cumulative_tax_bands_2026(
        period_number
    )

    if calculation_date >= revised_from:

        return bands

    if calculation_date >= previous_from:

        return (
            bands[0],
            bands[1],
            (None, Decimal("0.20")),
        )

    raise ValueError(
        "Earlier PAYE schedules require "
        "separate historical configuration."
    )


def calculate_effective_schedule_tax(
    chargeable_income,
    period_number,
    calculation_date,
):

    bands = get_effective_schedule_bands(
        period_number,
        calculation_date,
    )

    remaining = max(
        Decimal(0),
        as_decimal(chargeable_income),
    )

    tax = Decimal(0)

    for width, rate in bands:

        if remaining <= 0:
            break

        taxable = (
            remaining
            if width is None
            else min(remaining, width)
        )

        tax += taxable * rate

        remaining -= taxable

    return tax
