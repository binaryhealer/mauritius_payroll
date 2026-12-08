"""Consolidated Mauritius Statement of Emoluments evidence."""

from decimal import Decimal

import frappe

from mauritius_payroll.payroll.annual_reporting_financials import (
    amount,
    make_issue,
)

from mauritius_payroll.payroll.soe_annual_financials import (
    build_annual_soe_financials,
)

from mauritius_payroll.payroll.soe_prgf import (
    resolve_prgf_source,
    summarise_prgf,
)

from mauritius_payroll.payroll.annual_reporting_tax import (
    resolve_source_exemptions,
    resolve_source_paye,
    summarise_amounts,
)

from mauritius_payroll.payroll.roe_edf import (
    get_annual_edf_evidence,
)

from mauritius_payroll.payroll.roe_paye import (
    summarise_paye_records,
)


ZERO = Decimal("0")


def calculate_soe_tax_summary(
    total_emoluments,
    exempt_emoluments,
    recorded_edf,
    recorded_paye,
):

    gross = amount(total_emoluments)
    exempt = amount(exempt_emoluments)
    edf = amount(recorded_edf)
    paye = amount(recorded_paye)

    issues = []

    after_exemptions = None

    if gross is not None and exempt is not None:

        if exempt > gross:

            issues.append(make_issue(
                "SOE_EXEMPTIONS_EXCEED_EMOLUMENTS",
                "Exempt emoluments exceed classified earnings.",
            ))

        else:

            after_exemptions = gross - exempt

    return {
        "classified_emoluments": gross,
        "reviewed_exempt_emoluments": exempt,
        "emoluments_after_exemptions": after_exemptions,
        "recorded_edf": edf,
        "recorded_paye": paye,
        "verified_annual_emoluments": None,
        "verified_annual_exempt_emoluments": None,
        "verified_annual_edf": None,
        "verified_annual_paye": None,
        "paye_remitted": None,
        "issues": issues,
        "issue_ready": False,
        "export_ready": False,
    }


def build_annual_soe_reporting(
    company,
    income_year,
    as_of_date=None,
):

    report = build_annual_soe_financials(
        company,
        income_year,
        as_of_date=as_of_date,
    )

    rows = []

    all_prgf = []
    all_paye = []
    all_exemptions = []

    for employee_row in report["rows"]:

        employee = employee_row["employee"]

        records = employee_row["source_records"]
        sources = employee_row["resolved_sources"]
        allocations = employee_row["soe_allocations"]

        if not (
            len(records)
            == len(sources)
            == len(allocations)
        ):

            frappe.throw(
                "SOE reporting source count mismatch."
            )

        issues = list(employee_row["issues"])

        prgf_records = []
        paye_records = []
        exemption_records = []

        for record, source, allocation in zip(
            records,
            sources,
            allocations,
        ):

            for key in (
                "employee",
                "company",
                "source_name",
                "source_detail",
            ):

                if not (
                    record.get(key)
                    == source.get(key)
                    == allocation.get(key)
                ):

                    frappe.throw(
                        "SOE reporting identity mismatch: "
                        + key
                    )

            if (
                record["source"]
                    != source["source_type"]
                or source["source_type"]
                    != allocation["source_type"]
                or str(record["coverage_month"])
                    != source["payroll_month"]
                or source["payroll_month"]
                    != allocation["payroll_month"]
            ):

                frappe.throw(
                    "SOE reporting period mismatch."
                )

            prgf = resolve_prgf_source(record)

            paye = resolve_source_paye(
                record, source
            )

            exemption = resolve_source_exemptions(
                source, allocation
            )

            prgf_records.append(prgf)
            paye_records.append(paye)
            exemption_records.append(exemption)

            for evidence in (
                prgf, paye, exemption
            ):

                for issue in evidence["issues"]:

                    issues.append({
                        **issue,
                        "source_name":
                            source["source_name"],
                        "month":
                            source["payroll_month"],
                    })

        edf = get_annual_edf_evidence(
            company,
            employee,
            income_year,
            as_of_date=report["as_of_date"],
        )

        issues.extend(edf["issues"])

        prgf_totals = summarise_prgf(
            prgf_records
        )

        paye_totals = summarise_paye_records(
            paye_records
        )

        recorded_paye = summarise_amounts(
            paye_records,
            "recorded_paye",
        )

        exemption_totals = summarise_amounts(
            exemption_records,
            "reviewed_exempt_amount",
        )

        tax_summary = calculate_soe_tax_summary(
            employee_row["complete_source_total"],
            exemption_totals["complete_source_total"],
            edf["recorded_declared_amount"],
            recorded_paye["complete_source_total"],
        )

        issues.extend(tax_summary["issues"])

        rows.append({
            **employee_row,
            "prgf_records": prgf_records,
            "prgf_totals": prgf_totals,
            "paye_records": paye_records,
            "paye_totals": paye_totals,
            "recorded_paye_totals": recorded_paye,
            "exemption_records": exemption_records,
            "exemption_totals": exemption_totals,
            "edf_evidence": edf,
            "recorded_edf_amount":
                edf["recorded_declared_amount"],
            "tax_summary": tax_summary,
            "issues": issues,
            "issue_ready": False,
            "export_ready": False,
        })

        all_prgf.extend(prgf_records)
        all_paye.extend(paye_records)
        all_exemptions.extend(exemption_records)

    return {
        **report,
        "rows": rows,
        "prgf_totals": summarise_prgf(all_prgf),
        "paye_totals":
            summarise_paye_records(all_paye),
        "recorded_paye_totals":
            summarise_amounts(
                all_paye, "recorded_paye"
            ),
        "exemption_totals":
            summarise_amounts(
                all_exemptions,
                "reviewed_exempt_amount",
            ),
        "edf_totals": summarise_amounts(
            rows, "recorded_edf_amount"
        ),
        "verified_annual_total": None,
        "verified_annual_prgf": None,
        "verified_annual_paye": None,
        "verified_annual_edf": None,
        "verified_annual_exempt_emoluments": None,
        "bank_settlement_verified": False,
        "mra_remittance_verified": False,
        "issue_ready": False,
        "export_ready": False,
    }
