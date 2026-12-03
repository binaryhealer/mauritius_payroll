import json
import hashlib

import frappe
from frappe import _
from frappe.utils import now_datetime

from mauritius_payroll.payroll.arrear_snapshot import (
    SNAPSHOT_FIELD,
    get_arrear_input_fingerprint,
    validate_arrear_calculation_readiness,
)

from mauritius_payroll.payroll.arrear_salary_slip import (
    build_arrear_payroll_allocation,
)

from mauritius_payroll.payroll.payroll_opening import (
    lock_payroll_employee,
)


def get_authorisation_fingerprint(authorisation):

    payload = {
        key: value
        for key, value in authorisation.items()
        if key != "authorisation_fingerprint"
    }

    serialised = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
        default=str,
    )

    return hashlib.sha256(
        serialised.encode("utf-8")
    ).hexdigest()


def prepare_arrear_authorisation(doc):

    """
    Prepare server-side authorisation information.

    This function does not submit Additional Salary
    or enable payroll processing.
    """

    frappe.only_for([
        "HR Manager",
        "System Manager",
    ])

    doc.check_permission("submit")

    if doc.doctype != "Additional Salary":

        frappe.throw(
            _("Invalid arrear document.")
        )

    if doc.is_new():

        frappe.throw(
            _("Save the arrear before authorisation.")
        )

    employee = doc.employee

    lock_payroll_employee(employee)

    saved = frappe.get_doc(
        "Additional Salary",
        doc.name,
        for_update=True,
    )

    saved.check_permission("submit")

    if saved.docstatus != 0:

        frappe.throw(
            _("Only draft arrears can be authorised.")
        )

    if saved.employee != employee:

        frappe.throw(
            _("Arrear employee changed. Reload the document.")
        )

    if (
        get_arrear_input_fingerprint(saved)
        != get_arrear_input_fingerprint(doc)
    ):

        frappe.throw(
            _("Arrear inputs changed. Save and recalculate.")
        )

    from mauritius_payroll.payroll.arrear_tracking import (
        get_arrear_payroll_usage,
    )

    usage = get_arrear_payroll_usage(saved.name)

    if (
        usage["submitted_salary_slips"]
        or usage["draft_salary_slips"]
        or usage["issues"]
    ):

        frappe.throw(
            _("Arrear already has payroll references "
              "or unresolved payroll usage issues.")
        )

    fresh = validate_arrear_calculation_readiness(
        saved
    )

    allocation = build_arrear_payroll_allocation(
        fresh
    )

    stored = json.loads(
        saved.get(SNAPSHOT_FIELD)
    )

    authorisation = {
        "version": 1,
        "source": "Mauritius Arrear Authorisation",
        "additional_salary": saved.name,
        "employee": saved.employee,
        "company": saved.company,
        "currency": saved.currency,
        "payroll_date": str(saved.payroll_date),
        "input_fingerprint":
            fresh["input_fingerprint"],
        "source_fingerprint":
            fresh["source_fingerprint"],
        "calculated_by":
            stored["calculated_by"],
        "calculated_on":
            stored["calculated_on"],
        "authorised_by": frappe.session.user,
        "authorised_on": str(now_datetime()),
        "calculation": fresh,
        "payroll_allocation": allocation,
        "authorisation_prepared": True,
        "payroll_authorised": False,
        "submission_enabled": False,
    }

    authorisation["authorisation_fingerprint"] = (
        get_authorisation_fingerprint(
            authorisation
        )
    )

    return authorisation



