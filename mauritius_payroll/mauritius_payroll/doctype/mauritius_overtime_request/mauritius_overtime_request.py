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
    def validate(self):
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
            self.day_classification = "Normal Working Day"
            self.payroll_treatment = "Weekday Overtime"
            return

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

    @frappe.whitelist()
    def refresh_day_classification(self):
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

        existing = frappe.get_all(
            "Mauritius Overtime Request",
            filters={
                "employee": self.employee,
                "overtime_date": getdate(self.overtime_date),
                "name": ["!=", self.name or ""],
                "status": [
                    "not in",
                    ["Rejected", "Cancelled"],
                ],
            },
            fields=[
                "name",
                "from_time",
                "to_time",
            ],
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


    @frappe.whitelist()
    def submit_for_approval(self):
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

        self.status = "Pending Approval"
        self.save(ignore_permissions=True)

        return {
            "name": self.name,
            "status": self.status,
        }

    @frappe.whitelist()
    def approve(self):
        self.validate_approval_permission()

        if self.status != "Pending Approval":
            frappe.throw(
                _(
                    "Only Pending Approval overtime requests "
                    "can be approved."
                )
            )

        self.validate()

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

        self.status = "Approved"
        self.approved_by = frappe.session.user
        self.approved_on = now_datetime()
        self.rejection_reason = ""

        self.save(ignore_permissions=True)

        return {
            "name": self.name,
            "status": self.status,
            "approved_hours": self.approved_hours,
        }

    @frappe.whitelist()
    def reject(self, reason=None):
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

        self.status = "Rejected"
        self.rejection_reason = reason
        self.approved_hours = 0
        self.approved_weekday_hours = 0
        self.approved_public_holiday_normal_hours = 0
        self.approved_public_holiday_overtime_hours = 0
        self.approved_by = ""
        self.approved_on = None

        self.save(ignore_permissions=True)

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
