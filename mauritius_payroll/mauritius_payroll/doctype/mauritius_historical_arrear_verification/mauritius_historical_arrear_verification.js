
frappe.ui.form.on("Mauritius Historical Arrear Verification", {

    setup(frm) {

        frm.set_query("additional_salary", function () {

            return {
                filters: {
                    salary_component: "Arrear",
                    docstatus: 1,
                    is_recurring: 0
                }
            };
        });
    },

    refresh(frm) {

        mauritius_historical_arrear_buttons(frm);

        mauritius_historical_arrear_grid(frm);

        mauritius_historical_arrear_status(frm);

        if (frm.doc.docstatus === 0) {

            frm.set_intro(
                __("Confirm the original arrear period, monthly allocation and previous statutory treatment using supporting payroll records.")
            );
        }
    },

    additional_salary(frm) {

        if (!frm.is_new() || !frm.doc.additional_salary) {
            return;
        }

        const selected = frm.doc.additional_salary;

        frappe.call({

            method:
                "mauritius_payroll.payroll.historical_arrear_verification." +
                "load_historical_arrear_information",

            args: {
                additional_salary: selected
            },

            freeze: true,

            freeze_message:
                __("Retrieving historical arrear information..."),

            callback: async function (response) {

                if (
                    !response.message ||
                    frm.doc.additional_salary !== selected
                ) {
                    return;
                }

                const data = response.message;

                const fields = [
                    "employee",
                    "company",
                    "currency",
                    "original_arrear_amount",
                    "payroll_status",
                    "processed_salary_slip",
                    "arrear_type",
                    "original_period_from",
                    "original_period_to",
                    "statutory_treatment"
                ];

                for (const fieldname of fields) {

                    await frm.set_value(
                        fieldname,
                        data[fieldname] ?? null
                    );
                }

                frm.clear_table("monthly_breakdown");

                for (const row of data.monthly_breakdown || []) {

                    frm.add_child("monthly_breakdown", {
                        payroll_month: row.payroll_month,
                        arrear_amount: row.arrear_amount,
                        remarks: row.remarks
                    });
                }

                frm.refresh_field("monthly_breakdown");

                await frm.set_value({
                    supporting_document: null,
                    verification_notes: null,
                    statutory_treatment_notes: null,
                    history_confirmed: 0
                });

                frm.dirty();
            }
        });
    }

});


function mauritius_historical_arrear_buttons(frm) {

    const label = __("Generate Reconciliation");

    frm.remove_custom_button(label);

    if (frm.is_new() || frm.doc.docstatus !== 0) {
        return;
    }

    if (
        frm.doc.arrear_type !== "Basic Salary Adjustment"
    ) {
        return;
    }

    if ((frm.doc.contribution_details || []).length) {
        return;
    }

    frm.add_custom_button(
        label,
        () => mauritius_generate_historical_reconciliation(frm)
    );
}


function mauritius_generate_historical_reconciliation(frm) {

    if (frm.is_new() || frm.is_dirty()) {

        frappe.msgprint(
            __("Please save the historical arrear verification first.")
        );

        return;
    }

    if (
        !frm.doc.original_period_from ||
        !frm.doc.original_period_to ||
        !(frm.doc.monthly_breakdown || []).length
    ) {

        frappe.msgprint(
            __("Complete the original period and monthly allocation first.")
        );

        return;
    }

    if (
        !frm.doc.statutory_treatment ||
        frm.doc.statutory_treatment === "Unknown"
    ) {

        frappe.msgprint(
            __("Confirm the previous statutory treatment first.")
        );

        return;
    }

    frappe.call({

        method:
            "mauritius_payroll.payroll.historical_arrear_verification." +
            "generate_historical_arrear_reconciliation",

        type: "POST",

        args: {
            verification: frm.doc.name
        },

        freeze: true,

        freeze_message:
            __("Calculating expected statutory adjustments..."),

        callback: async function (response) {

            if (!response.message) {
                return;
            }

            await frm.reload_doc();

            frappe.show_alert({
                message: __("Contribution reconciliation generated."),
                indicator: "green"
            });
        }
    });
}


function mauritius_historical_arrear_grid(frm) {

    const field = frm.fields_dict.contribution_details;

    if (!field || !field.grid) {
        return;
    }

    const grid = field.grid;

    grid.cannot_add_rows = true;
    grid.cannot_delete_rows = true;

    grid.refresh();
}


function mauritius_historical_arrear_status(frm) {

    const status = frm.doc.reconciliation_status;

    const show_outstanding = [
        "Outstanding Adjustments",
        "Reconciled"
    ].includes(status);

    frm.toggle_display(
        "outstanding_employee_adjustment",
        show_outstanding
    );

    frm.toggle_display(
        "outstanding_employer_adjustment",
        show_outstanding
    );

    if (status === "Awaiting Confirmation") {

        frm.set_df_property(
            "reconciliation_status",
            "description",
            __("Confirm every previous contribution amount using supporting records. Outstanding totals remain unknown until all amounts are confirmed.")
        );

    } else if (status === "Outstanding Adjustments") {

        frm.set_df_property(
            "reconciliation_status",
            "description",
            __("Differences have been identified. Further statutory review and corrective processing are required.")
        );

    } else if (status === "Reconciled") {

        frm.set_df_property(
            "reconciliation_status",
            "description",
            __("Previous adjustments match the expected amounts. Supporting evidence and authorised verification are still required.")
        );

    } else {

        frm.set_df_property(
            "reconciliation_status",
            "description",
            __("Generate the statutory contribution reconciliation first.")
        );
    }
}


frappe.ui.form.on("Mauritius Arrear Contribution Detail", {

    previously_processed(frm, cdt, cdn) {

        mauritius_reset_contribution_confirmation(
            frm, cdt, cdn
        );
    },

    remarks(frm, cdt, cdn) {

        mauritius_reset_contribution_confirmation(
            frm, cdt, cdn
        );
    },

    amount_confirmed(frm, cdt, cdn) {

        const row = locals[cdt][cdn];

        if (
            row.amount_confirmed &&
            !(row.remarks || "").trim()
        ) {

            frappe.model.set_value(
                cdt, cdn,
                "amount_confirmed", 0
            );

            frappe.msgprint(
                __("Provide an evidence reference before confirming this amount.")
            );
        }

        frm.set_value("history_confirmed", 0);
    }

});


function mauritius_reset_contribution_confirmation(
    frm, cdt, cdn
) {

    frappe.model.set_value(
        cdt, cdn,
        "amount_confirmed", 0
    );

    frappe.model.set_value(
        cdt, cdn,
        "outstanding_adjustment", 0
    );

    frm.set_value("history_confirmed", 0);

    frm.toggle_display(
        "outstanding_employee_adjustment", false
    );

    frm.toggle_display(
        "outstanding_employer_adjustment", false
    );
}