def validate_arrear_authorisation_snapshot(
    doc, authorisation, require_authorised=True
):

    from mauritius_payroll.payroll.arrear_snapshot import (
        get_arrear_source_fingerprint,
        get_arrear_calculation_inputs,
    )

    def require(condition, message):

        if not condition:
            frappe.throw(_(message))

    require(
        doc.doctype == "Additional Salary",
        "Invalid arrear document."
    )

    require(
        isinstance(authorisation, dict),
        "Invalid arrear authorisation."
    )

    require(
        authorisation.get("version") == 1
        and authorisation.get("source")
        == "Mauritius Arrear Authorisation",
        "Unsupported arrear authorisation."
    )

    require(
        doc.salary_component == "Arrear",
        "Invalid arrear salary component."
    )

    identity = {
        "additional_salary": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "payroll_date": str(doc.payroll_date),
    }

    for key, value in identity.items():

        require(
            authorisation.get(key) == value,
            "Arrear authorisation identity mismatch: " + key
        )

    require(
        authorisation.get("authorisation_fingerprint")
        == get_authorisation_fingerprint(authorisation),
        "Arrear authorisation fingerprint mismatch."
    )

    require(
        authorisation.get("input_fingerprint")
        == get_arrear_input_fingerprint(doc),
        "Arrear inputs differ from the authorised calculation."
    )

    require(
        authorisation.get("authorisation_prepared") is True,
        "Arrear authorisation is incomplete."
    )

    require(
        bool(authorisation.get("authorised_by"))
        and bool(authorisation.get("authorised_on"))
        and bool(authorisation.get("calculated_by"))
        and bool(authorisation.get("calculated_on")),
        "Arrear authorisation audit trail is incomplete."
    )

    calculation = authorisation.get("calculation")

    require(
        isinstance(calculation, dict),
        "Authorised arrear calculation is missing."
    )

    require(
        calculation.get("inputs")
        == get_arrear_calculation_inputs(doc),
        "Authorised calculation inputs mismatch."
    )

    require(
        calculation.get("input_fingerprint")
        == authorisation["input_fingerprint"],
        "Authorised input fingerprint mismatch."
    )

    require(
        calculation.get("source_fingerprint")
        == authorisation.get("source_fingerprint")
        and calculation.get("source_fingerprint")
        == get_arrear_source_fingerprint(calculation),
        "Authorised historical calculation mismatch."
    )

    require(
        calculation.get("calculation_ready") is True,
        "Authorised calculation is not ready."
    )

    allocation = build_arrear_payroll_allocation(
        calculation
    )

    require(
        allocation == authorisation.get("payroll_allocation"),
        "Authorised payroll allocation mismatch."
    )

    if require_authorised:

        require(
            doc.docstatus == 1,
            "Only submitted arrears can enter payroll."
        )

        require(
            authorisation.get("payroll_authorised") is True
            and authorisation.get("submission_enabled") is True,
            "Arrear payroll processing has not been authorised."
        )

    else:

        require(
            doc.docstatus == 0,
            "Only draft arrears can undergo preparation review."
        )

        require(
            authorisation.get("payroll_authorised") is False
            and authorisation.get("submission_enabled") is False,
            "Invalid prepared arrear authorisation."
        )

    return allocation


def get_submitted_arrear_authorisation(additional_salary):

    doc = frappe.get_doc(
        "Additional Salary",
        additional_salary,
    )

    doc.check_permission("read")

    if doc.docstatus != 1:

        frappe.throw(
            _("Only submitted arrears can enter payroll.")
        )

    if doc.salary_component != "Arrear":

        frappe.throw(
            _("Invalid arrear salary component.")
        )

    stored = doc.get(SNAPSHOT_FIELD)

    if not stored:

        frappe.throw(
            _("Submitted arrear has no authorised calculation.")
        )

    try:

        snapshot = json.loads(stored)

    except (TypeError, ValueError):

        frappe.throw(
            _("Invalid submitted arrear snapshot.")
        )

    if not isinstance(snapshot, dict):

        frappe.throw(
            _("Invalid submitted arrear snapshot structure.")
        )

    authorisation = snapshot.get("authorisation")

    if not isinstance(authorisation, dict):

        frappe.throw(
            _("Submitted arrear has no payroll authorisation.")
        )

    allocation = validate_arrear_authorisation_snapshot(
        doc,
        authorisation,
        require_authorised=True,
    )

    if (
        snapshot.get("source_fingerprint")
        != authorisation["source_fingerprint"]
        or snapshot.get("input_fingerprint")
        != authorisation["input_fingerprint"]
    ):

        frappe.throw(
            _("Submitted arrear snapshot references do not reconcile.")
        )

    return {
        "additional_salary": doc.name,
        "employee": doc.employee,
        "company": doc.company,
        "currency": doc.currency,
        "payroll_date": str(doc.payroll_date),
        "authorisation": authorisation,
        "allocation": allocation,
    }



