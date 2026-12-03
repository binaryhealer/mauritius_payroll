import frappe
from frappe import _

from mauritius_payroll.payroll.arrear_calculation import (
    money,
    CONTRIBUTION_COMPONENTS,
)


ARREAR_COMPONENT_MAP = {
    component: {
        "component": component + " - Arrear",
        "table": (
            "deductions"
            if component in ("CSG Employee", "NSF Employee")
            else "employer_contributions"
        ),
    }
    for component in CONTRIBUTION_COMPONENTS
}


def build_arrear_payroll_allocation(snapshot):

    from mauritius_payroll.payroll.arrear_snapshot import (
        get_arrear_source_fingerprint,
        SNAPSHOT_VERSION,
    )

    if not isinstance(snapshot, dict):
        frappe.throw(_("Invalid arrear calculation."))

    if (
        snapshot.get("source") != "Mauritius Arrear Calculation"
        or snapshot.get("snapshot_version") != SNAPSHOT_VERSION
    ):
        frappe.throw(_("Unsupported arrear calculation."))

    if snapshot.get("calculation_ready") is not True:
        frappe.throw(_("Arrear calculation is not ready."))

    try:
        valid_fingerprint = (
            snapshot.get("source_fingerprint")
            == get_arrear_source_fingerprint(snapshot)
        )
    except (KeyError, TypeError, ValueError):
        valid_fingerprint = False

    if not valid_fingerprint:
        frappe.throw(
            _("Arrear calculation fingerprint is invalid.")
        )

    blockers = [
        issue
        for issue in snapshot.get("issues", [])
        if issue.get("category") != "Implementation Control"
    ]

    if blockers:
        frappe.throw(
            _("Arrear calculation has unresolved blockers.")
        )

    totals = {
        component: money(0)
        for component in CONTRIBUTION_COMPONENTS
    }

    monthly_details = []
    seen_months = set()
    gross_total = money(0)

    months = snapshot.get("months") or []

    if not months:
        frappe.throw(
            _("Arrear monthly calculation is missing.")
        )

    for month in months:

        payroll_month = month["payroll_month"]

        if payroll_month in seen_months:
            frappe.throw(
                _("Duplicate arrear payroll month.")
            )

        seen_months.add(payroll_month)

        if not month["historical_information_verified"]:
            frappe.throw(
                _("Historical payroll information is not verified.")
            )

        if not month["reconciliation"]["amounts_match"]:
            frappe.throw(
                _("Historical contributions do not reconcile.")
            )

        gross = money(month["arrear_amount"])

        if gross <= 0:
            frappe.throw(
                _("Invalid monthly arrear amount.")
            )

        gross_total += gross

        adjustments = month["adjustments"]

        if set(adjustments) != set(CONTRIBUTION_COMPONENTS):
            frappe.throw(
                _("Incomplete statutory adjustment components.")
            )

        for component in CONTRIBUTION_COMPONENTS:

            values = adjustments[component]

            if any(
                values.get(key) is None
                for key in ("original", "revised", "adjustment")
            ):
                frappe.throw(
                    _("Missing statutory contribution amount.")
                )

            original = money(values["original"])
            revised = money(values["revised"])
            adjustment = money(values["adjustment"])

            if original < 0 or revised < 0:
                frappe.throw(
                    _("Invalid statutory contribution amount.")
                )

            if revised - original != adjustment:
                frappe.throw(
                    _("Statutory adjustment does not reconcile.")
                )

            if adjustment < 0:
                frappe.throw(
                    _("Negative statutory adjustments require "
                      "manual review.")
                )

            totals[component] += adjustment

            monthly_details.append({
                "payroll_month": payroll_month,
                "regular_component": component,
                "arrear_component":
                    ARREAR_COMPONENT_MAP[component]["component"],
                "original_contribution": float(original),
                "revised_contribution": float(revised),
                "adjustment": float(adjustment),
            })

    if gross_total != money(snapshot["arrear_amount"]):
        frappe.throw(
            _("Monthly arrear amounts do not match gross arrear.")
        )

    employee_total = sum(
        (
            amount
            for component, amount in totals.items()
            if ARREAR_COMPONENT_MAP[component]["table"]
            == "deductions"
        ),
        money(0),
    )

    employer_total = sum(
        (
            amount
            for component, amount in totals.items()
            if ARREAR_COMPONENT_MAP[component]["table"]
            == "employer_contributions"
        ),
        money(0),
    )

    if (
        employee_total != money(snapshot["employee_adjustment"])
        or employer_total != money(snapshot["employer_adjustment"])
    ):
        frappe.throw(
            _("Arrear contribution totals do not reconcile.")
        )

    components = []

    for component, amount in totals.items():

        components.append({
            "regular_component": component,
            "salary_component":
                ARREAR_COMPONENT_MAP[component]["component"],
            "table":
                ARREAR_COMPONENT_MAP[component]["table"],
            "amount": float(amount),
        })

    return {
        "source_fingerprint":
            snapshot["source_fingerprint"],
        "gross_arrear": float(gross_total),
        "employee_adjustment": float(employee_total),
        "employer_adjustment": float(employer_total),
        "components": components,
        "monthly_details": monthly_details,
        "historical_warnings":
            snapshot.get("warnings", []),
        "payroll_authorised": False,
    }



