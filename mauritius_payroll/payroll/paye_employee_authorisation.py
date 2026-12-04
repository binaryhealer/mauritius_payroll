import frappe

from frappe.utils import cint

from mauritius_payroll.payroll.paye_authorisation import (
    resolve_paye_authorisation,
)

from mauritius_payroll.payroll.paye_payment_history import (
    as_amount,
)


STANDARD_EMPLOYEE = "Standard Employee"

FEES_ONLY = "Director / Board Member - Fees Only"

COMBINED_REMUNERATION = "Employee and Director's Fees"


def get_employee_paye_remuneration_type(employee):

    value = frappe.db.get_value(
        "Employee",
        employee,
        "custom_mauritius_paye_remuneration_type",
    ) or STANDARD_EMPLOYEE

    if value not in (
        STANDARD_EMPLOYEE,
        FEES_ONLY,
        COMBINED_REMUNERATION,
    ):

        frappe.throw(
            "Invalid PAYE remuneration classification."
        )

    return value


def verify_private_authorisation_file(
    employee,
    file_url,
):

    if not file_url:
        return False

    if not file_url.startswith("/private/files/"):
        return False

    return bool(
        frappe.db.exists(
            "File",
            {
                "file_url": file_url,
                "is_private": 1,
                "attached_to_doctype": "Employee",
                "attached_to_name": employee,
            },
        )
    )


def resolve_employee_paye_authorisation(
    employee,
    company,
    payment_date,
    monthly_taxable,
    threshold,
    edf_present=False,
):

    fields = [
        "company",
        "custom_mauritius_paye_remuneration_type",
        "custom_mauritius_no_edf_paye_rate",
        "custom_mauritius_paye_authorisation_a",
        "custom_mauritius_paye_authorisation_b",
        "custom_mauritius_paye_authorisation_c",
        "custom_mauritius_paye_authorisation_date",
        "custom_mauritius_paye_authorisation_file",
        "custom_mauritius_paye_authorisation_verified",
        "custom_mauritius_paye_revocation_date",
    ]

    row = frappe.db.get_value(
        "Employee",
        employee,
        fields,
        as_dict=True,
    )

    if not row:

        frappe.throw(
            "Employee not found for PAYE calculation."
        )

    if row.company != company:

        frappe.throw(
            "Employee company does not match payroll company."
        )

    remuneration_type = (
        row.custom_mauritius_paye_remuneration_type
        or STANDARD_EMPLOYEE
    )

    if remuneration_type not in (
        STANDARD_EMPLOYEE,
        FEES_ONLY,
        COMBINED_REMUNERATION,
    ):

        frappe.throw(
            "Invalid PAYE remuneration classification."
        )

    fees_only = remuneration_type == FEES_ONLY

    section_a = bool(
        cint(row.custom_mauritius_paye_authorisation_a)
    )

    section_b = bool(
        cint(row.custom_mauritius_paye_authorisation_b)
    )

    section_c = (
        row.custom_mauritius_paye_authorisation_c or 0
    )

    legacy_rate = as_amount(
        row.custom_mauritius_no_edf_paye_rate or 0
    )

    if (
        legacy_rate
        and not edf_present
    ):

        frappe.throw(
            "Legacy PAYE election requires review. "
            "Transfer the signed authorisation to "
            "Sections A, B or C and clear the legacy "
            "election before calculating PAYE."
        )

    file_url = (
        row.custom_mauritius_paye_authorisation_file
    )

    evidence_verified = (
        bool(
            cint(
                row.custom_mauritius_paye_authorisation_verified
            )
        )
        and verify_private_authorisation_file(
            employee,
            file_url,
        )
    )

    try:

        result = resolve_paye_authorisation(
            payment_date=payment_date,
            monthly_taxable=monthly_taxable,
            threshold=threshold,
            fees_only=fees_only,
            section_a=section_a,
            section_b=section_b,
            section_c=section_c,
            effective_date=(
                row.custom_mauritius_paye_authorisation_date
            ),
            revocation_date=(
                row.custom_mauritius_paye_revocation_date
            ),
            evidence_verified=evidence_verified,
            edf_present=edf_present,
        )

    except ValueError as error:

        frappe.throw(str(error))

    result.update({
        "employee": employee,
        "company": company,
        "remuneration_type": remuneration_type,
        "fees_only": fees_only,
        "evidence_verified": evidence_verified,
        "authorisation_effective_date": (
            str(row.custom_mauritius_paye_authorisation_date)
            if row.custom_mauritius_paye_authorisation_date
            else None
        ),
        "authorisation_revocation_date": (
            str(row.custom_mauritius_paye_revocation_date)
            if row.custom_mauritius_paye_revocation_date
            else None
        ),
    })

    return result



