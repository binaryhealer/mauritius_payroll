import frappe
from frappe import _
from frappe.utils import formatdate, getdate


RULE_SET_DOCTYPE = "Mauritius Statutory Rule Set"


def get_mauritius_statutory_rule_set(value, throw=True):
    target_date = getdate(value)

    matches = frappe.get_all(
        RULE_SET_DOCTYPE,
        filters=[
            ["status", "=", "Active"],
            ["effective_from", "<=", target_date],
            ["effective_to", ">=", target_date],
        ],
        fields=["name", "effective_from", "effective_to"],
        order_by="effective_from desc",
        limit=2,
    )

    if not matches:
        if throw:
            frappe.throw(
                _("No Active Mauritius Statutory Rule Set exists for {0}.").format(
                    formatdate(target_date)
                )
            )
        return None

    if len(matches) > 1:
        frappe.throw(
            _("More than one Active Mauritius Statutory Rule Set applies to {0}.").format(
                formatdate(target_date)
            )
        )

    return frappe.get_cached_doc(
        RULE_SET_DOCTYPE,
        matches[0].name,
    )


def get_mauritius_statutory_rule_value(value, fieldname, default=None):
    rule_set = get_mauritius_statutory_rule_set(value)
    result = rule_set.get(fieldname)

    if result is None:
        return default

    return result


def get_mauritius_fsc_threshold(value, period_number):
    period_number = int(period_number or 0)

    if period_number < 1 or period_number > 13:
        frappe.throw(_("Mauritius FSC period must be between 1 and 13."))

    rule_set = get_mauritius_statutory_rule_set(value)

    for row in rule_set.fsc_thresholds or []:
        if int(row.period_number or 0) == period_number:
            return row.threshold_amount

    frappe.throw(
        _(
            "FSC threshold for period {0} is missing from "
            "Mauritius Statutory Rule Set {1}."
        ).format(period_number, rule_set.name)
    )

def get_mauritius_reference_rate(rule_set, value, throw=True):
    """
    Return the latest Bank of Mauritius reference rate
    effective on or before the supplied date.

    The returned object includes the rate and its audit source.
    """

    from frappe.utils import flt, getdate

    if isinstance(rule_set, str):
        rule_set = frappe.get_doc(
            "Mauritius Statutory Rule Set",
            rule_set,
        )

    target_date = getdate(value)

    applicable = []
    seen_dates = set()

    for row in (
        rule_set.get("fringe_loan_reference_rates") or []
    ):
        if not row.effective_from:
            continue

        effective_from = getdate(row.effective_from)

        if effective_from in seen_dates:
            frappe.throw(
                "Duplicate Mauritius loan reference rate "
                f"for {effective_from}."
            )

        if flt(row.reference_rate_percent) < 0:
            frappe.throw(
                "Mauritius loan reference rate cannot be negative."
            )

        seen_dates.add(effective_from)

        if effective_from <= target_date:
            applicable.append(
                (
                    effective_from,
                    row,
                )
            )

    if not applicable:
        if throw:
            frappe.throw(
                "No Mauritius loan reference rate is "
                f"configured for {target_date}."
            )

        return None

    effective_from, row = max(
        applicable,
        key=lambda item: item[0],
    )

    return frappe._dict(
        {
            "effective_from": effective_from,
            "reference_rate_percent": flt(
                row.reference_rate_percent
            ),
            "source_reference": (
                row.source_reference or ""
            ),
            "source_url": row.source_url or "",
        }
    )

