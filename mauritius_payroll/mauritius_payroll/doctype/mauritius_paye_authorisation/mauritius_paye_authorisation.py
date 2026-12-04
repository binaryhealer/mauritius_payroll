import hashlib
import json

import frappe

from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime

from mauritius_payroll.payroll.payroll_opening import (
    lock_payroll_employee,
)

from mauritius_payroll.payroll.historical_verification import (
    validate_supporting_evidence,
    protect_verification_evidence,
)


DOCTYPE = "Mauritius PAYE Authorisation"


class MauritiusPAYEAuthorisation(Document):

    def validate(self):

        self.validate_identity()
        self.validate_instruction()

    def validate_identity(self):

        if not self.employee or not self.company:

            frappe.throw(
                "Employee and Company are required."
            )

        employee_company = frappe.db.get_value(
            "Employee",
            self.employee,
            "company",
        )

        if employee_company != self.company:

            frappe.throw(
                "Employee company does not match "
                "the PAYE authorisation company."
            )

        country = frappe.db.get_value(
            "Company",
            self.company,
            "country",
        )

        if country != "Mauritius":

            frappe.throw(
                "PAYE authorisation is available only "
                "for Mauritius companies."
            )

    def validate_instruction(self):

        if not self.effective_date:

            frappe.throw(
                "Effective date is required."
            )

        if self.instruction_type not in (
            "Authorisation",
            "Revocation",
        ):

            frappe.throw(
                "Invalid PAYE instruction type."
            )

        if self.section_c not in (
            None, "", "15", "20",
        ):

            frappe.throw(
                "Invalid Section C election."
            )

        selected = (
            cint(self.section_a)
            or cint(self.section_b)
            or self.section_c
        )

        if (
            self.instruction_type == "Authorisation"
            and not selected
        ):

            frappe.throw(
                "Select at least one PAYE "
                "authorisation category."
            )

        if (
            self.instruction_type == "Revocation"
            and selected
        ):

            frappe.throw(
                "Revocation must not contain "
                "PAYE election rates."
            )

    def get_previous_instruction(self):

        records = frappe.db.sql(
            """
            SELECT
                name,
                effective_date,
                instruction_type
            FROM `tabMauritius PAYE Authorisation`
            WHERE employee = %s
              AND company = %s
              AND docstatus = 1
              AND name != %s
            ORDER BY effective_date DESC, name DESC
            LIMIT 1
            FOR UPDATE
            """,
            (
                self.employee,
                self.company,
                self.name,
            ),
            as_dict=True,
        )

        return records[0] if records else None

    def validate_instruction_history(self):

        previous = self.get_previous_instruction()

        if previous:

            if (
                getdate(self.effective_date)
                <= getdate(previous.effective_date)
            ):

                frappe.throw(
                    "The effective date must be later "
                    "than the latest submitted PAYE "
                    "instruction."
                )

        if self.instruction_type == "Revocation":

            if (
                not previous
                or previous.instruction_type
                != "Authorisation"
            ):

                frappe.throw(
                    "Revocation requires an existing "
                    "authorisation that has not "
                    "already been revoked."
                )

        self.previous_instruction = (
            previous.name if previous else None
        )

    def validate_submitted_payroll_history(self):

        records = frappe.db.sql(
            """
            SELECT
                name,
                start_date,
                end_date,
                posting_date
            FROM `tabSalary Slip`
            WHERE employee = %s
              AND company = %s
              AND docstatus = 1
              AND (
                  posting_date >= %s
                  OR end_date >= %s
              )
            ORDER BY posting_date DESC, name DESC
            LIMIT 1
            FOR UPDATE
            """,
            (
                self.employee,
                self.company,
                getdate(self.effective_date),
                getdate(self.effective_date),
            ),
            as_dict=True,
        )

        if records:

            slip = records[0]

            frappe.throw(
                "The PAYE instruction effective date "
                "overlaps already submitted payroll: "
                + slip.name
                + ". Historical payroll correction "
                "requires manual review."
            )

    def before_submit(self):

        frappe.only_for([
            "HR Manager",
            "System Manager",
        ])

        lock_payroll_employee(self.employee)

        self.validate_identity()
        self.validate_instruction()
        self.validate_instruction_history()
        self.validate_submitted_payroll_history()

        if not cint(self.instruction_confirmed):

            frappe.throw(
                "Review and confirm the signed "
                "PAYE instruction before submission."
            )

        file_doc = validate_supporting_evidence(self)

        content = file_doc.get_content()

        if isinstance(content, str):
            content = content.encode("utf-8")

        if not content:

            frappe.throw(
                "Supporting document is empty."
            )

        self.verified_by = frappe.session.user
        self.verified_on = now_datetime()

        snapshot = {
            "snapshot_version": 1,
            "instruction": self.name,
            "employee": self.employee,
            "company": self.company,
            "instruction_type": self.instruction_type,
            "effective_date": str(
                getdate(self.effective_date)
            ),
            "section_a": cint(self.section_a),
            "section_b": cint(self.section_b),
            "section_c": self.section_c or "",
            "previous_instruction": (
                self.previous_instruction or None
            ),
            "instruction_confirmed": True,
            "verification_notes": (
                self.verification_notes or ""
            ),
            "verified_by": self.verified_by,
            "verified_on": str(self.verified_on),
            "supporting_file": {
                "file": file_doc.name,
                "file_url": file_doc.file_url,
                "sha256": hashlib.sha256(
                    content
                ).hexdigest(),
            },
        }

        self.evidence_snapshot = json.dumps(
            snapshot,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )

        protect_verification_evidence(file_doc)

    def before_update_after_submit(self):

        frappe.throw(
            "Submitted PAYE instructions cannot "
            "be modified. Create a new instruction."
        )

    def before_cancel(self):

        frappe.throw(
            "Submitted PAYE instructions cannot "
            "be cancelled. Create a new instruction."
        )

    def on_trash(self):

        if self.docstatus != 0:

            frappe.throw(
                "Submitted PAYE instruction history "
                "must be retained for auditing."
            )
