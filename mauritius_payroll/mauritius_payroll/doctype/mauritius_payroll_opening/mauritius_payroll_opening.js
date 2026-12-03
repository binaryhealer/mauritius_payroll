const mpo_amount_fields = [
    "basic_salary",
    "gross_cash_earnings",
    "taxable_emoluments",
    "paye_deducted",
    "fsc_deducted",
    "eoy_qualifying_earnings",
    "prescribed_eoy_bonus_paid",
    "prescribed_eoy_bonus_csg_base",
    "other_eoy_bonus_paid",
    "csg_employee",
    "csg_employer",
    "nsf_employee",
    "nsf_employer",
    "hrdc_levy",
    "prgf_employer"
];


frappe.ui.form.on("Mauritius Payroll Opening", {

    setup(frm) {
        frm.set_query("employee", function () {
            return {
                filters: {
                    company: frm.doc.company
                }
            };
        });

        frm.set_query("payroll_period", function () {
            return {
                filters: {
                    company: frm.doc.company
                }
            };
        });
    },

    refresh(frm) {
        if (frm.doc.docstatus !== 0) {
            return;
        }

        mpo_update_identity_fields(frm);

        frm.add_custom_button(
            __("Generate Missing Months"),
            () => mpo_prepare_months(frm),
            __("Payroll History")
        );

        frm.add_custom_button(
            __("Confirm All Months"),
            () => mpo_confirm_all(frm),
            __("Payroll History")
        );

        frm.add_custom_button(
            __("Clear Confirmations"),
            () => mpo_clear_confirmations(frm),
            __("Payroll History")
        );
    },

    company(frm) {
        mpo_prepare_months(frm);
    },

    employee(frm) {
        mpo_prepare_months(frm);
    },

    payroll_go_live_date(frm) {
        mpo_prepare_months(frm);
    },

    monthly_history_add(frm) {
        mpo_update_identity_fields(frm);
        mpo_recalculate_totals(frm);
    }

});


function mpo_update_identity_fields(frm) {
    const has_rows = (frm.doc.monthly_history || []).some(
        row => mpo_row_has_data(row)
    );

    frm.set_df_property("company", "read_only", has_rows ? 1 : 0);
    frm.set_df_property("employee", "read_only", has_rows ? 1 : 0);
}


async function mpo_prepare_months(frm) {
    if (frm.doc.docstatus !== 0) {
        return;
    }

    if (
        !frm.doc.company ||
        !frm.doc.employee ||
        !frm.doc.payroll_go_live_date
    ) {
        return;
    }

    const company = frm.doc.company;
    const employee = frm.doc.employee;
    const go_live_date = frm.doc.payroll_go_live_date;

    if (go_live_date.slice(-2) !== "01") {
        frappe.msgprint(
            __("Payroll Go-Live Date must be the first day of a month.")
        );
        return;
    }

    const response = await frappe.call({
        method:
            "mauritius_payroll.mauritius_payroll.doctype." +
            "mauritius_payroll_opening.mauritius_payroll_opening." +
            "get_payroll_opening_defaults",

        args: {
            company: company,
            employee: employee,
            go_live_date: go_live_date
        },

        freeze: true,
        freeze_message: __("Preparing historical payroll months...")
    });

    if (
        frm.doc.company !== company ||
        frm.doc.employee !== employee ||
        frm.doc.payroll_go_live_date !== go_live_date ||
        frm.doc.docstatus !== 0
    ) {
        return;
    }

    const data = response.message;

    if (!data) {
        return;
    }

    const existing_rows = (frm.doc.monthly_history || []).filter(
        row => mpo_row_has_data(row)
    );

    const existing_months = new Set(
        existing_rows.map(row => row.payroll_month)
    );

    const required_months = new Set(data.required_months);

    const invalid_rows = existing_rows.filter(
        row => !required_months.has(row.payroll_month)
    );

    if (invalid_rows.length) {
        frappe.msgprint(
            __("Some existing rows are outside the required historical period. " +
               "Review these rows manually. No historical amounts have been changed.")
        );

        return;
    }

    const dates_changed =
        frm.doc.opening_as_at !== data.opening_as_at ||
        frm.doc.payroll_period !== data.payroll_period;

    await frm.set_value("employee_name", data.employee_name);
    await frm.set_value("date_of_joining", data.date_of_joining);
    await frm.set_value("payroll_period", data.payroll_period);
    await frm.set_value("opening_as_at", data.opening_as_at);

    // Remove only completely empty placeholder rows.
    frm.doc.monthly_history = existing_rows;

    existing_rows.forEach((row, index) => {
        row.idx = index + 1;
    });

    let added = 0;

    for (const month of data.required_months) {
        if (!existing_months.has(month)) {
            frm.add_child("monthly_history", {
                payroll_month: month,
                history_confirmed: 0
            });

            added++;
        }
    }

    if (added || dates_changed) {
        await frm.set_value("history_verified", 0);
        frm.dirty();
    }

    frm.refresh_field("monthly_history");

    mpo_update_identity_fields(frm);
    mpo_recalculate_totals(frm);

    frappe.show_alert({
        message: added
            ? __("{0} historical months added.", [added])
            : __("Historical months are already present."),
        indicator: "green"
    });
}


