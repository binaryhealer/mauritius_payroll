"""Additional historical annual reporting evidence."""

from copy import deepcopy
from decimal import Decimal

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)


ZERO = Decimal("0")

EVIDENCE_FIELDS = {
    "gross_cash": "recorded_gross_cash",
    "fringe_benefits": "recorded_fringe_benefits",
    "taxable_emoluments": "recorded_taxable_emoluments",
}


def get_required_historical_evidence(source):

    required = []

    for suffix, fieldname in EVIDENCE_FIELDS.items():

        if amount(source.get(fieldname)) is None:

            required.append(suffix)

    gross = amount(
        source.get("recorded_gross_cash")
    )

    taxable = amount(
        source.get("recorded_taxable_emoluments")
    )

    if (
        source.get("source_type") == "Payroll Opening"
        and gross == ZERO
        and taxable is not None
        and taxable > ZERO
        and "gross_cash" not in required
    ):

        required.append("gross_cash")

    return required


def resolve_historical_evidence(source, supplied):

    effective = deepcopy(source)

    required = get_required_historical_evidence(
        source
    )

    issues = []
    supplied_amounts = {}

    result = {
        "original_source": deepcopy(source),
        "effective_source": effective,
        "required_fields": required,
        "supplied_amounts": supplied_amounts,
        "additional_evidence_required": bool(required),
        "historical_evidence_status": "Incomplete",
        "evidence_complete": False,
        "supporting_file_verified": False,
        "issues": issues,
        "export_ready": False,
    }

    for suffix, fieldname in EVIDENCE_FIELDS.items():

        selected = bool(
            supplied.get("provide_historical_" + suffix)
        )

        if selected and suffix not in required:

            issues.append(make_issue(
                "HISTORICAL_OVERRIDE_NOT_ALLOWED",
                "Known original payroll amounts "
                "cannot be overridden.",
                fieldname=fieldname,
            ))

            continue

        if suffix not in required:
            continue

        if not selected:

            issues.append(make_issue(
                "HISTORICAL_AMOUNT_NOT_PROVIDED",
                "Additional historical amount is required.",
                fieldname=fieldname,
            ))

            continue

        value = amount(
            supplied.get(
                "confirmed_historical_" + suffix
            )
        )

        if value is None:

            issues.append(make_issue(
                "HISTORICAL_SUPPLIED_AMOUNT_INVALID",
                "Historical amount is missing or invalid.",
                fieldname=fieldname,
            ))

            continue

        supplied_amounts[suffix] = value

    if not required:

        if not issues:

            result["historical_evidence_status"] = (
                "Not Required"
            )

            result["evidence_complete"] = True

        return result

    if not supplied.get("historical_evidence_confirmed"):

        issues.append(make_issue(
            "HISTORICAL_EVIDENCE_UNCONFIRMED",
            "Confirm additional historical amounts, "
            "including intentional zero amounts.",
        ))

    if not str(
        supplied.get("historical_evidence_document") or ""
    ).strip():

        issues.append(make_issue(
            "HISTORICAL_EVIDENCE_DOCUMENT_MISSING",
            "Additional supporting evidence is required.",
        ))

    if not str(
        supplied.get("historical_evidence_notes") or ""
    ).strip():

        issues.append(make_issue(
            "HISTORICAL_EVIDENCE_NOTES_MISSING",
            "Explain the historical evidence supplied.",
        ))

    if issues:
        return result

    for suffix, value in supplied_amounts.items():

        effective[EVIDENCE_FIELDS[suffix]] = value

    gross = amount(
        effective.get("recorded_gross_cash")
    )

    taxable = amount(
        effective.get("recorded_taxable_emoluments")
    )

    fringe = amount(
        effective.get("recorded_fringe_benefits")
    )

    if (
        gross is not None
        and taxable is not None
        and fringe is not None
        and taxable > gross + fringe
    ):

        issues.append(make_issue(
            "HISTORICAL_TAXABLE_AMOUNT_REVIEW",
            "Historical taxable emoluments exceed "
            "cash earnings and recorded benefits.",
        ))

    if issues:

        result["effective_source"] = deepcopy(source)

        return result

    # The original anomaly remains in original_source.
    # Remove it only from the provisional effective source
    # when additional amounts resolve the discrepancy.

    resolved_codes = set()

    if "gross_cash" in supplied_amounts:

        resolved_codes.add(
            "HISTORICAL_OPENING_GROSS_REVIEW"
        )

    if "fringe_benefits" in supplied_amounts:

        resolved_codes.add(
            "HISTORICAL_OPENING_FRINGE_UNKNOWN"
        )

    effective["issues"] = [
        issue
        for issue in effective.get("issues", [])
        if issue["code"] not in resolved_codes
    ]

    result["historical_evidence_status"] = (
        "Available for Review"
    )

    result["evidence_complete"] = True

    # Availability is not approval.
    # Supporting file integrity and approval authority
    # must be validated separately before submission.

    return result
