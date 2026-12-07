/**
 * Mauritius Statutory Reporting — Desk page
 *
 * Read-only review of a monthly MRA return (PACO, PAYE, CONT, PRGF) prepared by
 *   mauritius_payroll.payroll.statutory_reporting_api.get_reporting_preview
 *
 * Safeguards (do not remove):
 *   - Production CSV export is permanently disabled on this page. No draft download.
 *   - No inline editing; links open the source records only.
 *   - Missing / unverified values are never shown as zero.
 *   - Completeness is never presented as filing approval.
 *   - Stale responses are discarded when filters change (request_id).
 *   - All dynamic text is inserted with jQuery .text() / .attr(), never as HTML.
 */

frappe.pages["mauritius-statutory-reporting"].on_page_load = function (wrapper) {
	wrapper.mauritius_statutory_reporting = new MauritiusStatutoryReporting(wrapper);
};

const MR_RETURN_TYPES = {
	PACO: __("Joint PAYE / CSG / NSF return (PACO)"),
	PAYE: __("PAYE return"),
	CONT: __("Contributions return (CSG / NSF)"),
	PRGF: __("PRGF return"),
};

// Fields shown in the compact employee table, per return type. Fields that the API
// does not list in report.columns are dropped automatically.
const MR_COMPACT_COLUMNS = {
	PACO: ["employee_id", "total_wage_bill", "regular_csg", "nsf", "emoluments_excluding_travelling", "paye"],
	PAYE: ["employee_id", "emoluments_excluding_travelling", "paye", "emoluments_excluding_exemptions"],
	CONT: ["employee_id", "total_wage_bill", "regular_csg", "nsf", "eoy_csg"],
	PRGF: ["employee_id", "basic_salary", "allowances", "total_remuneration", "prgf_contribution"],
};

// Review categories. An issue goes to the FIRST category whose field list or pattern
// matches. Patterns are tested against "<code> <field> <message>" in upper case.
// Adjust the patterns here if the backend issue codes change; nothing else depends on them.
const MR_CATEGORIES = [
	{
		key: "identification",
		label: __("Employee identification"),
		hint: __("NIC / employee ID and names as they must appear on the return."),
		fields: ["employee_id", "surname", "other_names", "nic", "employment_start_date"],
		pattern: /\b(NIC|NCID|IDENTIF\w*|EMPLOYEE_ID|SURNAME|OTHER_NAMES|NAME|MASTER_DATA\w*)\b/,
	},
	{
		key: "historical",
		label: __("Historical payroll evidence"),
		hint: __("Opening balances, historical verification and payroll snapshots."),
		fields: [],
		pattern: /(HISTOR|OPENING|EVIDENCE|COVERAGE|SNAPSHOT|LEGACY|VERIFICATION|PRIOR_PERIOD)/,
	},
	{
		key: "classification",
		label: __("Salary component classification"),
		hint: __("Statutory classification of earnings and deductions feeding the return."),
		fields: [],
		pattern: /(COMPONENT|CLASSIF|MAPPING|CONTRIBUTION_BASE|STATUTORY_BASE)/,
	},
	{
		key: "payment",
		label: __("Payment verification"),
		hint: __("Payment dates, posting and payroll accounting evidence."),
		fields: [],
		pattern: /(PAYMENT|PAID|BANK|POSTING|ACCRUAL|JOURNAL|PAYROLL_ENTRY)/,
	},
	{
		key: "exceptional",
		label: __("Exceptional payroll treatment"),
		hint: __("Arrears, bonuses, off-cycle payments, fringe benefits, overtime, exits."),
		fields: ["eoy_qualifying_bonus", "eoy_csg", "no_remuneration_reason"],
		pattern: /(ARREAR|BONUS|EOY|OFF_CYCLE|SEPARATE|FRINGE|OVERTIME|TERMINAT|EXIT|LEAVE|EXCEPTION)/,
	},
	{
		key: "financial",
		label: __("Financial information"),
		hint: __("Return amounts that are missing, unverified or inconsistent."),
		fields: [], // numeric fields (report.totals keys) are added at runtime
		pattern: /(AMOUNT|VALUE|TOTAL|WAGE|CSG|NSF|PAYE|PRGF|EMOLUMENT|LEVY|REMUNERATION|FINANCIAL)/,
	},
	{
		key: "other",
		label: __("Other issues"),
		hint: __("Issues that do not fit another category."),
		fields: [],
		pattern: null,
	},
];

const MR_STATUS_FILTERS = {
	all: __("All records"),
	review: __("Requires review"),
	clear: __("No recorded issues"),
	unverified: __("Has unverified values"),
};