AUTHORISATION_FIELDS = (
    "custom_mauritius_paye_remuneration_type",
    "custom_mauritius_paye_authorisation_a",
    "custom_mauritius_paye_authorisation_b",
    "custom_mauritius_paye_authorisation_c",
    "custom_mauritius_paye_authorisation_date",
    "custom_mauritius_paye_authorisation_file",
)

VERIFIED_FIELD = (
    "custom_mauritius_paye_authorisation_verified"
)



LEGACY_PAYE_AUTHORISATION_FIELDS = (
    "custom_mauritius_no_edf_paye_rate",
    "custom_mauritius_paye_authorisation_date",
    "custom_mauritius_paye_authorisation_file",
    "custom_mauritius_paye_revocation_date",
    "custom_mauritius_paye_authorisation_a",
    "custom_mauritius_paye_authorisation_b",
    "custom_mauritius_paye_authorisation_c",
    "custom_mauritius_paye_authorisation_verified",
)


def protect_legacy_paye_authorisation_fields(doc):

    previous = doc.get_doc_before_save()

    def normalise(value):

        if value in (None, "", 0, "0"):
            return ""

        return str(value)

    for fieldname in LEGACY_PAYE_AUTHORISATION_FIELDS:

        old_value = normalise(
            previous.get(fieldname)
            if previous else None
        )

        new_value = normalise(doc.get(fieldname))

        if old_value != new_value:

            frappe.throw(
                "Legacy Employee PAYE authorisation "
                "fields cannot be modified. "
                "Use Mauritius PAYE Authorisation."
            )


def validate_employee_paye_authorisation(doc, method=None):

    protect_legacy_paye_authorisation_fields(doc)

    from frappe.utils import getdate

    if not doc.company:
        return

    country = frappe.get_cached_value(
        "Company", doc.company, "country"
    )

    if country != "Mauritius":
        return

    previous = doc.get_doc_before_save()

    if previous and cint(previous.get(VERIFIED_FIELD)):

        revocation_field = (
            "custom_mauritius_paye_revocation_date"
        )

        if (
            previous.get(revocation_field)
            != doc.get(revocation_field)
        ):

            roles = frappe.get_roles()

            if (
                frappe.session.user != "Administrator"
                and "HR Manager" not in roles
                and "System Manager" not in roles
            ):

                frappe.throw(
                    "Only an HR Manager or System Manager "
                    "may change a verified PAYE "
                    "authorisation revocation date."
                )

    if previous and cint(previous.get(VERIFIED_FIELD)):

        changed = any(
            previous.get(fieldname) != doc.get(fieldname)
            for fieldname in AUTHORISATION_FIELDS
        )

        if changed:

            doc.set(VERIFIED_FIELD, 0)

            frappe.msgprint(
                "PAYE authorisation details changed. "
                "Verification has been reset."
            )

    effective = doc.get(
        "custom_mauritius_paye_authorisation_date"
    )

    revoked = doc.get(
        "custom_mauritius_paye_revocation_date"
    )

    if revoked and not effective:

        frappe.throw(
            "PAYE authorisation effective date is required "
            "before recording revocation."
        )

    if (
        effective
        and revoked
        and getdate(revoked) < getdate(effective)
    ):

        frappe.throw(
            "Revocation cannot precede authorisation."
        )

    verified = cint(doc.get(VERIFIED_FIELD))

    if not verified:
        return

    previously_verified = bool(
        previous
        and cint(previous.get(VERIFIED_FIELD))
    )

    if not previously_verified:

        roles = frappe.get_roles()

        if (
            frappe.session.user != "Administrator"
            and "HR Manager" not in roles
            and "System Manager" not in roles
        ):

            frappe.throw(
                "Only an HR Manager or System Manager "
                "may verify PAYE authorisation."
            )

    if not effective:

        frappe.throw(
            "PAYE authorisation effective date is required."
        )

    if not (
        cint(doc.get("custom_mauritius_paye_authorisation_a"))
        or cint(doc.get("custom_mauritius_paye_authorisation_b"))
        or doc.get("custom_mauritius_paye_authorisation_c")
        in ("15", "20")
    ):

        frappe.throw(
            "Select at least one PAYE authorisation category."
        )

    if not verify_private_authorisation_file(
        doc.name,
        doc.get(
            "custom_mauritius_paye_authorisation_file"
        ),
    ):

        frappe.throw(
            "A private signed PAYE authorisation attached "
            "to this Employee is required."
        )
