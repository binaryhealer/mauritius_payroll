
const MHARV_DOCTYPE =
    "Mauritius Historical Annual Reporting Verification";

const MHARV_API =
    "mauritius_payroll.payroll.historical_annual_verification."
    + "get_historical_annual_source";

const MHARV_SOURCE_FIELDS = [
    "opening_detail",
    "employee",
    "employee_name",
    "company",
    "currency",
    "income_year",
    "recorded_gross_cash",
    "recorded_fringe_benefits",
    "recorded_taxable_emoluments",
    "recorded_paye",
    "recorded_fsc",
    "source_evidence_status"
];

const MHARV_FINANCIAL_FIELDS = [
    "salary_wages_allowances_bonus",
    "entertainment_allowance",
    "transport_travelling",
    "other_expense_reimbursement",
    "car_benefit",
    "house_benefit",
    "tax_benefit",
    "other_benefit",
    "lump_sum",
    "retirement_pension_annuity",
    "exempt_emoluments",
    "verified_recorded_paye"
];

function mharv_source_key(frm) {
    return JSON.stringify([
        frm.doc.source_type || "",
        frm.doc.salary_slip || "",
        frm.doc.payroll_opening || "",
        frm.doc.payroll_month || ""
    ]);
}

async function mharv_clear_confirmation(frm) {
    await frm.set_value({
        financial_breakdown_confirmed: 0,
        history_confirmed: 0
    });
}

async function mharv_clear_source(frm) {

    frm._mharv_request_id =
        (frm._mharv_request_id || 0) + 1;

    const values = {};

    MHARV_SOURCE_FIELDS.forEach(fieldname => {
        values[fieldname] = null;
    });

    await frm.set_value(values);
    await mharv_clear_confirmation(frm);
}

async function mharv_load_source(frm) {

    if (frm.doc.docstatus !== 0) return;

    if (frm.doc.source_type === "Salary Slip") {
        if (!frm.doc.salary_slip) return;
    } else if (frm.doc.source_type === "Payroll Opening") {
        if (!frm.doc.payroll_opening ||
            !frm.doc.payroll_month) return;
    } else {
        return;
    }

    const request_id =
        (frm._mharv_request_id || 0) + 1;

    frm._mharv_request_id = request_id;

    const key = mharv_source_key(frm);

    const response = await frappe.call({
        method: MHARV_API,
        args: {
            source_type: frm.doc.source_type,
            salary_slip: frm.doc.salary_slip || null,
            payroll_opening: frm.doc.payroll_opening || null,
            payroll_month: frm.doc.source_type === "Payroll Opening"
                ? frm.doc.payroll_month
                : null
        },
        freeze: true,
        freeze_message: __("Loading historical payroll information")
    });

    if (request_id !== frm._mharv_request_id ||
        key !== mharv_source_key(frm)) {
        return;
    }

    const data = response.message;

    if (!data) return;

    frm._mharv_loading = true;

    try {

        const values = {};

        MHARV_SOURCE_FIELDS.forEach(fieldname => {
            values[fieldname] = data[fieldname] ?? null;
        });

        values.payroll_month = data.payroll_month;

        values.source_evidence_status =
            (data.issues || [])
                .map(issue => issue.message)
                .join("\n");

        await frm.set_value(values);

        await mharv_clear_confirmation(frm);

        frappe.show_alert({
            message: __("Historical payroll information loaded"),
            indicator: "green"
        });

    } finally {

        frm._mharv_loading = false;
    }
}

function mharv_update_preview(frm) {

    const total = MHARV_FINANCIAL_FIELDS
        .filter(fieldname =>
            ![
                "exempt_emoluments",
                "verified_recorded_paye"
            ].includes(fieldname)
        )
        .reduce(
            (sum, fieldname) =>
                sum + flt(frm.doc[fieldname]),
            0
        );

    frm.set_value(
        "total_classified_emoluments",
        total
    );
}


