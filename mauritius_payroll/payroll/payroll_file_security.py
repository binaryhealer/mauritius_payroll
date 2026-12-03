import frappe
from frappe import _
from frappe.utils import cint


def is_protected_payroll_file(doc):
    if not frappe.db.has_column(
        "File", "custom_mauritius_payroll_import_file"
    ):
        return False

    if doc.get("custom_mauritius_payroll_import_file"):
        return True

    previous = doc.get_doc_before_save()

    if previous and previous.get(
        "custom_mauritius_payroll_import_file"
    ):
        return True

    for reference in (doc, previous):

        if not reference:
            continue

        for fieldname in ("content_hash", "file_url"):

            value = reference.get(fieldname)

            if not value:
                continue

            if frappe.db.exists(
                "File",
                {
                    fieldname: value,
                    "custom_mauritius_payroll_import_file": 1,
                },
            ):
                return True

    return False


def protect_payroll_file_privacy(doc, method=None):

    if doc.is_folder:
        return

    if not is_protected_payroll_file(doc):
        return

    if not cint(doc.is_private):
        frappe.throw(
            _("Payroll import files must remain private."),
            frappe.PermissionError,
        )

    if doc.file_url and not doc.file_url.startswith(
        "/private/files/"
    ):
        frappe.throw(
            _("Payroll import files require private storage."),
            frappe.PermissionError,
        )

    previous = doc.get_doc_before_save()

    if previous:

        for fieldname in (
            "file_url",
            "content_hash",
            "owner",
            "attached_to_doctype",
            "attached_to_name",
            "attached_to_field",
        ):

            if str(doc.get(fieldname) or "") != str(
                previous.get(fieldname) or ""
            ):
                frappe.throw(
                    _("Protected payroll file details cannot be changed."),
                    frappe.PermissionError,
                )

        if previous.get(
            "custom_mauritius_payroll_import_file"
        ):
            doc.custom_mauritius_payroll_import_file = 1


def validate_payroll_file_deletion(doc, method=None):

    if is_protected_payroll_file(doc):
        frappe.throw(
            _("Protected payroll import files are retained for auditing."),
            frappe.PermissionError,
        )


def validate_payroll_file_sharing(doc, method=None, share=None):

    if is_protected_payroll_file(doc):
        frappe.throw(
            _("Protected payroll import files cannot be shared."),
            frappe.PermissionError,
        )
