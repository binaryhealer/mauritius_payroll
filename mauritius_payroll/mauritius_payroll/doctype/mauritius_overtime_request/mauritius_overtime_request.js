frappe.ui.form.on("Mauritius Overtime Request", {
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
