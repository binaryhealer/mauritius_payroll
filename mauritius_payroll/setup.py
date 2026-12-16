import frappe


STATUTORY_SALARY_COMPONENTS = {
    "PAYE": {
        "type": "Deduction",
        "salary_component_abbr": "IT",
        "description": "Income Tax",
        "is_income_tax_component": 1,
        "is_tax_applicable": 1,
        "variable_based_on_taxable_salary": 1,
        "remove_if_zero_valued": 1,
    },
    "CSG Employee": {
        "type": "Deduction",
        "salary_component_abbr": "CSGEE",
        "description": "CSG Employee",
        "remove_if_zero_valued": 1,
    },
    "CSG Employer": {
        "type": "Employer Contribution",
        "salary_component_abbr": "CSGER",
        "description": "CSG Employer",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
    },
    "CSG Employee - EOY Bonus": {
        "type": "Deduction",
        "salary_component_abbr": "CSGEEB",
        "description": "CSG Employee - EOY Bonus",
        "remove_if_zero_valued": 1,
    },
    "CSG Employer - EOY Bonus": {
        "type": "Employer Contribution",
        "salary_component_abbr": "CSGERB",
        "description": "CSG Employer - EOY Bonus",
        "remove_if_zero_valued": 1,
    },
    "NSF Employee": {
        "type": "Deduction",
        "salary_component_abbr": "NSFEE",
        "description": "NSF Employee",
        "remove_if_zero_valued": 1,
    },
    "NSF Employer": {
        "type": "Employer Contribution",
        "salary_component_abbr": "NSFER",
        "description": "NSF Employer",
        "remove_if_zero_valued": 1,
    },
    "HRDC Training Levy": {
        "type": "Employer Contribution",
        "salary_component_abbr": "HRDC",
        "description": "HRDC Training Levy",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
    },
    "PRGF Employer": {
        "type": "Employer Contribution",
        "salary_component_abbr": "PRGF",
        "description": "PRGF Employer",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
    },
    "Fair Share Contribution": {
        "type": "Deduction",
        "salary_component_abbr": "FSC",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
    },
    "Statutory EOY Bonus": {
        "type": "Earning",
        "salary_component_abbr": "EOYB",
        "description": "Statutory EOY Bonus",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
        "custom_mauritius_csg_treatment": "Prescribed EOY Bonus",
    },
    "Transport Allowance": {
        "type": "Earning",
        "salary_component_abbr": "TRNSP",
        "description": "Mauritius Transport Allowance",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
        "custom_mauritius_transport_treatment": (
            "Private Car Transport Allowance"
        ),
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 0,
        "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    },
    "Bus Fare": {
        "type": "Earning",
        "salary_component_abbr": "BUS",
        "description": "Mauritius Bus / Public Transport Fare",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
        "custom_mauritius_transport_treatment": (
            "Bus / Public Transport Fare"
        ),
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 0,
        "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    },
    "Sales Commission": {
        "type": "Earning",
        "salary_component_abbr": "COMM",
        "description": "Employee Sales Commission",
        "is_tax_applicable": 1,
        "remove_if_zero_valued": 1,
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 0,
        "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    },
    "Overtime": {
        "type": "Earning",
        "salary_component_abbr": "OT",
        "description": "Mauritius Statutory Overtime",
        "is_tax_applicable": 1,
        "depends_on_payment_days": 0,
        "remove_if_zero_valued": 1,
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 1,
        "custom_mauritius_eoy_bonus_qualifying_earning": 1,
    },
    "Fringe Benefit": {
        "type": "Earning",
        "salary_component_abbr": "FB",
        "description": "Mauritius Taxable Fringe Benefit",
        "is_tax_applicable": 1,
        "depends_on_payment_days": 0,
        "do_not_include_in_total": 1,
        "do_not_include_in_accounts": 1,
        "remove_if_zero_valued": 1,
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 0,
        "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    },
}


STATUTORY_SALARY_COMPONENTS["Director's Fees"] = {
    "salary_component_abbr": "DF",
    "type": "Earning",
    "is_tax_applicable": 1,
    "depends_on_payment_days": 0,
    "do_not_include_in_total": 0,
    "do_not_include_in_accounts": 0,
    "statistical_component": 0,
    "is_flexible_benefit": 0,
    "custom_mauritius_csg_treatment": "",
    "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    "custom_mauritius_transport_treatment": "",
    "custom_mauritius_nsf_base": 0,
    "custom_mauritius_hrdc_levy_base": 0,
    "custom_mauritius_prgf_base": 0,
}




ARREAR_STATUTORY_COMPONENTS = {

    "CSG Employee - Arrear": ("CSG Employee", "CSGEEA"),

    "CSG Employer - Arrear": ("CSG Employer", "CSGERA"),

    "NSF Employee - Arrear": ("NSF Employee", "NSFEEA"),

    "NSF Employer - Arrear": ("NSF Employer", "NSFERA"),

    "HRDC Training Levy - Arrear": ("HRDC Training Levy", "HRDCA"),

    "PRGF Employer - Arrear": ("PRGF Employer", "PRGFA"),
}


for arrear_name, (
    regular_name,
    abbreviation,
) in ARREAR_STATUTORY_COMPONENTS.items():

    STATUTORY_SALARY_COMPONENTS[arrear_name] = {

        **STATUTORY_SALARY_COMPONENTS[regular_name],

        "salary_component_abbr": abbreviation,
        "description": arrear_name,

        "depends_on_payment_days": 0,
        "statistical_component": 0,
        "do_not_include_in_total": 0,
        "do_not_include_in_accounts": 0,
        "remove_if_zero_valued": 1,

        "is_income_tax_component": 0,
        "variable_based_on_taxable_salary": 0,

        "custom_mauritius_csg_treatment": "",
        "custom_mauritius_nsf_base": 0,
        "custom_mauritius_hrdc_levy_base": 0,
        "custom_mauritius_prgf_base": 0,
        "custom_mauritius_eoy_bonus_qualifying_earning": 0,
    }


STATUTORY_SALARY_COMPONENTS["Arrear"] = {

    "type": "Earning",
    "salary_component_abbr": "A",
    "description": "Mauritius Historical Salary Arrear",

    "is_tax_applicable": 1,
    "depends_on_payment_days": 0,
    "remove_if_zero_valued": 1,

    "statistical_component": 0,
    "do_not_include_in_total": 0,
    "do_not_include_in_accounts": 0,

    "round_to_the_nearest_integer": 0,
    "amount_based_on_formula": 0,

    "custom_mauritius_csg_treatment": "",
    "custom_mauritius_transport_treatment": "",
    "custom_mauritius_nsf_base": 0,
    "custom_mauritius_hrdc_levy_base": 0,
    "custom_mauritius_prgf_base": 0,
    "custom_mauritius_eoy_bonus_qualifying_earning": 0,
}


STANDARD_SALARY_COMPONENT_DEFAULTS = {
    "Basic": {
        "custom_mauritius_csg_treatment": "Regular Remuneration",
        "custom_mauritius_nsf_base": 1,
        "custom_mauritius_hrdc_levy_base": 1,
        "custom_mauritius_prgf_base": 1,
        "custom_mauritius_eoy_bonus_qualifying_earning": 1,
    },
}


def validate_shared_component_defaults(doc, values):

    from frappe.utils import cint

    differences = []

    for fieldname, expected in values.items():

        actual = doc.get(fieldname)

        field = doc.meta.get_field(fieldname)

        if field and field.fieldtype == "Check":

            matches = cint(actual) == cint(expected)

        elif expected == "":

            matches = actual in ("", None)

        else:

            matches = actual == expected

        if not matches:

            differences.append(
                f"{fieldname}: existing={actual!r}, "
                f"expected={expected!r}"
            )

    if differences:

        frappe.throw(
            "Shared Salary Component requires administrator review: "
            + doc.name
            + ". "
            + "; ".join(differences)
            + ". Company Setup will not overwrite "
              "existing shared statutory settings."
        )


def ensure_standard_salary_component_defaults(preserve_existing=False):
    """
    Apply Mauritius statutory treatment flags to standard ERPNext
    Salary Components without changing their company account mappings.
    """

    for component_name, values in STANDARD_SALARY_COMPONENT_DEFAULTS.items():
        if not frappe.db.exists("Salary Component", component_name):
            continue

        doc = frappe.get_doc("Salary Component", component_name)

        if preserve_existing:
            validate_shared_component_defaults(doc, values)
            continue

        changed = False

        for fieldname, value in values.items():
            if doc.get(fieldname) != value:
                doc.set(fieldname, value)
                changed = True

        if changed:
            doc.save(ignore_permissions=True)




def ensure_standard_basic_formula():
    """Configure a missing standard Basic formula safely."""

    from frappe.utils import cint, flt

    if not frappe.db.exists("Salary Component", "Basic"):
        frappe.throw("Basic Salary Component is required.")

    doc = frappe.get_doc("Salary Component", "Basic")

    supported_formulas = (
        "base", "base*1", "1*base",
    )

    formula = "".join((doc.get("formula") or "").split())

    if (
        doc.get("type") != "Earning"
        or cint(doc.get("statistical_component"))
        or (doc.get("condition") or "").strip()
    ):
        frappe.throw(
            "Basic Salary Component requires administrator "
            "review. Existing configuration is not standard."
        )

    if formula:

        if (
            formula not in supported_formulas
            or not cint(doc.get("amount_based_on_formula"))
        ):
            frappe.throw(
                "Basic Salary Component has an existing "
                "non-standard formula. Administrator review "
                "is required. It will not be overwritten."
            )

        return False

    if flt(doc.get("amount")):
        frappe.throw(
            "Basic Salary Component has an existing fixed "
            "amount. Administrator review is required."
        )

    # Basic is shared between companies. Check existing
    # Salary Structures before supplying a missing default.

    rows = frappe.get_all(
        "Salary Detail",
        filters={
            "parenttype": "Salary Structure",
            "salary_component": "Basic",
            "docstatus": ["<", 2],
        },
        fields=[
            "parent",
            "formula",
            "amount_based_on_formula",
            "condition",
        ],
    )

    conflicts = sorted({
        row.get("parent")
        for row in rows
        if (
            not cint(row.get("amount_based_on_formula"))
            or "".join(
                (row.get("formula") or "").split()
            ) not in supported_formulas
            or (row.get("condition") or "").strip()
        )
    })

    if conflicts:
        frappe.throw(
            "Basic formula cannot be configured automatically. "
            "Review existing Salary Structures: "
            + ", ".join(conflicts)
        )

    doc.set("amount_based_on_formula", 1)
    doc.set("formula", "base")

    doc.save(ignore_permissions=True)

    return True


def ensure_statutory_salary_components(preserve_existing=False):
    """Create or update Mauritius statutory Salary Components.

    Existing company-specific account mappings are intentionally preserved.
    """
    for component_name, values in STATUTORY_SALARY_COMPONENTS.items():
        if frappe.db.exists("Salary Component", component_name):
            doc = frappe.get_doc("Salary Component", component_name)

            if preserve_existing:
                validate_shared_component_defaults(doc, values)
                continue

            changed = False

            for fieldname, value in values.items():
                if doc.get(fieldname) != value:
                    doc.set(fieldname, value)
                    changed = True

            if changed:
                doc.save(ignore_permissions=True)

        else:
            doc = frappe.get_doc(
                {
                    "doctype": "Salary Component",
                    "salary_component": component_name,
                    **values,
                }
            )
            doc.insert(ignore_permissions=True)

DEFAULT_MAURITIUS_RULE_SET_2026_2027 = {
    "rule_set_name": "Mauritius 2026-2027",
    "status": "Active",
    "effective_from": "2026-07-01",
    "effective_to": "2027-06-30",
    "source_reference": (
        "Income Tax Act, First Schedule Part I and "
        "section 16C(3), as amended by Finance Act 2026, "
        "Act No. 14 of 2026, sections 7(b) and 7(v)"
    ),
    "source_url": (
        "https://mra.mu/download/FinanceAct2026.pdf"
    ),
    "notes": (
        "Initial rule set created from the validated "
        "Mauritius Payroll calculation engine."
    ),
    "paye_periods": 13,
    "paye_no_edf_monthly_threshold": 38462,
    "paye_no_edf_default_rate": 15.0,
    "csg_threshold": 50000,
    "csg_employee_lower_rate": 1.5,
    "csg_employee_upper_rate": 3.0,
    "csg_employer_lower_rate": 3.0,
    "csg_employer_upper_rate": 6.0,
    "nsf_minimum_base": 4580,
    "nsf_maximum_base": 29710,
    "nsf_employee_rate": 1.0,
    "nsf_employer_rate": 2.5,
    "nsf_minimum_age": 18,
    "nsf_retirement_age": 65,
    "prgf_rate": 4.5,
    "prgf_monthly_basic_ceiling": 200000,
    "prgf_minimum_age": 16,
    "hrdc_rate": 1.5,
    "hrdc_minimum_age": 18,
    "hrdc_final_retirement_age": 70,
    "fsc_rate": 0.0,
    "eoy_workers_rights_basic_threshold": 100000,
    "transport_private_car_basic_percent": 25.0,
    "transport_private_car_max_exemption": 20000,
    "overtime_general_hourly_divisor": 195,
    "overtime_normal_working_hours_per_day": 8,
    "overtime_garde_malade_hourly_divisor": 312,
    "overtime_weekday_multiplier": 1.5,
    "overtime_public_holiday_normal_multiplier": 2.0,
    "overtime_public_holiday_overtime_multiplier": 3.0,
    "fringe_car_cost_threshold_1": 3000000,
    "fringe_car_cost_threshold_2": 5000000,
    "fringe_car_cost_threshold_3": 8000000,
    "fringe_car_up_to_1600cc_value": 12000,
    "fringe_car_1601_to_2000cc_value": 13500,
    "fringe_car_above_2000cc_value": 15000,
    "fringe_car_electric_value": 13500,
    "fringe_car_over_3m_to_5m_value": 25000,
    "fringe_car_over_5m_to_8m_value": 35000,
    "fringe_car_over_8m_value": 50000,
    "fringe_housing_owned_unfurnished_percent": 10.0,
    "fringe_housing_owned_furnished_percent": 15.0,
    "fringe_hotel_full_board_single_value": 11500,
    "fringe_hotel_full_board_married_value": 15700,
    "fringe_hotel_accommodation_management_value": 4400,
    "fringe_hotel_accommodation_other_value": 2200,
    "fringe_loan_repo_margin_percent": 2.0,
}


DEFAULT_MAURITIUS_FSC_THRESHOLDS_2026_2027 = [
    (1, 923077),
    (2, 1846154),
    (3, 2769231),
    (4, 3692308),
    (5, 4615385),
    (6, 5538562),
    (7, 6461538),
    (8, 7384615),
    (9, 8307692),
    (10, 9230769),
    (11, 10153846),
    (12, 11076923),
    (13, 12000000),
]


DEFAULT_MAURITIUS_REFERENCE_RATES_2026_2027 = [
    {
        "effective_from": "2026-05-20",
        "reference_rate_percent": 4.75,
        "source_reference": (
            "Bank of Mauritius Key Rate - 20 May 2026"
        ),
        "source_url": "https://www.bom.mu/repo-rate",
    },
    {
        "effective_from": "2026-11-11",
        "reference_rate_percent": 5.00,
        "source_reference": (
            "Bank of Mauritius Key Rate - 11 November 2026"
        ),
        "source_url": "https://www.bom.mu/repo-rate",
    },
]


def correct_obsolete_individual_fsc_rates():
    """
    Finance Act 2026:
    Individual FSC is restricted to income year 2025-2026.

    Correct obsolete FSC rates without changing historical
    thresholds or other statutory configuration.
    """

    from frappe.utils import flt

    rule_sets = frappe.get_all(
        "Mauritius Statutory Rule Set",
        filters={
            "effective_from": [">=", "2026-07-01"],
            "fsc_rate": ["!=", 0],
        },
        fields=["name", "fsc_rate"],
    )

    for row in rule_sets:
        if flt(row.fsc_rate) == 0:
            continue

        doc = frappe.get_doc(
            "Mauritius Statutory Rule Set",
            row.name,
        )

        old_rate = doc.fsc_rate

        doc.fsc_rate = 0

        doc.save(ignore_permissions=True)

        frappe.clear_document_cache(
            "Mauritius Statutory Rule Set",
            doc.name,
        )

        print(
            f"Corrected obsolete individual FSC rate: "
            f"{doc.name}: {old_rate}% -> 0%"
        )


def ensure_default_statutory_rule_sets():
    """
    Seed the Mauritius 2026-2027 statutory rule set.

    Preserve existing statutory configuration except for
    targeted corrections required by legislation.
    """

    correct_obsolete_individual_fsc_rates()

    rule_set_name = "Mauritius 2026-2027"

    if frappe.db.exists(
        "Mauritius Statutory Rule Set",
        rule_set_name,
    ):

        existing = frappe.get_doc(
            "Mauritius Statutory Rule Set",
            rule_set_name,
        )

        changed = False

        if not existing.get("paye_tax_bands"):

            append_default_paye_tax_bands(existing)

            changed = True

        for fieldname in (
            "source_reference",
            "source_url",
        ):

            expected = (
                DEFAULT_MAURITIUS_RULE_SET_2026_2027
                [fieldname]
            )

            if existing.get(fieldname) != expected:

                existing.set(fieldname, expected)

                changed = True

        if changed:

            existing.save(ignore_permissions=True)

            frappe.clear_document_cache(
                existing.doctype,
                existing.name,
            )

        return

    doc = frappe.get_doc(
        {
            "doctype": "Mauritius Statutory Rule Set",
            **DEFAULT_MAURITIUS_RULE_SET_2026_2027,
        }
    )

    # Historical FSC thresholds are preserved on existing
    # Rule Sets. New 2026-2027 Rule Sets do not require them.
    if doc.fsc_rate:
        for period_number, threshold_amount in (
            DEFAULT_MAURITIUS_FSC_THRESHOLDS_2026_2027
        ):
            doc.append(
                "fsc_thresholds",
                {
                    "period_number": period_number,
                    "threshold_amount": threshold_amount,
                },
            )

    for reference_rate in (
        DEFAULT_MAURITIUS_REFERENCE_RATES_2026_2027
    ):
        doc.append(
            "fringe_loan_reference_rates",
            reference_rate,
        )

    append_default_paye_tax_bands(doc)

    doc.insert(ignore_permissions=True)



DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027 = {
    "name": "Mauritius Income Tax 2026-2027",
    "effective_from": "2026-07-01",
    "currency": "MUR",
    "allow_tax_exemption": 1,
    "slabs": [
        {
            "from_amount": 0,
            "to_amount": 500000,
            "percent_deduction": 0,
        },
        {
            "from_amount": 500001,
            "to_amount": 1000000,
            "percent_deduction": 10,
        },
        {
            "from_amount": 1000001,
            "to_amount": 12000000,
            "percent_deduction": 20,
        },
        {
            "from_amount": 12000001,
            "to_amount": 0,
            "percent_deduction": 35,
        },
    ],
}


def ensure_default_income_tax_slab():
    """
    Seed the validated Mauritius Income Tax Slab for 2026-2027.

    Existing slabs are intentionally left untouched so migrations never
    overwrite live payroll configuration.
    """

    slab_name = DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027["name"]

    if frappe.db.exists(
        "Income Tax Slab",
        slab_name,
    ):
        return

    doc = frappe.get_doc(
        {
            "doctype": "Income Tax Slab",
            "name": slab_name,
            "effective_from": (
                DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027[
                    "effective_from"
                ]
            ),
            "currency": (
                DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027[
                    "currency"
                ]
            ),
            "allow_tax_exemption": (
                DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027[
                    "allow_tax_exemption"
                ]
            ),
        }
    )

    for slab in (
        DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027["slabs"]
    ):
        doc.append(
            "slabs",
            slab,
        )

    doc.insert(ignore_permissions=True)

    # Match the validated clean-site configuration:
    # the statutory slab is created submitted and ready for use.
    doc.submit()


def setup_mauritius_payroll():
    """
    Ensure the standard Mauritius payroll configuration exists.
    """

    ensure_statutory_salary_components()
    ensure_standard_salary_component_defaults()
    ensure_default_statutory_rule_sets()
    # Income Tax Slabs are provisioned per company.




def append_default_paye_tax_bands(doc):

    if doc.get("paye_tax_bands"):
        return

    from frappe.utils import getdate

    if (
        getdate(doc.effective_from) != getdate("2026-07-01")
        or getdate(doc.effective_to) != getdate("2027-06-30")
    ):
        frappe.throw(
            "Default 2026-2027 PAYE tax bands cannot "
            "be applied to another statutory period."
        )

    slabs = DEFAULT_MAURITIUS_INCOME_TAX_SLAB_2026_2027["slabs"]

    for index, band in enumerate(slabs):

        doc.append(
            "paye_tax_bands",
            {
                "from_amount": band["from_amount"],
                "to_amount": band["to_amount"],
                "tax_rate": band["percent_deduction"],
                "open_ended": int(index == len(slabs) - 1),
            },
        )
