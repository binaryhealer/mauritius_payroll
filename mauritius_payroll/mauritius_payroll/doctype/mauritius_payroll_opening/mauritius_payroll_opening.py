import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import (
    add_days,
    add_months,
    flt,
    getdate,
    get_first_day,
    get_last_day,
)


AMOUNT_FIELDS = (
    "basic_salary",
    "gross_cash_earnings",
    "taxable_emoluments",
    "paye_deducted",
    "fsc_deducted",
    "eoy_qualifying_earnings",
    "prescribed_eoy_bonus_paid",
    "prescribed_eoy_bonus_csg_base",
    "other_eoy_bonus_paid",
    "csg_employee",
    "csg_employer",
    "nsf_employee",
    "nsf_employer",
    "hrdc_levy",
    "prgf_employer",
)


class MauritiusPayrollOpening(Document):

    def lock_payroll_employee(self):
        if not self.employee:
            return

        employee = frappe.db.get_value(
            "Employee",
            self.employee,
            "name",
            for_update=True,
        )

        if not employee:
            frappe.throw(_("Employee does not exist."))

        self.flags.payroll_employee_locked = True

    def before_validate(self):
        self.lock_payroll_employee()

    def get_payroll_dependency(self, doctype, filters):
        return frappe.db.get_value(
            doctype,
            filters,
            "name",
            for_update=bool(
                self.flags.payroll_employee_locked
            ),
        )

    def validate(self):
        self.set_employee_details()
        self.validate_opening_dates()
        self.validate_monthly_history()
        self.validate_eoy_csg_history()
        self.validate_duplicate_opening()
        self.validate_salary_slip_overlap()

        if self.flags.payroll_employee_locked:
            self.validate_submission_dependencies()

        self.invalidate_changed_history()

        from mauritius_payroll.payroll.payroll_opening_statutory import (
            validate_opening_statutory_verification,
        )

        validate_opening_statutory_verification(self)

        self.validate_verification_authority()
        self.update_opening_audit()
        self.calculate_opening_totals()

    def set_employee_details(self):
        if not self.employee or not self.company:
            return

        employee = frappe.db.get_value(
            "Employee",
            self.employee,
            [
                "employee_name",
                "company",
                "date_of_joining",
                "relieving_date",
            ],
            as_dict=True,
        )

        if not employee:
            frappe.throw(_("Employee does not exist."))

        if employee.company != self.company:
            frappe.throw(
                _("Employee does not belong to the selected Company.")
            )

        self.employee_name = employee.employee_name
        self.date_of_joining = employee.date_of_joining

        if not self.date_of_joining:
            frappe.throw(_("Employee Date of Joining is required."))

        company = frappe.db.get_value(
            "Company",
            self.company,
            ["country", "default_currency"],
            as_dict=True,
        )

        if (
            company.country != "Mauritius"
            or company.default_currency != "MUR"
        ):
            frappe.throw(
                _("Payroll Opening requires a Mauritius company using MUR.")
            )

        self.currency = "MUR"

    def validate_opening_dates(self):
        if not self.payroll_go_live_date:
            frappe.throw(_("Payroll Go-Live Date is required."))

        go_live = getdate(self.payroll_go_live_date)

        if go_live.day != 1:
            frappe.throw(
                _("Payroll Go-Live Date must be the first day of a month.")
            )

        self.opening_as_at = add_days(go_live, -1)

        if getdate(self.date_of_joining) >= go_live:
            frappe.throw(
                _("No historical payroll is required for an employee "
                  "joining on or after the Payroll Go-Live Date.")
            )

        period = frappe.get_doc(
            "Payroll Period",
            self.payroll_period,
        )

        if period.company != self.company:
            frappe.throw(
                _("Payroll Period belongs to another Company.")
            )

        if not (
            getdate(period.start_date)
            <= go_live
            <= getdate(period.end_date)
        ):
            frappe.throw(
                _("Payroll Go-Live Date must fall within the selected "
                  "Payroll Period.")
            )

        income_year = go_live.year

        if go_live.month < 7:
            income_year -= 1

        expected_start = getdate(
            f"{income_year}-07-01"
        )
        expected_end = getdate(
            f"{income_year + 1}-06-30"
        )

        if (
            getdate(period.start_date) != expected_start
            or getdate(period.end_date) != expected_end
        ):
            frappe.throw(
                _("Mauritius Payroll Period must run from "
                  "1 July to 30 June.")
            )

    def get_required_history_start(self):
        go_live = getdate(self.payroll_go_live_date)

        period_start = getdate(
            frappe.db.get_value(
                "Payroll Period",
                self.payroll_period,
                "start_date",
            )
        )

        calendar_start = getdate(
            f"{go_live.year}-01-01"
        )

        history_start = min(
            period_start,
            calendar_start,
        )

        return max(
            history_start,
            getdate(
                get_first_day(self.date_of_joining)
            ),
        )

    def get_expected_months(self):
        months = []

        current = self.get_required_history_start()
        go_live = getdate(self.payroll_go_live_date)

        while current < go_live:
            months.append(current)
            current = getdate(add_months(current, 1))

        return months

    def validate_monthly_history(self):
        seen = set()

        history_start = self.get_required_history_start()
        go_live = getdate(self.payroll_go_live_date)

        relieving_date = frappe.db.get_value(
            "Employee",
            self.employee,
            "relieving_date",
        )

        if relieving_date and getdate(relieving_date) < go_live:
            frappe.throw(
                _("Employee left before the Payroll Go-Live Date.")
            )

        for row in self.monthly_history:
            if not row.payroll_month:
                frappe.throw(
                    _("Row {0}: Payroll Month is required.")
                    .format(row.idx)
                )

            month = getdate(row.payroll_month)

            if month.day != 1:
                frappe.throw(
                    _("Row {0}: Payroll Month must be the first "
                      "day of a month.").format(row.idx)
                )

            if month in seen:
                frappe.throw(
                    _("Duplicate payroll month: {0}")
                    .format(month.strftime("%B %Y"))
                )

            seen.add(month)

            if not history_start <= month < go_live:
                frappe.throw(
                    _("Row {0}: Payroll Month is outside the "
                      "required historical period.").format(row.idx)
                )

            for fieldname in AMOUNT_FIELDS:
                if flt(row.get(fieldname)) < 0:
                    frappe.throw(
                        _("Row {0}: {1} cannot be negative.")
                        .format(
                            row.idx,
                            row.meta.get_label(fieldname),
                        )
                    )

    def validate_eoy_csg_history(self):
        previous = self.get_doc_before_save()

        old_rows = {
            str(getdate(row.payroll_month)): row
            for row in previous.monthly_history
        } if previous else {}

        for row in self.monthly_history:

            paid = flt(
                row.prescribed_eoy_bonus_paid
            )

            base = flt(
                row.prescribed_eoy_bonus_csg_base
            )

            if not 0 <= base <= paid:
                frappe.throw(
                    _("Row {0}: EOY Bonus CSG portion "
                      "must be between zero and the "
                      "prescribed EOY bonus paid.")
                    .format(row.idx)
                )

            old_row = old_rows.get(
                str(getdate(row.payroll_month))
            )

            if old_row and (
                flt(old_row.prescribed_eoy_bonus_paid)
                != paid
                or flt(
                    old_row.prescribed_eoy_bonus_csg_base
                ) != base
                or previous.employee != self.employee
                or previous.company != self.company
            ):
                row.eoy_csg_history_verified = 0

            previously_verified = bool(
                old_row
                and old_row.eoy_csg_history_verified
            )

            if (
                row.eoy_csg_history_verified
                and not previously_verified
            ):
                frappe.only_for([
                    "HR Manager",
                    "System Manager",
                ])

    def validate_duplicate_opening(self):
        duplicate = self.get_payroll_dependency(
            "Mauritius Payroll Opening",
            {
                "employee": self.employee,
                "company": self.company,
                "docstatus": ["<", 2],
                "name": ["!=", self.name or ""],
            },
        )

        if duplicate:
            frappe.throw(
                _("Payroll Opening already exists for this employee: {0}")
                .format(duplicate)
            )

    def validate_salary_slip_overlap(self):
        for row in self.monthly_history:
            month_start = getdate(row.payroll_month)
            month_end = getdate(get_last_day(month_start))

            existing = self.get_payroll_dependency(
                "Salary Slip",
                {
                    "employee": self.employee,
                    "company": self.company,
                    "docstatus": ["<", 2],
                    "start_date": ["<=", month_end],
                    "end_date": [">=", month_start],
                },
            )

            if existing:
                frappe.throw(
                    _("Historical payroll for {0} overlaps with "
                      "Salary Slip {1}.")
                    .format(
                        month_start.strftime("%B %Y"),
                        existing,
                    )
                )

    def invalidate_changed_history(self):
        previous = self.get_doc_before_save()

        if not previous:
            return

        identity_changed = any(
            str(self.get(fieldname) or "") !=
            str(previous.get(fieldname) or "")
            for fieldname in (
                "employee",
                "company",
                "payroll_go_live_date",
                "payroll_period",
                "date_of_joining",
            )
        )

        previous_rows = {
            str(getdate(row.payroll_month)): row
            for row in previous.monthly_history
        }

        current_months = set()
        changed = identity_changed

        for row in self.monthly_history:
            month = str(getdate(row.payroll_month))
            current_months.add(month)

            old_row = previous_rows.get(month)

            row_changed = (
                identity_changed
                or not old_row
                or any(
                    flt(row.get(fieldname)) !=
                    flt(old_row.get(fieldname))
                    for fieldname in AMOUNT_FIELDS
                )
                or bool(row.eoy_csg_history_verified) !=
                bool(old_row.eoy_csg_history_verified)
                or str(row.remarks or "") !=
                str(old_row.remarks or "")
            )

            if row_changed:
                row.history_confirmed = 0
                changed = True

        if current_months != set(previous_rows):
            changed = True

        if changed or any(
            not row.history_confirmed
            for row in self.monthly_history
        ):
            self.history_verified = 0

    def validate_verification_authority(self):
        previous = self.get_doc_before_save()

        previously_verified = bool(
            previous and previous.history_verified
        )

        if self.history_verified and not previously_verified:
            frappe.only_for(["HR Manager", "System Manager"])
            self.validate_history_completeness()

    def update_opening_audit(self):
        from frappe.utils import now_datetime

        previous = self.get_doc_before_save()

        protected_fields = (
            "import_source_file",
            "import_source_filename",
            "import_source_sha256",
            "imported_by",
            "imported_on",
            "verified_by",
            "verified_on",
            "submitted_by",
            "submitted_on",
        )

        for fieldname in protected_fields:
            self.set(
                fieldname,
                previous.get(fieldname) if previous else None
            )

        if not self.history_verified:
            self.verified_by = None
            self.verified_on = None

        elif not previous or not previous.history_verified:
            self.verified_by = frappe.session.user
            self.verified_on = now_datetime()

    def calculate_opening_totals(self):
        period_start = getdate(
            frappe.db.get_value(
                "Payroll Period",
                self.payroll_period,
                "start_date",
            )
        )

        calendar_year = getdate(
            self.payroll_go_live_date
        ).year

        self.total_opening_taxable_emoluments = 0
        self.total_opening_paye = 0
        self.total_opening_fsc = 0

        self.total_eoy_qualifying_earnings = 0
        self.total_eoy_bonus_paid = 0

        for row in self.monthly_history:
            month = getdate(row.payroll_month)

            if month >= period_start:
                self.total_opening_taxable_emoluments += flt(
                    row.taxable_emoluments
                )

                self.total_opening_paye += flt(
                    row.paye_deducted
                )

                self.total_opening_fsc += flt(
                    row.fsc_deducted
                )

            if month.year == calendar_year:
                self.total_eoy_qualifying_earnings += flt(
                    row.eoy_qualifying_earnings
                )

                self.total_eoy_bonus_paid += flt(
                    row.prescribed_eoy_bonus_paid
                )

    def validate_history_completeness(self):
        confirmed = set()

        for row in self.monthly_history:
            if row.history_confirmed:
                confirmed.add(
                    getdate(row.payroll_month)
                )

        missing = []

        for month in self.get_expected_months():
            if month not in confirmed:
                missing.append(
                    month.strftime("%B %Y")
                )

        if missing:
            frappe.throw(
                _("Missing or unconfirmed payroll history: {0}")
                .format(", ".join(missing))
            )

    def before_submit(self):
        from frappe.utils import now_datetime

        frappe.only_for(["HR Manager", "System Manager"])

        self.validate_history_completeness()

        if not self.history_verified:
            frappe.throw(
                _("Please confirm Historical Payroll Verified "
                  "before submitting.")
            )

        self.validate_submission_dependencies()

        from mauritius_payroll.payroll.payroll_opening_statutory import (
            prepare_opening_statutory_snapshots,
        )

        prepare_opening_statutory_snapshots(self)

        self.submitted_by = frappe.session.user
        self.submitted_on = now_datetime()



    def before_cancel(self):
        self.lock_payroll_employee()
        self.validate_cancellation_dependencies()

    def validate_cancellation_dependencies(self):
        go_live = getdate(self.payroll_go_live_date)

        salary_slip = self.get_payroll_dependency(
            "Salary Slip",
            {
                "employee": self.employee,
                "company": self.company,
                "docstatus": ["<", 2],
                "end_date": [">=", go_live],
            },
        )

        if salary_slip:
            frappe.throw(
                _(
                    "Cannot cancel Payroll Opening because "
                    "Salary Slip {0} exists after payroll go-live. "
                    "Cancel or remove dependent Salary Slips first."
                ).format(salary_slip)
            )

        additional_salary = self.get_payroll_dependency(
            "Additional Salary",
            {
                "employee": self.employee,
                "company": self.company,
                "docstatus": ["<", 2],
                "custom_mauritius_eoy_generated": 1,
                "payroll_date": [">=", go_live],
            },
        )

        if additional_salary:
            frappe.throw(
                _(
                    "Cannot cancel Payroll Opening because "
                    "EOY Additional Salary {0} exists. "
                    "Resolve the dependent EOY Bonus first."
                ).format(additional_salary)
            )


    def validate_submission_dependencies(self):
        go_live = getdate(self.payroll_go_live_date)

        salary_slip = self.get_payroll_dependency(
            "Salary Slip",
            {
                "employee": self.employee,
                "company": self.company,
                "docstatus": ["<", 2],
                "end_date": [">=", go_live],
            },
        )

        if salary_slip:
            frappe.throw(
                _(
                    "Cannot submit Payroll Opening because "
                    "Salary Slip {0} already exists after "
                    "payroll go-live. Resolve the existing "
                    "Salary Slip before submitting."
                ).format(salary_slip)
            )

        additional_salary = self.get_payroll_dependency(
            "Additional Salary",
            {
                "employee": self.employee,
                "company": self.company,
                "docstatus": ["<", 2],
                "custom_mauritius_eoy_generated": 1,
                "payroll_date": [
                    ">=", self.get_required_history_start()
                ],
            },
        )

        if additional_salary:
            frappe.throw(
                _(
                    "Cannot submit Payroll Opening because "
                    "EOY Additional Salary {0} already exists. "
                    "Resolve the existing EOY Bonus first."
                ).format(additional_salary)
            )



