frappe.ui.form.on("Mauritius Payroll Company Setup", {
    setup(frm) {

        const liabilityFields = [
            "payroll_payable_account",
            "paye_payable_account",
            "csg_payable_account",
            "nsf_payable_account",
            "fsc_payable_account",
            "hrdc_payable_account",
            "prgf_payable_account"
        ];

        const expenseFields = [
            "salary_expense_account",
            "employer_csg_expense_account",
            "employer_nsf_expense_account",
            "hrdc_expense_account",
            "prgf_expense_account",
            "eoy_bonus_expense_account",
            "transport_expense_account",
            "overtime_expense_account",
            "director_fees_expense_account"
        ];

        liabilityFields.forEach(field => {

            frm.set_query(field, () => ({
                filters: {
                    company: frm.doc.company || "",
                    root_type: "Liability",
                    is_group: 0,
                    disabled: 0
                }
            }));

        });

        expenseFields.forEach(field => {

            frm.set_query(field, () => ({
                filters: {
                    company: frm.doc.company || "",
                    root_type: "Expense",
                    is_group: 0,
                    disabled: 0
                }
            }));

        });

        frm.set_query("cost_center", () => ({
            filters: {
                company: frm.doc.company || "",
                is_group: 0,
                disabled: 0
            }
        }));

        frm.set_query(
            "default_payroll_salary_structure",
            () => ({
                filters: {
                    company: frm.doc.company || "",
                    currency: "MUR",
                    payroll_frequency: "Monthly",
                    is_active: "Yes",
                    docstatus: 1
                }
            })
        );

        frm.set_query("company", () => ({
            filters: {
                country: "Mauritius",
                default_currency: "MUR"
            }
        }));

    },

    refresh(frm) {
        if (frm.is_new()) {
            return;
        }

        frm.add_custom_button(
            __("Apply Account Mappings"),
            async () => {
                if (frm.is_dirty()) {
                    await frm.save();
                }

                frappe.dom.freeze(
                    __("Applying Mauritius payroll account mappings...")
                );

                try {
                    const response = await frm.call(
                        "apply_account_mappings"
                    );

                    frappe.show_alert(
                        {
                            message:
                                response.message?.status ||
                                __("Account mappings applied"),
                            indicator: "green",
                        },
                        5
                    );

                    await frm.reload_doc();
                } finally {
                    frappe.dom.unfreeze();
                }
            },
            __("Mauritius Payroll")
        );

        frm.add_custom_button(
            __("Ensure Core Payroll Setup"),
            async () => {
                if (frm.is_dirty()) {
                    await frm.save();
                }

                frappe.dom.freeze(
                    __("Preparing Mauritius payroll core setup...")
                );

                try {
                    const response = await frm.call(
                        "ensure_core_payroll_setup"
                    );

                    const result = response.message || {};

                    const yesNo = (value) =>
                        value ? __("Created") : __("Reused");

                    frappe.msgprint({
                        title: __("Mauritius Payroll Core Setup"),
                        indicator: "green",
                        wide: true,
                        message: `
                            <p>
                                <strong>
                                    ${frappe.utils.escape_html(
                                        result.status || ""
                                    )}
                                </strong>
                            </p>
                            <table class="table table-bordered">
                                <tbody>
                                    <tr>
                                        <td>${__("Statutory Rule Set")}</td>
                                        <td>${frappe.utils.escape_html(
                                            result.rule_set || ""
                                        )}</td>
                                    </tr>
                                    <tr>
                                        <td>${__("Payroll Period")}</td>
                                        <td>
                                            ${frappe.utils.escape_html(
                                                result.payroll_period || ""
                                            )}
                                            — ${yesNo(
                                                result.payroll_period_created
                                            )}
                                        </td>
                                    </tr>
                                    <tr>
                                        <td>${__("Income Tax Slab")}</td>
                                        <td>
                                            ${frappe.utils.escape_html(
                                                result.income_tax_slab || ""
                                            )}
                                            — ${yesNo(
                                                result.income_tax_slab_created
                                            )}
                                        </td>
                                    </tr>
                                    <tr>
                                        <td>${__("Salary Structure")}</td>
                                        <td>
                                            ${frappe.utils.escape_html(
                                                result.salary_structure || ""
                                            )}
                                            — ${yesNo(
                                                result.salary_structure_created
                                            )}
                                        </td>
                                    </tr>
                                </tbody>
                            </table>
                        `,
                    });

                    await frm.reload_doc();
                } finally {
                    frappe.dom.unfreeze();
                }
            },
            __("Mauritius Payroll")
        );

        frm.add_custom_button(
            __("Ensure Income Tax Slab"),
            async () => {
                if (frm.is_dirty()) {
                    await frm.save();
                }

                frappe.dom.freeze(
                    __("Ensuring company Mauritius Income Tax Slab...")
                );

                try {
                    const response = await frm.call(
                        "ensure_company_income_tax_slab"
                    );

                    const result = response.message || {};

                    frappe.show_alert(
                        {
                            message:
                                result.status ||
                                __("Income Tax Slab ready"),
                            indicator: "green",
                        },
                        5
                    );

                    if (result.income_tax_slab) {
                        frappe.msgprint({
                            title: __("Income Tax Slab Ready"),
                            indicator: "green",
                            message: __(
                                "Income Tax Slab: {0}",
                                [
                                    frappe.utils.escape_html(
                                        result.income_tax_slab
                                    ),
                                ]
                            ),
                        });
                    }

                    await frm.reload_doc();
                } finally {
                    frappe.dom.unfreeze();
                }
            },
            __("Mauritius Payroll")
        );

        frm.add_custom_button(
            __("Validate Payroll Setup"),
            async () => {
                if (frm.is_dirty()) {
                    await frm.save();
                }

                frappe.dom.freeze(
                    __("Validating Mauritius payroll setup...")
                );

                try {
                    const response = await frm.call(
                        "validate_payroll_setup"
                    );

                    const result = response.message;

                    if (!result) {
                        frappe.msgprint(
                            __("No readiness result was returned.")
                        );
                        return;
                    }

                    const rows = (result.checks || [])
                        .map((row) => {
                            const status = row.passed
                                ? __("PASS")
                                : __("FAIL");

                            const indicator = row.passed
                                ? "green"
                                : "red";

                            return `
                                <tr>
                                    <td>
                                        <span class="indicator-pill ${indicator}">
                                            ${frappe.utils.escape_html(status)}
                                        </span>
                                    </td>
                                    <td>
                                        ${frappe.utils.escape_html(
                                            row.label || ""
                                        )}
                                    </td>
                                    <td>
                                        ${frappe.utils.escape_html(
                                            row.detail || ""
                                        )}
                                    </td>
                                </tr>
                            `;
                        })
                        .join("");

                    const summary = result.ready
                        ? __(
                              "Payroll setup is ready: {0}/{1} checks passed.",
                              [result.passed, result.total]
                          )
                        : __(
                              "Payroll setup is not ready: {0}/{1} checks passed.",
                              [result.passed, result.total]
                          );

                    frappe.msgprint({
                        title: result.ready
                            ? __("Mauritius Payroll Ready")
                            : __("Mauritius Payroll Setup Issues"),
                        indicator: result.ready
                            ? "green"
                            : "orange",
                        wide: true,
                        message: `
                            <p>
                                <strong>
                                    ${frappe.utils.escape_html(summary)}
                                </strong>
                            </p>
                            <p>
                                ${__(
                                    "Readiness Date"
                                )}: ${frappe.utils.escape_html(
                                    result.readiness_date || ""
                                )}
                            </p>
                            <table class="table table-bordered">
                                <thead>
                                    <tr>
                                        <th>${__("Status")}</th>
                                        <th>${__("Check")}</th>
                                        <th>${__("Details")}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${rows}
                                </tbody>
                            </table>
                        `,
                    });
                } finally {
                    frappe.dom.unfreeze();
                }
            },
            __("Mauritius Payroll")
        );
    },
});
