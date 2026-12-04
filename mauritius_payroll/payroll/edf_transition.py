from decimal import Decimal, InvalidOperation


def as_relief_amount(value):

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid EDF relief amount.")

    if not amount.is_finite() or amount < 0:
        raise ValueError(
            "EDF relief must be finite and non-negative."
        )

    return amount


def calculate_edf_transition(
    annual_relief,
    previous_relief,
    temporary_periods,
    current_period,
    total_periods=13,
):
    """
    Calculate cumulative EDF relief following temporary
    previous-income-year EDF relief.

    Regulation 22(4)(f)(iii).

    This calculation assumes that eligibility and the
    historical relief evidence have already been verified.
    """

    annual = as_relief_amount(annual_relief)

    previous = as_relief_amount(previous_relief)

    if total_periods != 13:

        raise ValueError(
            "EDF transition requires 13 PAYE periods."
        )

    if temporary_periods not in (1, 2):

        raise ValueError(
            "Temporary EDF periods must be one or two."
        )

    if (
        not isinstance(current_period, int)
        or current_period <= temporary_periods
        or current_period > total_periods
    ):

        raise ValueError(
            "Invalid EDF transition calculation period."
        )

    remaining_relief = annual - previous

    if remaining_relief < 0:

        raise ValueError(
            "Previous temporary EDF relief exceeds "
            "the new annual declaration. "
            "Manual review is required."
        )

    remaining_periods = (
        total_periods - temporary_periods
    )

    elapsed_periods = (
        current_period - temporary_periods
    )

    monthly_relief = (
        remaining_relief
        / Decimal(remaining_periods)
    )

    cumulative_relief = (
        previous
        + monthly_relief * Decimal(elapsed_periods)
    )

    if current_period == total_periods:

        cumulative_relief = annual

    return {
        "annual_relief": annual,
        "previous_temporary_relief": previous,
        "temporary_periods": temporary_periods,
        "remaining_relief": remaining_relief,
        "remaining_periods": remaining_periods,
        "monthly_relief": monthly_relief,
        "cumulative_relief": cumulative_relief,
    }