def prepare_final_arrear_submission(doc):

    """
    Prepare the final server-generated submission snapshot.

    The caller must be the controlled Additional Salary
    submission workflow. No database commit is performed.
    """

    from frappe.utils import getdate, get_first_day, get_last_day

    from mauritius_payroll.payroll.arrears import (
        is_mauritius_arrear,
    )

    if not is_mauritius_arrear(doc):

        frappe.throw(
            _("Invalid Mauritius arrear document.")
        )

    if doc.docstatus != 1:

        frappe.throw(
            _("Final authorisation requires a submission transaction.")
        )

    authorisation = prepare_arrear_authorisation(doc)

    validate_modern_arrear_overlap(doc)

    payroll_date = getdate(doc.payroll_date)

    period_start = get_first_day(payroll_date)
    period_end = get_last_day(payroll_date)

    # Employee lock has already been acquired by
    # prepare_arrear_authorisation.

    # Do not introduce an arrear into an existing payroll.
    # Draft payroll must first be removed and recalculated.

    existing_payroll = frappe.db.sql(
        """
        SELECT name, docstatus
        FROM `tabSalary Slip`
        WHERE employee = %s
          AND company = %s
          AND docstatus IN (0, 1)
          AND start_date <= %s
          AND end_date >= %s
        FOR UPDATE
        """,
        (
            doc.employee,
            doc.company,
            period_end,
            period_start,
        ),
        as_dict=True,
    )

    if existing_payroll:

        frappe.throw(
            _("An active Salary Slip already exists for "
              "the arrear payment month. Resolve that payroll first.")
        )

    # Confirm the payroll component configuration and
    # company-specific accounting mappings.

    allocation = authorisation["payroll_allocation"]

    for item in allocation["components"]:

        name = item["salary_component"]

        if not frappe.db.exists(
            "Salary Component", name
        ):

            frappe.throw(
                _("Missing arrear Salary Component: {0}")
                .format(name)
            )

        component = frappe.get_doc(
            "Salary Component", name
        )

        expected_type = (
            "Deduction"
            if item["table"] == "deductions"
            else "Employer Contribution"
        )

        if (
            component.type != expected_type
            or component.disabled
            or component.depends_on_payment_days
            or component.statistical_component
            or component.do_not_include_in_total
            or component.do_not_include_in_accounts
            or component.is_income_tax_component
            or component.amount_based_on_formula
        ):

            frappe.throw(
                _("Invalid arrear component configuration: {0}")
                .format(name)
            )

        regular = frappe.get_doc(
            "Salary Component",
            item["regular_component"],
        )

        def get_mapping(component):

            rows = [
                row for row in component.accounts
                if row.company == doc.company
            ]

            if len(rows) != 1:

                frappe.throw(
                    _("Missing or duplicate company account "
                      "mapping: {0}")
                    .format(component.name)
                )

            return (
                rows[0].account,
                rows[0].liability_account,
            )

        actual = get_mapping(component)
        expected = get_mapping(regular)

        if (
            actual != expected
            or not all(actual)
        ):

            frappe.throw(
                _("Arrear component account mapping mismatch: {0}")
                .format(name)
            )

    authorisation["payroll_authorised"] = True
    authorisation["submission_enabled"] = True

    authorisation["authorisation_fingerprint"] = (
        get_authorisation_fingerprint(authorisation)
    )

    validate_arrear_authorisation_snapshot(
        doc,
        authorisation,
        require_authorised=True,
    )

    snapshot = dict(
        authorisation["calculation"]
    )

    snapshot["authorisation"] = authorisation

    snapshot["calculation_status"] = "Calculated"
    snapshot["ready_for_submission"] = True

    return snapshot



