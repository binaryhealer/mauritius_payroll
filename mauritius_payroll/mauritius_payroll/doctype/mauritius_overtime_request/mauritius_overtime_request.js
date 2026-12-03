async function refresh_day_classification(frm) {
    if (!frm.doc.employee || !frm.doc.overtime_date) {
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

    refresh(frm) {
        if (frm.is_new()) {
            return;
        }

        if (frm.doc.status === "Draft") {
            frm.add_custom_button(
                __("Submit for Approval"),
                async () => {
                    await frm.call("submit_for_approval");
                    await frm.reload_doc();
                }
            );
        }

        if (frm.doc.status === "Pending Approval") {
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
                        [
                            {
                                fieldname: "reason",
                                fieldtype: "Small Text",
                                label: __("Rejection Reason"),
                                reqd: 1,
                            },
                        ],
                        async (values) => {
                            await frm.call(
                                "reject",
                                {
                                    reason: values.reason,
                                }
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