class MauritiusStatutoryReporting {
	constructor(wrapper) {
		this.wrapper = $(wrapper).addClass("mr-page");
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Mauritius Statutory Reporting"),
			single_column: true,
		});

		this.request_id = 0;
		this.report = null;
		this.view = { search: "", status: "all", show_all: false };

		this.labels = {
			employee_id: "Employee ID",
			surname: "Surname",
			other_names: "Other Names",
			ern: "Employer Registration Number",
			brn: "Business Registration Number",
			employer_name: "Employer Name",
			tax_period: "Tax Period",
			telephone: "Telephone",
			mobile: "Mobile",
			declarant: "Declarant",
			email: "Email",
			wage_bill_before_relativity: "Wage Bill Before Relativity",
			wage_relativity_adjustment: "Wage Relativity",
			total_wage_bill: "Total Wage Bill",
			contribution_code: "Contribution Code",
			pay_code: "Pay Code",
			frequency: "Frequency",
			regular_csg: "Regular CSG",
			nsf: "NSF",
			levy_applicable: "HRDC Applicable",
			emoluments_excluding_travelling: "Emoluments Excl. Travelling",
			full_time_employment: "Full Time",
			paye: "PAYE",
			solidarity_levy: "Solidarity Levy",
			eoy_qualifying_bonus: "Qualifying EOY Bonus",
			eoy_csg: "EOY CSG",
			emoluments_excluding_exemptions: "Emoluments Excl. Exemptions",
			pension_scheme: "Pension Scheme",
			employment_start_date: "Employment Start Date",
			basic_salary: "Basic Salary",
			allowances: "Qualifying Allowances",
			commission: "Commission",
			total_remuneration: "PRGF Remuneration Base",
			prgf_contribution: "PRGF Contribution",
			no_remuneration_reason: "No Remuneration Reason",
		};

		this.add_styles();
		this.setup_filters();

		this.body = $("<div>").addClass("mr-root").appendTo(this.page.main);
		this.message(__("Select a company, reporting month and return type, then click Prepare Return."));

		this.page.set_primary_action(__("Prepare Return"), () => this.load_report(), "refresh");
		this.page.add_inner_button(__("Company Setup"), () => this.open_company_setup());
	}

	// ------------------------------------------------------------------ filters

	setup_filters() {
		const invalidate = () => {
			this.request_id++;
			this.report = null;
			if (this.body) {
				this.message(__("Filters changed. Click Prepare Return to refresh."));
			}
		};

		this.company = this.page.add_field({
			label: __("Company"),
			fieldname: "company",
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
			get_query: () => ({ filters: { country: "Mauritius" } }),
			change: invalidate,
		});

		this.month = this.page.add_field({
			label: __("Reporting Month"),
			fieldname: "reporting_month",
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
			change: invalidate,
		});

		this.return_type = this.page.add_field({
			label: __("Return Type"),
			fieldname: "return_type",
			fieldtype: "Select",
			options: Object.keys(MR_RETURN_TYPES).join("\n"),
			default: "PACO",
			change: invalidate,
		});
	}

	open_company_setup(company) {
		frappe.set_route("List", "Mauritius Payroll Company Setup", {
			company: company || this.company.get_value() || undefined,
		});
	}

	// ------------------------------------------------------------------ data

	async load_report() {
		const company = this.company.get_value();
		const month = this.month.get_value();
		const return_type = this.return_type.get_value();

		if (!company || !month || !return_type) {
			frappe.msgprint(__("Please complete all reporting filters."));
			return;
		}

		const request_id = ++this.request_id;
		this.report = null;
		this.message(__("Preparing statutory return preview..."));

		try {
			const response = await frappe.call({
				method: "mauritius_payroll.payroll.statutory_reporting_api.get_reporting_preview",
				args: { company, month, return_type },
				freeze: true,
				freeze_message: __("Preparing statutory return"),
			});

			if (request_id !== this.request_id) return; // filters changed meanwhile

			if (!response || !response.message) {
				throw new Error("No report returned");
			}

			this.report = this.prepare(response.message);
			this.view = { search: "", status: "all", show_all: false };
			this.render();
		} catch (error) {
			if (request_id === this.request_id) {
				this.message(__("Unable to prepare the return. Check permissions and reporting configuration."), "error");
			}
			console.error(error);
		}
	}

	/** Normalise the API response defensively without changing its meaning. */
	prepare(raw) {
		const report = Object.assign({}, raw);

            // Normalise backend return type aliases for the UI.
            const raw_type = String(
                raw.return_type || ""
            ).trim().toUpperCase();

            const type_aliases = {
                "MRA PACO": "PACO",
                "PACO": "PACO",
                "PAYE": "PAYE",
                "CONT": "CONT",
                "PRGF": "PRGF"
            };

            report.return_type =
                type_aliases[raw_type] || raw_type;
		report.rows = Array.isArray(raw.rows) ? raw.rows : [];
		report.columns = Array.isArray(raw.columns) ? raw.columns : [];
		report.totals = raw.totals && typeof raw.totals === "object" ? raw.totals : {};
		report.issues = (Array.isArray(raw.issues) ? raw.issues : []).map((i) => this.issue(i));
		report.employer = raw.employer || {};
		report.employer.values = report.employer.values || {};
		report.employer.issues = (report.employer.issues || []).map((i) => this.issue(i));
		report.summary = raw.summary || {};
		report.numeric_fields = new Set(Object.keys(report.totals));

		report.rows.forEach((row) => {
			row.values = row.values || {};
			row.issues = (row.issues || []).map((i) => this.issue(i));
			row._unverified = report.columns.filter((f) => this.is_missing(row.values[f]) && (f !== "no_remuneration_reason" || row.issues.some(i => i.field === f)));
			row._search = [row.employee, row.employee_name, row.source_name, row.values.employee_id]
				.filter((x) => x !== null && x !== undefined)
				.join(" ")
				.toLowerCase();
		});

		report.categories = this.categorise(report);
		return report;
	}

	issue(i) {
		if (i === null || i === undefined) return { message: __("Review required") };
		if (typeof i === "string") return { message: i };
		return i;
	}

	issue_text(i) {
		return i.message || i.description || i.code || __("Review required");
	}

	categorise(report) {
		const numeric = report.numeric_fields;
		const buckets = MR_CATEGORIES.map((c) => ({ def: c, groups: new Map(), records: new Map(), issue_count: 0 }));
		const by_key = Object.fromEntries(buckets.map((b) => [b.def.key, b]));

		const pick = (issue) => {
			const field = issue.field || "";
			if (/PAYMENT|BANK_SETTLEMENT/.test(String(issue.code || "").toUpperCase())) return "payment";
			const hay = [issue.code, issue.field, issue.message, issue.description]
				.filter(Boolean)
				.join(" ")
				.toUpperCase();
			for (const c of MR_CATEGORIES) {
				if (c.key === "other") continue;
				if (c.fields.includes(field)) return c.key;
				if (c.key === "financial" && field && numeric.has(field)) return c.key;
				if (c.pattern && c.pattern.test(hay)) return c.key;
			}
			return "other";
		};

		report.rows.forEach((row) => {
			row.issues.forEach((issue) => {
				const bucket = by_key[pick(issue)];
				issue._category = bucket.def.key;
				const gkey = JSON.stringify([issue.code || "", issue.field || "", this.issue_text(issue)]);
				if (!bucket.groups.has(gkey)) bucket.groups.set(gkey, { issue, rows: new Map() });
				bucket.groups.get(gkey).rows.set(row.source_name || row.employee, row);
				bucket.records.set(row.source_name || row.employee, row);
				bucket.issue_count++;
			});
		});

		return buckets
			.filter((b) => b.issue_count)
			.map((b) => ({
				...b,
				groups: Array.from(b.groups.values()).sort((a, z) => z.rows.size - a.rows.size),
			}));
	}

	// ------------------------------------------------------------------ helpers

	el(tag, cls, text) {
		const $e = $(document.createElement(tag));
		if (cls) $e.addClass(cls);
		if (text !== undefined && text !== null) $e.text(String(text));
		return $e;
	}

	label(field) {
		return __(
			this.labels[field] ||
				String(field || "")
					.replace(/_/g, " ")
					.replace(/\b\w/g, (c) => c.toUpperCase())
		);
	}

	is_missing(value) {
		return value === null || value === undefined || value === "";
	}

	/** Formats a raw numeric string with thousands separators; never invents a value. */
	amount(value) {
		const text = String(value);
		if (!/^-?\d+(\.\d+)?$/.test(text)) return text;
		const parts = text.split(".");
		parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
		return parts.join(".");
	}

	/** Renders a return value. Missing values get a distinct "Not verified" badge. */
	value_node(field, value, numeric) {
		if (this.is_missing(value)) {
			if (!numeric && ["brn", "no_remuneration_reason", "telephone", "mobile"].includes(field)) {
				return this.el("span", "mr-muted", __("Not provided"));
			}
			return this.el("span", "mr-unverified", __("Not verified")).attr(
				"title",
				__("No verified value. This is not zero.")
			);
		}
		const text = numeric ? this.amount(value) : String(value);
		const $v = this.el("span", numeric ? "mr-num" : "", text);
		if (numeric && Number(value) === 0) {
			$v.addClass("mr-zero").attr("title", __("Verified zero amount"));
		}
		return $v;
	}

	link(doctype, name, label) {
		if (!name) return this.el("span", "mr-muted", label || "—");
		const slug = frappe.router && frappe.router.slug ? frappe.router.slug(doctype) : doctype.toLowerCase().replace(/ /g, "-");
		const href = `/app/${slug}/${encodeURIComponent(name)}`;
		return this.el("a", "mr-link", label || name)
			.attr("href", href)
			.on("click", (e) => {
				if (e.ctrlKey || e.metaKey || e.shiftKey || e.button === 1) return; // allow new tab
				e.preventDefault();
				frappe.set_route("Form", doctype, name);
			});
	}

	badge(text, tone) {
		return this.el("span", `mr-badge mr-tone-${tone || "neutral"}`, text);
	}

	card(cls) {
		return this.el("section", `mr-card ${cls || ""}`);
	}

	heading($parent, title, aside) {
		const $h = this.el("div", "mr-card-head").appendTo($parent);
		this.el("h3", "mr-card-title", title).appendTo($h);
		if (aside) $h.append(aside);
		return $h;
	}

	message(text, tone) {
		this.body.empty();
		this.el("div", `mr-empty ${tone === "error" ? "mr-tone-red" : ""}`, text).appendTo(this.body);
	}

	// ------------------------------------------------------------------ render

	render() {
		const r = this.report;
		this.body.empty();

		this.render_header(r);
		this.render_readiness(r);
		this.render_summary(r);

		const grid = this.el("div", "mr-grid-2").appendTo(this.body);
		this.render_employer(r, grid);
		this.render_categories(r, grid);

		this.render_employees(r);
		this.render_reconciliation(r);
		this.render_technical(r);
		this.render_footer(r);
	}

	render_header(r) {
		const $h = this.el("div", "mr-header").appendTo(this.body);
		const $l = this.el("div").appendTo($h);
		const month = r.reporting_month && window.moment ? moment(r.reporting_month).format("MMMM YYYY") : r.reporting_month;
		this.el("div", "mr-eyebrow", [r.company, month].filter(Boolean).join(" · ")).appendTo($l);
		this.el("h2", "mr-title", MR_RETURN_TYPES[r.return_type] || r.return_type).appendTo($l);
		this.badge(__("Development preview"), "blue").appendTo($h);
	}

	readiness_counts(r) {
		const s = r.summary;
		const incomplete = Object.values(r.totals).filter(
			(t) => t && (this.is_missing(t.complete_total) || Number(t.missing_rows) > 0)
		).length;
		return {
			employer: Number(s.employer_issue_count) || r.employer.issues.length,
			review: Number(s.review_rows) || r.rows.filter((x) => x.issues.length).length,
			returns: Number(s.return_issue_count) || r.issues.length,
			incomplete,
			records: Number(s.employee_count) || r.rows.length,
		};
	}

	render_readiness(r) {
		const c = this.readiness_counts(r);
		const no_data = !r.rows.length || !r.columns.length || !Object.keys(r.totals).length;
		const blocked = no_data || c.employer || c.review || c.returns || c.incomplete;

		const $p = this.card(`mr-readiness ${blocked ? "mr-tone-border-red" : "mr-tone-border-amber"}`).appendTo(this.body);
		const $top = this.el("div", "mr-readiness-top").appendTo($p);
		const $left = this.el("div", "mr-readiness-left").appendTo($top);

		const $status = this.el("div", "mr-readiness-status").appendTo($left);
		this.badge(blocked ? __("NOT READY TO FILE") : __("CHECKS COMPLETE — FILING NOT ENABLED"), blocked ? "red" : "amber").appendTo(
			$status
		);

		const reasons = [];
		if (no_data) reasons.push(__("No complete reporting dataset returned"));
		if (c.employer) reasons.push(__("{0} employer issue(s)", [c.employer]));
		if (c.review) reasons.push(__("{0} of {1} employee records need review", [c.review, c.records]));
		if (c.incomplete) reasons.push(__("{0} financial field(s) incomplete", [c.incomplete]));
		if (c.returns) reasons.push(__("{0} return-level issue(s)", [c.returns]));
		this.el(
			"span",
			"mr-muted",
			reasons.length ? reasons.join(" · ") : __("No blocking issues were reported by the validation rules.")
		).appendTo($status);

		// three-stage tracker
		const stages = [
			{
				n: 1,
				title: __("Employer details"),
				state: c.employer ? "red" : "green",
				text: c.employer ? __("{0} issue(s)", [c.employer]) : __("No issues reported"),
				target: "mr-sec-employer",
			},
			{
				n: 2,
				title: __("Employee data"),
				state: !r.rows.length ? "neutral" : c.review ? "red" : "green",
				text: c.review ? __("{0} record(s) to review", [c.review]) : __("No issues reported"),
				target: "mr-sec-employees",
			},
			{
				n: 3,
				title: __("Financial reconciliation"),
				state: !Object.keys(r.totals).length ? "neutral" : c.incomplete ? "amber" : "green",
				text: !Object.keys(r.totals).length
					? __("No totals returned")
					: c.incomplete
					? __("{0} field(s) incomplete", [c.incomplete])
					: __("Totals complete — not a filing approval"),
				target: "mr-sec-reconciliation",
			},
		];
		const $stages = this.el("div", "mr-stages").appendTo($left);
		stages.forEach((s) => {
			const $s = this.el("button", `mr-stage mr-stage-${s.state}`)
				.attr("type", "button")
				.on("click", () => {
					const node = document.getElementById(s.target);
					if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
				})
				.appendTo($stages);
			this.el("span", "mr-stage-bar").appendTo($s);
			this.el("span", "mr-stage-title", `${s.n} · ${s.title}`).appendTo($s);
			this.el("span", "mr-stage-text", s.text).appendTo($s);
		});

		const $right = this.el("div", "mr-readiness-right").appendTo($top);
		this.export_button().appendTo($right);
		this.el("div", "mr-muted mr-small", __("Production CSV export is disabled in this release.")).appendTo($right);
		this.el("div", "mr-muted mr-small", __("Complete values do not mean the return is approved for filing.")).appendTo(
			$right
		);
	}

	export_button() {
		// Permanently disabled: no click handler is attached on purpose.
		return this.el("button", "btn btn-default btn-sm", __("Download MRA CSV"))
			.attr({ type: "button", disabled: true, "aria-disabled": "true", title: __("Production filing is disabled") });
	}

	render_summary(r) {
		const c = this.readiness_counts(r);
		const s = r.summary;
		const complete = this.is_missing(s.complete_rows) ? null : Number(s.complete_rows);
		const cards = [
			{ label: __("Employee records"), value: c.records, tone: "neutral", sub: __("in this return") },
			{
				label: __("Require review"),
				value: c.review,
				tone: c.review ? "red" : "green",
				sub: __("records with recorded issues"),
			},
			{
				label: __("Complete values"),
				value: complete === null ? __("Not reported") : complete,
				tone: complete !== null && complete === c.records ? "green" : "amber",
				sub: complete === null ? "" : __("of {0} records", [c.records]),
			},
			{ label: __("Employer issues"), value: c.employer, tone: c.employer ? "red" : "green", sub: __("header fields") },
			{
				label: __("Incomplete totals"),
				value: c.incomplete,
				tone: c.incomplete ? "amber" : "green",
				sub: __("of {0} financial fields", [Object.keys(r.totals).length]),
			},
			{ label: __("Return issues"), value: c.returns, tone: c.returns ? "amber" : "green", sub: __("return-level checks") },
		];
		const $g = this.el("div", "mr-summary").appendTo(this.body);
		cards.forEach((k) => {
			const $c = this.el("div", `mr-stat mr-stat-${k.tone}`).appendTo($g);
			this.el("div", "mr-stat-label", k.label).appendTo($c);
			this.el("div", "mr-stat-value", k.value).appendTo($c);
			if (k.sub) this.el("div", "mr-stat-sub", k.sub).appendTo($c);
		});
	}

	render_employer(r, $grid) {
		const values = r.employer.values;
		const issues = r.employer.issues;
		const $c = this.card().attr("id", "mr-sec-employer").appendTo($grid);
		this.heading(
			$c,
			__("1 · Employer details"),
			this.badge(issues.length ? __("{0} issue(s)", [issues.length]) : __("No issues"), issues.length ? "red" : "green")
		);
		this.el("p", "mr-muted mr-small", __("Read-only. Values come from Mauritius Payroll Company Setup.")).appendTo($c);

		const $fields = this.el("div", "mr-fields").appendTo($c);
		const shown = new Set();
		Object.entries(values).forEach(([field, value]) => {
			shown.add(field);
			const field_issues = issues.filter((i) => i.field === field);
			const $f = this.el("div", "mr-field").appendTo($fields);
			this.el("div", "mr-field-label", this.label(field)).appendTo($f);
			const $v = this.el("div", `mr-field-value ${field_issues.length ? "mr-invalid" : ""}`).appendTo($f);
			$v.append(this.value_node(field, value, false));
			field_issues.forEach((i) => this.el("div", "mr-field-error", this.issue_text(i)).appendTo($f));
		});

		const other = issues.filter((i) => !i.field || !shown.has(i.field));
		if (other.length) {
			const $o = this.el("div", "mr-other-issues").appendTo($c);
			other.forEach((i) => this.el("div", "mr-field-error", this.issue_text(i)).appendTo($o));
		}

		const $actions = this.el("div", "mr-actions").appendTo($c);
		this.el("button", "btn btn-default btn-sm", __("Open Company Setup"))
			.attr("type", "button")
			.on("click", () => this.open_company_setup(r.company))
			.appendTo($actions);
	}

	render_categories(r, $grid) {
		const $c = this.card().attr("id", "mr-sec-employees").appendTo($grid);
		const affected = r.rows.filter((x) => x.issues.length).length;
		this.heading(
			$c,
			__("2 · Employee data"),
			this.badge(
				affected ? __("{0} of {1} records", [affected, r.rows.length]) : __("No issues"),
				affected ? "red" : "green"
			)
		);
		this.el("p", "mr-muted mr-small", __("Issues grouped by cause. Expand a category to see every issue and record.")).appendTo(
			$c
		);

		if (!r.categories.length) {
			this.el("div", "mr-empty-inline", __("No employee issues recorded.")).appendTo($c);
			return;
		}

		r.categories.forEach((cat) => {
			const tone = cat.def.key === "other" ? "neutral" : cat.def.key === "identification" || cat.def.key === "financial" ? "red" : "amber";
			const $d = this.el("details", `mr-category mr-cat-${tone}`).appendTo($c);
			const $s = this.el("summary", "mr-category-summary").appendTo($d);
			const $t = this.el("div", "mr-category-text").appendTo($s);
			this.el("div", "mr-category-title", cat.def.label).appendTo($t);
			this.el("div", "mr-muted mr-small", cat.def.hint).appendTo($t);
			const $n = this.el("div", "mr-category-counts").appendTo($s);
			this.badge(__("{0} record(s)", [cat.records.size]), tone).appendTo($n);
			this.el("span", "mr-muted mr-small", __("{0} issue(s)", [cat.issue_count])).appendTo($n);

			const $body = this.el("div", "mr-category-body").appendTo($d);
			cat.groups.forEach((g) => {
				const $g = this.el("div", "mr-issue-group").appendTo($body);
				const $gh = this.el("div", "mr-issue-group-head").appendTo($g);
				this.el("strong", "", this.issue_text(g.issue)).appendTo($gh);
				const meta = [g.issue.field ? this.label(g.issue.field) : null, g.issue.severity, g.issue.code].filter(Boolean);
				if (meta.length) this.el("div", "mr-muted mr-small mr-mono", meta.join(" · ")).appendTo($gh);

				const $list = this.el("div", "mr-record-list").appendTo($g);
				g.rows.forEach((row) => {
					const $rec = this.el("div", "mr-record").appendTo($list);
					this.link("Employee", row.employee, row.employee_name || row.employee).appendTo($rec);
					this.link("Salary Slip", row.source_name, __("Salary Slip")).appendTo($rec);
					this.el("button", "btn btn-xs btn-default", __("Review"))
						.attr("type", "button")
						.on("click", () => this.show_employee(row))
						.appendTo($rec);
				});
			});
		});
	}

	// ------------------------------------------------------------------ employee table

	render_employees(r) {
		const $c = this.card().attr("id", "mr-sec-records").appendTo(this.body);
		const $count = this.el("span", "mr-muted mr-small");
		this.heading($c, __("Employee return details"), $count);

		if (!r.rows.length) {
			this.el("div", "mr-empty-inline", __("No submitted payroll records found.")).appendTo($c);
			return;
		}

		const $bar = this.el("div", "mr-toolbar").appendTo($c);
		const $search = this.el("input", "form-control mr-search")
			.attr({ type: "search", placeholder: __("Search employee, NIC or salary slip"), autocomplete: "off", "aria-label": __("Search") })
			.val(this.view.search)
			.appendTo($bar);
		const $status = this.el("select", "form-control mr-select").attr("aria-label", __("Review status")).appendTo($bar);
		Object.entries(MR_STATUS_FILTERS).forEach(([k, v]) => this.el("option", "", v).attr("value", k).appendTo($status));
		$status.val(this.view.status);
		const all_cols = r.columns;
		const $toggle = this.el("button", "btn btn-default btn-sm").attr("type", "button").appendTo($bar);

		const $wrap = this.el("div", "mr-table-wrap").appendTo($c);
		const $table = this.el("table", "mr-table").appendTo($wrap);
		const $thead = this.el("thead").appendTo($table);
		const $tbody = this.el("tbody").appendTo($table);
		this.el("div", "mr-muted mr-small mr-legend", __("“Not verified” means no verified value is available. It is never zero.")).appendTo($c);

		const columns = () => {
			const compact = (MR_COMPACT_COLUMNS[r.return_type] || all_cols).filter((f) => all_cols.includes(f));
			return this.view.show_all || !compact.length ? all_cols : compact;
		};

		const draw = () => {
			const cols = columns();
			$toggle.text(this.view.show_all ? __("Show compact view") : __("Show all {0} MRA fields", [all_cols.length]));

			$thead.empty();
			const $hr = this.el("tr").appendTo($thead);
			[__("Employee"), __("Salary Slip"), __("Status")].forEach((h) => this.el("th", "", h).appendTo($hr));
			cols.forEach((f) => this.el("th", r.numeric_fields.has(f) ? "mr-num" : "", this.label(f)).appendTo($hr));
			this.el("th", "", "").appendTo($hr);

			const term = this.view.search.toLowerCase().trim();
			const rows = r.rows.filter((row) => {
				if (term && !row._search.includes(term)) return false;
				if (this.view.status === "review") return row.issues.length > 0;
				if (this.view.status === "clear") return row.issues.length === 0;
				if (this.view.status === "unverified") return row._unverified.length > 0;
				return true;
			});
			$count.text(__("{0} of {1} records", [rows.length, r.rows.length]));

			$tbody.empty();
			if (!rows.length) {
				this.el("td", "mr-empty-inline", __("No records match the current search or filter."))
					.attr("colspan", cols.length + 4)
					.appendTo(this.el("tr").appendTo($tbody));
				return;
			}
			rows.forEach((row) => {
				const fields_with_issues = new Set(row.issues.map((i) => i.field).filter(Boolean));
				const $tr = this.el("tr", row.issues.length ? "mr-row-review" : "").appendTo($tbody);
				this.link("Employee", row.employee, row.employee_name || row.employee).appendTo(this.el("td").appendTo($tr));
				this.link("Salary Slip", row.source_name, row.source_name).appendTo(this.el("td", "mr-nowrap").appendTo($tr));
				const n = row.issues.length;
				this.badge(n ? __("{0} issue(s)", [n]) : __("No issues"), n ? "red" : "green").appendTo(this.el("td").appendTo($tr));
				cols.forEach((f) => {
					const numeric = r.numeric_fields.has(f);
					const $td = this.el("td", numeric ? "mr-num" : "").appendTo($tr);
					if (fields_with_issues.has(f)) {
						$td.addClass("mr-cell-issue").attr(
							"title",
							row.issues
								.filter((i) => i.field === f)
								.map((i) => this.issue_text(i))
								.join("\n")
						);
					}
					$td.append(this.value_node(f, row.values[f], numeric));
				});
				this.el("button", "btn btn-xs btn-default", __("Details"))
					.attr("type", "button")
					.on("click", () => this.show_employee(row))
					.appendTo(this.el("td").appendTo($tr));
			});
		};

		$search.on("input", frappe.utils.debounce(() => {
			if (this.report !== r) return;
			this.view.search = String($search.val() || "");
			draw();
		}, 150));
		$status.on("change", () => {
			this.view.status = String($status.val() || "all");
			draw();
		});
		$toggle.on("click", () => {
			this.view.show_all = !this.view.show_all;
			draw();
		});
		draw();
	}

	show_employee(row) {
		const r = this.report;
		if (!r) return;
		const d = new frappe.ui.Dialog({
			title: __("Employee return record"),
			size: "extra-large",
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});
		const $b = $(d.fields_dict.body.wrapper).addClass("mr-root mr-dialog");

		this.el("h4", "mr-dialog-title", row.employee_name || row.employee || "").appendTo($b);
		const $links = this.el("div", "mr-actions").appendTo($b);
		this.link("Employee", row.employee, __("Open Employee")).appendTo($links);
		this.link("Salary Slip", row.source_name, __("Open Salary Slip")).appendTo($links);

		const by_field = Object.create(null);
		const general = [];
		row.issues.forEach((i) => (i.field ? (by_field[i.field] = by_field[i.field] || []).push(i) : general.push(i)));

		this.el("h4", "mr-dialog-title", __("All return fields")).appendTo($b);
		const $t = this.el("table", "mr-table").appendTo(this.el("div", "mr-table-wrap").appendTo($b));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[__("Field"), __("Value"), __("Validation")].forEach((x) => this.el("th", "", x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const fields = r.columns.length ? r.columns : Object.keys(row.values);
		fields.forEach((f) => {
			const numeric = r.numeric_fields.has(f);
			const $tr = this.el("tr", by_field[f] ? "mr-row-review" : "").appendTo($tb);
			this.el("td", "", this.label(f)).appendTo($tr);
			this.el("td", numeric ? "mr-num" : "").append(this.value_node(f, row.values[f], numeric)).appendTo($tr);
			const $v = this.el("td").appendTo($tr);
			(by_field[f] || []).forEach((i) => this.el("div", "mr-field-error", this.issue_text(i)).appendTo($v));
			if (!by_field[f]) this.el("span", "mr-muted", "—").appendTo($v);
		});

		// issues on fields that are not return columns, plus record-level issues
		const extra = [...general, ...Object.keys(by_field).filter((f) => !fields.includes(f)).flatMap((f) => by_field[f])];
		this.el("h4", "mr-dialog-title", __("Record-level issues")).appendTo($b);
		if (!extra.length) this.el("div", "mr-muted", __("None.")).appendTo($b);
		extra.forEach((i) => this.issue_line(i).appendTo($b));

		d.show();
	}

	issue_line(i) {
		const $i = this.el("div", "mr-issue-line");
		this.el("strong", "", i.field ? this.label(i.field) : __("General")).appendTo($i);
		this.el("div", "", this.issue_text(i)).appendTo($i);
		const meta = [i.severity, i.code].filter(Boolean).join(" · ");
		if (meta) this.el("div", "mr-muted mr-small mr-mono", meta).appendTo($i);
		return $i;
	}

	// ------------------------------------------------------------------ reconciliation

	render_reconciliation(r) {
		const $c = this.card().attr("id", "mr-sec-reconciliation").appendTo(this.body);
		const entries = Object.entries(r.totals);
		const incomplete = entries.filter(([, t]) => t && (this.is_missing(t.complete_total) || Number(t.missing_rows) > 0)).length;
		this.heading(
			$c,
			__("3 · Financial reconciliation"),
			this.badge(!entries.length || !r.rows.length ? __("No totals to verify") : incomplete ? __("{0} incomplete", [incomplete]) : __("All complete"), !entries.length || !r.rows.length || incomplete ? "amber" : "green")
		);
		this.el(
			"p",
			"mr-muted mr-small",
			__("Amounts in MUR. Known subtotals cover verified records only. This checks return coverage; comparison against the general ledger is not yet implemented. Completeness is not filing approval.")
		).appendTo($c);

		if (!entries.length) {
			this.el("div", "mr-empty-inline", __("No financial totals were returned for this return type.")).appendTo($c);
			return;
		}

		const $t = this.el("table", "mr-table").appendTo(this.el("div", "mr-table-wrap").appendTo($c));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[
			[__("Financial field"), ""],
			[__("Known subtotal"), "mr-num"],
			[__("Verified records"), "mr-num"],
			[__("Missing records"), "mr-num"],
			[__("Coverage"), ""],
			[__("Complete total"), "mr-num"],
		].forEach(([x, cls]) => this.el("th", cls, x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);

		entries.forEach(([field, t]) => {
			t = t || {};
			const known = Number(t.known_rows) || 0;
			const missing = Number(t.missing_rows) || 0;
			const total_rows = known + missing;
			const $tr = this.el("tr", missing ? "mr-row-review" : "").appendTo($tb);
			this.el("td", "", this.label(field)).appendTo($tr);
			this.el("td", "mr-num")
				.append(known === 0 ? this.value_node(field, null, true) : this.value_node(field, t.known_subtotal, true))
				.appendTo($tr);
			this.el("td", "mr-num", this.is_missing(t.known_rows) ? "—" : known).appendTo($tr);
			this.el("td", `mr-num ${missing ? "mr-text-red" : ""}`, this.is_missing(t.missing_rows) ? "—" : missing).appendTo($tr);
			const $cov = this.el("td").appendTo($tr);
			const pct = total_rows ? Math.round((known / total_rows) * 100) : 0;
			const $bar = this.el("div", "mr-progress").attr({ role: "img", "aria-label": __("{0}% of records verified", [pct]) }).appendTo($cov);
			this.el("span", `mr-progress-fill ${missing ? "mr-fill-amber" : "mr-fill-green"}`).css("width", pct + "%").appendTo($bar);
			const $ct = this.el("td", "mr-num").appendTo($tr);
			if (this.is_missing(t.complete_total)) {
				this.badge(__("Incomplete"), "amber").appendTo($ct);
			} else {
				$ct.append(this.value_node(field, t.complete_total, true));
			}
		});
	}

	// ------------------------------------------------------------------ technical + footer

	render_technical(r) {
		const all = [
			...r.issues.map((i) => ({ scope: __("Return"), i })),
			...r.employer.issues.map((i) => ({ scope: __("Employer"), i })),
		];
		const row_issue_count = r.rows.reduce((a, x) => a + x.issues.length, 0);
		const $d = this.el("details", "mr-card mr-technical").appendTo(this.body);
		this.el(
			"summary",
			"mr-card-title",
			__("Technical validation details ({0} return/employer, {1} employee)", [all.length, row_issue_count])
		).appendTo($d);
		const $b = this.el("div", "mr-technical-body").appendTo($d);
		if (!all.length && !row_issue_count) {
			this.el("div", "mr-muted", __("No validation issues recorded.")).appendTo($b);
		}
		all.forEach(({ scope, i }) => {
			const $l = this.issue_line(i).appendTo($b);
			this.badge(scope, "neutral").prependTo($l);
		});
		if (row_issue_count) {
			this.el("h4", "mr-dialog-title", __("Employee issues by record")).appendTo($b);
			r.rows
				.filter((x) => x.issues.length)
				.forEach((row) => {
					const $rd = this.el("details", "mr-tech-record").appendTo($b);
					this.el("summary", "", `${row.employee_name || row.employee || ""} — ${row.source_name || ""} (${row.issues.length})`).appendTo(
						$rd
					);
					row.issues.forEach((i) => this.issue_line(i).appendTo($rd));
				});
		}
	}

	render_footer() {
		const $f = this.el("div", "mr-footer").appendTo(this.body);
		this.el(
			"span",
			"mr-muted mr-small",
			__("Development preview. Production filing is disabled; no file on this page is valid for submission to the MRA.")
		).appendTo($f);
		this.export_button().appendTo($f);
	}

	// ------------------------------------------------------------------ styles

	add_styles() {
		if (document.getElementById("mr-reporting-styles")) return;
		const css = `
.mr-page .container { max-width: 100% !important; width: 100% !important; }
.mr-page .layout-main-section { max-width: 100%; }

.mr-root {
	--mr-gap: 16px; --mr-radius: 10px;
	--mr-red: #b91c1c;   --mr-red-bg: #fef2f2;   --mr-red-bd: #fecaca;
	--mr-amber: #92400e; --mr-amber-bg: #fffbeb; --mr-amber-bd: #fde68a;
	--mr-green: #166534; --mr-green-bg: #f0fdf4; --mr-green-bd: #bbf7d0;
	--mr-blue: #1e40af;  --mr-blue-bg: #eff6ff;  --mr-blue-bd: #bfdbfe;
	display: flex; flex-direction: column; gap: var(--mr-gap);
	padding: 8px 0 40px; color: var(--text-color); font-size: 13px;
}
html[data-theme="dark"] .mr-root {
	--mr-red: #fca5a5;   --mr-red-bg: rgba(239,68,68,.12);  --mr-red-bd: rgba(239,68,68,.35);
	--mr-amber: #fcd34d; --mr-amber-bg: rgba(245,158,11,.12); --mr-amber-bd: rgba(245,158,11,.35);
	--mr-green: #86efac; --mr-green-bg: rgba(34,197,94,.12); --mr-green-bd: rgba(34,197,94,.35);
	--mr-blue: #93c5fd;  --mr-blue-bg: rgba(59,130,246,.12); --mr-blue-bd: rgba(59,130,246,.35);
}
.mr-root .mr-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--mr-radius); padding: 18px; min-width: 0; }
.mr-root .mr-card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 6px; flex-wrap: wrap; }
.mr-root .mr-card-title { margin: 0; font-size: 15px; font-weight: 600; color: var(--heading-color, var(--text-color)); }
.mr-root .mr-muted { color: var(--text-muted); }
.mr-root .mr-small { font-size: 12px; }
.mr-root .mr-mono { font-family: var(--font-family-monospace, monospace); }
.mr-root .mr-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.mr-root .mr-nowrap { white-space: nowrap; }
.mr-root .mr-empty { padding: 32px; text-align: center; color: var(--text-muted); background: var(--card-bg); border: 1px dashed var(--border-color); border-radius: var(--mr-radius); }
.mr-root .mr-empty-inline { padding: 16px 0; color: var(--text-muted); text-align: center; }

.mr-root .mr-header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.mr-root .mr-eyebrow { color: var(--text-muted); font-size: 13px; }
.mr-root .mr-title { margin: 2px 0 0; font-size: 20px; font-weight: 700; }

.mr-root .mr-badge { display: inline-flex; align-items: center; font-size: 11.5px; font-weight: 600; padding: 3px 10px; border-radius: 999px; border: 1px solid transparent; white-space: nowrap; }
.mr-root .mr-tone-red { color: var(--mr-red); background: var(--mr-red-bg); border-color: var(--mr-red-bd); }
.mr-root .mr-tone-amber { color: var(--mr-amber); background: var(--mr-amber-bg); border-color: var(--mr-amber-bd); }
.mr-root .mr-tone-green { color: var(--mr-green); background: var(--mr-green-bg); border-color: var(--mr-green-bd); }
.mr-root .mr-tone-blue { color: var(--mr-blue); background: var(--mr-blue-bg); border-color: var(--mr-blue-bd); }
.mr-root .mr-tone-neutral { color: var(--text-color); background: var(--control-bg); border-color: var(--border-color); }
.mr-root .mr-text-red { color: var(--mr-red); font-weight: 600; }

.mr-root .mr-readiness { padding: 20px; }
.mr-root .mr-tone-border-red { border-color: var(--mr-red-bd); }
.mr-root .mr-tone-border-amber { border-color: var(--mr-amber-bd); }
.mr-root .mr-readiness-top { display: flex; gap: 24px; justify-content: space-between; flex-wrap: wrap; }
.mr-root .mr-readiness-left { flex: 1 1 560px; min-width: 0; display: flex; flex-direction: column; gap: 14px; }
.mr-root .mr-readiness-status { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.mr-root .mr-readiness-status .mr-badge { font-size: 12px; padding: 4px 12px; }
.mr-root .mr-readiness-right { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; text-align: right; flex: 0 1 280px; }
.mr-root .mr-stages { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.mr-root .mr-stage { display: flex; flex-direction: column; gap: 2px; text-align: left; background: none; border: 0; padding: 0; cursor: pointer; color: inherit; }
.mr-root .mr-stage-bar { height: 6px; border-radius: 3px; background: var(--border-color); margin-bottom: 6px; }
.mr-root .mr-stage-red .mr-stage-bar { background: var(--mr-red); }
.mr-root .mr-stage-amber .mr-stage-bar { background: #d97706; }
.mr-root .mr-stage-green .mr-stage-bar { background: #16a34a; }
.mr-root .mr-stage-title { font-weight: 600; }
.mr-root .mr-stage-text { color: var(--text-muted); font-size: 12px; }
.mr-root .mr-stage:focus-visible { outline: 2px solid var(--primary, #2490ef); outline-offset: 4px; border-radius: 4px; }

.mr-root .mr-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.mr-root .mr-stat { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--mr-radius); padding: 14px 16px; border-top-width: 3px; }
.mr-root .mr-stat-red { border-top-color: var(--mr-red); }
.mr-root .mr-stat-amber { border-top-color: #d97706; }
.mr-root .mr-stat-green { border-top-color: #16a34a; }
.mr-root .mr-stat-label { color: var(--text-muted); font-size: 12px; }
.mr-root .mr-stat-value { font-size: 24px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.mr-root .mr-stat-sub { color: var(--text-muted); font-size: 11.5px; }

.mr-root .mr-grid-2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr); gap: var(--mr-gap); align-items: start; }
.mr-root .mr-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 16px; margin-top: 10px; }
.mr-root .mr-field-label { font-size: 12px; color: var(--text-muted); margin-bottom: 4px; }
.mr-root .mr-field-value { border: 1px solid var(--border-color); background: var(--control-bg); border-radius: 6px; padding: 8px 10px; min-height: 36px; overflow-wrap: anywhere; }
.mr-root .mr-field-value.mr-invalid { border-color: var(--mr-red); background: var(--mr-red-bg); }
.mr-root .mr-field-error { color: var(--mr-red); font-size: 12px; margin-top: 4px; }
.mr-root .mr-other-issues { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border-color); }
.mr-root .mr-actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 14px; }

.mr-root .mr-category { border: 1px solid var(--border-color); border-left-width: 4px; border-radius: 8px; margin-top: 10px; background: var(--card-bg); }
.mr-root .mr-cat-red { border-left-color: var(--mr-red); }
.mr-root .mr-cat-amber { border-left-color: #d97706; }
.mr-root .mr-cat-neutral { border-left-color: var(--text-muted); }
.mr-root .mr-category-summary { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px; cursor: pointer; list-style: none; }
.mr-root .mr-category-summary::-webkit-details-marker { display: none; }
.mr-root .mr-category-summary::before { content: "▸"; color: var(--text-muted); margin-right: 2px; transition: transform .15s; }
.mr-root .mr-category[open] > .mr-category-summary::before { transform: rotate(90deg); }
.mr-root .mr-category-text { flex: 1; min-width: 0; }
.mr-root .mr-category-title { font-weight: 600; }
.mr-root .mr-category-counts { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
.mr-root .mr-category-body { padding: 0 14px 12px; display: flex; flex-direction: column; gap: 10px; }
.mr-root .mr-issue-group { background: var(--control-bg); border-radius: 6px; padding: 10px 12px; }
.mr-root .mr-issue-group-head { margin-bottom: 6px; }
.mr-root .mr-record-list { display: flex; flex-direction: column; }
.mr-root .mr-record { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; padding: 6px 0; border-top: 1px solid var(--border-color); }
.mr-root .mr-link { color: var(--text-color); text-decoration: underline; text-decoration-color: var(--border-color); text-underline-offset: 3px; }
.mr-root .mr-link:hover { text-decoration-color: currentColor; }

.mr-root .mr-toolbar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin: 10px 0 12px; }
.mr-root .mr-search { max-width: 320px; }
.mr-root .mr-select { max-width: 220px; }
.mr-root .mr-table-wrap { overflow-x: auto; border: 1px solid var(--border-color); border-radius: 8px; }
.mr-root .mr-table { width: 100%; border-collapse: collapse; }
.mr-root .mr-table th { position: sticky; top: 0; background: var(--subtle-fg, var(--control-bg)); color: var(--text-muted); font-size: 12px; font-weight: 600; text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
.mr-root .mr-table th.mr-num { text-align: right; }
.mr-root .mr-table td { padding: 9px 10px; border-bottom: 1px solid var(--border-color); vertical-align: middle; }
.mr-root .mr-table tbody tr:last-child td { border-bottom: 0; }
.mr-root .mr-table tbody tr:hover td { background: var(--subtle-accent, var(--control-bg)); }
.mr-root .mr-row-review td:first-child { box-shadow: inset 3px 0 0 var(--mr-red); }
.mr-root .mr-cell-issue { background: var(--mr-red-bg); }
.mr-root .mr-unverified { display: inline-block; font-size: 11px; font-style: italic; color: var(--text-muted); border: 1px dashed var(--border-color); border-radius: 4px; padding: 1px 6px; white-space: nowrap; }
.mr-root .mr-zero { color: var(--text-muted); }
.mr-root .mr-legend { margin-top: 8px; }

.mr-root .mr-progress { width: 120px; height: 6px; background: var(--border-color); border-radius: 3px; overflow: hidden; }
.mr-root .mr-progress-fill { display: block; height: 100%; }
.mr-root .mr-fill-green { background: #16a34a; }
.mr-root .mr-fill-amber { background: #d97706; }

.mr-root .mr-technical > summary { cursor: pointer; }
.mr-root .mr-technical-body { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.mr-root .mr-issue-line { padding: 8px 0; border-bottom: 1px solid var(--border-color); display: flex; flex-direction: column; gap: 2px; }
.mr-root .mr-issue-line .mr-badge { align-self: flex-start; margin-bottom: 4px; }
.mr-root .mr-tech-record { border: 1px solid var(--border-color); border-radius: 6px; padding: 8px 12px; }
.mr-root .mr-tech-record > summary { cursor: pointer; font-weight: 600; }
.mr-root .mr-dialog-title { font-size: 13px; font-weight: 600; margin: 18px 0 8px; }

.mr-root .mr-footer { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; padding: 14px 18px; border: 1px solid var(--mr-blue-bd); background: var(--mr-blue-bg); border-radius: var(--mr-radius); }

@media (max-width: 1100px) {
	.mr-root .mr-grid-2 { grid-template-columns: minmax(0, 1fr); }
	.mr-root .mr-readiness-right { align-items: flex-start; text-align: left; flex-basis: 100%; }
}
@media (max-width: 640px) {
	.mr-root .mr-stages, .mr-root .mr-fields { grid-template-columns: minmax(0, 1fr); }
	.mr-root .mr-search, .mr-root .mr-select { max-width: none; }
}`;
		$("<style>").attr("id", "mr-reporting-styles").text(css).appendTo("head");
	}
}