def validate_modern_arrear_overlap(doc):

    from frappe.utils import getdate

    start = getdate(
        doc.custom_mauritius_arrear_from
    ).replace(day=1)

    end = getdate(
        doc.custom_mauritius_arrear_to
    ).replace(day=1)

    # The employee transaction lock must already be held.
    # Use a current database read to detect recently
    # submitted arrears.

    previous = frappe.db.sql(
        """
        SELECT name,
               custom_mauritius_arrear_from AS period_from,
               custom_mauritius_arrear_to AS period_to,
               custom_mauritius_arrear_calculation_snapshot AS snapshot
        FROM `tabAdditional Salary`
        WHERE employee = %s
          AND company = %s
          AND salary_component = 'Arrear'
          AND docstatus = 1
          AND name != %s
        FOR UPDATE
        """,
        (doc.employee, doc.company, doc.name),
        as_dict=True,
    )

    for row in previous:

        if not row.snapshot:
            continue

        if not row.period_from or not row.period_to:

            frappe.throw(
                _("Previous authorised arrear requires review.")
            )

        previous_start = getdate(
            row.period_from
        ).replace(day=1)

        previous_end = getdate(
            row.period_to
        ).replace(day=1)

        if start <= previous_end and end >= previous_start:

            frappe.throw(
                _("Arrear overlaps an existing calculated arrear: {0}. "
                  "Successive automatic adjustments require review.")
                .format(row.name)
            )


def protect_authorised_arrear(doc, method=None):

    previous = doc.get_doc_before_save()

    if not previous or previous.docstatus != 1:
        return

    if previous.salary_component != "Arrear":
        return

    raw = previous.get(SNAPSHOT_FIELD)

    if not raw:
        return

    if (
        previous.get(SNAPSHOT_FIELD)
        != doc.get(SNAPSHOT_FIELD)
    ):

        frappe.throw(
            _("Submitted arrear calculation cannot be modified.")
        )

    if (
        get_arrear_input_fingerprint(previous)
        != get_arrear_input_fingerprint(doc)
    ):

        frappe.throw(
            _("Submitted authorised arrear inputs cannot be modified.")
        )

    if method != "before_cancel":
        return

    lock_payroll_employee(previous.employee)

    references = frappe.db.sql(
        """
        SELECT ss.name
        FROM `tabSalary Detail` sd
        INNER JOIN `tabSalary Slip` ss
            ON ss.name = sd.parent
        WHERE sd.parenttype = 'Salary Slip'
          AND sd.parentfield = 'earnings'
          AND sd.additional_salary = %s
          AND ss.docstatus IN (0, 1)
        FOR UPDATE
        """,
        (doc.name,),
        as_dict=True,
    )

    if references:

        frappe.throw(
            _("Cancel or resolve the active Salary Slip "
              "before cancelling this arrear.")
        )

    # Conservatively prevent cancellation where another
    # calculated arrear may depend on the existing history.

    later_arrears = frappe.db.sql(
        """
        SELECT name
        FROM `tabAdditional Salary`
        WHERE employee = %s
          AND company = %s
          AND salary_component = 'Arrear'
          AND docstatus = 1
          AND name != %s
          AND custom_mauritius_arrear_calculation_snapshot IS NOT NULL
          AND custom_mauritius_arrear_calculation_snapshot != ''
        FOR UPDATE
        """,
        (doc.employee, doc.company, doc.name),
        as_dict=True,
    )

    if later_arrears:

        frappe.throw(
            _("Other calculated arrears exist for this employee. "
              "Cancellation requires historical review.")
        )
