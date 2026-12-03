from decimal import Decimal, InvalidOperation


def as_decimal(value, label):

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{label} must be a valid number.")

    if not result.is_finite():
        raise ValueError(f"{label} must be a finite number.")

    return result


def validate_tax_bands(rows):

    rows = list(rows or [])

    if not rows:
        raise ValueError("At least one PAYE tax band is required.")

    previous_end = None
    previous_rate = None
    result = []

    for index, row in enumerate(rows, start=1):

        start = as_decimal(
            row.get("from_amount"),
            f"Band {index}: From Amount",
        )

        end = as_decimal(
            row.get("to_amount") or 0,
            f"Band {index}: To Amount",
        )

        rate = as_decimal(
            row.get("tax_rate"),
            f"Band {index}: Tax Rate",
        )

        raw_open = row.get("open_ended", 0)

        if str(raw_open) not in (
            "0", "1", "False", "True"
        ):
            raise ValueError(
                f"Band {index}: Invalid open-ended setting."
            )

        open_ended = str(raw_open) in ("1", "True")

        if start < 0 or end < 0:
            raise ValueError(
                f"Band {index}: Income limits cannot be negative."
            )

        if start != start.to_integral_value():
            raise ValueError(
                f"Band {index}: From Amount must be a whole rupee."
            )

        if end != end.to_integral_value():
            raise ValueError(
                f"Band {index}: To Amount must be a whole rupee."
            )

        if rate < 0 or rate > 100:
            raise ValueError(
                f"Band {index}: Tax rate must be between 0 and 100."
            )

        if index == 1 and start != 0:
            raise ValueError(
                "The first PAYE tax band must start at zero."
            )

        if previous_end is not None:

            if start != previous_end + 1:
                raise ValueError(
                    f"Band {index}: Tax bands overlap "
                    "or contain a gap."
                )

        if previous_rate is not None and rate < previous_rate:
            raise ValueError(
                f"Band {index}: Tax rates must not decrease."
            )

        if open_ended:

            if index != len(rows):
                raise ValueError(
                    "Only the final PAYE band can be open-ended."
                )

            if end != 0:
                raise ValueError(
                    "An open-ended PAYE band must have "
                    "a zero or blank To Amount."
                )

        else:

            if index == len(rows):
                raise ValueError(
                    "The final PAYE band must be open-ended."
                )

            if end < start:
                raise ValueError(
                    f"Band {index}: To Amount is below From Amount."
                )

        result.append({
            "from_amount": start,
            "to_amount": end,
            "tax_rate": rate,
            "open_ended": int(open_ended),
        })

        previous_end = end
        previous_rate = rate

    return result


def get_native_income_tax_bands(rows):

    return [
        {
            "from_amount": float(row["from_amount"]),
            "to_amount": (
                0 if row["open_ended"]
                else float(row["to_amount"])
            ),
            "percent_deduction": float(row["tax_rate"]),
        }
        for row in validate_tax_bands(rows)
    ]
