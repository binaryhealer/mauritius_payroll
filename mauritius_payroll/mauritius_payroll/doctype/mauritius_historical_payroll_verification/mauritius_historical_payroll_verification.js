frappe.ui.form.on("Mauritius Historical Payroll Verification", {

    setup(frm) {
        frm.set_query("salary_slip", function () {
            return {
                filters: {
                    docstatus: 1,
                    payroll_frequency: "Monthly"
                }
            };
        });
    },

    async salary_slip(frm) {

        if (!frm.is_new() || frm.doc.docstatus !== 0) {
            return;
        }

        const selected = frm.doc.salary_slip;

        if (!selected) {
            return;
        }

        try {

            const response = await frappe.call({
                method: "mauritius_payroll.payroll.historical_verification.load_historical_salary_information",
                args: {
                    salary_slip: selected
                },
                freeze: true,
                freeze_message: __("Loading historical payroll information...")
            });

            if (frm.doc.salary_slip !== selected) {
                return;
            }

            if (!response.message) {
                return;
            }

            await frm.set_value(response.message);

            await frm.set_value({
                history_confirmed: 0,
                supporting_document: "",
                verification_notes: ""
            });

            frappe.show_alert({
                message: __("Historical payroll information loaded. Please review and confirm."),
                indicator: "blue"
            });

        } catch (error) {

            if (frm.doc.salary_slip === selected) {
                await frm.set_value("salary_slip", "");
            }

            console.error(error);
        }
    },

    refresh(frm) {

        if (frm.doc.docstatus === 0) {

            frm.set_intro(
                __("Suggested historical values must be checked against original payroll records before verification."),
                "blue"
            );

        } else {
            frm.set_intro("");
        }
    }

});
