async function refresh_day_classification(frm) {
    if (
        !frm.doc.employee ||
        !frm.doc.overtime_date ||
        !frm.doc.from_time ||
        !frm.doc.to_time ||
        frm.doc.status !== "Draft"
    ) {
        return;
    }

    const response = await frm.call(
        "refresh_day_classification"
    );

    const values = response.message || {};

    await frm.set_value(
        "company",
        values.company || ""
    );
    await frm.set_value(
        "holiday_list",
        values.holiday_list || ""
    );
    await frm.set_value(
        "holiday_description",
        values.holiday_description || ""
    );
    await frm.set_value(
        "day_classification",
        values.day_classification || ""
    );
    await frm.set_value(
        "payroll_treatment",
        values.payroll_treatment || ""
    );
    await frm.set_value(
        "requested_hours",
        values.requested_hours || 0
    );
    await frm.set_value(
        "public_holiday_normal_hours",
        values.public_holiday_normal_hours || 0
    );
    await frm.set_value(
        "public_holiday_overtime_hours",
        values.public_holiday_overtime_hours || 0
    );
}

frappe.ui.form.on("Mauritius Overtime Request", {
    employee(frm) {
        return refresh_day_classification(frm);
    },

    overtime_date(frm) {
        return refresh_day_classification(frm);
    },

    from_time(frm) {
        return refresh_day_classification(frm);
    },

    to_time(frm) {
        return refresh_day_classification(frm);
    },

    break_minutes(frm) {
        return refresh_day_classification(frm);
    },

    async refresh(frm) {

        const response = await frappe.call({
            method:
                "mauritius_payroll.overtime_permissions.get_overtime_ui_context",
            args: {
                name: frm.is_new() ? null : frm.doc.name
            }
        });

        const context = response.message || {};

        if (frm.is_new() && !context.is_hr) {

            frm.set_df_property("employee", "read_only", 1);
            frm.set_df_property("company", "read_only", 1);

            await frm.set_value("company", context.company);
            await frm.set_value("employee", context.employee);
            await frm.set_value(
                "employee_name",
                context.employee_name
            );

            return;
        }

        if (frm.is_new()) {
            return;
        }

        if (!context.is_hr) {
            frm.set_df_property("employee", "read_only", 1);
            frm.set_df_property("company", "read_only", 1);
        }

        if (frm.doc.status !== "Draft") {
            for (const field of [
                "employee", "company", "overtime_date",
                "from_time", "to_time", "break_minutes",
                "reason", "proof"
            ]) {
                frm.set_df_property(field, "read_only", 1);
            }
        }

        // Approved and pending requests cannot be edited.
        if (!context.can_submit) {
            frm.disable_save();
        } else {
            frm.enable_save();
        }

        // Sharing is prohibited by the server controller.
        frm.page.sidebar.find(".form-shared").hide();

        if (context.can_submit) {
            frm.add_custom_button(
                __("Submit for Approval"),
                async () => {

                    if (frm.is_dirty()) {
                        frappe.msgprint(
                            __("Save your changes first.")
                        );
                        return;
                    }

                    await frm.call("submit_for_approval");
                    await frm.reload_doc();
                }
            );
        }

        if (context.can_approve) {

            frm.add_custom_button(
                __("Approve"),
                async () => {
                    await frm.call("approve");
                    await frm.reload_doc();
                },
                __("Actions")
            );

            frm.add_custom_button(
                __("Reject"),
                () => {
                    frappe.prompt(
                        [{
                            fieldname: "reason",
                            fieldtype: "Small Text",
                            label: __("Rejection Reason"),
                            reqd: 1
                        }],
                        async (values) => {
                            await frm.call(
                                "reject",
                                {reason: values.reason}
                            );
                            await frm.reload_doc();
                        },
                        __("Reject Overtime Request"),
                        __("Reject")
                    );
                },
                __("Actions")
            );
        }
    },
});
