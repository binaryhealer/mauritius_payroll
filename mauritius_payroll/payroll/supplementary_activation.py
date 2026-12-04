import frappe


def get_supplementary_activation_status():
    """
    Central supplementary payroll readiness assessment.

    Production processing remains disabled until all
    mandatory financial safeguards are implemented.
    """

    requirements = {
        "earning_classification": True,
        "paye_simulation": True,
        "contribution_simulation": True,
        "accounting_builder": True,
        "accounting_reconciliation": True,
        "source_duplicate_protection": True,
        "accounting_reference_validation": True,

        "statutory_verification": False,
        "verified_financial_history": False,
        "financial_approval_workflow": False,
        "exclusive_accounting_reference_assignment": False,
        "actual_payment_evidence": False,
        "payment_reversal_protection": False,
        "regular_payroll_financial_recognition": False,
        "statutory_reporting_integration": False,
    }

    outstanding = [
        name
        for name, completed in requirements.items()
        if not completed
    ]

    return {
        "requirements": requirements,
        "outstanding_requirements": outstanding,
        "financial_preview_available": (
            frappe.local.site == "payroll-final-test.local"
        ),
        "submission_enabled": False,
        "accounting_posting_enabled": False,
        "payment_recognition_enabled": False,
        "production_ready": False,
    }


def require_supplementary_activation():

    status = get_supplementary_activation_status()

    if not status["submission_enabled"]:

        frappe.throw(
            "Supplementary Payroll is currently restricted "
            "to draft development. Outstanding requirements: "
            + ", ".join(status["outstanding_requirements"])
        )
