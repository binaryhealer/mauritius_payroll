from mauritius_payroll.payroll.paye_payment_history import (
    as_date,
    as_amount,
    get_income_year_bounds,
)


def get_regular_income_year_period(value):

    value = as_date(value)

    return (value.month - 7) % 12 + 1


def calculate_regular_paye_period_context(
    payroll_date,
    current_prescribed_bonus=0,
    previous_prescribed_bonus=0,
):

    payroll_date = as_date(payroll_date)

    current_bonus = as_amount(
        current_prescribed_bonus
    )

    previous_bonus = as_amount(
        previous_prescribed_bonus
    )

    if min(current_bonus, previous_bonus) < 0:
        raise ValueError(
            "Negative prescribed bonus requires manual review."
        )

    year_start, year_end = get_income_year_bounds(
        payroll_date
    )

    regular_periods = get_regular_income_year_period(
        payroll_date
    )

    bonus_previously_paid = previous_bonus > 0
    bonus_currently_paid = current_bonus > 0

    bonus_period = int(
        bonus_previously_paid or bonus_currently_paid
    )

    income_year_period = (
        regular_periods + bonus_period
    )

    return {
        "income_year_start": str(year_start),
        "income_year_end": str(year_end),
        "regular_periods": regular_periods,
        "bonus_period": bonus_period,
        "income_year_period": income_year_period,
        "previous_prescribed_bonus": previous_bonus,
        "current_prescribed_bonus": current_bonus,
        "bonus_previously_paid": bonus_previously_paid,
        "bonus_currently_paid": bonus_currently_paid,
        "new_bonus_period": int(
            bonus_currently_paid
            and not bonus_previously_paid
        ),
        "paye_periods": 13,
        "preview_only": True,
    }
