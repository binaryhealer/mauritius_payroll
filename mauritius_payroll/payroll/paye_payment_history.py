from datetime import date
from decimal import Decimal, InvalidOperation


def as_date(value):

    if isinstance(value, date):
        return date(value.year, value.month, value.day)

    return date.fromisoformat(str(value))


def as_amount(value):

    try:
        result = Decimal(str(value if value is not None else 0))

    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid payroll amount.")

    if not result.is_finite():
        raise ValueError("Payroll amount must be finite.")

    return result


def get_income_year_bounds(value):

    value = as_date(value)

    year = value.year if value.month >= 7 else value.year - 1

    return date(year, 7, 1), date(year + 1, 6, 30)


def summarise_payment_history(
    events,
    employee,
    company,
    payment_date,
    current_reference=None,
):

    payment_date = as_date(payment_date)

    year_start, year_end = get_income_year_bounds(
        payment_date
    )

    result = {
        "previous_taxable": Decimal("0"),
        "previous_paye": Decimal("0"),
        "same_month_taxable": Decimal("0"),
        "same_month_paye": Decimal("0"),
        "previous_prescribed_bonus": Decimal("0"),
        "references": [],
    }

    seen = set()

    for event in events:

        if event.get("employee") != employee:
            continue

        if event.get("company") != company:
            continue

        if event.get("docstatus") != 1:
            continue

        reference = event.get("reference")

        if not reference:
            raise ValueError("Payment reference is required.")

        if reference == current_reference:
            continue

        event_date = as_date(event["payment_date"])

        if not year_start <= event_date <= year_end:
            continue

        if event_date > payment_date:
            continue

        if reference in seen:
            raise ValueError(
                f"Duplicate payment reference: {reference}"
            )

        seen.add(reference)

        taxable = as_amount(
            event.get("taxable_emoluments")
        )

        paye = as_amount(event.get("paye"))

        bonus = as_amount(
            event.get("prescribed_bonus")
        )

        if min(taxable, paye, bonus) < 0:
            raise ValueError(
                "Negative payment history requires manual review."
            )

        result["previous_taxable"] += taxable
        result["previous_paye"] += paye
        result["previous_prescribed_bonus"] += bonus

        if (
            event_date.year == payment_date.year
            and event_date.month == payment_date.month
        ):

            result["same_month_taxable"] += taxable
            result["same_month_paye"] += paye

        result["references"].append(reference)

    result["references"].sort()

    return result
