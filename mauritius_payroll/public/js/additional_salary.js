frappe.ui.form.on("Additional Salary", {

    refresh(frm) {
        mauritius_arrear_buttons(frm);
    },

    salary_component(frm) {
        mauritius_arrear_buttons(frm);
    }

});


function mauritius_arrear_buttons(frm) {

    const button_label = __("Generate Monthly Breakdown");

    frm.remove_custom_button(button_label);
    frm.remove_custom_button(__("Calculate Arrear"));
    frm.remove_custom_button(__("View Arrear Calculation"));

    if (
        frm.doc.docstatus !== 0 ||
        frm.doc.salary_component !== "Arrear"
    ) {
        return;
    }

    frm.add_custom_button(
        button_label,
        function () {
            mauritius_generate_arrear_breakdown(frm);
        }
    );

    if (frm.is_new()) {
        return;
    }

    if (
        frm.doc.custom_mauritius_arrear_type
        === "Basic Salary Adjustment"
    ) {
        frm.add_custom_button(
            __("Calculate Arrear"),
            () => mauritius_calculate_arrear(frm)
        );
    }

    if (frm.doc.custom_mauritius_arrear_calculation_snapshot) {

        frm.add_custom_button(
            __("View Arrear Calculation"),
            () => mauritius_view_arrear_calculation(frm)
        );
    }
}


function mauritius_generate_arrear_breakdown(frm) {

    if (
        (frm.doc.custom_mauritius_arrear_details || [])
            .length
    ) {
        frappe.msgprint(
            __("A monthly breakdown already exists. " +
               "Review or clear the existing rows " +
               "before generating another breakdown.")
        );
        return;
    }

    const required_fields = [
        ["employee", "Employee"],
        ["company", "Company"],
        ["custom_mauritius_arrear_type", "Arrear Type"],
        ["custom_mauritius_arrear_from", "Original Period From"],
        ["custom_mauritius_arrear_to", "Original Period To"],
        ["custom_mauritius_arrear_reason", "Reason for Arrear"],
        ["payroll_date", "Payroll Date"]
    ];

    for (const [fieldname, label] of required_fields) {

        if (!frm.doc[fieldname]) {

            frappe.msgprint(
                __("Please enter {0}.", [__(label)])
            );

            return;
        }
    }

    if (flt(frm.doc.amount) <= 0) {

        frappe.msgprint(
            __("Arrear amount must be positive.")
        );

        return;
    }

    frappe.call({

        method:
            "mauritius_payroll.payroll.arrears." +
            "preview_monthly_arrear_breakdown",

        args: {
            doc: JSON.stringify(frm.doc)
        },

        freeze: true,

        freeze_message:
            __("Generating monthly arrear breakdown..."),

        callback: function (response) {

            if (!response.message) {
                return;
            }

            if (
                (frm.doc.custom_mauritius_arrear_details || [])
                    .length
            ) {
                frappe.msgprint(
                    __("Existing allocation preserved.")
                );
                return;
            }

            for (const row of response.message) {

                frm.add_child(
                    "custom_mauritius_arrear_details",
                    {
                        payroll_month: row.payroll_month,
                        arrear_amount: row.arrear_amount,
                        remarks: row.remarks
                    }
                );
            }

            frm.refresh_field(
                "custom_mauritius_arrear_details"
            );

            frm.dirty();

            frappe.msgprint({
                title: __("Monthly Breakdown Generated"),
                message: __(
                    "Please review and adjust the suggested " +
                    "monthly amounts before saving."
                ),
                indicator: "green"
            });
        }
    });
}


function mauritius_calculate_arrear(frm) {

    if (frm.is_new() || frm.is_dirty()) {

        frappe.msgprint(
            __("Please save the arrear before calculating.")
        );

        return;
    }

    if (
        !(frm.doc.custom_mauritius_arrear_details || []).length
    ) {

        frappe.msgprint(
            __("Please generate and review the monthly breakdown first.")
        );

        return;
    }

    frappe.call({

        method:
            "mauritius_payroll.payroll.arrear_snapshot." +
            "calculate_arrear",

        type: "POST",

        args: {
            additional_salary: frm.doc.name
        },

        freeze: true,

        freeze_message:
            __("Calculating statutory arrear adjustments..."),

        callback: async function (response) {

            if (!response.message) {
                return;
            }

            await frm.reload_doc();

            mauritius_view_arrear_calculation(frm);
        }
    });
}


function mauritius_view_arrear_calculation(frm) {

    if (frm.is_dirty()) {

        frappe.msgprint(
            __("Please save your changes before viewing the calculation.")
        );

        return;
    }

    const stored =
        frm.doc.custom_mauritius_arrear_calculation_snapshot;

    if (!stored) {

        frappe.msgprint(
            __("No stored calculation is available.")
        );

        return;
    }

    let snapshot;

    try {
        snapshot = JSON.parse(stored);
    } catch (error) {

        frappe.msgprint(
            __("The stored calculation is invalid. Please recalculate.")
        );

        return;
    }

    if (
        !snapshot ||
        !Array.isArray(snapshot.months) ||
        !Array.isArray(snapshot.issues)
    ) {

        frappe.msgprint(
            __("The stored calculation is incomplete.")
        );

        return;
    }

    mauritius_show_arrear_calculation(
        snapshot,
        frm.doc.currency
    );
}


