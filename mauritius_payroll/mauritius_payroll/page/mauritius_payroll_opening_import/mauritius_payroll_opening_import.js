frappe.pages["mauritius-payroll-opening-import"].on_page_load =
function (wrapper) {

    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("Mauritius Payroll Opening Import"),
        single_column: true
    });

    const api =
        "mauritius_payroll.payroll.payroll_opening_import.";

    let uploaded_file = null;
    let reviewed = null;

    const company_field = page.add_field({
        fieldname: "company",
        label: __("Company"),
        fieldtype: "Link",
        options: "Company",
        reqd: 1,
        default: frappe.defaults.get_default("company")
    });

    const date_field = page.add_field({
        fieldname: "go_live_date",
        label: __("Payroll Go-Live Date"),
        fieldtype: "Date",
        reqd: 1
    });

    const $content = $(`
        <div class="payroll-opening-import">
            <div class="frappe-card p-4 mb-4">
                <h4>Import Historical Payroll</h4>
                <p class="text-muted">
                    Import historical monthly payroll information
                    without creating historical accounting entries.
                </p>
                <p class="text-muted">
                    1. Download the template.
                    2. Complete the payroll figures.
                    3. Upload privately.
                    4. Preview and generate drafts.
                </p>
                <p class="text-muted">
                    Historical EOY bonus CSG portions must be
                    checked and verified separately on the
                    Payroll Opening form.
                </p>
                <div class="import-file-label mt-3"></div>
                <div class="import-context mt-2"></div>
            </div>
            <div class="import-summary"></div>
            <div class="import-preview mt-4"></div>
            <div class="import-errors mt-4"></div>
            <div class="import-excluded mt-4"></div>
            <div class="import-created mt-4"></div>
        </div>
    `).appendTo(page.body);

    const $file_label = $content.find(".import-file-label");
    const $context = $content.find(".import-context");
    const $summary = $content.find(".import-summary");
    const $preview = $content.find(".import-preview");
    const $errors = $content.find(".import-errors");
    const $excluded = $content.find(".import-excluded");
    const $created = $content.find(".import-created");


    function get_settings() {

        const company = company_field.get_value();
        const go_live_date = date_field.get_value();

        if (!company || !go_live_date) {
            frappe.msgprint(
                __("Select Company and Payroll Go-Live Date.")
            );
            return null;
        }

        if (go_live_date.slice(-2) !== "01") {
            frappe.msgprint(
                __("Go-Live Date must be the first day of a month.")
            );
            return null;
        }

        return { company, go_live_date };
    }


    function invalidate_review() {

        reviewed = null;

        $generate_button.prop("disabled", true);

        $context.empty();
        $summary.empty();
        $preview.empty();
        $errors.empty();
        $excluded.empty();
        $created.empty();
    }


    function render_table(container, title, columns, rows) {

        container.empty();

        $("<h4>").text(title).appendTo(container);

        if (!rows || !rows.length) {
            $("<div>")
                .addClass("frappe-card p-3 text-muted")
                .text(__("No records."))
                .appendTo(container);

            return;
        }

        const $card = $("<div>")
            .addClass("frappe-card table-responsive")
            .appendTo(container);

        const $table = $("<table>")
            .addClass("table table-bordered table-hover mb-0")
            .appendTo($card);

        const $head = $("<tr>");

        columns.forEach(column => {
            $("<th>").text(column.label).appendTo($head);
        });

        $("<thead>").append($head).appendTo($table);

        const $body = $("<tbody>").appendTo($table);

        rows.forEach(row => {

            const $tr = $("<tr>").appendTo($body);

            columns.forEach(column => {

                const value = row[column.field];

                const $td = $("<td>").appendTo($tr);

                if (column.link && value) {

                    $("<a>")
                        .text(value)
                        .attr("href", "#")
                        .on("click", function (event) {
                            event.preventDefault();

                            frappe.set_route(
                                "Form",
                                "Mauritius Payroll Opening",
                                value
                            );
                        })
                        .appendTo($td);

                } else {

                    $td.text(
                        column.currency && value != null
                            ? format_currency(value, "MUR")
                            : value == null ? "-" : value
                    );
                }
            });
        });
    }


    function render_preview(result) {

        const rows = result.preview || [];
        const errors = result.errors || [];

        const context = result.context || {};

        $context.text(
            "Payroll Period: " +
            (context.payroll_period || "-") +
            " | Opening As At: " +
            (context.opening_as_at || "-")
        );

        const totals = {
            historical_months: 0,
            taxable_emoluments: 0,
            paye: 0,
            fsc: 0,
            eoy_qualifying_earnings: 0,
            eoy_bonus_paid: 0
        };

        rows.forEach(row => {

            Object.keys(totals).forEach(field => {
                totals[field] += flt(row[field]);
            });
        });

        $summary.empty();

        const $card = $("<div>")
            .addClass("frappe-card p-4")
            .appendTo($summary);

        $("<h4>")
            .text(
                result.ready
                    ? __("Import Ready")
                    : __("Import Requires Correction")
            )
            .appendTo($card);

        [
            ["Employees ready", rows.length],
            ["Historical months", totals.historical_months],
            ["Validation errors", errors.length],
            ["Excluded employees", (result.excluded || []).length],
            ["Opening taxable earnings",
                format_currency(totals.taxable_emoluments, "MUR")],
            ["Opening PAYE",
                format_currency(totals.paye, "MUR")],
            ["Opening FSC",
                format_currency(totals.fsc, "MUR")],
            ["EOY qualifying earnings",
                format_currency(totals.eoy_qualifying_earnings, "MUR")],
            ["EOY bonus already paid",
                format_currency(totals.eoy_bonus_paid, "MUR")]
        ].forEach(item => {

            $("<div>")
                .text(item[0] + ": " + item[1])
                .appendTo($card);
        });

        render_table(
            $preview,
            __("Employee Opening Balances"),
            [
                {field: "employee", label: "Employee ID"},
                {field: "employee_name", label: "Employee Name"},
                {field: "historical_months", label: "Months"},
                {field: "taxable_emoluments", label: "Taxable", currency: true},
                {field: "paye", label: "PAYE", currency: true},
                {field: "fsc", label: "FSC", currency: true},
                {field: "eoy_qualifying_earnings", label: "EOY Earnings", currency: true},
                {field: "eoy_bonus_paid", label: "EOY Paid", currency: true},
                {field: "eoy_csg_base", label: "EOY CSG Portion", currency: true},
                {field: "eoy_csg_unverified_months", label: "CSG Months to Verify"},
                {field: "status", label: "Status"}
            ],
            rows
        );

        render_table(
            $errors,
            __("Validation Errors"),
            [
                {field: "row", label: "File Row"},
                {field: "employee", label: "Employee"},
                {field: "error", label: "Error"}
            ],
            errors
        );

        render_table(
            $excluded,
            __("Excluded Employees"),
            [
                {field: "employee", label: "Employee"},
                {field: "employee_name", label: "Employee Name"},
                {field: "reason", label: "Reason"}
            ],
            result.excluded || []
        );
    }


    const $generate_button = page.add_inner_button(
        __("Generate Draft Openings"),
        function () {

            const settings = get_settings();

            if (!settings || !uploaded_file || !reviewed) {
                frappe.msgprint(
                    __("Run a successful import preview first.")
                );
                return;
            }

            if (
                settings.company !== reviewed.company ||
                settings.go_live_date !== reviewed.go_live_date ||
                uploaded_file !== reviewed.file_url
            ) {
                invalidate_review();
                frappe.msgprint(__("Run Preview again."));
                return;
            }

            const request = {
                ...settings,
                file_url: uploaded_file,
                file_digest: reviewed.file_digest
            };

            frappe.confirm(
                __("Create draft Payroll Openings? No records will be submitted automatically."),

                async function () {

                    $generate_button.prop("disabled", true);
                    reviewed = null;

                    const response = await frappe.call({
                        method: api + "generate_uploaded_opening_drafts",
                        type: "POST",
                        args: request,
                        freeze: true,
                        freeze_message: __("Creating draft openings...")
                    });

                    const result = response.message || {};

                    render_table(
                        $created,
                        __("Created Draft Openings"),
                        [
                            {field: "name", label: "Payroll Opening", link: true},
                            {field: "employee", label: "Employee"},
                            {field: "historical_months", label: "Months"}
                        ],
                        result.created || []
                    );

                    render_table(
                        $errors,
                        __("Validation Errors"),
                        [
                            {field: "row", label: "File Row"},
                            {field: "employee", label: "Employee"},
                            {field: "error", label: "Error"}
                        ],
                        result.errors || []
                    );

                    frappe.msgprint(
                        __("{0} draft opening(s) created.", [
                            (result.created || []).length
                        ])
                    );
                }
            );
        }
    );

    $generate_button.prop("disabled", true);


    company_field.df.change = invalidate_review;
    date_field.df.change = invalidate_review;


    page.add_inner_button(
        __("Download Excel Template"),
        function () {

            const settings = get_settings();

            if (!settings) {
                return;
            }

            const url =
                "/api/method/" +
                api +
                "download_opening_template" +
                "?company=" +
                encodeURIComponent(settings.company) +
                "&go_live_date=" +
                encodeURIComponent(settings.go_live_date);

            window.open(url, "_blank");
        }
    );


    page.add_inner_button(
        __("Upload Completed File"),
        function () {

            invalidate_review();

            new frappe.ui.FileUploader({

                allow_multiple: false,
                make_attachments_public: false,
                method: api + "upload_private_payroll_opening_file",

                restrictions: {
                    allowed_file_types: [".xlsx", ".csv"],
                    max_file_size: 10 * 1024 * 1024
                },

                on_success(file) {

                    invalidate_review();

                    if (
                        !file.file_url ||
                        !file.file_url.startsWith("/private/files/")
                    ) {
                        uploaded_file = null;

                        frappe.msgprint(
                            __("File is not private. Remove the public file immediately and upload it privately.")
                        );

                        return;
                    }

                    uploaded_file = file.file_url;

                    $file_label.text(
                        "Uploaded file: " + file.file_name
                    );
                }
            });
        }
    );


    page.set_primary_action(
        __("Validate & Preview"),
        async function () {

            const settings = get_settings();

            if (!settings) {
                return;
            }

            if (!uploaded_file) {
                frappe.msgprint(
                    __("Upload a completed payroll history file first.")
                );
                return;
            }

            invalidate_review();

            const request = {
                ...settings,
                file_url: uploaded_file
            };

            const response = await frappe.call({
                method: api + "preview_uploaded_opening_import",
                args: request,
                freeze: true,
                freeze_message: __("Validating historical payroll...")
            });

            const result = response.message || {};

            render_preview(result);

            if (
                result.ready &&
                request.company === company_field.get_value() &&
                request.go_live_date === date_field.get_value() &&
                request.file_url === uploaded_file
            ) {

                reviewed = {
                    ...request,
                    file_digest: result.file_digest
                };

                $generate_button.prop("disabled", false);
            }
        }
    );


    // =====================================================
    // BULK REVIEW, VERIFICATION AND SUBMISSION
    // =====================================================

    let draft_review = [];
    let review_settings = null;
    let selected_drafts = new Set();

    const $draft_review = $("<div>")
        .addClass("mt-4")
        .appendTo($content);


    function reset_draft_review() {

        draft_review = [];
        review_settings = null;
        selected_drafts.clear();

        $draft_review.empty();

        update_review_buttons();
    }


    function selected_rows() {

        return draft_review.filter(
            row => selected_drafts.has(row.name)
        );
    }


    function update_review_buttons() {

        const rows = selected_rows();

        $verify_button.prop(
            "disabled",
            !rows.length ||
            !rows.some(
                row => row.status === "Awaiting Verification"
            ) ||
            rows.some(
                row => row.status === "Validation Error"
            )
        );

        $submit_button.prop(
            "disabled",
            !rows.length ||
            !rows.every(
                row => row.status === "Ready to Submit"
            )
        );
    }


    function render_draft_review() {

        $draft_review.empty();

        $("<h4>")
            .text(__("Payroll Opening Draft Review"))
            .appendTo($draft_review);

        const $card = $("<div>")
            .addClass("frappe-card p-3")
            .appendTo($draft_review);

        const ready_count = draft_review.filter(
            row => row.status === "Ready to Submit"
        ).length;

        const error_count = draft_review.filter(
            row => row.status === "Validation Error"
        ).length;

        $("<div>")
            .addClass("mb-3")
            .text(
                "Drafts: " + draft_review.length +
                " | Verified: " + ready_count +
                " | Awaiting verification: " +
                (draft_review.length - ready_count - error_count) +
                " | Errors: " + error_count
            )
            .appendTo($card);

        if (!draft_review.length) {

            $("<div>")
                .addClass("text-muted")
                .text(__("No draft openings awaiting processing."))
                .appendTo($card);

            update_review_buttons();
            return;
        }

        const $table = $("<table>")
            .addClass("table table-bordered table-hover")
            .appendTo(
                $("<div>")
                    .addClass("table-responsive")
                    .appendTo($card)
            );

        const $head = $("<tr>");

        const $select_all = $("<input>")
            .attr("type", "checkbox");

        $("<th>")
            .append($select_all)
            .appendTo($head);

        [
            "Payroll Opening",
            "Employee",
            "Months",
            "Confirmed",
            "Taxable",
            "PAYE",
            "FSC",
            "EOY Earnings",
            "EOY Paid",
            "EOY CSG Portion",
            "CSG Months to Verify",
            "Status",
            "Error"
        ].forEach(label => {
            $("<th>").text(label).appendTo($head);
        });

        $("<thead>").append($head).appendTo($table);

        const $body = $("<tbody>").appendTo($table);

        const checkboxes = [];

        draft_review.forEach(row => {

            const $tr = $("<tr>").appendTo($body);

            const selectable =
                row.status !== "Validation Error";

            const $check = $("<input>")
                .attr("type", "checkbox")
                .prop("disabled", !selectable)
                .prop("checked", selected_drafts.has(row.name));

            $check.on("change", function () {

                if (this.checked) {
                    selected_drafts.add(row.name);
                } else {
                    selected_drafts.delete(row.name);
                }

                $select_all.prop(
                    "checked",
                    checkboxes.length > 0 &&
                    checkboxes.every(item =>
                        selected_drafts.has(item.name)
                    )
                );

                update_selection_summary();
                update_review_buttons();
            });

            if (selectable) {
                checkboxes.push({
                    name: row.name,
                    checkbox: $check
                });
            }

            $("<td>").append($check).appendTo($tr);

            const $link = $("<a>")
                .attr("href", "#")
                .text(row.name)
                .on("click", function (event) {

                    event.preventDefault();

                    frappe.set_route(
                        "Form",
                        "Mauritius Payroll Opening",
                        row.name
                    );
                });

            $("<td>").append($link).appendTo($tr);

            $("<td>")
                .text(row.employee_name + " (" + row.employee + ")")
                .appendTo($tr);

            $("<td>")
                .text(row.historical_months)
                .appendTo($tr);

            $("<td>")
                .text(row.confirmed_months)
                .appendTo($tr);

            [
                "taxable_emoluments",
                "paye",
                "fsc",
                "eoy_qualifying_earnings",
                "eoy_bonus_paid",
                "eoy_csg_base"
            ].forEach(field => {

                $("<td>")
                    .text(format_currency(row[field] || 0, "MUR"))
                    .appendTo($tr);
            });

            $("<td>")
                .text(row.eoy_csg_unverified_months || 0)
                .appendTo($tr);

            $("<td>")
                .text(row.status)
                .appendTo($tr);

            $("<td>")
                .text(row.error || "-")
                .appendTo($tr);
        });

        $select_all.on("change", function () {

            const checked = this.checked;

            selected_drafts.clear();

            checkboxes.forEach(item => {

                item.checkbox.prop("checked", checked);

                if (checked) {
                    selected_drafts.add(item.name);
                }
            });

            update_selection_summary();
            update_review_buttons();
        });

        const $selection_summary = $("<div>")
            .addClass("mt-3")
            .appendTo($card);


        function update_selection_summary() {

            const rows = selected_rows();

            const totals = {
                taxable_emoluments: 0,
                paye: 0,
                fsc: 0,
                eoy_qualifying_earnings: 0,
                eoy_bonus_paid: 0
            };

            rows.forEach(row => {

                Object.keys(totals).forEach(field => {
                    totals[field] += flt(row[field]);
                });
            });

            $selection_summary.empty();

            $("<h5>")
                .text("Selected openings: " + rows.length)
                .appendTo($selection_summary);

            [
                ["Taxable Emoluments", totals.taxable_emoluments],
                ["PAYE", totals.paye],
                ["FSC", totals.fsc],
                ["EOY Qualifying Earnings", totals.eoy_qualifying_earnings],
                ["EOY Bonus Already Paid", totals.eoy_bonus_paid]
            ].forEach(item => {

                $("<div>")
                    .text(
                        item[0] + ": " +
                        format_currency(item[1], "MUR")
                    )
                    .appendTo($selection_summary);
            });
        }

        update_selection_summary();
        update_review_buttons();
    }


    async function load_draft_review() {

        const settings = get_settings();

        if (!settings) {
            return;
        }

        reset_draft_review();

        const response = await frappe.call({

            method: api + "review_opening_drafts",
            args: settings,
            freeze: true,
            freeze_message: __("Reviewing draft openings...")
        });

        if (
            settings.company !== company_field.get_value() ||
            settings.go_live_date !== date_field.get_value()
        ) {
            return;
        }

        review_settings = settings;

        draft_review = response.message || [];

        render_draft_review();
    }


    function get_review_request() {

        const settings = get_settings();

        if (!settings || !review_settings) {
            return null;
        }

        if (
            settings.company !== review_settings.company ||
            settings.go_live_date !== review_settings.go_live_date
        ) {

            reset_draft_review();

            frappe.msgprint(__("Review the drafts again."));
            return null;
        }

        const rows = selected_rows();

        if (!rows.length) {

            frappe.msgprint(__("Select at least one opening."));
            return null;
        }

        if (rows.length > 500) {

            frappe.msgprint(
                __("Select a maximum of 500 openings at a time.")
            );

            return null;
        }

        return {
            ...settings,
            selected: JSON.stringify(
                rows.map(row => ({
                    name: row.name,
                    review_digest: row.review_digest
                }))
            )
        };
    }


    page.add_inner_button(
        __("Review Draft Openings"),
        load_draft_review
    );


    const $verify_button = page.add_inner_button(
        __("Verify Selected Openings"),

        function () {

            const request = get_review_request();

            if (!request) {
                return;
            }

            const count = selected_rows().length;

            frappe.confirm(

                __("Confirm that all historical payroll figures for the selected {0} opening(s) have been reconciled against the original payroll records? EOY CSG verification remains a separate confirmation.", [count]),

                async function () {

                    reset_draft_review();

                    const response = await frappe.call({

                        method: api + "verify_selected_openings",
                        type: "POST",

                        args: {
                            ...request,
                            reconciliation_confirmed: 1
                        },

                        freeze: true,
                        freeze_message: __("Verifying selected openings...")
                    });

                    frappe.msgprint(
                        __("{0} opening(s) verified.", [
                            response.message.count
                        ])
                    );

                    await load_draft_review();
                }
            );
        }
    );


    const $submit_button = page.add_inner_button(
        __("Submit Verified Openings"),

        function () {

            const request = get_review_request();

            if (!request) {
                return;
            }

            const count = selected_rows().length;

            frappe.confirm(

                __("Submit {0} verified Payroll Opening(s)? No historical accounting entries will be generated.", [count]),

                async function () {

                    reset_draft_review();

                    const response = await frappe.call({

                        method: api + "submit_verified_openings",
                        type: "POST",

                        args: {
                            ...request,
                            submission_confirmed: 1
                        },

                        freeze: true,
                        freeze_message: __("Submitting verified openings...")
                    });

                    const result = response.message || {};

                    frappe.msgprint(
                        __("{0} opening(s) submitted.", [
                            result.count || 0
                        ])
                    );

                    await load_draft_review();

                    render_table(
                        $created,
                        __("Submitted Payroll Openings"),
                        [
                            {
                                field: "name",
                                label: "Payroll Opening",
                                link: true
                            },
                            {
                                field: "status",
                                label: "Status"
                            }
                        ],
                        (result.submitted || []).map(name => ({
                            name: name,
                            status: "Submitted"
                        }))
                    );
                }
            );
        }
    );


    const previous_company_change = company_field.df.change;
    const previous_date_change = date_field.df.change;

    company_field.df.change = function () {

        if (previous_company_change) {
            previous_company_change();
        }

        reset_draft_review();
    };

    date_field.df.change = function () {

        if (previous_date_change) {
            previous_date_change();
        }

        reset_draft_review();
    };

    update_review_buttons();

    $file_label.text(__("No payroll file uploaded."));
};
