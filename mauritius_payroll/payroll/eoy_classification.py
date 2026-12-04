import frappe

from collections import Counter
from frappe import _
from frappe.utils import cint, flt


EOY_FIELD = (
    "custom_mauritius_eoy_bonus_qualifying_earning"
)

CSG_FIELD = "custom_mauritius_csg_treatment"


def get_eoy_classified_earnings(
    salary_slip,
    basic_only=False,
):
    """Use frozen classifications for submitted payroll.

    Draft payroll uses current reviewed classifications.
    Missing historical snapshots require manual review.
    """

    if cint(salary_slip.docstatus) == 1:

        from mauritius_payroll.payroll.statutory_snapshot import (
            get_submitted_statutory_snapshot,
        )

        snapshot = get_submitted_statutory_snapshot(
            salary_slip
        )

        if snapshot is None:

            from mauritius_payroll.payroll.historical_eoy_verification import (
                get_submitted_historical_eoy_verification,
            )

            verification = (
                get_submitted_historical_eoy_verification(
                    salary_slip
                )
            )

            if verification is None:

                frappe.throw(
                    _(
                        "Historical statutory snapshot is missing "
                        "for Salary Slip {0}. Historical EOY "
                        "classification requires manual review. "
                        "Create and submit a Mauritius Historical "
                        "EOY Verification."
                    ).format(salary_slip.name)
                )

            fieldname = (
                "eoy_csg_qualifying_basic"
                if basic_only
                else "eoy_qualifying_earnings"
            )

            return flt(verification[fieldname])

        rows = snapshot.get("earnings")

        if not isinstance(rows, list):
            frappe.throw(
                _("Historical earning classifications are missing.")
            )

        for row in rows:

            if (
                not isinstance(row, dict)
                or not row.get("salary_component")
                or "amount" not in row
                or not isinstance(
                    row.get("classification"), dict
                )
                or EOY_FIELD not in row["classification"]
                or CSG_FIELD not in row["classification"]
            ):
                frappe.throw(
                    _("Incomplete historical earning classification.")
                )

        historical_amounts = Counter(
            (
                row["salary_component"],
                flt(row["amount"]),
            )
            for row in rows
        )

        submitted_amounts = Counter(
            (
                row.salary_component,
                flt(row.amount),
            )
            for row in salary_slip.get("earnings", [])
        )

        if historical_amounts != submitted_amounts:
            frappe.throw(
                _(
                    "Historical earning amounts do not match "
                    "the submitted Salary Slip."
                )
            )

        total = 0.0

        for row in rows:

            classification = row["classification"]

            if not cint(classification.get(EOY_FIELD)):
                continue

            if basic_only and (
                classification.get(CSG_FIELD)
                != "Regular Remuneration"
            ):
                continue

            total += flt(row["amount"])

        return total

    if cint(salary_slip.docstatus) != 0:
        frappe.throw(
            _("Cancelled payroll cannot contribute to EOY earnings.")
        )

    from mauritius_payroll.payroll.salary_component import (
        validate_salary_slip_classification_review,
    )

    validate_salary_slip_classification_review(
        salary_slip
    )

    total = 0.0

    for row in salary_slip.get("earnings", []):

        component = frappe.get_cached_doc(
            "Salary Component",
            row.salary_component,
        )

        if not cint(component.get(EOY_FIELD)):
            continue

        if basic_only and (
            component.get(CSG_FIELD)
            != "Regular Remuneration"
        ):
            continue

        total += flt(row.amount)

    return total


def get_historical_prescribed_bonus_amount(
    salary_slip,
):
    """
    Retrieve historical prescribed EOY bonus earnings.

    Submitted snapshots preserve the original component
    classification.

    Legacy payroll supports the original standard
    Statutory EOY Bonus component without consulting
    current Salary Component settings.

    This does not verify the historical CSG base.
    """

    from decimal import Decimal

    from mauritius_payroll.payroll.statutory_snapshot import (
        get_submitted_statutory_snapshot,
    )

    from mauritius_payroll.payroll.eoy_csg import (
        round_eoy_csg_amount,
    )

    if cint(salary_slip.docstatus) != 1:
        frappe.throw(
            "Historical EOY bonus requires a "
            "submitted Salary Slip."
        )

    snapshot = get_submitted_statutory_snapshot(
        salary_slip
    )

    total = Decimal("0")

    if snapshot is None:

        # Legacy compatibility is deliberately restricted
        # to the original standard bonus component name.

        for row in salary_slip.get("earnings", []):

            if row.salary_component != "Statutory EOY Bonus":
                continue

            amount = Decimal(
                str(row.amount or 0)
            )

            if not amount.is_finite() or amount < 0:
                frappe.throw(
                    "Invalid historical prescribed "
                    "bonus amount on " + salary_slip.name
                )

            total += amount

        return round_eoy_csg_amount(total)

    rows = snapshot.get("earnings")

    if not isinstance(rows, list):
        frappe.throw(
            "Historical earning classifications "
            "are missing."
        )

    for row in rows:

        if (
            not isinstance(row, dict)
            or not row.get("salary_component")
            or "amount" not in row
            or not isinstance(
                row.get("classification"), dict
            )
            or CSG_FIELD not in row["classification"]
        ):
            frappe.throw(
                "Incomplete historical bonus "
                "classification."
            )

    historical_amounts = Counter(
        (
            row["salary_component"],
            flt(row["amount"]),
        )
        for row in rows
    )

    submitted_amounts = Counter(
        (
            row.salary_component,
            flt(row.amount),
        )
        for row in salary_slip.get("earnings", [])
    )

    if historical_amounts != submitted_amounts:
        frappe.throw(
            "Historical earning amounts do not "
            "match the submitted Salary Slip."
        )

    for row in rows:

        treatment = row["classification"].get(
            CSG_FIELD
        )

        if treatment not in (
            "",
            None,
            "Regular Remuneration",
            "Prescribed EOY Bonus",
        ):
            frappe.throw(
                "Unknown historical CSG classification."
            )

        if (
            row["salary_component"]
            == "Statutory EOY Bonus"
            and treatment != "Prescribed EOY Bonus"
        ):
            frappe.throw(
                "Historical statutory bonus "
                "classification requires review."
            )

        if treatment != "Prescribed EOY Bonus":
            continue

        amount = Decimal(str(row["amount"]))

        if not amount.is_finite() or amount < 0:
            frappe.throw(
                "Invalid historical prescribed "
                "bonus amount."
            )

        total += amount

    return round_eoy_csg_amount(total)