function mauritius_show_arrear_calculation(data, currency) {

    const escape = value =>
        frappe.utils.escape_html(String(value ?? ""));

    const money = value =>
        escape(format_currency(flt(value), currency));

    const amount = flt(data.arrear_amount);
    const employee = flt(data.employee_adjustment);
    const employer = flt(data.employer_adjustment);

    let html = `
        <div class="alert alert-warning">
            <strong>${__("Provisional Arrear Calculation")}</strong>
            <br>
            ${__("This calculation excludes PAYE and EOY Bonus adjustments.")}
            <br>
            ${__("Historical records and previous arrears must be revalidated before approval.")}
        </div>

        <table class="table table-bordered">
            <tbody>
                <tr>
                    <td>${__("Calculation Status")}</td>
                    <td>
                        <strong>${escape(data.calculation_status)}</strong>
                    </td>
                </tr>
                <tr>
                    <td>${__("Gross Arrear")}</td>
                    <td>${money(amount)}</td>
                </tr>
                <tr>
                    <td>${__("Employee Statutory Adjustment")}</td>
                    <td>${money(employee)}</td>
                </tr>
                <tr>
                    <td>${__("Employer Statutory Adjustment")}</td>
                    <td>${money(employer)}</td>
                </tr>
                <tr>
                    <td><strong>${__("Arrear Before PAYE")}</strong></td>
                    <td><strong>${money(amount - employee)}</strong></td>
                </tr>
                <tr>
                    <td><strong>${__("Additional Employer Cost")}</strong></td>
                    <td><strong>${money(amount + employer)}</strong></td>
                </tr>
                <tr>
                    <td>${__("Calculated By")}</td>
                    <td>${escape(data.calculated_by)}</td>
                </tr>
                <tr>
                    <td>${__("Calculated On")}</td>
                    <td>${escape(data.calculated_on)}</td>
                </tr>
            </tbody>
        </table>

        <h4>${__("Monthly Statutory Breakdown")}</h4>
    `;

    for (const month of data.months) {

        html += `
            <div class="border rounded p-3 mb-3">

                <h5>${escape(month.payroll_month)}</h5>

                <table class="table table-sm">
                    <tbody>
                        <tr>
                            <td>${__("Original Basic Salary")}</td>
                            <td>${money(month.original_basic)}</td>
                        </tr>
                        <tr>
                            <td>${__("Arrear Amount")}</td>
                            <td>${money(month.arrear_amount)}</td>
                        </tr>
                        <tr>
                            <td>${__("Revised Basic Salary")}</td>
                            <td>${money(month.revised_basic)}</td>
                        </tr>
                        <tr>
                            <td>${__("Historical Source")}</td>
                            <td>${escape(month.historical_source)}</td>
                        </tr>
                        <tr>
                            <td>${__("Salary Slip")}</td>
                            <td>${escape(month.salary_slip || "-")}</td>
                        </tr>
                        <tr>
                            <td>${__("Historical Verification")}</td>
                            <td>${escape(month.historical_verification || "-")}</td>
                        </tr>
                        <tr>
                            <td>${__("Payroll Opening")}</td>
                            <td>${escape(month.payroll_opening || "-")}</td>
                        </tr>
                        <tr>
                            <td>${__("Statutory Rule Set")}</td>
                            <td>${escape(month.rule_set)}</td>
                        </tr>
                        <tr>
                            <td>${__("Historical Information Verified")}</td>
                            <td>
                                ${month.historical_information_verified
                                    ? __("Yes") : __("No")}
                            </td>
                        </tr>
                        <tr>
                            <td>${__("Original Contributions Reconciled")}</td>
                            <td>
                                ${month.reconciliation?.amounts_match
                                    ? __("Yes") : __("No")}
                            </td>
                        </tr>
                    </tbody>
                </table>

                <div style="overflow-x:auto">

                <table class="table table-bordered table-sm">
                    <thead>
                        <tr>
                            <th>${__("Contribution")}</th>
                            <th>${__("Original")}</th>
                            <th>${__("Revised")}</th>
                            <th>${__("Adjustment")}</th>
                        </tr>
                    </thead>
                    <tbody>
        `;

        for (
            const [component, values]
            of Object.entries(month.adjustments || {})
        ) {

            html += `
                <tr>
                    <td>${escape(component)}</td>
                    <td>${money(values.original)}</td>
                    <td>${money(values.revised)}</td>
                    <td><strong>${money(values.adjustment)}</strong></td>
                </tr>
            `;
        }

        html += `
                    </tbody>
                </table>
                </div>
            </div>
        `;
    }

    if (data.issues.length) {

        html += `
            <div class="alert alert-warning">
                <h5>${__("Outstanding Review Issues")}</h5>
                <ul>
        `;

        for (const issue of data.issues) {

            html += `
                <li>
                    <strong>${escape(issue.category || "")}</strong>
                    ${issue.document
                        ? " — " + escape(issue.document)
                        : ""}
                    ${issue.payroll_month
                        ? " — " + escape(issue.payroll_month)
                        : ""}
                    : ${escape(issue.reason)}
                </li>
            `;
        }

        html += `
                </ul>
            </div>
        `;
    }

    const dialog = new frappe.ui.Dialog({

        title: __("Arrear Calculation Summary"),

        size: "extra-large",

        fields: [
            {
                fieldtype: "HTML",
                fieldname: "calculation_html"
            }
        ],

        primary_action_label: __("Close"),

        primary_action() {
            dialog.hide();
        }
    });

    dialog.fields_dict.calculation_html.$wrapper.html(html);

    dialog.show();
}
