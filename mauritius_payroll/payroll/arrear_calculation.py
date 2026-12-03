"""
Mauritius retrospective statutory contribution calculations.

This module calculates contribution adjustments without
modifying historical Salary Slips or posting payroll entries.
"""

from decimal import Decimal, ROUND_HALF_UP

from mauritius_payroll.payroll.salary_slip import (
    calculate_mauritius_contribution_amount,
)


CONTRIBUTION_COMPONENTS = (
    "CSG Employee",
    "CSG Employer",
    "NSF Employee",
    "NSF Employer",
    "HRDC Training Levy",
    "PRGF Employer",
)


def money(value):
    return Decimal(str(value or 0)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def calculate_monthly_contributions(
    bases,
    rules,
    eligibility,
    precision=2,
):
    """
    Calculate statutory contributions from explicitly
    supplied contribution bases and eligibility.

    No current Employee or Salary Structure Assignment
    information is retrieved by this function.
    """

    required_bases = (
        "csg",
        "nsf",
        "hrdc",
        "prgf",
    )

    required_eligibility = (
        "csg",
        "nsf",
        "hrdc",
        "prgf",
    )

    for key in required_bases:
        if key not in bases or bases[key] is None:
            raise ValueError(
                f"Missing contribution base: {key}"
            )

        if money(bases[key]) < 0:
            raise ValueError(
                f"Negative contribution base: {key}"
            )

    for key in required_eligibility:
        if (
            key not in eligibility
            or not isinstance(eligibility[key], bool)
        ):
            raise ValueError(
                f"Unconfirmed eligibility: {key}"
            )

    result = {
        component: 0.0
        for component in CONTRIBUTION_COMPONENTS
    }

    csg_base = money(bases["csg"])
    nsf_base = money(bases["nsf"])
    hrdc_base = money(bases["hrdc"])
    prgf_base = money(bases["prgf"])

    # Regular CSG: employee and employer.

    if eligibility["csg"] and csg_base > 0:

        lower_band = (
            csg_base <= money(rules.csg_threshold)
        )

        employee_rate = (
            rules.csg_employee_lower_rate
            if lower_band
            else rules.csg_employee_upper_rate
        )

        employer_rate = (
            rules.csg_employer_lower_rate
            if lower_band
            else rules.csg_employer_upper_rate
        )

        result["CSG Employee"] = (
            calculate_mauritius_contribution_amount(
                csg_base,
                employee_rate,
                precision,
            )
        )

        result["CSG Employer"] = (
            calculate_mauritius_contribution_amount(
                csg_base,
                employer_rate,
                precision,
            )
        )

    # NSF: statutory minimum and maximum bases.

    if eligibility["nsf"] and nsf_base > 0:

        insured_base = min(
            max(
                nsf_base,
                money(rules.nsf_minimum_base),
            ),
            money(rules.nsf_maximum_base),
        )

        result["NSF Employee"] = (
            calculate_mauritius_contribution_amount(
                insured_base,
                rules.nsf_employee_rate,
                0,
            )
        )

        result["NSF Employer"] = (
            calculate_mauritius_contribution_amount(
                insured_base,
                rules.nsf_employer_rate,
                0,
            )
        )

    # HRDC Training Levy.

    if eligibility["hrdc"] and hrdc_base > 0:

        result["HRDC Training Levy"] = (
            calculate_mauritius_contribution_amount(
                hrdc_base,
                rules.hrdc_rate,
                precision,
            )
        )

    # PRGF: historical eligibility supplied separately.

    if eligibility["prgf"] and prgf_base > 0:

        result["PRGF Employer"] = (
            calculate_mauritius_contribution_amount(
                prgf_base,
                rules.prgf_rate,
                precision,
            )
        )

    return result


def calculate_contribution_adjustments(
    original_bases,
    revised_bases,
    rules,
    original_eligibility,
    revised_eligibility,
    precision=2,
):
    """
    Compare original and revised statutory liabilities.

    The caller must separately verify historical records
    and previously accounted adjustments.
    """

    original = calculate_monthly_contributions(
        original_bases,
        rules,
        original_eligibility,
        precision,
    )

    revised = calculate_monthly_contributions(
        revised_bases,
        rules,
        revised_eligibility,
        precision,
    )

    result = {}

    for component in CONTRIBUTION_COMPONENTS:

        difference = (
            money(revised[component])
            - money(original[component])
        )

        result[component] = {
            "original": original[component],
            "revised": revised[component],
            "adjustment": float(difference),
        }

    return result
