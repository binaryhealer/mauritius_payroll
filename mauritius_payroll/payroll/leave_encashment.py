import frappe


def sync_additional_salary_link(doc, method=None):
    """
    Ensure Leave Encashment.additional_salary points to the submitted
    Additional Salary created by standard HRMS.
    """

    if not doc.name:
        return

    additional_salary = frappe.db.get_value(
        "Additional Salary",
        {
            "ref_doctype": "Leave Encashment",
            "ref_docname": doc.name,
            "docstatus": 1,
        },
        "name",
    )

    if (
        additional_salary
        and doc.additional_salary != additional_salary
    ):
        frappe.db.set_value(
            "Leave Encashment",
            doc.name,
            "additional_salary",
            additional_salary,
            update_modified=False,
        )

        doc.additional_salary = additional_salary


def prepare_leave_encashment_cancel(doc, method=None):
    """
    Populate the Additional Salary link before standard HRMS on_cancel
    runs, so HRMS can cancel the generated Additional Salary itself.
    """

    sync_additional_salary_link(doc)