async function mharv_suggest_breakdown(frm) {

    if (frm.doc.docstatus !== 0) return;

    if (!frm.doc.employee || !frm.doc.payroll_month) {

        frappe.msgprint(
            __("Load the historical payroll information first.")
        );

        return;
    }

    const source_key = mharv_source_key(frm);

    const response = await frappe.call({
        method:
            "mauritius_payroll.payroll."
            + "historical_annual_suggestions."
            + "get_historical_annual_suggestions",
        args: {
            source_type: frm.doc.source_type,
            salary_slip: frm.doc.salary_slip || null,
            payroll_opening: frm.doc.payroll_opening || null,
            payroll_month: frm.doc.payroll_month
        },
        freeze: true,
        freeze_message: __("Preparing financial suggestions")
    });

    if (source_key !== mharv_source_key(frm)) return;

    const data = response.message;

    if (!data) return;

    const suggestions = Object.entries(
        data.suggestions || {}
    ).filter(([fieldname, value]) =>
        MHARV_FINANCIAL_FIELDS.includes(fieldname)
        && value !== null
        && value !== ""
        && Number.isFinite(Number(value))
        && Number(value) >= 0
    );

    const escape = value =>
        frappe.utils.escape_html(String(value ?? ""));

    let html = `
        <p>
            These are provisional financial suggestions.
            Review them before applying.
        </p>
        <table class="table table-bordered">
            <thead>
                <tr>
                    <th>Financial Category</th>
                    <th class="text-right">Current</th>
                    <th class="text-right">Suggested</th>
                </tr>
            </thead>
            <tbody>
    `;

    suggestions.forEach(([fieldname, value]) => {

        const label =
            frm.get_field(fieldname).df.label;

        const current = frm.doc[fieldname];

        html += `
            <tr>
                <td>${escape(label)}</td>
                <td class="text-right">
                    ${current === null ||
                      current === undefined ||
                      current === ""
                        ? "Not entered"
                        : escape(format_currency(
                            current, frm.doc.currency
                        ))}
                </td>
                <td class="text-right">
                    ${escape(format_currency(
                        Number(value), frm.doc.currency
                    ))}
                </td>
            </tr>
        `;
    });

    html += "</tbody></table>";

    const messages = data.review_messages || [];

    if (messages.length) {

        html += "<p><strong>Review Notes</strong></p><ul>";

        messages.forEach(message => {
            html += `<li>${escape(message)}</li>`;
        });

        html += "</ul>";
    }

    const dialog = new frappe.ui.Dialog({
        title: __("Suggested Financial Breakdown"),
        size: "large",
        fields: [
            {
                fieldname: "preview",
                fieldtype: "HTML",
                options: html
            },
            {
                fieldname: "replace_existing",
                fieldtype: "Check",
                label: __("Replace existing financial amounts"),
                default: 0,
                description: __(
                    "Leave unchecked to preserve existing values, "
                    + "including amounts explicitly entered as zero."
                )
            }
        ],
        primary_action_label: __("Apply Suggestions"),

        async primary_action(values) {

            if (
                frm.doc.docstatus !== 0 ||
                source_key !== mharv_source_key(frm)
            ) {

                dialog.hide();

                frappe.msgprint(
                    __("Payroll source changed. Generate suggestions again.")
                );

                return;
            }

            const updates = {};

            suggestions.forEach(([fieldname, value]) => {

                const current = frm.doc[fieldname];

                const empty =
                    current === null ||
                    current === undefined ||
                    current === "";

                if (empty || values.replace_existing) {
                    updates[fieldname] = Number(value);
                }
            });

            if (!Object.keys(updates).length) {

                frappe.msgprint(
                    __("No empty fields to populate. "
                    + "Existing amounts have been preserved.")
                );

                return;
            }

            frm._mharv_loading = true;

            try {

                await frm.set_value(updates);

                await mharv_clear_confirmation(frm);

                mharv_update_preview(frm);

                dialog.hide();

                frappe.show_alert({
                    message: __("Financial suggestions applied. Review required."),
                    indicator: "green"
                });

            } finally {

                frm._mharv_loading = false;
            }
        }
    });

    dialog.show();
}


const mharv_events = {

    setup(frm) {

        frm.set_query("salary_slip", () => ({
            filters: {
                docstatus: 1
            }
        }));

        frm.set_query("payroll_opening", () => ({
            filters: {
                docstatus: 1
            }
        }));
    },

    refresh(frm) {

        if (frm.doc.docstatus !== 0) return;

        frm.add_custom_button(
            __("Load Payroll Information"),
            () => mharv_load_source(frm)
        );

        frm.add_custom_button(
            __("Suggest Financial Breakdown"),
            () => mharv_suggest_breakdown(frm)
        );

        frm.set_df_property(
            "payroll_month",
            "read_only",
            frm.doc.source_type === "Salary Slip" ? 1 : 0
        );

        frm.set_intro(
            __("Review the original payroll information and complete "
                + "the annual reporting breakdown. "
                + "Controlled approval requires complete supporting evidence and reconciliation. Production statutory filing remains disabled."),
            "blue"
        );
    },

    async source_type(frm) {

        if (frm._mharv_loading) return;

        frm._mharv_loading = true;

        try {

            await frm.set_value({
                salary_slip: null,
                payroll_opening: null,
                payroll_month: null
            });

            await mharv_clear_source(frm);

        } finally {

            frm._mharv_loading = false;
        }

        frm.set_df_property(
            "payroll_month",
            "read_only",
            frm.doc.source_type === "Salary Slip" ? 1 : 0
        );
    },

    async salary_slip(frm) {

        if (frm._mharv_loading) return;

        await mharv_clear_source(frm);
        await mharv_load_source(frm);
    },

    async payroll_opening(frm) {

        if (frm._mharv_loading) return;

        await mharv_clear_source(frm);
        await mharv_load_source(frm);
    },

    async payroll_month(frm) {

        if (frm._mharv_loading) return;

        if (frm.doc.source_type === "Payroll Opening") {

            await mharv_clear_source(frm);
            await mharv_load_source(frm);
        }
    }
};

MHARV_FINANCIAL_FIELDS.forEach(fieldname => {

    mharv_events[fieldname] = async function(frm) {

        if (frm._mharv_loading) return;

        await mharv_clear_confirmation(frm);
        mharv_update_preview(frm);
    };
});

[
    "supporting_document",
    "verification_notes",
    "actual_payment_date",
    "payment_evidence_type",
    "payment_reference",
    "payment_supporting_document"
].forEach(fieldname => {

    mharv_events[fieldname] = async function(frm) {

        if (frm._mharv_loading) return;

        await mharv_clear_confirmation(frm);
    };
});

frappe.ui.form.on(MHARV_DOCTYPE, mharv_events);