SALARY_SLIP_ARREAR_SNAPSHOT_FIELD = (
    "custom_mauritius_arrear_snapshot"
)


def apply_arrear_contribution_rows(
    salary_slip, allocation
):

    """
    Insert server-calculated historical contributions.

    Internal processing helper only.
    Authorisation must be validated by the caller.
    """

    from mauritius_payroll.payroll.salary_slip import (
        add_mauritius_csg_component,
    )

    reserved = {
        value["component"]: value["table"]
        for value in ARREAR_COMPONENT_MAP.values()
    }

    expected = {}

    for item in allocation["components"]:

        name = item["salary_component"]
        table = item["table"]

        if name not in reserved:

            frappe.throw(
                _("Unsupported arrear contribution component.")
            )

        if reserved[name] != table:

            frappe.throw(
                _("Incorrect arrear contribution table.")
            )

        if name in expected:

            frappe.throw(
                _("Duplicate arrear contribution allocation.")
            )

        if item.get("amount") is None:

            frappe.throw(
                _("Missing arrear contribution amount.")
            )

        amount = money(item["amount"])

        if amount < 0:

            frappe.throw(
                _("Negative arrear adjustment requires review.")
            )

        expected[name] = amount

    if set(expected) != set(reserved):

        frappe.throw(
            _("Incomplete arrear contribution allocation.")
        )

    # Validate the complete configuration before changing rows.

    for name, table in reserved.items():

        if not frappe.db.exists("Salary Component", name):

            frappe.throw(
                _("Missing Salary Component: {0}")
                .format(name)
            )

        component = frappe.get_cached_doc(
            "Salary Component", name
        )

        expected_type = (
            "Deduction"
            if table == "deductions"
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

    # Reject direct Additional Salary entries using the
    # reserved statutory arrear components.

    for table in (
        "earnings",
        "deductions",
        "employer_contributions",
    ):

        for row in salary_slip.get(table, []):

            if row.salary_component not in reserved:
                continue

            if (
                row.additional_salary
                or reserved[row.salary_component] != table
            ):

                frappe.throw(
                    _("Invalid direct arrear contribution entry.")
                )

    # Remove only engine-reserved contribution rows.
    # Normal statutory contribution rows remain untouched.

    for table in (
        "deductions",
        "employer_contributions",
    ):

        for row in list(salary_slip.get(table, [])):

            if row.salary_component in reserved:

                salary_slip.remove(row)

    # Insert each non-zero historical adjustment once.

    for name, amount in expected.items():

        if amount == 0:
            continue

        add_mauritius_csg_component(
            salary_slip,
            name,
            float(amount),
            reserved[name],
        )

    # Confirm the actual resulting Salary Slip rows.

    for name, amount in expected.items():

        table = reserved[name]

        rows = [
            row
            for row in salary_slip.get(table, [])
            if row.salary_component == name
        ]

        if amount == 0:

            if rows:

                frappe.throw(
                    _("Unexpected zero arrear contribution row.")
                )

            continue

        if (
            len(rows) != 1
            or money(rows[0].amount) != amount
            or rows[0].depends_on_payment_days
        ):

            frappe.throw(
                _("Arrear contribution insertion failed: {0}")
                .format(name)
            )

    return {
        name: float(amount)
        for name, amount in expected.items()
    }



def collect_salary_slip_arrears(salary_slip):

    from frappe.utils import getdate

    from mauritius_payroll.payroll.arrear_authorisation import (
        get_submitted_arrear_authorisation,
    )

    from mauritius_payroll.payroll.arrear_tracking import (
        get_arrear_payroll_usage,
    )

    if not salary_slip.employee or not salary_slip.company:

        frappe.throw(
            _("Salary Slip employee and company are required.")
        )

    if not salary_slip.start_date or not salary_slip.end_date:

        frappe.throw(
            _("Salary Slip payroll period is required.")
        )

    expected = frappe.get_all(
        "Additional Salary",
        filters={
            "employee": salary_slip.employee,
            "company": salary_slip.company,
            "salary_component": "Arrear",
            "docstatus": 1,
            "payroll_date": [
                "between",
                [
                    salary_slip.start_date,
                    salary_slip.end_date,
                ],
            ],
        },
        fields=["name", "amount", "payroll_date"],
        order_by="name asc",
    )

    expected_names = {
        row.name for row in expected
    }

    earning_rows = {}

    for row in salary_slip.get("earnings", []):

        if row.salary_component != "Arrear":
            continue

        if not row.additional_salary:

            frappe.throw(
                _("Arrear earnings require an authorised "
                  "Additional Salary reference.")
            )

        if row.additional_salary in earning_rows:

            frappe.throw(
                _("Duplicate arrear earning reference.")
            )

        earning_rows[row.additional_salary] = row

    if set(earning_rows) != expected_names:

        frappe.throw(
            _("Arrear earnings do not match submitted "
              "Additional Salary transactions for this period.")
        )

    if expected and salary_slip.payroll_frequency != "Monthly":

        frappe.throw(
            _("Automatic arrears require monthly payroll.")
        )

    totals = {
        component: money(0)
        for component in CONTRIBUTION_COMPONENTS
    }

    gross_total = money(0)

    allocations = []

    historical_warnings = []

    for item in expected:

        authorised = get_submitted_arrear_authorisation(
            item.name
        )

        allocation = authorised["allocation"]

        if (
            authorised["employee"] != salary_slip.employee
            or authorised["company"] != salary_slip.company
            or authorised["currency"] != salary_slip.currency
        ):

            frappe.throw(
                _("Arrear payroll identity mismatch.")
            )

        if not (
            getdate(salary_slip.start_date)
            <= getdate(authorised["payroll_date"])
            <= getdate(salary_slip.end_date)
        ):

            frappe.throw(
                _("Arrear payroll date mismatch.")
            )

        row = earning_rows[item.name]

        if (
            money(row.amount)
            != money(allocation["gross_arrear"])
            or money(row.additional_amount)
            != money(allocation["gross_arrear"])
            or money(item.amount)
            != money(allocation["gross_arrear"])
        ):

            frappe.throw(
                _("Gross arrear earning does not match "
                  "the authorised amount.")
            )

        if (
            row.depends_on_payment_days
            or row.do_not_include_in_total
            or not row.is_tax_applicable
            or row.statistical_component
        ):

            frappe.throw(
                _("Invalid gross arrear earning configuration.")
            )

        usage = get_arrear_payroll_usage(
            item.name
        )

        other_active = [

            reference

            for reference in (
                usage["submitted_salary_slips"]
                + usage["draft_salary_slips"]
            )

            if reference["salary_slip"] != salary_slip.name
        ]

        if other_active or usage["issues"]:

            frappe.throw(
                _("Arrear {0} has conflicting payroll references.")
                .format(item.name)
            )

        gross_total += money(
            allocation["gross_arrear"]
        )

        for component in allocation["components"]:

            totals[
                component["regular_component"]
            ] += money(component["amount"])

        allocations.append({

            "additional_salary": item.name,

            "authorisation_fingerprint":
                authorised["authorisation"][
                    "authorisation_fingerprint"
                ],

            "source_fingerprint":
                allocation["source_fingerprint"],

            "gross_arrear":
                allocation["gross_arrear"],

            "employee_adjustment":
                allocation["employee_adjustment"],

            "employer_adjustment":
                allocation["employer_adjustment"],

            "monthly_details":
                allocation["monthly_details"],

            "components":
                allocation["components"],
        })

        for warning in allocation["historical_warnings"]:

            historical_warnings.append({
                "additional_salary": item.name,
                "warning": warning,
            })

    components = []

    for component, amount in totals.items():

        config = ARREAR_COMPONENT_MAP[component]

        components.append({
            "regular_component": component,
            "salary_component": config["component"],
            "table": config["table"],
            "amount": float(amount),
        })

    employee_total = sum(
        (
            money(row["amount"])
            for row in components
            if row["table"] == "deductions"
        ),
        money(0),
    )

    employer_total = sum(
        (
            money(row["amount"])
            for row in components
            if row["table"] == "employer_contributions"
        ),
        money(0),
    )

    return {
        "gross_arrear": float(gross_total),
        "employee_adjustment": float(employee_total),
        "employer_adjustment": float(employer_total),
        "components": components,
        "arrears": allocations,
        "historical_warnings": historical_warnings,
    }



def get_salary_slip_arrear_fingerprint(snapshot):

    import hashlib
    import json

    payload = {
        key: value
        for key, value in snapshot.items()
        if key != "fingerprint"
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


def build_salary_slip_arrear_snapshot(salary_slip):

    allocation = collect_salary_slip_arrears(
        salary_slip
    )

    snapshot = {
        "version": 1,
        "source": "Mauritius Salary Slip Arrears",
        "employee": salary_slip.employee,
        "company": salary_slip.company,
        "currency": salary_slip.currency,
        "start_date": str(salary_slip.start_date),
        "end_date": str(salary_slip.end_date),
        **allocation,
    }

    snapshot["fingerprint"] = (
        get_salary_slip_arrear_fingerprint(snapshot)
    )

    return snapshot


def apply_mauritius_salary_slip_arrears(salary_slip):

    import json

    # HRMS creates an unsaved Salary Slip for its future
    # income tax projection. It is not a payroll transaction.
    #
    # Actual Salary Slip submission validation remains
    # independent of this temporary projection flag.

    if (
        salary_slip.flags.get("mauritius_tax_projection")
        and salary_slip.is_new()
    ):

        reserved = {
            config["component"]
            for config in ARREAR_COMPONENT_MAP.values()
        }

        for table in (
            "deductions",
            "employer_contributions",
        ):

            for row in list(salary_slip.get(table, [])):

                if row.salary_component in reserved:

                    salary_slip.remove(row)

        salary_slip.set(
            SALARY_SLIP_ARREAR_SNAPSHOT_FIELD,
            None,
        )

        return

    if frappe.get_cached_value(
        "Company",
        salary_slip.company,
        "country",
    ) != "Mauritius":

        return

    if salary_slip.docstatus == 2:

        return

    snapshot = build_salary_slip_arrear_snapshot(
        salary_slip
    )

    apply_arrear_contribution_rows(
        salary_slip,
        snapshot,
    )

    if snapshot["arrears"]:

        salary_slip.set(
            SALARY_SLIP_ARREAR_SNAPSHOT_FIELD,
            json.dumps(
                snapshot,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                default=str,
            ),
        )

    else:

        salary_slip.set(
            SALARY_SLIP_ARREAR_SNAPSHOT_FIELD,
            None,
        )

    return snapshot



def validate_salary_slip_arrear_rows(
    salary_slip, snapshot
):

    expected = {
        row["salary_component"]: row
        for row in snapshot["components"]
    }

    reserved = {
        config["component"]: config["table"]
        for config in ARREAR_COMPONENT_MAP.values()
    }

    if set(expected) != set(reserved):

        frappe.throw(
            _("Incomplete arrear contribution snapshot.")
        )

    actual = {}

    for table in (
        "earnings",
        "deductions",
        "employer_contributions",
    ):

        for row in salary_slip.get(table, []):

            name = row.salary_component

            if name not in reserved:
                continue

            if reserved[name] != table:

                frappe.throw(
                    _("Arrear contribution is in the wrong table.")
                )

            if name in actual:

                frappe.throw(
                    _("Duplicate arrear contribution: {0}")
                    .format(name)
                )

            if (
                row.additional_salary
                or row.depends_on_payment_days
                or row.statistical_component
                or row.do_not_include_in_total
                or row.do_not_include_in_accounts
            ):

                frappe.throw(
                    _("Invalid arrear contribution row: {0}")
                    .format(name)
                )

            actual[name] = money(row.amount)

    for name, item in expected.items():

        amount = money(item["amount"])

        if amount == 0:

            if name in actual:

                frappe.throw(
                    _("Unexpected arrear contribution: {0}")
                    .format(name)
                )

        elif actual.get(name) != amount:

            frappe.throw(
                _("Arrear contribution amount mismatch: {0}")
                .format(name)
            )

    return True


def validate_salary_slip_arrear_submission(
    doc, method=None
):

    import json

    from mauritius_payroll.payroll.payroll_opening import (
        lock_payroll_employee,
    )

    if frappe.get_cached_value(
        "Company", doc.company, "country"
    ) != "Mauritius":

        return

    lock_payroll_employee(doc.employee)

    validate_current_arrear_payroll_references(doc)

    fresh = build_salary_slip_arrear_snapshot(doc)

    raw = doc.get(
        SALARY_SLIP_ARREAR_SNAPSHOT_FIELD
    )

    if not fresh["arrears"]:

        if raw:

            frappe.throw(
                _("Unexpected Salary Slip arrear snapshot.")
            )

        validate_salary_slip_arrear_rows(
            doc, fresh
        )

        return

    if not raw:

        frappe.throw(
            _("Salary Slip arrear snapshot is missing. "
              "Recalculate payroll.")
        )

    try:

        stored = json.loads(raw)

        valid = (
            isinstance(stored, dict)
            and stored.get("fingerprint")
            == get_salary_slip_arrear_fingerprint(stored)
        )

    except (TypeError, ValueError, KeyError):

        valid = False

    if not valid:

        frappe.throw(
            _("Invalid Salary Slip arrear snapshot.")
        )

    if stored != fresh:

        frappe.throw(
            _("Authorised arrear information changed. "
              "Recalculate payroll before submission.")
        )

    validate_salary_slip_arrear_rows(
        doc, fresh
    )

    return True


def protect_submitted_arrear_snapshot(
    doc, method=None
):

    previous = doc.get_doc_before_save()

    if not previous:

        return

    if previous.docstatus != 1:

        return

    fieldname = SALARY_SLIP_ARREAR_SNAPSHOT_FIELD

    if previous.get(fieldname) != doc.get(fieldname):

        frappe.throw(
            _("Submitted Salary Slip arrear snapshots "
              "cannot be modified.")
        )

    reserved = {
        config["component"]
        for config in ARREAR_COMPONENT_MAP.values()
    }

    reserved.add("Arrear")

    def get_protected_rows(document):

        return sorted(
            (
                table,
                row.salary_component,
                str(money(row.amount)),
                str(money(row.additional_amount)),
                row.additional_salary or "",
            )
            for table in (
                "earnings",
                "deductions",
                "employer_contributions",
            )
            for row in document.get(table, [])
            if row.salary_component in reserved
        )

    if get_protected_rows(previous) != get_protected_rows(doc):

        frappe.throw(
            _("Submitted arrear payroll rows cannot be modified.")
        )



def validate_current_arrear_payroll_references(doc):

    # Called while the employee transaction lock is held.

    submitted_arrears = frappe.db.sql(
        """
        SELECT name
        FROM `tabAdditional Salary`
        WHERE employee = %s
          AND company = %s
          AND salary_component = 'Arrear'
          AND docstatus = 1
          AND payroll_date BETWEEN %s AND %s
        FOR UPDATE
        """,
        (
            doc.employee,
            doc.company,
            doc.start_date,
            doc.end_date,
        ),
        as_dict=True,
    )

    expected = {
        row.name for row in submitted_arrears
    }

    actual = {
        row.additional_salary
        for row in doc.get("earnings", [])
        if row.salary_component == "Arrear"
    }

    if expected != actual:

        frappe.throw(
            _("Submitted arrear transactions changed. "
              "Recalculate the Salary Slip.")
        )

    for name in sorted(expected):

        references = frappe.db.sql(
            """
            SELECT ss.name, ss.docstatus
            FROM `tabSalary Detail` sd
            INNER JOIN `tabSalary Slip` ss
                ON ss.name = sd.parent
            WHERE sd.parenttype = 'Salary Slip'
              AND sd.parentfield = 'earnings'
              AND sd.additional_salary = %s
              AND ss.docstatus IN (0, 1)
              AND ss.name != %s
            FOR UPDATE
            """,
            (name, doc.name),
            as_dict=True,
        )

        if references:

            frappe.throw(
                _("Arrear {0} has conflicting payroll references.")
                .format(name)
            )

    return True
