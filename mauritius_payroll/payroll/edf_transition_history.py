import json

import frappe

from datetime import date
from frappe.utils import getdate

from mauritius_payroll.payroll.edf_transition import (
    as_relief_amount,
)


def get_temporary_edf_history(
    salary_slip,
    first_edf_effective_date,
):
    """
    Retrieve actual temporary EDF relief from submitted
    July and August payroll evidence.

    Read-only. Never reconstruct missing historical relief
    from current EDF declarations or company settings.
    """

    result = {
        "status": "No Temporary Relief",
        "temporary_periods": 0,
        "previous_temporary_relief": "0",
        "salary_slips": [],
        "review_reasons": [],
    }

    def review(reason):

        result["status"] = "Manual Review Required"

        result["review_reasons"].append(reason)

    period = salary_slip.payroll_period

    if not period:

        review("Payroll Period is missing.")

        return result

    period_name = (
        period if isinstance(period, str)
        else period.name
    )

    period = frappe.get_doc(
        "Payroll Period",
        period_name,
    )

    if period.company != salary_slip.company:

        frappe.throw("EDF transition company mismatch.")

    year_start = getdate(period.start_date)
    year_end = getdate(period.end_date)

    if (
        year_start.month != 7
        or year_start.day != 1
        or year_end != date(year_start.year + 1, 6, 30)
    ):

        frappe.throw("Invalid Mauritius income year.")

    effective = getdate(first_edf_effective_date)

    if not year_start <= effective <= year_end:

        frappe.throw("EDF effective date is outside the income year.")

    if effective.day != 1:

        frappe.throw("EDF effective date must start a month.")

    if effective == year_start:

        return result

    august_end = date(year_start.year, 8, 31)

    history_end = min(
        august_end,
        getdate(salary_slip.start_date),
        effective,
    )

    records = frappe.get_all(
        "Salary Slip",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "docstatus": 1,
            "start_date": [
                "between",
                [year_start, august_end],
            ],
        },
        fields=[
            "name",
            "start_date",
            "end_date",
            "custom_mauritius_paye_snapshot",
        ],
        order_by="start_date asc",
    )

    # Imported opening balances currently do not contain
    # verified temporary EDF relief evidence.

    opening_rows = frappe.db.sql(
        """
        SELECT
            parent.name AS opening,
            detail.payroll_month
        FROM `tabMauritius Payroll Opening Detail` detail
        INNER JOIN `tabMauritius Payroll Opening` parent
            ON parent.name = detail.parent
        WHERE parent.employee = %s
          AND parent.company = %s
          AND parent.docstatus = 1
          AND detail.parenttype = 'Mauritius Payroll Opening'
          AND detail.parentfield = 'monthly_history'
          AND detail.payroll_month >= %s
          AND detail.payroll_month <= %s
        """,
        (
            salary_slip.employee,
            salary_slip.company,
            year_start,
            august_end,
        ),
        as_dict=True,
    )

    for row in opening_rows:

        if getdate(row.payroll_month) < effective:

            review(
                "Imported payroll opening has no verified "
                "temporary EDF evidence: " + row.opening
            )

    seen_months = set()
    temporary_months = []
    previous_cumulative = as_relief_amount(0)

    for row in records:

        start = getdate(row.start_date)
        end = getdate(row.end_date)

        if (
            start >= effective
            or start >= getdate(salary_slip.start_date)
        ):
            continue

        if start.month in seen_months:

            review("Duplicate historical payroll month.")

            continue

        seen_months.add(start.month)

        expected_end = date(
            year_start.year,
            start.month,
            31,
        )

        if start.day != 1 or end != expected_end:

            review(
                "Unsupported historical payroll dates: "
                + row.name
            )

            continue

        raw = row.custom_mauritius_paye_snapshot

        if not raw:

            review(
                "Historical PAYE snapshot missing: "
                + row.name
            )

            continue

        try:

            snapshot = json.loads(raw)

            if (
                snapshot.get("snapshot_version") != 2
                or snapshot.get("employee")
                    != salary_slip.employee
                or snapshot.get("company")
                    != salary_slip.company
                or snapshot.get("start_date") != str(start)
                or snapshot.get("end_date") != str(end)
            ):

                raise ValueError(
                    "Invalid PAYE snapshot identity."
                )

            actual = snapshot["actual_calculation"]

            evidence = snapshot["edf_source_evidence"]

            if actual.get("reconciled") is not True:

                raise ValueError(
                    "Historical PAYE snapshot is not reconciled."
                )

            source = evidence.get("source")

            if source == "No EDF":

                if snapshot.get("edf_present") is not False:

                    raise ValueError(
                        "Inconsistent no-EDF evidence."
                    )

                continue

            if source == "Current Income Year EDF":

                if snapshot.get("edf_present") is not True:

                    raise ValueError(
                        "Inconsistent current-year EDF evidence."
                    )

                continue

            if source != "Previous Income Year EDF":

                raise ValueError("Unknown EDF evidence source.")

            if (
                snapshot.get("edf_present") is not True
                or evidence.get("temporary") is not True
                or evidence.get("employee")
                    != salary_slip.employee
                or evidence.get("company")
                    != salary_slip.company
                or not evidence.get("declaration")
                or evidence.get("valid_until")
                    != str(august_end)
                or evidence.get("source_period_start")
                    != str(date(year_start.year - 1, 7, 1))
                or evidence.get("source_period_end")
                    != str(date(year_start.year, 6, 30))
            ):

                raise ValueError(
                    "Invalid temporary EDF source evidence."
                )

            annual = as_relief_amount(
                evidence["annual_relief"]
            )

            actual_annual = as_relief_amount(
                actual["annual_edf_relief"]
            )

            cumulative = as_relief_amount(
                actual["cumulative_edf_relief"]
            )

            if actual_annual != annual:

                raise ValueError(
                    "Additional or inconsistent annual relief "
                    "requires manual review."
                )

            if (
                cumulative < previous_cumulative
                or cumulative > annual
            ):

                raise ValueError(
                    "Invalid cumulative temporary relief."
                )

            temporary_months.append(start.month)

            previous_cumulative = cumulative

            result["salary_slips"].append({
                "salary_slip": row.name,
                "payroll_month": str(start),
                "source_declaration":
                    evidence["declaration"],
                "annual_relief": str(annual),
                "cumulative_relief": str(cumulative),
            })

        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as error:

            review(row.name + ": " + str(error))

    if temporary_months:

        expected_months = list(
            range(7, 7 + len(temporary_months))
        )

        if temporary_months != expected_months:

            review(
                "Non-contiguous temporary EDF months "
                "require manual review."
            )

        result["temporary_periods"] = len(
            temporary_months
        )

        result["previous_temporary_relief"] = str(
            previous_cumulative
        )

        if result["status"] != "Manual Review Required":

            result["status"] = "Verified Temporary Relief"

    return result


