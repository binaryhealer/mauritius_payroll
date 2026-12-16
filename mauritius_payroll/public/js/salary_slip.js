
frappe.ui.form.on("Salary Slip", {

    refresh(frm) {
        render_mauritius_paye(frm);
    },

    custom_mauritius_paye_snapshot(frm) {
        render_mauritius_paye(frm);
    }

});


function render_mauritius_paye(frm) {

    const field = frm.fields_dict.custom_mauritius_paye_breakdown;

    if (!field) {
        return;
    }

    const wrapper = field.$wrapper;

    wrapper.empty();

    const raw = frm.doc.custom_mauritius_paye_snapshot;

    if (!raw) {

        wrapper.html(`
            <div class="text-muted" style="padding: 15px 0;">
                Mauritius PAYE calculation details are not available.
                Older submitted Salary Slips may not contain a snapshot.
            </div>
        `);

        return;
    }

    let snapshot;

    try {

        snapshot = JSON.parse(raw);

        if (
            ![1, 2].includes(snapshot.snapshot_version) ||
            !snapshot.actual_calculation ||
            !snapshot.projection
        ) {
            throw new Error("Invalid PAYE snapshot");
        }

    } catch (error) {

        wrapper.html(`
            <div class="text-danger">
                Unable to display the Mauritius PAYE snapshot.
            </div>
        `);

        return;
    }

    const actual = snapshot.actual_calculation;
    const projection = snapshot.projection;
    const context = snapshot.employment_context || {};

    const escape = value =>
        frappe.utils.escape_html(String(value ?? ""));

    const money = value => {

        if (value === null || value === undefined) {
            return "Not applicable";
        }

        return escape(
            Number(value).toLocaleString("en-GB", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            })
        );
    };

    const row = (label, value, bold = false) => `
        <tr style="${bold ? "font-weight:600;" : ""}">
            <td style="padding:7px 10px;">
                ${escape(label)}
            </td>
            <td style="padding:7px 10px;text-align:right;">
                ${value}
            </td>
        </tr>
    `;

    const heading = title => `
        <div style="
            font-size:14px;
            font-weight:600;
            margin:18px 0 8px;
        ">
            ${escape(title)}
        </div>
    `;

    const table = content => `
        <table class="table table-bordered"
            style="width:100%;font-size:13px;margin-bottom:10px;">
            ${content}
        </table>
    `;

    let html = `
        <div style="padding:12px 0;">

            <h4>Mauritius PAYE Calculation</h4>

            <div class="text-muted">
                ${escape(snapshot.start_date)}
                to
                ${escape(snapshot.end_date)}
                &nbsp; | &nbsp;
                ${escape(snapshot.currency)}
            </div>
    `;

    html += heading("Calculation Method");

    html += table(
        row("PAYE method",
            escape(snapshot.calculation_method))
        + row("EDF submitted",
            snapshot.edf_present ? "Yes" : "No")
        + row("Income-year period",
            escape(snapshot.income_year_period)
            + " / "
            + escape(snapshot.paye_periods))
        + row("Statutory rule set",
            escape(snapshot.rule_set))
    );

    if (snapshot.edf_present) {

        html += heading("Employment Information");

        html += table(
            row("Employment classification",
                escape(context.employment_type))
            + row("Employment commencement",
                escape(context.joining_date))
            + row("Employment periods elapsed",
                escape(context.employment_elapsed_periods))
            + row("Applicable tax band periods",
                escape(context.tax_band_period))
            + row("Initial EDF divisor",
                escape(context.edf_divisor))
        );
    }

    html += heading("Actual PAYE Calculation");

    let actualRows =
        row("Previous taxable emoluments",
            money(actual.previous_taxable))
        + row("Current taxable emoluments",
            money(actual.current_taxable))
        + row("Cumulative taxable emoluments",
            money(actual.cumulative_taxable), true);

    if (snapshot.edf_present) {

        actualRows +=
            row("Annual EDF relief declared",
                money(actual.annual_edf_relief))
            + row("Applicable cumulative EDF relief",
                money(actual.cumulative_edf_relief))
            + row("Cumulative chargeable income",
                money(actual.cumulative_chargeable), true)
            + row("Cumulative PAYE liability",
                money(actual.cumulative_tax));
    }

    actualRows +=
        row("Previous PAYE deducted",
            money(actual.previous_paye))
        + row("Current PAYE deduction",
            money(actual.current_paye), true)
        + row("PAYE deducted to date",
            money(actual.deducted_to_date));

    html += table(actualRows);

    html += `
        <div style="
            border:1px solid var(--border-color);
            border-radius:8px;
            padding:16px;
            margin:12px 0;
        ">
            <div class="text-muted">
                Actual Current PAYE Deduction
            </div>

            <div style="font-size:24px;font-weight:600;">
                ${escape(snapshot.currency)}
                ${money(actual.current_paye)}
            </div>
        </div>
    `;

    html += heading("Estimated Withholding to Income-Year End");

    let projectedRows =
        row("Estimated recurring monthly taxable earnings",
            money(projection.recurring_monthly_taxable))
        + row("Remaining regular months",
            escape(projection.remaining_regular_months))
        + row("Estimated future taxable earnings",
            money(projection.future_taxable))
        + row("Projected total taxable emoluments",
            money(projection.projected_taxable), true);

    if (snapshot.edf_present) {

        projectedRows +=
            row("Projected applicable EDF relief",
                money(projection.projected_edf_relief))
            + row("Projected chargeable income",
                money(projection.projected_chargeable))
            + row("Projected tax band periods",
                escape(projection.projected_tax_periods));
    }

    projectedRows +=
        row("Projected total PAYE",
            money(projection.projected_paye))
        + row("PAYE deducted to date",
            money(projection.deducted_to_date))
        + row("Estimated remaining PAYE",
            money(projection.future_paye), true);

    html += table(projectedRows);

    html += `
        <div class="text-muted" style="
            font-size:12px;
            line-height:1.6;
            margin-top:10px;
        ">
            ${escape(snapshot.projection_note)}
            <br>
            This is an estimate of employer withholding,
            not the employee's final personal income tax liability.
        </div>
        </div>
    `;

    wrapper.html(html);
}
