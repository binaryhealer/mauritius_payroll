import frappe

from frappe.utils import flt

from mauritius_payroll.payroll.paye_employee_authorisation import (
    STANDARD_EMPLOYEE,
    FEES_ONLY,
    COMBINED_REMUNERATION,
)


DIRECTOR_FEES = "Director's Fees"

NOT_APPLICABLE = "Not Applicable"
NOT_CONFIRMED = "Not Confirmed"
EXECUTIVE = "Executive Director"
NON_EXECUTIVE = "Non-Executive Director"


def validate_director_classification(
    remuneration_type,
    director_capacity,
):

    remuneration_type = (
        remuneration_type or STANDARD_EMPLOYEE
    )

    director_capacity = (
        director_capacity or NOT_APPLICABLE
    )

    if remuneration_type not in (
        STANDARD_EMPLOYEE,
        FEES_ONLY,
        COMBINED_REMUNERATION,
    ):

        raise ValueError(
            "Invalid PAYE remuneration classification."
        )

    if director_capacity not in (
        NOT_APPLICABLE,
        NOT_CONFIRMED,
        EXECUTIVE,
        NON_EXECUTIVE,
    ):

        raise ValueError(
            "Invalid director capacity."
        )

    if director_capacity == NOT_CONFIRMED:

        raise ValueError(
            "Director capacity must be confirmed "
            "before processing payroll."
        )

    if remuneration_type == STANDARD_EMPLOYEE:

        if director_capacity == NON_EXECUTIVE:

            raise ValueError(
                "Non-executive director with employment "
                "remuneration requires manual review."
            )

    elif remuneration_type == FEES_ONLY:

        if director_capacity != NON_EXECUTIVE:

            raise ValueError(
                "Fee-only payroll currently requires "
                "confirmed non-executive director capacity."
            )

    elif remuneration_type == COMBINED_REMUNERATION:

        if director_capacity != EXECUTIVE:

            raise ValueError(
                "Combined salary and director fees "
                "currently requires executive director capacity."
            )

    return {
        "remuneration_type": remuneration_type,
        "director_capacity": director_capacity,
        "fees_only": remuneration_type == FEES_ONLY,
        "combined_remuneration": (
            remuneration_type == COMBINED_REMUNERATION
        ),
        "is_director": director_capacity in (
            EXECUTIVE,
            NON_EXECUTIVE,
        ),
    }


def get_director_remuneration_context(salary_slip):

    employee = frappe.db.get_value(
        "Employee",
        salary_slip.employee,
        [
            "company",
            "custom_mauritius_paye_remuneration_type",
            "custom_mauritius_director_capacity",
            "custom_mauritius_director_employment_status",
        ],
        as_dict=True,
    )

    if not employee:

        frappe.throw("Employee does not exist.")

    if employee.company != salary_slip.company:

        frappe.throw(
            "Employee company does not match payroll company."
        )

    try:

        context = validate_director_classification(
            employee.custom_mauritius_paye_remuneration_type,
            employee.custom_mauritius_director_capacity,
        )

    except ValueError as error:

        frappe.throw(str(error))

    employment_status = (
        employee.custom_mauritius_director_employment_status
        or "Not Confirmed"
    )

    try:

        employment_eligible = (
            validate_director_employment_relationship(
                context,
                employment_status,
            )
        )

    except ValueError as error:

        frappe.throw(str(error))

    context.update({
        "employment_relationship": employment_status,
        "employment_contributions_eligible": (
            employment_eligible
        ),
    })

    fees = 0
    other_earnings = []

    for row in salary_slip.get("earnings", []):

        amount = flt(row.amount)

        if row.salary_component == DIRECTOR_FEES:

            if amount < 0:

                frappe.throw(
                    "Negative director fees require manual review."
                )

            fees += amount

        elif amount != 0:

            other_earnings.append(
                row.salary_component
            )

    if (
        context["remuneration_type"] == STANDARD_EMPLOYEE
        and fees != 0
    ):

        frappe.throw(
            "Director's Fees cannot be processed under "
            "Standard Employee remuneration classification."
        )

    if context["fees_only"] and other_earnings:

        frappe.throw(
            "Fee-only director payroll cannot contain "
            "other non-zero earnings: "
            + ", ".join(sorted(set(other_earnings)))
        )

    context.update({
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "director_fees": fees,
        "other_earnings": sorted(set(other_earnings)),
    })

    return context



def is_director_csg_eligible(salary_slip):

    context = get_director_remuneration_context(
        salary_slip
    )

    return (
        context["director_capacity"]
        != NON_EXECUTIVE
    )



def validate_director_employment_relationship(
    context,
    employment_status,
):

    employment_status = (
        employment_status or "Not Confirmed"
    )

    if employment_status not in (
        "Not Confirmed",
        "Employment Contract",
        "Board Appointment Only",
    ):

        raise ValueError(
            "Invalid director employment relationship."
        )

    if not context["is_director"]:
        return True

    if employment_status == "Not Confirmed":

        raise ValueError(
            "Confirm the director employment relationship "
            "before processing director fees."
        )

    if context["fees_only"]:

        if employment_status != "Board Appointment Only":

            raise ValueError(
                "Fee-only director with an employment "
                "relationship requires manual review."
            )

        return False

    if employment_status != "Employment Contract":

        raise ValueError(
            "Salaried director requires a confirmed "
            "employment relationship."
        )

    return True



def is_employment_contribution_eligible(salary_slip):

    context = get_director_remuneration_context(
        salary_slip
    )

    return context["employment_contributions_eligible"]



def validate_director_fee_recognition(
    salary_slip,
    context=None,
):

    from frappe.utils import cint, getdate

    if context is None:

        context = get_director_remuneration_context(
            salary_slip
        )

    if not context["director_fees"]:

        return {
            "recognition_required": False,
            "recognition_date": None,
            "recognition_confirmed": False,
            "already_accrued": False,
        }

    recognition_date = salary_slip.get(
        "custom_mauritius_director_recognition_date"
    )

    already_accrued = cint(
        salary_slip.get(
            "custom_mauritius_director_fees_accrued"
        )
    )

    confirmed = cint(
        salary_slip.get(
            "custom_mauritius_director_recognition_confirmed"
        )
    )

    if already_accrued:

        frappe.throw(
            "Director fees already accrued separately "
            "require accounting and PAYE review before "
            "processing through payroll."
        )

    if not recognition_date:

        frappe.throw(
            "Director Fees Recognition Date is required."
        )

    if not (
        salary_slip.start_date
        and salary_slip.end_date
        and salary_slip.posting_date
    ):

        frappe.throw(
            "Payroll period and posting date are required."
        )

    recognition_date = getdate(recognition_date)

    if not (
        getdate(salary_slip.start_date)
        <= recognition_date
        <= getdate(salary_slip.end_date)
    ):

        frappe.throw(
            "Director fees recognised outside the "
            "current payroll period require manual review."
        )

    if recognition_date != getdate(
        salary_slip.posting_date
    ):

        frappe.throw(
            "Director fee recognition date must match "
            "the payroll posting date for automatic processing."
        )

    if not confirmed:

        frappe.throw(
            "Confirm Director Fees Recognition "
            "before processing payroll."
        )

    return {
        "recognition_required": True,
        "recognition_date": str(recognition_date),
        "recognition_confirmed": True,
        "already_accrued": False,
    }