function mpo_confirm_all(frm) {
    const rows = frm.doc.monthly_history || [];

    if (!rows.length) {
        frappe.msgprint(__("Generate historical months first."));
        return;
    }

    frappe.confirm(
        __("Have you reviewed all historical payroll amounts against the original payroll records?"),

        async function () {
            for (const row of rows) {
                await frappe.model.set_value(
                    row.doctype,
                    row.name,
                    "history_confirmed",
                    1
                );
            }

            frm.refresh_field("monthly_history");
            frm.dirty();

            frappe.show_alert({
                message: __("All monthly rows confirmed."),
                indicator: "green"
            });
        }
    );
}


async function mpo_clear_confirmations(frm) {
    for (const row of frm.doc.monthly_history || []) {
        await frappe.model.set_value(
            row.doctype,
            row.name,
            "history_confirmed",
            0
        );
    }

    await frm.set_value("history_verified", 0);

    frm.refresh_field("monthly_history");
    frm.dirty();
}


function mpo_recalculate_totals(frm) {
    const go_live = frm.doc.payroll_go_live_date;

    if (!go_live || frm.doc.docstatus !== 0) {
        return;
    }

    const year = Number(go_live.slice(0, 4));
    const month = Number(go_live.slice(5, 7));

    const income_year = month >= 7 ? year : year - 1;
    const period_start = `${income_year}-07-01`;

    let taxable = 0;
    let paye = 0;
    let fsc = 0;
    let eoy_earnings = 0;
    let eoy_paid = 0;

    for (const row of frm.doc.monthly_history || []) {
        if (!row.payroll_month || row.payroll_month >= go_live) {
            continue;
        }

        if (row.payroll_month >= period_start) {
            taxable += flt(row.taxable_emoluments);
            paye += flt(row.paye_deducted);
            fsc += flt(row.fsc_deducted);
        }

        if (Number(row.payroll_month.slice(0, 4)) === year) {
            eoy_earnings += flt(row.eoy_qualifying_earnings);
            eoy_paid += flt(row.prescribed_eoy_bonus_paid);
        }
    }

    frm.set_value({
        total_opening_taxable_emoluments: taxable,
        total_opening_paye: paye,
        total_opening_fsc: fsc,
        total_eoy_qualifying_earnings: eoy_earnings,
        total_eoy_bonus_paid: eoy_paid
    });
}


async function mpo_history_changed(frm, cdt, cdn) {
    await frappe.model.set_value(
        cdt,
        cdn,
        "history_confirmed",
        0
    );

    await frm.set_value("history_verified", 0);

    mpo_recalculate_totals(frm);
}


const mpo_child_events = {

    payroll_month(frm, cdt, cdn) {
        return mpo_history_changed(frm, cdt, cdn);
    },

    history_confirmed(frm, cdt, cdn) {
        const row = locals[cdt][cdn];

        if (!row.history_confirmed) {
            frm.set_value("history_verified", 0);
        }
    },

    monthly_history_add(frm) {
        frm.set_value("history_verified", 0);
        mpo_update_identity_fields(frm);
        mpo_recalculate_totals(frm);
    },

    monthly_history_remove(frm) {
        frm.set_value("history_verified", 0);
        mpo_update_identity_fields(frm);
        mpo_recalculate_totals(frm);
    }
};


for (const fieldname of mpo_amount_fields) {
    mpo_child_events[fieldname] = mpo_history_changed;
}


async function mpo_eoy_csg_changed(frm, cdt, cdn) {

    await frappe.model.set_value(
        cdt,
        cdn,
        "eoy_csg_history_verified",
        0
    );

    return mpo_history_changed(frm, cdt, cdn);
}

mpo_child_events.prescribed_eoy_bonus_paid =
    mpo_eoy_csg_changed;

mpo_child_events.prescribed_eoy_bonus_csg_base =
    mpo_eoy_csg_changed;

mpo_child_events.payroll_month =
    mpo_eoy_csg_changed;

mpo_child_events.eoy_csg_history_verified =
    mpo_history_changed;


frappe.ui.form.on(
    "Mauritius Payroll Opening Detail",
    mpo_child_events
);


function mpo_row_has_data(row) {
    return Boolean(
        row.payroll_month ||
        row.history_confirmed ||
        row.eoy_csg_history_verified ||
        row.remarks ||
        mpo_amount_fields.some(
            fieldname => flt(row[fieldname]) !== 0
        )
    );
}
