import frappe

DT = "Mauritius Overtime Request"

HR_ROLES = {
    "HR User",
    "HR Manager",
    "System Manager",
}


def is_hr_user(user=None):
    user = user or frappe.session.user
    return (
        user == "Administrator"
        or bool(HR_ROLES.intersection(frappe.get_roles(user)))
    )


def employee_scope(employee, user=None):
    user = user or frappe.session.user

    if not employee or user == "Guest":
        return None

    if "Employee" not in frappe.get_roles(user):
        return None

    row = frappe.db.get_value(
        "Employee", employee,
        ["user_id", "reports_to", "company"],
        as_dict=True,
    )

    if not row:
        return None

    if row.user_id == user:
        return "own"

    if row.reports_to:
        supervisor = frappe.db.get_value(
            "Employee", row.reports_to,
            ["user_id", "company"],
            as_dict=True,
        )

        if (
            supervisor
            and supervisor.user_id == user
            and supervisor.company == row.company
        ):
            return "supervisor"

    return None


def overtime_has_permission(doc, ptype=None, user=None):
    user = user or frappe.session.user

    if is_hr_user(user):
        return True

    saved = (
        frappe.db.get_value(
            DT, doc.name,
            ["employee", "company", "status"],
            as_dict=True,
        )
        if doc.name else None
    )

    target = saved or doc

    scope = employee_scope(target.employee, user)

    if not scope:
        return False

    company = frappe.db.get_value(
        "Employee", target.employee, "company"
    )

    if target.company != company:
        return False

    if ptype in (None, "read", "select"):
        return True

    if ptype == "create":
        return not saved and scope == "own"

    if ptype == "write":
        return bool(
            scope == "own"
            and target.status in (None, "", "Draft")
            and doc.employee == target.employee
            and doc.company == target.company
        )

    return False


def overtime_query_conditions(user=None):
    user = user or frappe.session.user

    if is_hr_user(user):
        return ""

    if "Employee" not in frappe.get_roles(user):
        return "1=0"

    escaped = frappe.db.escape(user)

    return f"""
        EXISTS (
            SELECT 1
            FROM `tabEmployee` e
            LEFT JOIN `tabEmployee` s
                ON s.name = e.reports_to
                AND s.company = e.company
            WHERE
                e.name = `tabMauritius Overtime Request`.employee
                AND e.company = `tabMauritius Overtime Request`.company
                AND (
                    e.user_id = {escaped}
                    OR s.user_id = {escaped}
                )
        )
    """


@frappe.whitelist(methods=["POST"])
def get_overtime_ui_context(name=None):

    user = frappe.session.user
    roles = set(frappe.get_roles(user))
    hr = is_hr_user(user)

    result = {
        "is_hr": hr,
        "can_submit": False,
        "can_approve": False,
    }

    if not name:

        if not frappe.has_permission(DT, "create"):
            frappe.throw_permission_error()

        if not hr:

            employees = frappe.get_all(
                "Employee",
                filters={
                    "user_id": user,
                    "status": "Active",
                },
                fields=["name", "company", "employee_name"],
                limit_page_length=2,
            )

            if len(employees) != 1:
                frappe.throw(
                    "Exactly one active Employee must be "
                    "linked to your User account."
                )

            employee = employees[0]

            if frappe.db.get_value(
                "Company", employee.company, "country"
            ) != "Mauritius":
                frappe.throw_permission_error()

            result.update({
                "employee": employee.name,
                "company": employee.company,
                "employee_name": employee.employee_name,
            })

        return result

    doc = frappe.get_doc(DT, name)
    doc.check_permission("read")
    doc._check_employee_scope()

    result["can_submit"] = bool(
        doc.status == "Draft"
        and frappe.has_permission(DT, "write", doc=doc)
    )

    if doc.status == "Pending Approval":

        context = doc.get_approval_context()
        employee = context["employee"]
        supervisor = context["supervisor"]

        management = (
            user == "Administrator"
            or bool(roles.intersection({
                "HR Manager", "System Manager"
            }))
        )

        result["can_approve"] = bool(
            management
            or (
                employee.user_id != user
                and supervisor
                and supervisor.user_id == user
            )
        )

    return result
