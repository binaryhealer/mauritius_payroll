frappe.ui.form.on(
    "Mauritius Historical EOY Verification",
    {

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

        refresh(frm) {

            frm.trigger("show_original_earnings");

        },

        async salary_slip(frm) {

            if (frm.doc.docstatus !== 0) {
                return;
            }

            await frm.set_value({
                employee: "",
                company: "",
                payroll_month: "",
                currency: "",
                eoy_qualifying_earnings: 0,
                eoy_csg_qualifying_basic: 0,
                history_confirmed: 0,
                supporting_document: "",
                verification_notes: ""
            });

            frm.trigger("show_original_earnings");

        },

        async show_original_earnings(frm) {

            const wrapper = frm.fields_dict
                .original_earnings_reference.$wrapper;

            wrapper.empty();

            if (!frm.doc.salary_slip) {
                return;
            }

            const selected = frm.doc.salary_slip;

            if (frm.doc.docstatus !== 0) {

                try {

                    const snapshot = JSON.parse(
                        frm.doc.eoy_history_snapshot || "{}"
                    );

                    frm.events.render_earnings(
                        frm,
                        snapshot.original_earnings || []
                    );

                } catch (error) {

                    wrapper.text(
                        __("Historical earning reference unavailable.")
                    );

                }

                return;

            }

            const response = await frappe.call({
                method:
                    "mauritius_payroll.payroll." +
                    "historical_eoy_verification." +
                    "load_historical_eoy_information",
                args: {
                    salary_slip: selected
                }
            });

            if (frm.doc.salary_slip !== selected) {
                return;
            }

            const data = response.message;

            if (!data) {
                return;
            }

            await frm.set_value({
                employee: data.employee,
                company: data.company,
                currency: data.currency,
                payroll_month: data.payroll_month
            });

            frm.events.render_earnings(
                frm, data.earnings || []
            );

        },

        render_earnings(frm, earnings) {

            const wrapper = frm.fields_dict
                .original_earnings_reference.$wrapper;

            wrapper.empty();

            $("<h6>")
                .text(__("Original Salary Slip Earnings"))
                .appendTo(wrapper);

            $("<p>")
                .addClass("text-muted")
                .text(__(
                    "For reference only. Verify the original " +
                    "payroll treatment before entering EOY amounts."
                ))
                .appendTo(wrapper);

            const table = $("<table>")
                .addClass("table table-bordered")
                .appendTo(wrapper);

            const header = $("<tr>").appendTo(table);

            $("<th>")
                .text(__("Salary Component"))
                .appendTo(header);

            $("<th>")
                .addClass("text-right")
                .text(__("Recorded Amount"))
                .appendTo(header);

            let total = 0;

            earnings.forEach(function (earning) {

                const amount = flt(earning.amount);

                total += amount;

                const row = $("<tr>").appendTo(table);

                $("<td>")
                    .text(earning.salary_component)
                    .appendTo(row);

                $("<td>")
                    .addClass("text-right")
                    .text(format_currency(
                        amount, frm.doc.currency
                    ))
                    .appendTo(row);

            });

            const last = $("<tr>").appendTo(table);

            $("<th>")
                .text(__("Total Recorded Earnings"))
                .appendTo(last);

            $("<th>")
                .addClass("text-right")
                .text(format_currency(
                    total, frm.doc.currency
                ))
                .appendTo(last);

        }

    }
);
