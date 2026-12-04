from mauritius_payroll.payroll.paye_payment_history import (
    as_date,
    as_amount,
)


def resolve_paye_authorisation(
    payment_date,
    monthly_taxable,
    threshold,
    fees_only=False,
    section_a=False,
    section_b=False,
    section_c=0,
    effective_date=None,
    revocation_date=None,
    evidence_verified=False,
    edf_present=False,
):

    payment_date = as_date(payment_date)
    taxable = as_amount(monthly_taxable)
    threshold = as_amount(threshold)
    section_c = as_amount(section_c or 0)

    if min(taxable, threshold) < 0:
        raise ValueError("Negative PAYE amounts are not supported.")

    if section_c not in (0, 15, 20):
        raise ValueError("Invalid Section C authorisation rate.")

    if edf_present:

        if fees_only:
            raise ValueError(
                "Fee-only director with EDF requires manual review."
            )

        return {
            "rate": 0,
            "section": None,
            "status": "EDF Applicable",
        }

    if not (section_a or section_b or section_c):

        return {
            "rate": 0,
            "section": None,
            "status": "No Authorisation",
        }

    if not effective_date:
        raise ValueError(
            "PAYE authorisation effective date is required."
        )

    effective_date = as_date(effective_date)

    if revocation_date:

        revocation_date = as_date(revocation_date)

        if revocation_date < effective_date:
            raise ValueError(
                "Revocation cannot precede authorisation."
            )

    if payment_date < effective_date:

        return {
            "rate": 0,
            "section": None,
            "status": "Not Yet Effective",
        }

    if (
        revocation_date
        and payment_date >= revocation_date
    ):

        return {
            "rate": 0,
            "section": None,
            "status": "Revoked",
        }

    if not evidence_verified:
        raise ValueError(
            "Signed PAYE authorisation evidence must be verified."
        )

    if fees_only:

        section = "A"
        rate = 20 if section_a else 0

    elif taxable > threshold:

        section = "B"
        rate = 20 if section_b else 0

    else:

        section = "C"
        rate = int(section_c)

    return {
        "rate": rate,
        "section": section,
        "status": (
            "Authorised"
            if rate
            else "No Election for Category"
        ),
    }
