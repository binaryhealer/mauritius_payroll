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
                    ...(field === "payroll_payable_account"
                        ? { account_type: "Payable" }
                        : {}),
                    account_currency: "MUR",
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
                    account_currency: "MUR",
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

        if (frm.perm && frm.perm[0] && frm.perm[0].write) {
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

                        const esc = (value) =>
                            frappe.utils.escape_html(
                                String(value ?? "")
                            );

                        const warnings = [
                            ...(result.leave_types_requiring_review || [])
                                .map(name =>
                                    __("Leave Type {0}: earning component missing", [name])
                                ),
                            ...(result.leave_encashment_assignments_requiring_review || [])
                                .map(row =>
                                    __(
                                        "{0}: review encashment rate on {1}",
                                        [
                                            row.employee,
                                            row.salary_structure_assignment
                                        ]
                                    )
                                )
                        ];

                        const warningHtml = warnings.length
                            ? `<div class="alert alert-warning">
                                <strong>${esc(__("Leave Encashment Review"))}</strong>
                                <ul class="mb-0">
                                    ${warnings.map(w =>
                                        `<li>${esc(w)}</li>`
                                    ).join("")}
                                </ul>
                               </div>`
                            : "";

                        const yesNo = (value) =>
                            value ? __("Created") : __("Reused");

                        frappe.msgprint({
                            title: __("Mauritius Payroll Core Setup"),
                            indicator: warnings.length ? "orange" : "green",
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
                                ${warningHtml}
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

        }

        frm.add_custom_button(
            __("Validate Payroll Setup"),
            async () => {

                if (frm.is_dirty()) {
                    frappe.msgprint({
                        title: __("Save Required"),
                        indicator: "orange",
                        message: __(
                            "Save your Company Setup changes before validating payroll readiness."
                        )
                    });
                    return;
                }

                frappe.dom.freeze(
                    __("Validating Mauritius payroll setup...")
                );

                try {

                    const response = await frm.call(
                        "validate_payroll_setup"
                    );

                    const result = response.message;

                    if (
                        !result ||
                        !result.core_readiness ||
                        !result.employee_readiness ||
                        !result.reporting_readiness
                    ) {
                        frappe.msgprint(
                            __("No complete readiness result was returned.")
                        );
                        return;
                    }

                    const esc = (value) =>
                        frappe.utils.escape_html(
                            String(value ?? "")
                        );

                    const pill = (ready) => `
                        <span class="indicator-pill ${ready ? "green" : "orange"}">
                            ${esc(ready ? __("Ready") : __("Incomplete"))}
                        </span>
                    `;

                    const table = (rows) => `
                        <div class="table-responsive">
                            <table class="table table-bordered">
                                <thead>
                                    <tr>
                                        <th>${esc(__("Status"))}</th>
                                        <th>${esc(__("Check"))}</th>
                                        <th>${esc(__("Details"))}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${(rows || []).map(row => `
                                        <tr>
                                            <td>
                                                <span class="indicator-pill ${row.passed ? "green" : "orange"}">
                                                    ${esc(row.passed ? __("PASS") : __("REVIEW"))}
                                                </span>
                                            </td>
                                            <td>${esc(row.label)}</td>
                                            <td style="overflow-wrap:anywhere">
                                                ${esc(row.detail)}
                                            </td>
                                        </tr>
                                    `).join("")}
                                </tbody>
                            </table>
                        </div>
                    `;

                    const category = (title, data, extra = "") => {

                        const passed = Number(data.passed) || 0;
                        const total = Number(data.total) || 0;

                        const percent = total
                            ? Math.max(
                                0,
                                Math.min(100, passed / total * 100)
                            )
                            : 0;

                        return `
                            <section class="border rounded p-3 mb-3">
                                <div class="d-flex justify-content-between align-items-center mb-2">
                                    <h5 class="mb-0">${esc(title)}</h5>
                                    ${pill(data.ready)}
                                </div>
                                <div class="text-muted mb-2">
                                    ${esc(__("{0}/{1} checks passed", [passed, total]))}
                                </div>
                                <div class="progress mb-3" style="height:8px">
                                    <div
                                        class="progress-bar bg-success"
                                        role="progressbar"
                                        aria-valuenow="${percent}"
                                        aria-valuemin="0"
                                        aria-valuemax="100"
                                        style="width:${percent}%">
                                    </div>
                                </div>
                                ${extra}
                                ${table(data.checks)}
                            </section>
                        `;
                    };

                    const reporting = result.reporting_readiness;

                    const labels = {
                        ern: __("Employer Registration Number (ERN)"),
                        brn: __("Business Registration Number (BRN)"),
                        declarant: __("Declarant Name"),
                        telephone: __("Telephone / Mobile"),
                        mobile: __("Mobile"),
                        email: __("Reporting Email"),
                        employer_name: __("Employer Name"),
                        income_year: __("Income Year"),
                        tax_period: __("Tax Period")
                    };

                    const reportIssues = (title, ready, issues) => `
                        <div class="mb-3">
                            <div class="d-flex justify-content-between align-items-center mb-2">
                                <strong>${esc(title)}</strong>
                                ${pill(ready)}
                            </div>
                            ${
                                issues.length
                                ? `<ul class="mb-0">
                                    ${issues.map(issue => `
                                        <li>
                                            <strong>
                                                ${esc(labels[issue.field] || issue.field || "")}
                                            </strong>:
                                            ${esc(issue.message || "")}
                                        </li>
                                    `).join("")}
                                   </ul>`
                                : `<p class="text-muted mb-0">
                                    ${esc(__("Employer configuration checks passed."))}
                                   </p>`
                            }
                        </div>
                    `;

                    const leaveWarnings =
                        result.leave_encashment_warnings || [];

                    const leaveHtml = leaveWarnings.length
                        ? `<section class="alert alert-warning">
                            <strong>
                                ${esc(__("Leave Encashment Review"))}
                            </strong>
                            <ul class="mb-0">
                                ${leaveWarnings.map(warning => `
                                    <li>${esc(warning)}</li>
                                `).join("")}
                            </ul>
                           </section>`
                        : "";

                    const payrollReady =
                        result.payroll_processing_ready === true;

                    frappe.msgprint({
                        title: __("Mauritius Payroll Readiness"),
                        indicator: (
                            payrollReady && reporting.ready
                            ? "green"
                            : "orange"
                        ),
                        wide: true,
                        message: `
                            <div class="mb-3">
                                <h4>${esc(result.company)}</h4>
                                <div class="text-muted">
                                    ${esc(__("Readiness Date"))}:
                                    ${esc(result.readiness_date)}
                                </div>
                            </div>

                            <div class="border rounded p-3 mb-3">
                                <strong>
                                    ${esc(
                                        payrollReady
                                        ? __("Payroll configuration checks passed")
                                        : __("Payroll configuration requires attention")
                                    )}
                                </strong>
                                <div class="text-muted mt-1">
                                    ${esc(__(
                                        "Readiness checks assess configuration, not completed payroll calculations or statutory filing approval."
                                    ))}
                                </div>
                            </div>

                            ${category(
                                __("1. Core Payroll Configuration"),
                                result.core_readiness
                            )}

                            ${category(
                                __("2. Employee Payroll Readiness"),
                                result.employee_readiness,
                                `<p class="text-muted">
                                    ${esc(
                                        result.employee_readiness.restricted
                                        ? __("Employee readiness cannot be assessed with your current permissions.")
                                        : __(
                                            "{0} eligible payroll employee(s)",
                                            [result.employee_readiness.employee_count || 0]
                                        )
                                    )}
                                 </p>`
                            )}

                            <section class="border rounded p-3 mb-3">
                                <div class="d-flex justify-content-between align-items-center mb-3">
                                    <h5 class="mb-0">
                                        ${esc(__("3. MRA Employer Configuration"))}
                                    </h5>
                                    ${pill(reporting.ready)}
                                </div>

                                ${reportIssues(
                                    __("Annual ROE"),
                                    reporting.roe_ready,
                                    reporting.roe_issues || []
                                )}

                                ${reportIssues(
                                    __("Monthly PACO"),
                                    reporting.paco_ready,
                                    reporting.paco_issues || []
                                )}

                                <div class="text-muted">
                                    ${esc(__(
                                        "Employer details are checked for completeness and format only."
                                    ))}
                                </div>
                            </section>

                            ${leaveHtml}

                            <div class="alert alert-info mb-0">
                                ${esc(__(
                                    "Statutory file export remains disabled. Employer identity and filing readiness require separate verification."
                                ))}
                            </div>
                        `
                    });

                } finally {
                    frappe.dom.unfreeze();
                }
            },
            __("Mauritius Payroll")
        );
    },
});
