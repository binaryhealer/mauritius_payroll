import datetime

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime

from erpnext.setup.doctype.employee.employee import (
    get_holiday_list_for_employee,
)

from mauritius_payroll.payroll.statutory_rules import (
    get_mauritius_statutory_rule_set,
)


class MauritiusOvertimeRequest(Document):

    def _check_employee_scope(self):

        if not self.employee:
            frappe.throw(_("Employee is required."))

        from frappe.permissions import has_permission

        employee = frappe.get_doc(
            "Employee", self.employee
        )

        from mauritius_payroll.overtime_permissions import (
            is_hr_user,
            employee_scope,
        )

        company = frappe.get_doc(
            "Company", employee.company
        )

        if is_hr_user():

            if not has_permission(
                "Employee",
                ptype="read",
                doc=employee,
            ):
                frappe.throw_permission_error()

            if not any(
                has_permission(
                    "Company",
                    ptype=permission,
                    doc=company,
                )
                for permission in ("read", "select")
            ):
                frappe.throw_permission_error()

        else:
            if not employee_scope(employee.name):
                frappe.throw_permission_error()

        if company.country != "Mauritius":
            frappe.throw(
                _("Mauritius overtime requests require "
                  "a Mauritius company.")
            )

        if self.company and self.company != employee.company:
            frappe.throw(
                _("Overtime request company does not match "
                  "the employee company.")
            )

        if self.overtime_date:

            work_date = getdate(self.overtime_date)

            if (
                employee.date_of_joining
                and work_date < getdate(employee.date_of_joining)
            ):
                frappe.throw(
                    _("Overtime date cannot precede employment.")
                )

            if (
                employee.relieving_date
                and work_date > getdate(employee.relieving_date)
            ):
                frappe.throw(
                    _("Overtime date cannot follow employment termination.")
                )

        return employee

    def _get_authorized_saved_request(self, permission):

        from frappe.permissions import has_permission

        if not self.name or not frappe.db.exists(
            self.doctype, self.name
        ):
            frappe.throw(
                _("Save the overtime request before "
                  "performing this action.")
            )

        saved = frappe.get_doc(
            self.doctype, self.name
        )

        if not has_permission(
            saved.doctype,
            ptype=permission,
            doc=saved,
        ):
            frappe.throw_permission_error()

        saved._check_employee_scope()

        original = saved.get_valid_dict()
        supplied = self.get_valid_dict()

        for df in saved.meta.fields:

            field = df.fieldname

            if field not in original:
                continue

            expected = original.get(field)
            actual = supplied.get(field)

            if df.fieldtype in (
                "Float", "Currency", "Int", "Check"
            ):
                matches = flt(expected) == flt(actual)

            elif df.fieldtype == "Time":

                matches = (
                    saved._time_to_seconds(expected)
                    == saved._time_to_seconds(actual)
                    if expected is not None
                    and actual is not None
                    else expected == actual
                )

            else:

                matches = str(expected or "") == str(
                    actual or ""
                )

            if not matches:
                frappe.throw(
                    _("Overtime request contains unsaved "
                      "changes. Save and reload before "
                      "performing this action.")
                )

        return saved

    def _validate_protected_overtime_fields(self):

        fields = (
            "approved_hours",
            "approved_weekday_hours",
            "approved_public_holiday_normal_hours",
            "approved_public_holiday_overtime_hours",
            "approved_by",
            "approved_on",
            "rejection_reason",
            "salary_slip",
            "processed_on",
        )

        previous = self.get_doc_before_save()

        if self.is_new():

            if self.status not in (None, "", "Draft"):
                frappe.throw(
                    _("New overtime requests must start "
                      "in Draft status."),
                    frappe.PermissionError,
                )

            self.status = "Draft"

            if any(self.get(field) for field in fields):
                frappe.throw(
                    _("Approval and payroll fields cannot "
                      "be supplied on a new request."),
                    frappe.PermissionError,
                )

            return

        if not previous:
            previous = frappe.get_doc(
                self.doctype, self.name
            )

        authorized_transition = getattr(
            self,
            "_authorized_overtime_transition",
            None,
        )

        if self.status != previous.status:

            transition = (
                previous.status,
                self.status,
            )

            allowed = {
                ("Draft", "Pending Approval"),
                ("Pending Approval", "Approved"),
                ("Pending Approval", "Rejected"),
            }

            if (
                transition not in allowed
                or authorized_transition != transition
            ):
                frappe.throw(
                    _("Use the authorized overtime workflow "
                      "actions to change status."),
                    frappe.PermissionError,
                )

        if not authorized_transition:

            for field in fields:

                old = previous.get(field)
                new = self.get(field)

                if field.startswith("approved_") and field.endswith("hours"):
                    changed = flt(old) != flt(new)
                else:
                    changed = str(old or "") != str(new or "")

                if changed:
                    frappe.throw(
                        _("Protected overtime field cannot "
                          "be modified: {0}").format(field),
                        frappe.PermissionError,
                    )

        if previous.status != "Draft":

            immutable_fields = (
                "employee",
                "company",
                "overtime_date",
                "from_time",
                "to_time",
                "break_minutes",
                "reason",
                "proof",
            )

            for field in immutable_fields:

                old = previous.get(field)
                new = self.get(field)

                if field in ("from_time", "to_time"):
                    changed = (
                        self._time_to_seconds(old)
                        != self._time_to_seconds(new)
                    )
                elif field == "break_minutes":
                    changed = flt(old) != flt(new)
                else:
                    changed = str(old or "") != str(new or "")

                if changed:
                    frappe.throw(
                        _("Submitted overtime request "
                          "details cannot be changed."),
                        frappe.PermissionError,
                    )

            if not authorized_transition:
                frappe.throw(
                    _("Only Draft overtime requests "
                      "can be edited."),
                    frappe.PermissionError,
                )

    def validate_share(self, docshare):
        frappe.throw(
            _("Document sharing is disabled for Mauritius "
              "Overtime Requests. Access is controlled by "
              "employee, supervisor and HR permissions."),
            frappe.PermissionError,
        )

    def on_trash(self):

        saved_status = frappe.db.get_value(
            self.doctype, self.name, "status"
        )

        if saved_status != "Draft":
            frappe.throw(
                _("Only Draft overtime requests "
                  "can be deleted.")
            )

    def validate(self):
        self._check_employee_scope()

        from mauritius_payroll.overtime_permissions import (
            is_hr_user,
            employee_scope,
        )

        if not is_hr_user():

            scope = employee_scope(self.employee)

            if self.is_new() and scope != "own":
                frappe.throw_permission_error()

            if not self.is_new():
                previous = self.get_doc_before_save()

                if previous and (
                    previous.employee != self.employee
                    or previous.company != self.company
                ):
                    frappe.throw_permission_error()

            transition = getattr(
                self, "_authorized_overtime_transition", None
            )

            if scope != "own" and transition not in (
                ("Pending Approval", "Approved"),
                ("Pending Approval", "Rejected"),
            ):
                frappe.throw_permission_error()
        self._validate_protected_overtime_fields()
        self.set_employee_details()
        self.calculate_requested_hours()
        self.classify_day()
        self.calculate_public_holiday_split()
        self.validate_public_holiday_split()
        self.validate_overlap()

    def set_employee_details(self):
        if not self.employee:
            return

        employee = frappe.db.get_value(
            "Employee",
            self.employee,
            [
                "employee_name",
                "company",
            ],
            as_dict=True,
        )

        if not employee:
            frappe.throw(
                _("Employee {0} does not exist.").format(
                    self.employee
                )
            )

        self.employee_name = employee.employee_name
        self.company = employee.company

    def calculate_requested_hours(self):
        if not self.from_time or not self.to_time:
            self.requested_hours = 0
            return

        start = self._time_to_seconds(self.from_time)
        end = self._time_to_seconds(self.to_time)

        if not (
            0 <= start < 86400
            and 0 <= end < 86400
        ):
            frappe.throw(
                _("Overtime times must be within the same calendar day.")
            )

        if end <= start:
            frappe.throw(
                _(
                    "To Time must be later than From Time. "
                    "Create separate overtime requests when work crosses midnight."
                )
            )

        break_minutes = flt(self.break_minutes or 0)

        if break_minutes < 0:
            frappe.throw(
                _("Break Minutes cannot be negative.")
            )

        gross_hours = (end - start) / 3600
        net_hours = gross_hours - (break_minutes / 60)

        if net_hours <= 0:
            frappe.throw(
                _(
                    "Requested overtime hours must be greater than zero "
                    "after deducting the break."
                )
            )

        self.requested_hours = flt(net_hours, 2)

    def classify_day(self):
        if not self.employee or not self.overtime_date:
            return

        holiday_list = get_holiday_list_for_employee(
            self.employee,
            raise_exception=False,
            as_on=getdate(self.overtime_date),
        )

        self.holiday_list = holiday_list or ""
        self.holiday_description = ""

        if not holiday_list:
            frappe.throw(
                _("A valid Holiday List is required before "
                  "overtime can be classified.")
            )

        holiday_period = frappe.db.get_value(
            "Holiday List",
            holiday_list,
            ["from_date", "to_date"],
            as_dict=True,
        )

        if (
            not holiday_period
            or not holiday_period.from_date
            or not holiday_period.to_date
            or not (
                getdate(holiday_period.from_date)
                <= getdate(self.overtime_date)
                <= getdate(holiday_period.to_date)
            )
        ):
            frappe.throw(
                _("Holiday List does not cover the overtime date.")
            )

        holiday = frappe.db.get_value(
            "Holiday",
            {
                "parent": holiday_list,
                "parenttype": "Holiday List",
                "holiday_date": getdate(self.overtime_date),
            },
            [
                "weekly_off",
                "description",
            ],
            as_dict=True,
        )

        if not holiday:
            self.day_classification = "Normal Working Day"
            self.payroll_treatment = "Weekday Overtime"
            return

        self.holiday_description = holiday.description or ""

        if holiday.weekly_off:
            self.day_classification = "Weekly Rest Day"
            self.payroll_treatment = "Manual Review"
            return

        self.day_classification = "Public Holiday"
        self.payroll_treatment = "Public Holiday Split"

    @frappe.whitelist(methods=["POST"])
    def refresh_day_classification(self):

        if self.is_new():
            if not frappe.has_permission(
                self.doctype, "create"
            ):
                frappe.throw_permission_error()
        else:
            frappe.get_doc(
                self.doctype, self.name
            ).check_permission("write")

        self._check_employee_scope()
        self.set_employee_details()
        self.calculate_requested_hours()
        self.classify_day()
        self.calculate_public_holiday_split()

        return {
            "company": self.company,
            "holiday_list": self.holiday_list,
            "holiday_description": self.holiday_description,
            "day_classification": self.day_classification,
            "payroll_treatment": self.payroll_treatment,
            "requested_hours": self.requested_hours,
            "public_holiday_normal_hours": self.public_holiday_normal_hours,
            "public_holiday_overtime_hours": self.public_holiday_overtime_hours,
        }

    def calculate_public_holiday_split(self):
        if self.day_classification != "Public Holiday":
            self.public_holiday_normal_hours = 0
            self.public_holiday_overtime_hours = 0
            return

        if not self.overtime_date:
            return

        rules = get_mauritius_statutory_rule_set(
            self.overtime_date
        )

        normal_daily_hours = flt(
            rules.overtime_normal_working_hours_per_day
            or 0
        )

        if normal_daily_hours <= 0:
            frappe.throw(
                _(
                    "Normal Working Hours Per Day must be "
                    "greater than zero in Mauritius "
                    "Statutory Rule Set {0}."
                ).format(rules.name)
            )

        requested_hours = flt(
            self.requested_hours or 0,
            2,
        )

        self.public_holiday_normal_hours = flt(
            min(
                requested_hours,
                normal_daily_hours,
            ),
            2,
        )

        self.public_holiday_overtime_hours = flt(
            max(
                requested_hours
                - normal_daily_hours,
                0,
            ),
            2,
        )

    def validate_public_holiday_split(self):
        normal_hours = flt(
            self.public_holiday_normal_hours or 0
        )
        overtime_hours = flt(
            self.public_holiday_overtime_hours or 0
        )

        if normal_hours < 0 or overtime_hours < 0:
            frappe.throw(
                _(
                    "Public holiday overtime hours cannot be negative."
                )
            )

        if self.day_classification != "Public Holiday":
            self.public_holiday_normal_hours = 0
            self.public_holiday_overtime_hours = 0
            return

        split_total = flt(
            normal_hours + overtime_hours,
            2,
        )

        if split_total != flt(self.requested_hours, 2):
            frappe.throw(
                _(
                    "Public Holiday Normal Hours plus Public Holiday "
                    "Overtime Hours must equal Requested Hours ({0})."
                ).format(
                    flt(self.requested_hours, 2)
                )
            )

    def validate_overlap(self):
        if (
            not self.employee
            or not self.overtime_date
            or not self.from_time
            or not self.to_time
        ):
            return

        # Serialize overtime validation for the same employee.
        frappe.db.sql(
            """
            SELECT name
            FROM `tabEmployee`
            WHERE name = %s
            FOR UPDATE
            """,
            (self.employee,),
        )

        # Locking read ensures recently committed requests
        # remain visible even under an older transaction snapshot.
        existing = frappe.db.sql(
            """
            SELECT name, from_time, to_time
            FROM `tabMauritius Overtime Request`
            WHERE employee = %s
              AND overtime_date = %s
              AND name != %s
              AND status NOT IN ('Rejected', 'Cancelled')
            FOR UPDATE
            """,
            (
                self.employee,
                getdate(self.overtime_date),
                self.name or "",
            ),
            as_dict=True,
        )

        start = self._time_to_seconds(self.from_time)
        end = self._time_to_seconds(self.to_time)

        for row in existing:
            other_start = self._time_to_seconds(
                row.from_time
            )
            other_end = self._time_to_seconds(
                row.to_time
            )

            if start < other_end and end > other_start:
                frappe.throw(
                    _(
                        "Overtime overlaps with existing request {0}."
                    ).format(row.name)
                )

    def get_approval_context(self):
        """
        Return the employee, supervisor and approval-user context.
        """

        employee = frappe.db.get_value(
            "Employee",
            self.employee,
            [
                "name",
                "employee_name",
                "user_id",
                "reports_to",
            ],
            as_dict=True,
        )

        if not employee:
            frappe.throw(
                _("Employee {0} does not exist.").format(
                    self.employee
                )
            )

        supervisor = None

        if employee.reports_to:
            supervisor = frappe.db.get_value(
                "Employee",
                employee.reports_to,
                [
                    "name",
                    "employee_name",
                    "user_id",
                ],
                as_dict=True,
            )

        return {
            "employee": employee,
            "supervisor": supervisor,
        }

    def validate_approval_permission(self):
        """
        Allow approval/rejection by:
        - the employee's mapped supervisor user;
        - HR Manager; or
        - System Manager.

        Employees cannot approve their own overtime unless they also
        hold a management override role.
        """

        user = frappe.session.user
        roles = set(frappe.get_roles(user))

        management_override = bool(
            roles.intersection({
                "HR Manager",
                "System Manager",
            })
        )

        context = self.get_approval_context()

        employee = context["employee"]
        supervisor = context["supervisor"]

        if employee.user_id == user and not management_override:
            frappe.throw(
                _(
                    "You cannot approve your own overtime request."
                )
            )

        if management_override:
            return

        if not employee.reports_to:
            frappe.throw(
                _(
                    "Employee {0} has no supervisor configured "
                    "in Reports To. An HR Manager must review "
                    "this overtime request."
                ).format(
                    employee.employee_name or employee.name
                )
            )

        if not supervisor:
            frappe.throw(
                _(
                    "The configured supervisor Employee {0} "
                    "could not be found."
                ).format(employee.reports_to)
            )

        if not supervisor.user_id:
            frappe.throw(
                _(
                    "Supervisor {0} does not have a User linked. "
                    "Link a User to the supervisor or have an "
                    "HR Manager review this request."
                ).format(
                    supervisor.employee_name
                    or supervisor.name
                )
            )

        if supervisor.user_id != user:
            frappe.throw(
                _(
                    "Only supervisor {0}, an HR Manager, or a "
                    "System Manager can approve this overtime request."
                ).format(
                    supervisor.employee_name
                    or supervisor.name
                )
            )


    @frappe.whitelist(methods=["POST"])
    def submit_for_approval(self):
        saved = self._get_authorized_saved_request("write")
        return saved._submit_for_approval()

    def _submit_for_approval(self):
        if self.status != "Draft":
            frappe.throw(
                _(
                    "Only Draft overtime requests can be submitted "
                    "for approval."
                )
            )

        self.validate()

        if self.day_classification == "Weekly Rest Day":
            frappe.throw(
                _(
                    "Weekly Rest Day overtime requires manual review "
                    "before it can be submitted for payroll approval."
                )
            )

        self._authorized_overtime_transition = (
            "Draft", "Pending Approval"
        )

        self.status = "Pending Approval"

        try:
            self.save()
        finally:
            self._authorized_overtime_transition = None

        return {
            "name": self.name,
            "status": self.status,
        }

    @frappe.whitelist(methods=["POST"])
    def approve(self):
        saved = self._get_authorized_saved_request("read")
        return saved._approve()

    def _approve(self):
        self.validate_approval_permission()

        if self.status != "Pending Approval":
            frappe.throw(
                _(
                    "Only Pending Approval overtime requests "
                    "can be approved."
                )
            )

        self._check_employee_scope()
        self.set_employee_details()
        self.calculate_requested_hours()
        self.classify_day()
        self.calculate_public_holiday_split()
        self.validate_public_holiday_split()
        self.validate_overlap()

        self.approved_hours = flt(
            self.requested_hours,
            2,
        )

        self.approved_weekday_hours = 0
        self.approved_public_holiday_normal_hours = 0
        self.approved_public_holiday_overtime_hours = 0

        if self.payroll_treatment == "Weekday Overtime":
            self.approved_weekday_hours = self.approved_hours

        elif self.payroll_treatment == "Public Holiday Split":
            self.approved_public_holiday_normal_hours = flt(
                self.public_holiday_normal_hours,
                2,
            )
            self.approved_public_holiday_overtime_hours = flt(
                self.public_holiday_overtime_hours,
                2,
            )

        else:
            frappe.throw(
                _(
                    "This overtime request requires manual review "
                    "and cannot be automatically approved for payroll."
                )
            )

        self._authorized_overtime_transition = (
            "Pending Approval", "Approved"
        )

        self.status = "Approved"
        self.approved_by = frappe.session.user
        self.approved_on = now_datetime()
        self.rejection_reason = ""

        try:
            self.save(ignore_permissions=True)
        finally:
            self._authorized_overtime_transition = None

        return {
            "name": self.name,
            "status": self.status,
            "approved_hours": self.approved_hours,
        }

    @frappe.whitelist(methods=["POST"])
    def reject(self, reason=None):
        saved = self._get_authorized_saved_request("read")
        return saved._reject(reason=reason)

    def _reject(self, reason=None):
        self.validate_approval_permission()

        if self.status != "Pending Approval":
            frappe.throw(
                _(
                    "Only Pending Approval overtime requests "
                    "can be rejected."
                )
            )

        reason = (reason or "").strip()

        if not reason:
            frappe.throw(
                _("Rejection Reason is required.")
            )

        self._authorized_overtime_transition = (
            "Pending Approval", "Rejected"
        )

        self.status = "Rejected"
        self.rejection_reason = reason
        self.approved_hours = 0
        self.approved_weekday_hours = 0
        self.approved_public_holiday_normal_hours = 0
        self.approved_public_holiday_overtime_hours = 0
        self.approved_by = ""
        self.approved_on = None

        try:
            self.save(ignore_permissions=True)
        finally:
            self._authorized_overtime_transition = None

        return {
            "name": self.name,
            "status": self.status,
        }

    @staticmethod
    def _time_to_seconds(value):
        if isinstance(value, datetime.timedelta):
            return int(value.total_seconds())

        if isinstance(value, datetime.time):
            return (
                value.hour * 3600
                + value.minute * 60
                + value.second
            )

        if isinstance(value, str):
            parts = value.split(":")

            if len(parts) < 2:
                frappe.throw(
                    _("Invalid time value: {0}").format(
                        value
                    )
                )

            hour = int(parts[0])
            minute = int(parts[1])
            second = (
                int(float(parts[2]))
                if len(parts) > 2
                else 0
            )

            return (
                hour * 3600
                + minute * 60
                + second
            )

        frappe.throw(
            _("Unsupported time value: {0}").format(value)
        )