def resolve_edf_transition(
    salary_slip,
    declaration,
    period_number,
    total_periods=13,
):
    """
    Resolve historical temporary EDF relief before
    calculating the first current-year EDF.
    """

    from mauritius_payroll.payroll.edf_transition import (
        calculate_edf_transition,
    )

    effective = getdate(
        declaration.custom_mauritius_edf_effective_from
    )

    period = salary_slip.payroll_period

    period_name = (
        period if isinstance(period, str)
        else period.name
    )

    period = frappe.get_doc(
        "Payroll Period", period_name
    )

    year_start = getdate(period.start_date)

    if effective == year_start:
        return None

    employee = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        ["company", "date_of_joining"],
        as_dict=True,
    )

    if not employee or not employee.date_of_joining:

        frappe.throw(
            "Employee joining date is required "
            "for EDF transition validation."
        )

    if employee.company != salary_slip.company:

        frappe.throw(
            "EDF transition employee company mismatch."
        )

    # New employees cannot have temporary relief
    # carried forward from this employer.

    if getdate(employee.date_of_joining) >= year_start:

        return None

    history = get_temporary_edf_history(
        salary_slip,
        effective,
    )

    if history["status"] == "No Temporary Relief":

        return None

    if history["status"] == "Manual Review Required":

        frappe.throw(
            "EDF transition requires historical review: "
            + "; ".join(
                dict.fromkeys(history["review_reasons"])
            )
        )

    expected_temporary_periods = {
        8: 1,
        9: 2,
    }.get(effective.month)

    if expected_temporary_periods is None:

        frappe.throw(
            "EDF transition outside August or September "
            "requires manual statutory review."
        )

    if (
        history["temporary_periods"]
        != expected_temporary_periods
    ):

        frappe.throw(
            "Temporary EDF history does not match "
            "the new declaration effective month."
        )

    try:

        calculation = calculate_edf_transition(
            annual_relief=(
                declaration.total_exemption_amount
            ),
            previous_relief=(
                history["previous_temporary_relief"]
            ),
            temporary_periods=(
                history["temporary_periods"]
            ),
            current_period=period_number,
            total_periods=total_periods,
        )

    except ValueError as error:

        frappe.throw(str(error))

    return {
        "method": "Temporary EDF Transition",
        "current_declaration": declaration.name,
        "effective_from": str(effective),
        "historical_evidence": history,
        "calculation": {
            key: str(value)
            for key, value in calculation.items()
        },
    }