@frappe.whitelist()
def get_payroll_opening_defaults(company, employee, go_live_date):
    doctype = "Mauritius Payroll Opening"

    if not (
        frappe.has_permission(doctype, "create")
        or frappe.has_permission(doctype, "write")
    ):
        frappe.throw(_("Not permitted."), frappe.PermissionError)

    employee_doc = frappe.get_doc("Employee", employee)
    employee_doc.check_permission("read")

    go_live = getdate(go_live_date)

    if go_live.day != 1:
        frappe.throw(
            _("Payroll Go-Live Date must be the first day of a month.")
        )

    periods = frappe.get_list(
        "Payroll Period",
        filters={
            "company": company,
            "start_date": ["<=", go_live],
            "end_date": [">=", go_live],
        },
        fields=["name", "start_date", "end_date"],
        limit_page_length=2,
    )

    if not periods:
        frappe.throw(
            _("No accessible Payroll Period covers the Go-Live Date.")
        )

    if len(periods) > 1:
        frappe.throw(
            _("Multiple Payroll Periods cover the Go-Live Date.")
        )

    opening = frappe.new_doc(doctype)
    opening.company = company
    opening.employee = employee
    opening.payroll_go_live_date = go_live
    opening.payroll_period = periods[0].name

    opening.set_employee_details()
    opening.validate_opening_dates()

    return {
        "employee_name": opening.employee_name,
        "date_of_joining": str(opening.date_of_joining),
        "payroll_period": opening.payroll_period,
        "opening_as_at": str(opening.opening_as_at),
        "required_months": [
            str(month)
            for month in opening.get_expected_months()
        ],
    }
