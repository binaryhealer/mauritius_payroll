/**
 * Return of Employees (ROE) — annual review page
 *
 * Read-only review of the annual ROE preview returned by
 *   mauritius_payroll.payroll.mra_roe_api.get_roe_preview(company, income_year)
 *
 * Safeguards (do not remove):
 *   - The production ROE CSV export is permanently disabled. No draft download exists.
 *   - No inline editing. Buttons only open existing records or a new, unsaved
 *     Historical Annual Reporting Verification form for the user to complete.
 *   - Unknown amounts (null) are never shown as zero. Recorded amounts are labelled
 *     "recorded" / "provisional", never as verified filing amounts.
 *   - No amount is calculated on the frontend; only API values are displayed.
 *   - All dynamic text goes through jQuery .text() / .attr(); nothing is inserted as HTML.
 *   - No browser storage. Report data is dropped whenever a filter changes, and a slower
 *     earlier request can never overwrite a newer one (request_id).
 */

frappe.pages["mauritius-annual-roe"].on_page_load = function (wrapper) {
	wrapper.mauritius_annual_roe = new MauritiusAnnualROE(wrapper);
};

const ROE_PAGE_SIZE = 50;
const ROE_VERIFICATION_DOCTYPE = "Mauritius Historical Annual Reporting Verification";
const ROE_COMPANY_SETUP_DOCTYPE = "Mauritius Payroll Company Setup";
const ROE_OPENING_DOCTYPE = "Mauritius Payroll Opening";
const ROE_EDF_DOCTYPE = "Employee Tax Exemption Declaration";

const ROE_FINANCIAL_LABELS = {
	salary_wages_allowances_bonus: __("Salary, wages, allowances and bonuses"),
	entertainment_allowance: __("Entertainment allowance"),
	transport_travelling: __("Transport and travelling"),
	other_expense_reimbursement: __("Other expense reimbursements"),
	car_benefit: __("Car benefit"),
	house_benefit: __("House benefit"),
	tax_benefit: __("Tax benefit"),
	other_benefit: __("Other benefit"),
	lump_sum: __("Lump sum"),
	retirement_pension_annuity: __("Retirement pension or annuity"),
};

// Coverage statuses returned in rows[].months[].status
const ROE_COVERAGE = {
	"Salary Slip": { short: "SS", tone: "blue", label: __("Salary Slip") },
	"Payroll Opening": { short: "PO", tone: "teal", label: __("Payroll Opening") },
	"Multiple Sources": { short: "MS", tone: "purple", label: __("Multiple Sources") },
	"Missing Payroll": { short: "!", tone: "red", label: __("Missing Payroll") },
	"Outside Employment": { short: "–", tone: "muted", label: __("Outside Employment") },
	"Period Not Completed": { short: "·", tone: "empty", label: __("Period Not Completed") },
};

// Review Centre: corrective-action categories. An issue goes to the first category whose
// code list contains its code, else whose pattern matches "CODE SOURCE_DOCTYPE FIELD".
// Adjust here only; the rendering does not depend on specific codes.
const ROE_REVIEW_CATEGORIES = [
	{
		key: "statutory",
		label: __("Statutory filing requirements"),
		action: __("Conditions that block filing until the year closes and the return is validated."),
		codes: ["ROE_PREVIEW_ONLY", "ROE_INTERIM_COVERAGE_REVIEW", "ANNUAL_YEAR_INCOMPLETE"],
		pattern: /FILING_REQUIRE|PREVIEW_ONLY|YEAR_INCOMPLETE/,
	},
	{
		key: "employer",
		label: __("Employer configuration"),
		action: __("Complete the employer details in Mauritius Payroll Company Setup."),
		codes: [],
		pattern: /ROE_EMPLOYER_(?!GL|BANK)|EMPLOYER_|COMPANY_SETUP/,
		scope: "employer",
	},
	{
		key: "identification",
		label: __("Employee identification"),
		action: __("Complete the MRA identification type, number and names on each Employee."),
		codes: ["ROE_EMPLOYEE_ID_TYPE_REQUIRED"],
		pattern: /EMPLOYEE_ID|ID_TYPE|IDENTITY|NIC\b|SURNAME|OTHER_NAMES/,
		doctype: "Employee",
	},
	{
		key: "payment",
		label: __("Payment and remittance reconciliation"),
		action: __("Match salary payments, PAYE accounting entries and MRA remittances."),
		codes: ["ROE_EMPLOYER_GL_REVIEW", "ROE_EMPLOYER_BANK_REVIEW"],
		pattern: /PAYMENT|REMITTANCE|BANK|_GL_|ATTRIBUTION/,
	},
	{
		key: "coverage",
		label: __("Missing payroll history"),
		action: __("Record the missing months through submitted Salary Slips or a Payroll Opening."),
		codes: ["FUTURE_PAYROLL_RECORD"],
		pattern: /MISSING_PAYROLL|COVERAGE|FUTURE_PAYROLL|GAP/,
	},
	{
		key: "edf",
		label: __("EDF declarations"),
		action: __("Confirm each employee's current-year EDF, or confirm that none was filed."),
		codes: [],
		pattern: /EDF|EXEMPTION_DECLARATION/,
	},
	{
		key: "exempt",
		label: __("Exempt emoluments"),
		action: __("Provide evidence for exempt emoluments in the historical verification."),
		codes: [],
		pattern: /EXEMPT/,
	},
	{
		key: "paye",
		label: __("PAYE evidence"),
		action: __("Confirm historical and imported PAYE in the historical verification."),
		codes: [],
		pattern: /PAYE/,
	},
	{
		key: "historical",
		label: __("Historical payroll verification"),
		action: __("Complete a Historical Annual Reporting Verification for each unverified source."),
		codes: [],
		pattern: /HISTOR|SNAPSHOT|OPENING_STATUTORY|OPENING_FILING|APPROVAL/,
	},
	{
		key: "classification",
		label: __("Financial classification"),
		action: __("Classify each source into the ROE financial categories in its verification."),
		codes: [],
		pattern: /FINANCIAL|BREAKDOWN|CLASSIF|ALLOCATION|GROSS|EOY/,
	},
	{
		key: "other",
		label: __("Other issues"),
		action: __("Review the individual issues."),
		codes: [],
		pattern: null,
	},
];

const ROE_FILTERS = {
	all: __("All employees"),
	review: __("Requires review"),
	master: __("Missing master data"),
	missing: __("Missing payroll"),
	unverified: __("Unverified historical records"),
};

class MauritiusAnnualROE {
	constructor(wrapper) {
		this.wrapper = $(wrapper).addClass("roe-page");
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Return of Employees (ROE)"),
			single_column: true,
		});

		this.request_id = 0;
		this.report = null;
		this.names = Object.create(null);
		this.tab = "employees";
		this.view = this.default_view();

		this.add_styles();
		this.setup_filters();

		this.body = $("<div>").addClass("roe-root").appendTo(this.page.main);
		this.message(__("Select a company and income year, then click Load Preview."));

		this.page.set_primary_action(__("Load Preview"), () => this.load(), "refresh");
		this.page.add_inner_button(__("Company Setup"), () => this.open_company_setup());
		this.page.add_inner_button(__("Monthly Statutory Reporting"), () => frappe.set_route("mauritius-statutory-reporting"));
	}

	default_view() {
		return { search: "", filter: "all", sort: "employee", dir: 1, page: 0, cov_page: 0 };
	}

	// ------------------------------------------------------------------ filters

	current_income_year() {
		// Mauritius income year runs 1 July – 30 June and is named by the year it ends.
		const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
		return today.getMonth() >= 6 ? today.getFullYear() + 1 : today.getFullYear();
	}

	year_range(year) {
		const y = Number(year);
		if (!y) return "";
		return __("1 July {0} – 30 June {1}", [y - 1, y]);
	}

	setup_filters() {
		const invalidate = () => {
			this.request_id++;
			this.report = null;
			this.names = Object.create(null);
			this.update_range_label();
			if (this.body) this.message(__("Filters changed. Click Load Preview to refresh."));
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

		const current = this.current_income_year();
		const years = [];
		for (let y = current; y >= 2025; y--) years.push(String(y));
		this.income_year = this.page.add_field({
			label: __("Income Year (ending)"),
			fieldname: "income_year",
			fieldtype: "Select",
			options: years.join("\n"),
			default: String(current),
			reqd: 1,
			change: invalidate,
		});

		this.range_label = $('<div class="roe-range-label text-muted small"></div>').appendTo(this.page.page_form || this.page.wrapper);
		this.update_range_label();
	}

	update_range_label() {
		if (this.range_label) this.range_label.text(this.year_range(this.income_year && this.income_year.get_value()));
	}

	open_company_setup(name) {
		if (name) frappe.set_route("Form", ROE_COMPANY_SETUP_DOCTYPE, name);
		else frappe.set_route("List", ROE_COMPANY_SETUP_DOCTYPE, { company: this.company.get_value() || undefined });
	}

	// ------------------------------------------------------------------ data

	async load() {
		const company = this.company.get_value();
		const income_year = Number(this.income_year.get_value());
		if (!company || !income_year) {
			frappe.msgprint(__("Select a company and an income year."));
			return;
		}

		const request_id = ++this.request_id;
		this.report = null;
		this.names = Object.create(null);
		this.message(__("Preparing the annual ROE preview…"));

		try {
			// as_of_date is deliberately omitted: retrospective cutoffs are not supported yet.
			const response = await frappe.call({
				method: "mauritius_payroll.payroll.mra_roe_api.get_roe_preview",
				args: { company, income_year },
				freeze: true,
				freeze_message: __("Preparing annual ROE preview"),
			});
			if (request_id !== this.request_id) return;
			if (!response || !response.message) throw new Error("No preview returned");

			this.report = this.prepare(response.message);
			this.view = this.default_view();
			this.tab = "employees";
			this.render();
			this.fetch_names(request_id);
		} catch (error) {
			if (request_id === this.request_id) {
				const status = error && (error.status || (error.xhr && error.xhr.status));
				this.message(
					status === 403
						? __("You do not have permission to view the ROE preview for this company.")
						: __("Unable to prepare the ROE preview. See the error message for details, then check the filters and reporting configuration."),
					"error"
				);
			}
			console.error(error);
		}
	}

	/** Employee names are not part of the ROE API response; fetch them with normal permissions. */
	async fetch_names(request_id) {
		const ids = this.report.rows.map((r) => r.employee).filter(Boolean);
		for (let i = 0; i < ids.length; i += 500) {
			try {
				const res = await frappe.db.get_list("Employee", {
					filters: { name: ["in", ids.slice(i, i + 500)] },
					fields: ["name", "employee_name"],
					limit: 500,
				});
				if (request_id !== this.request_id) return;
				(res || []).forEach((e) => (this.names[e.name] = e.employee_name));
			} catch (e) {
				return; // names are a convenience; the page works with IDs only
			}
		}
		if (request_id !== this.request_id || !this.report) return;
		this.report.rows.forEach((r) => (r._search = this.search_text(r)));
		this.$body_tab && this.render_tab();
	}

	prepare(raw) {
		const r = Object.assign({}, raw);
		r.summary = raw.summary || {};
		r.employer = raw.employer || {};
		r.employer.values = r.employer.values || {};
		r.employer.issues = this.issues(r.employer.issues);
		r.reconciliation = raw.reconciliation || {};
		r.financial_fields = Array.isArray(raw.financial_fields) && raw.financial_fields.length
			? raw.financial_fields
			: Object.keys(ROE_FINANCIAL_LABELS);
		r.financial_category_totals = raw.financial_category_totals || {};
		r.issue_summary = raw.issue_summary || {};
		r.rows = (Array.isArray(raw.rows) ? raw.rows : []).map((row) => this.prepare_row(row));
		r.source_index = Object.create(null);
		r.rows.forEach((row) => row.sources.forEach((s) => (r.source_index[s.source_name] = s.source_type)));
		r.review = this.build_review(r);
		return r;
	}

	prepare_row(raw) {
		const row = Object.assign({}, raw);
		row.identity = raw.identity || {};
		row.identity.issues = this.issues(row.identity.issues);
		row.months = Array.isArray(raw.months) ? raw.months.slice().sort((a, b) => String(a.month).localeCompare(String(b.month))) : [];
		row.sources = Array.isArray(raw.sources) ? raw.sources : [];
		row.sources.forEach((s) => (s.issues = this.issues(s.issues)));
		row.issues = this.issues(raw.issues);
		row.coverage_summary = raw.coverage_summary || {};
		row.financial_category_totals = raw.financial_category_totals || {};
		row._search = this.search_text(row);
		return row;
	}

	issues(list) {
		return (Array.isArray(list) ? list : []).map((i) =>
			i === null || i === undefined ? { message: __("Review required"), severity: "Blocking" } : typeof i === "string" ? { message: i, severity: "Blocking" } : i
		);
	}

	search_text(row) {
		const id = row.identity || {};
		return [row.employee, this.names[row.employee], id.surname, id.other_names, id.employee_id_masked]
			.filter((x) => x !== null && x !== undefined)
			.join(" ")
			.toLowerCase();
	}

	// ------------------------------------------------------------------ review centre model

	category_of(issue, scope) {
		const code = String(issue.code || "").toUpperCase();
		for (const c of ROE_REVIEW_CATEGORIES) if (c.codes.includes(code)) return c.key;
		if (scope === "employer" && (code === "REQUIRED_FIELD" || /ROE_EMPLOYER_(?!GL|BANK)/.test(code))) return "employer";
		if (issue.source_doctype === "Employee") return "identification";
		const hay = [code, issue.source_doctype, issue.field].filter(Boolean).join(" ").toUpperCase();
		for (const c of ROE_REVIEW_CATEGORIES) if (c.pattern && c.pattern.test(hay)) return c.key;
		return "other";
	}

	/** Groups row-level and employer issues by corrective action. rows[].issues already
	 *  include identity and source issues, so sources are not counted again. */
	build_review(r) {
		const cats = new Map(ROE_REVIEW_CATEGORIES.map((c) => [c.key, { def: c, codes: new Map(), employees: new Set(), occurrences: 0, employer: 0 }]));
		const add = (issue, row) => {
			const cat = cats.get(this.category_of(issue, row ? "employee" : "employer"));
			const key = issue.code || issue.message;
			if (!cat.codes.has(key)) cat.codes.set(key, { code: issue.code, message: this.issue_text(issue), severity: issue.severity, items: [], employees: new Set() });
			const g = cat.codes.get(key);
			g.items.push({ issue, row });
			cat.occurrences++;
			if (row) {
				g.employees.add(row.employee);
				cat.employees.add(row.employee);
			} else {
				cat.employer++;
			}
		};
		r.employer.issues.forEach((i) => add(i, null));
		r.rows.forEach((row) => row.issues.forEach((i) => add(i, row)));
		return Array.from(cats.values())
			.filter((c) => c.occurrences)
			.map((c) => ({ ...c, codes: Array.from(c.codes.values()).sort((a, b) => b.items.length - a.items.length) }));
	}

	// ------------------------------------------------------------------ helpers

	el(tag, cls, text) {
		const $e = $(document.createElement(tag));
		if (cls) $e.addClass(cls);
		if (text !== undefined && text !== null) $e.text(String(text));
		return $e;
	}

	is_missing(v) {
		return v === null || v === undefined || v === "";
	}

	issue_text(i) {
		return i.message || i.code || __("Review required");
	}

	money(value) {
		const cur = (this.report && this.report.currency) || "MUR";
		return format_currency(flt(value), cur, 2);
	}

	/** An amount node. null → "Not available" (never zero). opts.unverified forces "Not verified". */
	amount(value, opts = {}) {
		if (opts.unverified || this.is_missing(value)) {
			return this.el("span", "roe-na", opts.unverified ? __("Not verified") : opts.na || __("Not available")).attr(
				"title",
				__("No value is available. This is not zero.")
			);
		}
		const $a = this.el("span", "roe-num", this.money(value));
		if (Number(value) === 0) $a.addClass("roe-zero");
		return $a;
	}

	date(value) {
		return this.is_missing(value) ? "—" : frappe.datetime.str_to_user(value);
	}

	month_label(value, long) {
		if (this.is_missing(value)) return "—";
		const d = frappe.datetime.str_to_obj(value);
		return d.toLocaleDateString(undefined, long ? { month: "long", year: "numeric" } : { month: "short", year: "2-digit" });
	}

	badge(text, tone) {
		return this.el("span", `roe-badge roe-tone-${tone || "neutral"}`, text);
	}

	slug(doctype) {
		return frappe.router && frappe.router.slug ? frappe.router.slug(doctype) : doctype.toLowerCase().replace(/ /g, "-");
	}

	link(doctype, name, label) {
		if (!doctype || !name) return this.el("span", "roe-muted", label || "—");
		return this.el("a", "roe-link", label || name)
			.attr("href", `/app/${this.slug(doctype)}/${encodeURIComponent(name)}`)
			.on("click", (e) => {
				if (e.ctrlKey || e.metaKey || e.shiftKey || e.button === 1) return;
				e.preventDefault();
				frappe.set_route("Form", doctype, name);
			});
	}

	source_doctype(source_type, source_name) {
		const t = source_type || (this.report && this.report.source_index[source_name]);
		if (t === "Salary Slip") return "Salary Slip";
		if (t === "Payroll Opening" || t === ROE_OPENING_DOCTYPE) return ROE_OPENING_DOCTYPE;
		return null;
	}

	issue_doctype(issue) {
		return issue.source_doctype || this.source_doctype(null, issue.source_name);
	}

	employee_label(row) {
		const name = this.names[row.employee];
		if (name) return name;
		const id = row.identity || {};
		return [id.other_names, id.surname].filter(Boolean).join(" ") || row.employee;
	}

	card(cls) {
		return this.el("section", `roe-card ${cls || ""}`);
	}

	heading($p, title, aside) {
		const $h = this.el("div", "roe-card-head").appendTo($p);
		this.el("h3", "roe-card-title", title).appendTo($h);
		if (aside) $h.append(aside);
		return $h;
	}

	message(text, tone) {
		this.body.empty();
		this.$body_tab = null;
		this.el("div", `roe-empty ${tone === "error" ? "roe-tone-red" : ""}`, text).appendTo(this.body);
	}

	pager($parent, total, page, on_change) {
		const pages = Math.max(1, Math.ceil(total / ROE_PAGE_SIZE));
		if (pages <= 1) return;
		const $p = this.el("div", "roe-pager").appendTo($parent);
		this.el("button", "btn btn-xs btn-default", __("Previous"))
			.attr({ type: "button", disabled: page <= 0 })
			.on("click", () => on_change(page - 1))
			.appendTo($p);
		this.el("span", "roe-muted roe-small", __("Page {0} of {1}", [page + 1, pages])).appendTo($p);
		this.el("button", "btn btn-xs btn-default", __("Next"))
			.attr({ type: "button", disabled: page >= pages - 1 })
			.on("click", () => on_change(page + 1))
			.appendTo($p);
	}

	// ------------------------------------------------------------------ render

	render() {
		const r = this.report;
		this.body.empty();
		this.render_header(r);
		if (!r.year_complete) this.render_interim(r);

		const $top = this.el("div", "roe-grid-2").appendTo(this.body);
		this.render_filing(r, $top);
		this.render_employer(r, $top);

		this.render_summary(r);
		this.render_tabs();
	}

	render_header(r) {
		const $h = this.el("div", "roe-header").appendTo(this.body);
		const $l = this.el("div").appendTo($h);
		this.el("div", "roe-eyebrow", `${r.company || ""} · ${__("Income year {0}", [r.income_year])}`).appendTo($l);
		this.el("h2", "roe-title", __("Return of Employees — {0}", [this.year_range(r.income_year)])).appendTo($l);
		this.el(
			"div",
			"roe-muted roe-small",
			__("Payroll period cutoff: {0}.", [this.date(r.as_of_date)]) +
				" " +
				(r.strict_as_of_filtering ? "" : __("Completed-period filtering applied. Actual payment dates and statutory filing amounts remain unverified."))
		).appendTo($l);

		const $b = this.el("div", "roe-header-badges").appendTo($h);
		this.badge(__("Filing: {0}", [r.filing_status || __("Blocked")]), "red").appendTo($b);
		if (r.preview_only) this.badge(__("Preview only"), "blue").appendTo($b);
		this.badge(r.year_complete ? __("Year complete") : __("Year in progress"), r.year_complete ? "neutral" : "amber").appendTo($b);
	}

	render_interim(r) {
		const $n = this.el("div", "roe-notice roe-tone-amber").appendTo(this.body);
		this.el("strong", "", __("Interim preview.")).appendTo($n);
		this.el(
			"span",
			"",
			" " +
				__("The income year ends on {0}. Financial totals exclude payroll periods ending after the cutoff. Excluded payroll sources remain visible for review.", [
					this.date(r.end_date),
				])
		).appendTo($n);
	}

	render_filing(r, $grid) {
		const s = r.summary;
		const rec = r.reconciliation;
		const $c = this.card("roe-filing roe-tone-border-red").appendTo($grid);
		this.heading($c, __("Filing status"), this.badge(__("NOT READY TO FILE"), "red"));

		const reqs = [];
		if (!r.year_complete) reqs.push(__("The income year has not ended."));
		if (r.employer.identity_complete === false) reqs.push(__("Employer details are incomplete."));
		if (Number(s.incomplete_employee_identity_count)) reqs.push(__("{0} employee identities are incomplete.", [s.incomplete_employee_identity_count]));
		if (Number(s.missing_payroll_months)) reqs.push(__("{0} payroll months are missing.", [s.missing_payroll_months]));
		if (Number(s.unverified_source_count)) reqs.push(__("{0} of {1} payroll sources need historical verification.", [s.unverified_source_count, s.source_record_count]));
		if (Number(s.cutoff_excluded_source_count)) reqs.push(__("{0} payroll sources are excluded from totals because their periods end after the cutoff.", [s.cutoff_excluded_source_count]));
                if (Number(s.unallocated_source_count)) reqs.push(__("{0} payroll sources are not yet classified into ROE categories.", [s.unallocated_source_count]));
		if (rec.gl_reconciled === false) reqs.push(__("General ledger reconciliation has not been performed."));
		if (rec.bank_reconciled === false) reqs.push(__("Bank payment reconciliation has not been performed."));
		if (rec.mra_remittance_reconciled === false) reqs.push(__("MRA remittance reconciliation has not been performed."));
		if (rec.internal_totals_reconciled === false) reqs.push(__("Internal totals do not reconcile."));

		this.el("div", "roe-muted roe-small", __("Outstanding before the ROE can be filed:")).appendTo($c);
		const $ul = this.el("ul", "roe-reqs").appendTo($c);
		(reqs.length ? reqs : [__("Filing validation is not yet available in this release.")]).forEach((t) => this.el("li", "", t).appendTo($ul));

		const $f = this.el("div", "roe-actions").appendTo($c);
		this.export_button().appendTo($f);
		this.el("span", "roe-muted roe-small", __("The production ROE export is disabled in this release.")).appendTo($f);
	}

	export_button() {
		// Permanently disabled: no click handler is attached on purpose.
		return this.el("button", "btn btn-default btn-sm", __("Download ROE CSV")).attr({
			type: "button",
			disabled: true,
			"aria-disabled": "true",
			title: __("Production ROE export is disabled"),
		});
	}

	render_employer(r, $grid) {
		const v = r.employer.values;
		const $c = this.card().appendTo($grid);
		const complete = r.employer.identity_complete;
		this.heading($c, __("Employer information"), this.badge(complete ? __("Complete") : __("Incomplete"), complete ? "green" : "red"));
		const fields = [
			["employer_name", __("Employer name")],
			["ern", __("ERN (masked)")],
			["brn", __("BRN (masked)")],
			["declarant", __("Declarant")],
			["telephone", __("Reporting telephone")],
			["mobile", __("Reporting mobile")],
			["email", __("Reporting email")],
		];
		const $g = this.el("div", "roe-fields").appendTo($c);
		fields.forEach(([key, label]) => {
			const $f = this.el("div", "roe-field").appendTo($g);
			this.el("div", "roe-field-label", label).appendTo($f);
			const val = v[key];
			if (this.is_missing(val)) this.el("div", "roe-field-value roe-missing", __("Missing")).appendTo($f);
			else this.el("div", "roe-field-value", val).appendTo($f);
		});
		const missing = fields.filter(([k]) => this.is_missing(v[k]) && k !== "brn" && k !== "telephone" && k !== "mobile").map(([, l]) => l);
		if (this.is_missing(v.telephone) && this.is_missing(v.mobile)) missing.push(__("Telephone or mobile"));
		if (missing.length) this.el("div", "roe-error roe-small", __("Missing: {0}", [missing.join(", ")])).appendTo($c);
		const $a = this.el("div", "roe-actions").appendTo($c);
		this.el("button", "btn btn-default btn-sm", __("Open Company Setup"))
			.attr("type", "button")
			.on("click", () => this.open_company_setup(r.employer.company_setup))
			.appendTo($a);
	}

	render_summary(r) {
		const s = r.summary;
		const rec = r.reconciliation;
		const has_sources = Number(s.source_record_count) > 0;
		const cards = [
			{ label: __("Employees"), value: s.employee_count, sub: __("in this preview"), tone: "neutral" },
			{
				label: __("Recorded gross payroll"),
				node: has_sources ? this.amount(s.recorded_gross) : this.amount(null, { na: __("No records") }),
				sub: __("Recorded, provisional"),
				tone: "neutral",
			},
			{
				label: __("Recorded PAYE"),
				node: has_sources ? this.amount(s.recorded_paye) : this.amount(null, { na: __("No records") }),
				sub: __("Recorded, provisional"),
				tone: "neutral",
			},
			{
				label: __("Recorded annual EDF"),
				node: Number(s.edf_known_count) ? this.amount(s.recorded_edf) : this.amount(null, { na: __("No EDF recorded") }),
				sub: __("Known for {0}, unknown for {1} employees", [s.edf_known_count || 0, s.edf_missing_count || 0]),
				tone: Number(s.edf_missing_count) ? "amber" : "neutral",
			},
			{
				label: __("Missing payroll months"),
				value: s.missing_payroll_months,
				sub: __("employee-months"),
				tone: Number(s.missing_payroll_months) ? "red" : "green",
			},
			{
				label: __("Sources requiring verification"),
				value: s.unverified_source_count,
				sub: __("of {0} payroll sources", [s.source_record_count || 0]),
				tone: Number(s.unverified_source_count) ? "red" : "green",
			},
			{
				label: __("Incomplete identities"),
				value: s.incomplete_employee_identity_count,
				sub: __("of {0} employees", [s.employee_count || 0]),
				tone: Number(s.incomplete_employee_identity_count) ? "red" : "green",
			},
			{
				label: __("Internal reconciliation"),
				value: rec.internal_totals_reconciled ? __("Consistent") : __("Differences"),
				sub: __("{0} of {1} checks passed · internal only", [rec.passed_checks || 0, rec.check_count || 0]),
				tone: rec.internal_totals_reconciled ? "green" : "red",
			},
		];
		const $g = this.el("div", "roe-summary").appendTo(this.body);
		cards.forEach((k) => {
			const $c = this.el("div", `roe-stat roe-stat-${k.tone}`).appendTo($g);
			this.el("div", "roe-stat-label", k.label).appendTo($c);
			const $v = this.el("div", "roe-stat-value").appendTo($c);
			if (k.node) $v.append(k.node);
			else $v.text(this.is_missing(k.value) ? "—" : String(k.value));
			if (k.sub) this.el("div", "roe-stat-sub", k.sub).appendTo($c);
		});
	}

	// ------------------------------------------------------------------ tabs

	render_tabs() {
		const r = this.report;
		const tabs = [
			["employees", __("Employees"), r.rows.length],
			["coverage", __("Payroll Coverage"), null],
			["review", __("Review Centre"), r.review.reduce((a, c) => a + c.occurrences, 0)],
			["reconciliation", __("Reconciliation"), null],
		];
		const $nav = this.el("div", "roe-tabs").attr("role", "tablist").appendTo(this.body);
		tabs.forEach(([key, label, count]) => {
			const $t = this.el("button", `roe-tab ${this.tab === key ? "active" : ""}`)
				.attr({ type: "button", role: "tab", "aria-selected": this.tab === key ? "true" : "false" })
				.on("click", () => {
					this.tab = key;
					$nav.find(".roe-tab").removeClass("active").attr("aria-selected", "false");
					$t.addClass("active").attr("aria-selected", "true");
					this.render_tab();
				})
				.appendTo($nav);
			this.el("span", "", label).appendTo($t);
			if (count !== null) this.el("span", "roe-tab-count", count).appendTo($t);
		});
		this.$body_tab = this.el("div", "roe-tab-body").appendTo(this.body);
		this.render_tab();
	}

	render_tab() {
		if (!this.report || !this.$body_tab) return;
		this.$body_tab.empty();
		if (this.tab === "employees") this.render_employees();
		else if (this.tab === "coverage") this.render_coverage();
		else if (this.tab === "review") this.render_review();
		else this.render_reconciliation();
	}

	// ------------------------------------------------------------------ A. Employees

	row_matches(row) {
		const v = this.view;
		const term = v.search.toLowerCase().trim();
		if (term && !row._search.includes(term)) return false;
		if (v.filter === "review") return row.status === "Review Required" || Number(row.blocking_issue_count) > 0;
		if (v.filter === "master") return row.identity.identity_complete === false;
		if (v.filter === "missing") return Number(row.coverage_summary["Missing Payroll"]) > 0;
		if (v.filter === "unverified") return Number(row.unverified_source_count) > 0;
		return true;
	}

	sort_value(row, key) {
		switch (key) {
			case "name":
				return this.employee_label(row).toLowerCase();
			case "gross":
				return this.is_missing(row.recorded_gross_subtotal) ? null : Number(row.recorded_gross_subtotal);
			case "paye":
				return this.is_missing(row.recorded_paye) ? null : Number(row.recorded_paye);
			case "edf":
				return this.is_missing(row.recorded_edf) ? null : Number(row.recorded_edf);
			case "sources":
				return Number(row.source_record_count) || 0;
			case "unverified":
				return Number(row.unverified_source_count) || 0;
			case "blocking":
				return Number(row.blocking_issue_count) || 0;
			case "status":
				return String(row.status || "");
			default:
				return String(row.employee || "");
		}
	}

	render_employees() {
		const r = this.report;
		const $c = this.card().appendTo(this.$body_tab);
		const $count = this.el("span", "roe-muted roe-small");
		this.heading($c, __("Employees"), $count);
		if (!r.rows.length) {
			this.el("div", "roe-empty-inline", __("No employees with payroll in this income year.")).appendTo($c);
			return;
		}

		const $bar = this.el("div", "roe-toolbar").appendTo($c);
		const $search = this.el("input", "form-control roe-search")
			.attr({ type: "search", placeholder: __("Search employee, name or masked ID"), autocomplete: "off", "aria-label": __("Search employees") })
			.val(this.view.search)
			.appendTo($bar);
		const $filter = this.el("select", "form-control roe-select").attr("aria-label", __("Filter employees")).appendTo($bar);
		Object.entries(ROE_FILTERS).forEach(([k, v]) => this.el("option", "", v).attr("value", k).appendTo($filter));
		$filter.val(this.view.filter);

		const $wrap = this.el("div", "roe-table-wrap").appendTo($c);
		const $table = this.el("table", "roe-table").appendTo($wrap);
		const $thead = this.el("thead").appendTo($table);
		const $tbody = this.el("tbody").appendTo($table);
		const $foot = this.el("div").appendTo($c);
		this.el("div", "roe-muted roe-small roe-legend", __("Amounts are recorded payroll values, not verified filing amounts. “Not available” is never zero.")).appendTo($c);

		const cols = [
			["employee", __("Employee"), ""],
			["name", __("Name"), ""],
			[null, __("MRA ID"), ""],
			["gross", __("Recorded gross"), "roe-num"],
			["paye", __("Recorded PAYE"), "roe-num"],
			["edf", __("Recorded EDF"), "roe-num"],
			["sources", __("Sources"), "roe-num"],
			["unverified", __("Unverified"), "roe-num"],
			["blocking", __("Blocking"), "roe-num"],
			["status", __("Status"), ""],
			[null, "", ""],
		];

		const draw = () => {
			$thead.empty();
			const $hr = this.el("tr").appendTo($thead);
			cols.forEach(([key, label, cls]) => {
				const $th = this.el("th", cls, label).appendTo($hr);
				if (!key) return;
				const active = this.view.sort === key;
				$th.addClass("roe-sortable")
					.attr({ tabindex: 0, "aria-sort": active ? (this.view.dir > 0 ? "ascending" : "descending") : "none" })
					.on("click keydown", (e) => {
						if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
						e.preventDefault();
						this.view.dir = this.view.sort === key ? -this.view.dir : 1;
						this.view.sort = key;
						draw();
					});
				if (active) this.el("span", "roe-sort", this.view.dir > 0 ? " ▲" : " ▼").appendTo($th);
			});

			const rows = r.rows.filter((row) => this.row_matches(row));
			const key = this.view.sort;
			const dir = this.view.dir;
			rows.sort((a, b) => {
				const x = this.sort_value(a, key);
				const y = this.sort_value(b, key);
				if (x === null && y === null) return 0;
				if (x === null) return 1; // unknown values always last
				if (y === null) return -1;
				return (x > y ? 1 : x < y ? -1 : 0) * dir;
			});
			const pages = Math.max(1, Math.ceil(rows.length / ROE_PAGE_SIZE));
			this.view.page = Math.min(this.view.page, pages - 1);
			const start = this.view.page * ROE_PAGE_SIZE;
			$count.text(__("{0} of {1} employees", [rows.length, r.rows.length]));

			$tbody.empty();
			if (!rows.length) {
				this.el("td", "roe-empty-inline", __("No employees match the current search or filter."))
					.attr("colspan", cols.length)
					.appendTo(this.el("tr").appendTo($tbody));
			}
			rows.slice(start, start + ROE_PAGE_SIZE).forEach((row) => {
				const blocking = Number(row.blocking_issue_count) || 0;
				const $tr = this.el("tr", blocking ? "roe-row-review" : "").appendTo($tbody);
				this.link("Employee", row.employee, row.employee).appendTo(this.el("td", "roe-nowrap").appendTo($tr));
				this.el("td", "", this.employee_label(row)).appendTo($tr);
				const masked = row.identity.employee_id_masked;
				this.el("td", "roe-mono").append(this.is_missing(masked) ? this.el("span", "roe-error", __("Missing")) : this.el("span", "", masked)).appendTo($tr);
				const no_src = !Number(row.source_record_count);
				this.el("td", "roe-num").append(no_src ? this.amount(null, { na: __("No records") }) : this.amount(row.recorded_gross_subtotal)).appendTo($tr);
				this.el("td", "roe-num").append(no_src ? this.amount(null, { na: __("No records") }) : this.amount(row.recorded_paye)).appendTo($tr);
				this.el("td", "roe-num").append(this.amount(row.recorded_edf, { na: row.edf_status || __("Not available") })).appendTo($tr);
				this.el("td", "roe-num", row.source_record_count ?? "—").appendTo($tr);
				this.el("td", `roe-num ${Number(row.unverified_source_count) ? "roe-text-red" : ""}`, row.unverified_source_count ?? "—").appendTo($tr);
				this.el("td", `roe-num ${blocking ? "roe-text-red" : ""}`, blocking).appendTo($tr);
				this.badge(row.status || "—", row.status === "Review Required" ? "red" : "amber").appendTo(this.el("td").appendTo($tr));
				this.el("button", "btn btn-xs btn-default", __("View details"))
					.attr("type", "button")
					.on("click", () => this.show_employee(row))
					.appendTo(this.el("td").appendTo($tr));
			});

			$foot.empty();
			this.pager($foot, rows.length, this.view.page, (p) => {
				this.view.page = p;
				draw();
			});
		};

		$search.on(
			"input",
			frappe.utils.debounce(() => {
				if (!this.report) return;
				this.view.search = String($search.val() || "");
				this.view.page = 0;
				draw();
			}, 200)
		);
		$filter.on("change", () => {
			this.view.filter = String($filter.val() || "all");
			this.view.page = 0;
			draw();
		});
		draw();
	}

	// ------------------------------------------------------------------ employee detail

	show_employee(row) {
		const r = this.report;
		if (!r) return;
		const d = new frappe.ui.Dialog({
			title: __("{0} — {1}", [row.employee, this.employee_label(row)]),
			size: "extra-large",
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});
		const $b = $(d.fields_dict.body.wrapper).addClass("roe-root roe-dialog");

		// identity
		const id = row.identity;
		const $id = this.card().appendTo($b);
		this.heading($id, __("Employee identity"), this.badge(id.identity_complete ? __("Complete") : __("Incomplete"), id.identity_complete ? "green" : "red"));
		const $f = this.el("div", "roe-fields roe-fields-4").appendTo($id);
		[
			[__("Employee"), row.employee],
			[__("Name"), this.employee_label(row)],
			[__("Surname (return)"), id.surname],
			[__("Other names (return)"), id.other_names],
			[__("MRA ID (masked)"), id.employee_id_masked],
			[__("Identification type"), id.id_type],
		].forEach(([label, value]) => {
			const $x = this.el("div", "roe-field").appendTo($f);
			this.el("div", "roe-field-label", label).appendTo($x);
			if (this.is_missing(value)) this.el("div", "roe-field-value roe-missing", __("Missing")).appendTo($x);
			else this.el("div", "roe-field-value", value).appendTo($x);
		});
		if (id.issues.length) {
			const $ul = this.el("ul", "roe-reqs").appendTo($id);
			id.issues.forEach((i) => {
				const $li = this.el("li", "roe-error", this.issue_text(i)).appendTo($ul);
				if (i.source_field) this.el("span", "roe-muted roe-mono roe-small", ` (${i.source_field})`).appendTo($li);
			});
		}
		const $ia = this.el("div", "roe-actions").appendTo($id);
		this.link("Employee", row.employee, __("Open Employee")).addClass("btn btn-default btn-sm").appendTo($ia);

		// financial breakdown
		const $fin = this.card().appendTo($b);
		this.heading($fin, __("Annual financial breakdown"));
		this.el(
			"p",
			"roe-muted roe-small",
			__("Recorded gross for the year: {0}. Classified subtotal: {1}. A classified subtotal only covers sources already classified; a complete source total exists only when no source is missing; a verified annual total exists only after verification.", [
				this.is_missing(row.recorded_gross_subtotal) ? __("not available") : this.money(row.recorded_gross_subtotal),
				Number(row.allocated_source_count) ? this.money(row.classified_subtotal) : __("not verified"),
			])
		).appendTo($fin);
		const $t = this.el("table", "roe-table").appendTo(this.el("div", "roe-table-wrap").appendTo($fin));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[
			["#", ""],
			[__("ROE category"), ""],
			[__("Known subtotal"), "roe-num"],
			[__("Known"), "roe-num"],
			[__("Missing"), "roe-num"],
			[__("Complete source total"), "roe-num"],
			[__("Verified annual total"), "roe-num"],
		].forEach(([x, cls]) => this.el("th", cls, x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const fin_row = (n, label, t, subtotal_key, note) => {
			t = t || {};
			const known = Number(t.known_records) || 0;
			const $tr = this.el("tr", Number(t.missing_records) ? "roe-row-review" : "").appendTo($tb);
			this.el("td", "roe-muted", n).appendTo($tr);
			const $l = this.el("td", "", label).appendTo($tr);
			if (note) this.el("div", "roe-muted roe-small", note).appendTo($l);
			this.el("td", "roe-num").append(known ? this.amount(t[subtotal_key]) : this.amount(null, { unverified: true })).appendTo($tr);
			this.el("td", "roe-num", t.known_records ?? "—").appendTo($tr);
			this.el("td", `roe-num ${Number(t.missing_records) ? "roe-text-red" : ""}`, t.missing_records ?? "—").appendTo($tr);
			this.el("td", "roe-num").append(this.amount(t.complete_source_total, { na: __("Incomplete") })).appendTo($tr);
			this.el("td", "roe-num").append(this.amount(t.verified_annual_total, { unverified: this.is_missing(t.verified_annual_total) })).appendTo($tr);
		};
		r.financial_fields.forEach((f, i) => fin_row(i + 1, ROE_FINANCIAL_LABELS[f] || f, row.financial_category_totals[f], "classified_subtotal"));
		const n = r.financial_fields.length;
		fin_row(n + 1, __("Exempt emoluments"), row.reviewed_exemption_totals, "known_subtotal");

		// EDF and PAYE: recorded values plus verification status
		const $edf = this.el("tr").appendTo($tb);
		this.el("td", "roe-muted", n + 2).appendTo($edf);
		const $el = this.el("td", "", __("EDF deductions")).appendTo($edf);
		const $es = this.el("div", "roe-muted roe-small", row.edf_status || "").appendTo($el);
		if (row.edf_declaration) $es.append(" · ").append(this.link(ROE_EDF_DOCTYPE, row.edf_declaration, row.edf_declaration));
		this.el("td", "roe-num").append(this.amount(row.recorded_edf, { na: __("Not recorded") })).append(this.el("div", "roe-muted roe-small", __("recorded"))).appendTo($edf);
		this.el("td", "roe-num", "—").appendTo($edf);
		this.el("td", "roe-num", "—").appendTo($edf);
		this.el("td", "roe-num", "—").appendTo($edf);
		this.el("td", "roe-num").append(this.amount(row.verified_annual_edf, { unverified: this.is_missing(row.verified_annual_edf) })).appendTo($edf);

		fin_row(n + 3, __("PAYE"), row.historical_paye_totals, "known_subtotal", __("Recorded PAYE: {0} (provisional)", [this.is_missing(row.recorded_paye) ? __("not available") : this.money(row.recorded_paye)]));
		const $last = $tb.children().last();
		$last.children().last().empty().append(this.amount(row.verified_annual_paye, { unverified: this.is_missing(row.verified_annual_paye) }));

		// sources
		const $src = this.card().appendTo($b);
		this.heading($src, __("Payroll sources"), this.el("span", "roe-muted roe-small", __("{0} sources · {1} unverified", [row.sources.length, row.unverified_source_count || 0])));
		if (!row.sources.length) {
			this.el("div", "roe-empty-inline", __("No payroll sources for this employee.")).appendTo($src);
		} else {
			const $st = this.el("table", "roe-table").appendTo(this.el("div", "roe-table-wrap").appendTo($src));
			const $sh = this.el("tr").appendTo(this.el("thead").appendTo($st));
			[__("Month"), __("Source"), __("Document"), __("Evidence"), __("Verification"), __("Allocation"), [__("Classified"), "roe-num"], __("Issues"), ""].forEach((x) =>
				Array.isArray(x) ? this.el("th", x[1], x[0]).appendTo($sh) : this.el("th", "", x).appendTo($sh)
			);
			const $sb = this.el("tbody").appendTo($st);
			row.sources
				.slice()
				.sort((a, b) => String(a.payroll_month).localeCompare(String(b.payroll_month)))
				.forEach((s) => this.source_row(row, s).appendTo($sb));
		}

		// all row issues, grouped by code, collapsed
		const $iss = this.el("details", "roe-card roe-technical").appendTo($b);
		this.el("summary", "roe-card-title", __("All reporting issues for this employee ({0})", [row.issues.length])).appendTo($iss);
		const groups = new Map();
		row.issues.forEach((i) => {
			const k = i.code || i.message;
			if (!groups.has(k)) groups.set(k, []);
			groups.get(k).push(i);
		});
		const $il = this.el("div", "roe-technical-body").appendTo($iss);
		groups.forEach((items) => {
			const $g = this.el("div", "roe-issue-line").appendTo($il);
			this.el("strong", "", this.issue_text(items[0])).appendTo($g);
			this.el("div", "roe-muted roe-small roe-mono", [items[0].code, items[0].severity, __("{0} occurrence(s)", [items.length])].filter(Boolean).join(" · ")).appendTo($g);
			const months = items.filter((i) => i.month || i.source_name);
			if (months.length) {
				const $m = this.el("div", "roe-chips").appendTo($g);
				months.forEach((i) => {
					const $chip = this.el("span", "roe-chip").appendTo($m);
					if (i.month) this.el("span", "", this.month_label(i.month)).appendTo($chip);
					if (i.source_name) $chip.append(" ").append(this.link(this.issue_doctype(i), i.source_name, i.source_name));
				});
			}
		});

		d.show();
	}

	source_row(row, s) {
		const $tr = this.el("tr", s.evidence_available ? "" : "roe-row-review");
		this.el("td", "roe-nowrap", this.month_label(s.payroll_month, true)).appendTo($tr);
		this.el("td", "", s.source_type === ROE_OPENING_DOCTYPE ? __("Payroll Opening") : s.source_type).appendTo($tr);
		const $doc = this.el("td", "roe-nowrap").appendTo($tr);
		this.link(this.source_doctype(s.source_type, s.source_name), s.source_name, s.source_name).appendTo($doc);
		if (s.source_detail) this.el("div", "roe-muted roe-small roe-mono", __("Row {0}", [s.source_detail])).appendTo($doc);
		this.badge(s.evidence_type || (s.evidence_available ? __("Available") : __("Unverified")), s.evidence_available ? "green" : "amber").appendTo(this.el("td").appendTo($tr));
		const $v = this.el("td").appendTo($tr);
		if (s.verification_document) this.link(ROE_VERIFICATION_DOCTYPE, s.verification_document, s.verification_document).appendTo($v);
		else this.el("span", "roe-muted", __("None")).appendTo($v);
		this.badge(s.allocation_complete ? __("Classified") : __("Not classified"), s.allocation_complete ? "green" : "amber").appendTo(this.el("td").appendTo($tr));
		this.el("td", "roe-num").append(this.amount(s.classified_total, { unverified: this.is_missing(s.classified_total) })).appendTo($tr);
		const $i = this.el("td").appendTo($tr);
		if (s.issues.length) {
			const $det = this.el("details", "roe-inline-details").appendTo($i);
			this.el("summary", "roe-text-red", __("{0} issue(s)", [s.issues.length])).appendTo($det);
			s.issues.forEach((x) => this.el("div", "roe-small", this.issue_text(x)).appendTo($det));
		} else {
			this.el("span", "roe-muted", "—").appendTo($i);
		}
		const $a = this.el("td", "roe-nowrap").appendTo($tr);
		this.verification_action(row, s).appendTo($a);
		return $tr;
	}

	/** Opens the existing verification, an existing draft for the same source, or a new
	 *  unsaved draft with the source pre-filled. Never saves or submits anything. */
	verification_action(row, s) {
		if (s.verification_document) {
			return this.link(ROE_VERIFICATION_DOCTYPE, s.verification_document, __("Open verification")).addClass("btn btn-xs btn-default");
		}
		if (s.evidence_available) return this.el("span", "roe-muted", "—");
		const is_slip = s.source_type === "Salary Slip";
		const is_opening = s.source_type === ROE_OPENING_DOCTYPE || s.source_type === "Payroll Opening";
		if (!is_slip && !is_opening) return this.el("span", "roe-muted", "—");
		if (!frappe.model.can_create(ROE_VERIFICATION_DOCTYPE) && !frappe.model.can_read(ROE_VERIFICATION_DOCTYPE)) {
			return this.el("span", "roe-muted roe-small", __("No permission"));
		}
		return this.el("button", "btn btn-xs btn-primary", __("Verify"))
			.attr({ type: "button", title: __("Open or start a Historical Annual Reporting Verification for this source") })
			.on("click", () => this.open_verification(s, is_slip));
	}

	async open_verification(s, is_slip) {
		const link_field = is_slip ? "salary_slip" : "payroll_opening";
		try {
			const existing = await frappe.db.get_list(ROE_VERIFICATION_DOCTYPE, {
				filters: { [link_field]: s.source_name, payroll_month: s.payroll_month, docstatus: ["<", 2] },
				fields: ["name"],
				order_by: "modified desc",
				limit: 1,
			});
			if (existing && existing.length) {
				frappe.set_route("Form", ROE_VERIFICATION_DOCTYPE, existing[0].name);
				return;
			}
		} catch (e) {
			// fall through: lookup is a convenience; the form's own validation prevents duplicates
		}
		if (!frappe.model.can_create(ROE_VERIFICATION_DOCTYPE)) {
			frappe.msgprint(__("You do not have permission to create a {0}.", [__(ROE_VERIFICATION_DOCTYPE)]));
			return;
		}
		// Only source fields are pre-filled. Company, employee, income year, opening_detail and the
		// recorded amounts are read-only and are expected to be resolved by the DocType itself.
		frappe.new_doc(ROE_VERIFICATION_DOCTYPE, {
			source_type: is_slip ? "Salary Slip" : "Payroll Opening",
			[link_field]: s.source_name,
			payroll_month: s.payroll_month,
		});
	}

	// ------------------------------------------------------------------ B. Coverage

	render_coverage() {
		const r = this.report;
		const $c = this.card().appendTo(this.$body_tab);
		this.heading($c, __("Payroll coverage — July to June"), this.el("span", "roe-muted roe-small", this.year_range(r.income_year)));
            this.el("div", "roe-muted roe-small", __("EX = one or more sources in this month are excluded from financial totals by the reporting cutoff.")).appendTo($c);
		this.el(
			"p",
			"roe-muted roe-small",
			__("A month shows which payroll source exists. A source being present does not mean it is verified for annual filing: the dot shows verification. Click a month with a source for details.")
		).appendTo($c);

		const $legend = this.el("div", "roe-legend-row").appendTo($c);
		Object.entries(ROE_COVERAGE).forEach(([status, m]) => {
			const $l = this.el("span", "roe-legend-item").appendTo($legend);
			this.el("span", `roe-cell roe-cov-${m.tone}`, m.short).attr("aria-hidden", "true").appendTo($l);
			this.el("span", "", m.label).appendTo($l);
			const n = (r.summary.coverage_summary || {})[status];
			if (n !== undefined) this.el("span", "roe-muted", `(${n})`).appendTo($l);
		});
		const $lv = this.el("span", "roe-legend-item").appendTo($legend);
		this.el("span", "roe-dot roe-dot-ok").appendTo($lv);
		this.el("span", "", __("Evidence verified")).appendTo($lv);
		const $lu = this.el("span", "roe-legend-item").appendTo($legend);
		this.el("span", "roe-dot roe-dot-no").appendTo($lu);
		this.el("span", "", __("Not verified")).appendTo($lu);

		if (!r.rows.length) {
			this.el("div", "roe-empty-inline", __("No employees with payroll in this income year.")).appendTo($c);
			return;
		}

		// month axis from the income-year start date, falling back to the first row's months
		const start = frappe.datetime.str_to_obj(r.start_date || (r.rows[0].months[0] || {}).month);
		const axis = [];
		for (let i = 0; i < 12; i++) {
			const d = new Date(start.getFullYear(), start.getMonth() + i, 1);
			axis.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`);
		}

		const $wrap = this.el("div", "roe-table-wrap").appendTo($c);
		const $t = this.el("table", "roe-table roe-matrix").appendTo($wrap);
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		this.el("th", "", __("Employee")).appendTo($h);
		axis.forEach((m) => this.el("th", "roe-center", this.month_label(m)).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const $foot = this.el("div").appendTo($c);

		const draw = () => {
			$tb.empty();
			const start_i = this.view.cov_page * ROE_PAGE_SIZE;
			r.rows.slice(start_i, start_i + ROE_PAGE_SIZE).forEach((row) => {
				const $tr = this.el("tr").appendTo($tb);
				const $n = this.el("td", "roe-nowrap").appendTo($tr);
				this.el("div", "", this.employee_label(row)).appendTo($n);
				this.el("div", "roe-muted roe-small", row.employee).appendTo($n);
				const by_month = Object.create(null);
				row.months.forEach((m) => (by_month[String(m.month).slice(0, 10)] = m));
				axis.forEach((month) => {
					const m = by_month[month];
					const $td = this.el("td", "roe-center").appendTo($tr);
					if (!m) {
						this.el("span", "roe-muted", "—").attr("title", __("No coverage information")).appendTo($td);
						return;
					}
					const meta = ROE_COVERAGE[m.status] || { short: "?", tone: "muted", label: m.status };
					const srcs = row.sources.filter((s) => String(s.payroll_month).slice(0, 10) === month);
					const has = (m.sources || []).length > 0 || srcs.length > 0;
					const verified = srcs.length > 0 && srcs.every((s) => s.evidence_available);
					const $cell = this.el(has ? "button" : "span", `roe-cell roe-cov-${meta.tone}`, meta.short)
						.attr({ title: `${this.month_label(month, true)}: ${meta.label}${has ? " · " + (verified ? __("evidence verified") : __("not verified")) : ""}` })
						.appendTo($td);
					if (has) {
						$cell.attr({ type: "button", "aria-label": `${this.employee_label(row)}, ${this.month_label(month, true)}: ${meta.label}` });
						this.el("span", `roe-dot ${verified ? "roe-dot-ok" : "roe-dot-no"}`).appendTo($cell);
						if ((m.sources || []).some((source) => source.included_in_totals === false)) {
                                                this.el("span", "roe-small roe-tone-amber", " EX")
                                                        .attr("title", __("Source excluded from financial totals by reporting cutoff"))
                                                        .appendTo($cell);
                                        }
                                        $cell.on("click", () => this.show_month(row, m, srcs));
					}
				});
			});
			$foot.empty();
			this.pager($foot, r.rows.length, this.view.cov_page, (p) => {
				this.view.cov_page = p;
				draw();
			});
		};
		draw();
	}

	show_month(row, m, srcs) {
		const d = new frappe.ui.Dialog({
			title: __("{0} — {1}", [this.employee_label(row), this.month_label(m.month, true)]),
			size: "large",
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});
		const $b = $(d.fields_dict.body.wrapper).addClass("roe-root roe-dialog");
		const meta = ROE_COVERAGE[m.status] || { tone: "neutral", label: m.status };
		this.badge(meta.label, meta.tone === "red" ? "red" : "neutral").appendTo($b);

		// coverage sources (as listed for the month)
		const $l = this.el("div", "roe-month-sources").appendTo($b);
		(m.sources || []).forEach((src) => {
			const $s = this.el("div", "roe-issue-line").appendTo($l);
			this.link(this.source_doctype(src.source_type, src.source_name), src.source_name, `${src.source_type}: ${src.source_name}`).appendTo($s);
			if (src.source_row) this.el("div", "roe-muted roe-small roe-mono", __("Row {0}", [src.source_row])).appendTo($s);
			if (src.history_verified !== undefined) {
				this.el(
					"div",
					"roe-small",
					src.history_verified
						? __("Opening history verified (statutory history only — not annual ROE evidence).")
						: __("Opening history not verified.")
				).appendTo($s);
			}
		});

		if (srcs.length) {
			this.el("h4", "roe-dialog-title", __("Annual reporting evidence")).appendTo($b);
			const $t = this.el("table", "roe-table").appendTo(this.el("div", "roe-table-wrap").appendTo($b));
			const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
			[__("Month"), __("Source"), __("Document"), __("Evidence"), __("Verification"), __("Allocation"), [__("Classified"), "roe-num"], __("Issues"), ""].forEach((x) =>
				Array.isArray(x) ? this.el("th", x[1], x[0]).appendTo($h) : this.el("th", "", x).appendTo($h)
			);
			const $tb = this.el("tbody").appendTo($t);
			srcs.forEach((s) => this.source_row(row, s).appendTo($tb));
		}
		d.show();
	}

	// ------------------------------------------------------------------ C. Review Centre

	render_review() {
		const r = this.report;
		const is = r.issue_summary || {};
		const $c = this.card().appendTo(this.$body_tab);
		this.heading(
			$c,
			__("Review Centre"),
			this.el("span", "roe-muted roe-small", __("{0} issue occurrences · {1} distinct issues · {2} employees with blocking issues", [
				is.issue_occurrence_count ?? "—",
				is.distinct_issue_count ?? "—",
				is.employees_with_blocking_issues ?? "—",
			]))
		);
		this.el("p", "roe-muted roe-small", __("Issues are grouped by the action that resolves them. Nothing here resolves or dismisses an issue; fix the source record and reload the preview.")).appendTo($c);

		if (!r.review.length) {
			this.el("div", "roe-empty-inline", __("No reporting issues were returned.")).appendTo($c);
			return;
		}

		r.review.forEach((cat) => {
			const tone = cat.def.key === "other" ? "neutral" : ["identification", "employer", "coverage", "statutory"].includes(cat.def.key) ? "red" : "amber";
			const $d = this.el("details", `roe-category roe-cat-${tone}`).appendTo($c);
			const $s = this.el("summary", "roe-category-summary").appendTo($d);
			const $t = this.el("div", "roe-category-text").appendTo($s);
			this.el("div", "roe-category-title", cat.def.label).appendTo($t);
			this.el("div", "roe-muted roe-small", cat.def.action).appendTo($t);
			const $n = this.el("div", "roe-category-counts").appendTo($s);
			if (cat.employees.size) this.badge(__("{0} employee(s)", [cat.employees.size]), tone).appendTo($n);
			if (cat.employer) this.badge(__("Employer"), tone).appendTo($n);
			this.el("span", "roe-muted roe-small", __("{0} occurrence(s) · {1} issue type(s)", [cat.occurrences, cat.codes.length])).appendTo($n);

			const $body = this.el("div", "roe-category-body").appendTo($d);
			let rendered = false;
			$d.on("toggle", () => {
				if (!$d.prop("open") || rendered) return;
				rendered = true;
				cat.codes.forEach((g) => this.review_group(g).appendTo($body));
				if (cat.def.key === "employer") {
					this.el("button", "btn btn-xs btn-default", __("Open Company Setup"))
						.attr("type", "button")
						.on("click", () => this.open_company_setup(r.employer.company_setup))
						.appendTo($body);
				}
			});
		});
	}

	review_group(g) {
		const $g = this.el("details", "roe-issue-group");
		const $s = this.el("summary", "roe-issue-group-head").appendTo($g);
		this.el("strong", "", g.message).appendTo($s);
		this.el(
			"div",
			"roe-muted roe-small roe-mono",
			[g.code, g.severity, __("{0} occurrence(s)", [g.items.length]), g.employees.size ? __("{0} employee(s)", [g.employees.size]) : __("employer")].filter(Boolean).join(" · ")
		).appendTo($s);

		const $list = this.el("div", "roe-record-list").appendTo($g);
		let shown = false;
		$g.on("toggle", () => {
			if (!$g.prop("open") || shown) return;
			shown = true;
			const by_emp = new Map();
			g.items.forEach(({ issue, row }) => {
				const k = row ? row.employee : "__employer__";
				if (!by_emp.has(k)) by_emp.set(k, { row, issues: [] });
				by_emp.get(k).issues.push(issue);
			});
			by_emp.forEach(({ row, issues }) => {
				const $rec = this.el("div", "roe-record").appendTo($list);
				if (row) {
					this.link("Employee", row.employee, `${row.employee} · ${this.employee_label(row)}`).appendTo($rec);
					this.el("button", "btn btn-xs btn-default", __("View details"))
						.attr("type", "button")
						.on("click", () => this.show_employee(row))
						.appendTo($rec);
				} else {
					this.el("span", "", __("Employer")).appendTo($rec);
				}
				const $chips = this.el("div", "roe-chips").appendTo($rec);
				issues.forEach((i) => {
					if (!i.month && !i.source_name && !i.source_field) return;
					const $chip = this.el("span", "roe-chip").appendTo($chips);
					if (i.month) this.el("span", "", this.month_label(i.month)).appendTo($chip);
					if (i.source_name) $chip.append(" ").append(this.link(this.issue_doctype(i), i.source_name, i.source_name));
					if (i.source_field) this.el("span", "roe-muted roe-mono", ` ${i.source_field}`).appendTo($chip);
				});
			});
		});
		return $g;
	}

	// ------------------------------------------------------------------ D. Reconciliation

	render_reconciliation() {
		const r = this.report;
		const s = r.summary;
		const rec = r.reconciliation;
		const has_sources = Number(s.source_record_count) > 0;

		const $c = this.card().appendTo(this.$body_tab);
		this.heading($c, __("Recorded payroll totals"), this.badge(__("Recorded, provisional"), "amber"));
		const $g = this.el("div", "roe-kv").appendTo($c);
		const kv = (label, node, note) => {
			const $r = this.el("div", "roe-kv-row").appendTo($g);
			const $l = this.el("div", "roe-kv-label", label).appendTo($r);
			if (note) this.el("div", "roe-muted roe-small", note).appendTo($l);
			this.el("div", "roe-kv-value").append(node).appendTo($r);
		};
		const rec_amount = (v) => (has_sources ? this.amount(v) : this.amount(null, { na: __("No records") }));
		kv(__("Recorded gross payroll"), rec_amount(s.recorded_gross));
		kv(__("Total recorded PAYE"), rec_amount(s.recorded_paye), __("All payroll sources, as reported by the preview"));
		kv(__("Recorded PAYE from Payroll Opening"), rec_amount(s.opening_paye));
		kv(
			__("Recorded PAYE from Salary Slips"),
			rec_amount(s.salary_slip_paye),
			__("Recorded PAYE from included Salary Slips, as reported by the backend.")
		);
		kv(__("Recorded annual EDF"), Number(s.edf_known_count) ? this.amount(s.recorded_edf) : this.amount(null, { na: __("No EDF recorded") }), __("Known for {0}, unknown for {1} employees", [s.edf_known_count || 0, s.edf_missing_count || 0]));
		kv(__("Verified annual total"), this.amount(s.verified_annual_total, { unverified: this.is_missing(s.verified_annual_total) }));
		kv(__("Verified annual PAYE"), this.amount(s.verified_annual_paye, { unverified: this.is_missing(s.verified_annual_paye) }));

		const $st = this.card().appendTo(this.$body_tab);
		this.heading($st, __("Reconciliation status"));
		this.el(
			"p",
			"roe-muted roe-small",
			__("Internal reconciliation only confirms that the preview's own totals agree with each other. It does not verify that salaries were paid, that PAYE was posted to the ledger, or that PAYE was remitted to the MRA.")
		).appendTo($st);
		const $t = this.el("table", "roe-table").appendTo(this.el("div", "roe-table-wrap").appendTo($st));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[__("Check"), __("Status"), __("Detail")].forEach((x) => this.el("th", "", x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const status_row = (label, ok, detail) => {
			const $tr = this.el("tr").appendTo($tb);
			this.el("td", "", label).appendTo($tr);
			const tone = ok === true ? "green" : ok === false ? "red" : "neutral";
			const text = ok === true ? __("Reconciled") : ok === false ? __("Not reconciled") : __("Not reported");
			this.badge(text, tone).appendTo(this.el("td").appendTo($tr));
			this.el("td", "roe-muted roe-small", detail || "").appendTo($tr);
		};
		status_row(__("Internal financial reconciliation"), rec.internal_totals_reconciled, __("{0} of {1} checks passed, {2} failed", [rec.passed_checks ?? "—", rec.check_count ?? "—", rec.failed_checks ?? "—"]));
		status_row(__("General ledger (PAYE accounting entries)"), rec.gl_reconciled, rec.gl_reconciled === false ? __("Not performed by the preview") : "");
		status_row(__("Bank payments (actual salary payments)"), rec.bank_reconciled, rec.bank_reconciled === false ? __("Not performed by the preview") : "");
		status_row(__("MRA remittance (PAYE paid to MRA)"), rec.mra_remittance_reconciled, rec.mra_remittance_reconciled === false ? __("Not performed by the preview") : "");

		// company-level financial categories
		const $fc = this.card().appendTo(this.$body_tab);
		this.heading($fc, __("ROE financial categories — employer totals"));
		const $ft = this.el("table", "roe-table").appendTo(this.el("div", "roe-table-wrap").appendTo($fc));
		const $fh = this.el("tr").appendTo(this.el("thead").appendTo($ft));
		[[__("Category"), ""], [__("Classified subtotal"), "roe-num"], [__("Known sources"), "roe-num"], [__("Missing sources"), "roe-num"], [__("Complete source total"), "roe-num"], [__("Verified annual total"), "roe-num"]].forEach(([x, cls]) =>
			this.el("th", cls, x).appendTo($fh)
		);
		const $fb = this.el("tbody").appendTo($ft);
		r.financial_fields.forEach((f) => {
			const t = r.financial_category_totals[f] || {};
			const $tr = this.el("tr", Number(t.missing_records) ? "roe-row-review" : "").appendTo($fb);
			this.el("td", "", ROE_FINANCIAL_LABELS[f] || f).appendTo($tr);
			this.el("td", "roe-num").append(Number(t.known_records) ? this.amount(t.classified_subtotal) : this.amount(null, { unverified: true })).appendTo($tr);
			this.el("td", "roe-num", t.known_records ?? "—").appendTo($tr);
			this.el("td", `roe-num ${Number(t.missing_records) ? "roe-text-red" : ""}`, t.missing_records ?? "—").appendTo($tr);
			this.el("td", "roe-num").append(this.amount(t.complete_source_total, { na: __("Incomplete") })).appendTo($tr);
			this.el("td", "roe-num").append(this.amount(t.verified_annual_total, { unverified: this.is_missing(t.verified_annual_total) })).appendTo($tr);
		});

		// employer issues
		const $ei = this.card().appendTo(this.$body_tab);
		this.heading($ei, __("Employer reporting issues"), this.el("span", "roe-muted roe-small", r.employer.issues.length));
		if (!r.employer.issues.length) this.el("div", "roe-empty-inline", __("None.")).appendTo($ei);
		r.employer.issues.forEach((i) => {
			const $l = this.el("div", "roe-issue-line").appendTo($ei);
			this.el("strong", "", this.issue_text(i)).appendTo($l);
			this.el("div", "roe-muted roe-small roe-mono", [i.code, i.severity, i.field].filter(Boolean).join(" · ")).appendTo($l);
		});
	}

	// ------------------------------------------------------------------ styles

	add_styles() {
		if (document.getElementById("roe-page-styles")) return;
		const css = `
.roe-page .container { max-width: 100% !important; width: 100% !important; }
.roe-page .roe-range-label { align-self: center; padding: 0 8px; white-space: nowrap; }
.roe-root {
	--roe-gap: 16px; --roe-radius: 10px;
	--roe-red: #b91c1c; --roe-red-bg: #fef2f2; --roe-red-bd: #fecaca;
	--roe-amber: #92400e; --roe-amber-bg: #fffbeb; --roe-amber-bd: #fde68a;
	--roe-green: #166534; --roe-green-bg: #f0fdf4; --roe-green-bd: #bbf7d0;
	--roe-blue: #1e40af; --roe-blue-bg: #eff6ff; --roe-blue-bd: #bfdbfe;
	--roe-teal: #115e59; --roe-teal-bg: #f0fdfa; --roe-teal-bd: #99f6e4;
	--roe-purple: #6b21a8; --roe-purple-bg: #faf5ff; --roe-purple-bd: #e9d5ff;
	display: flex; flex-direction: column; gap: var(--roe-gap); padding: 8px 0 40px; color: var(--text-color); font-size: 13px;
}
html[data-theme="dark"] .roe-root {
	--roe-red: #fca5a5; --roe-red-bg: rgba(239,68,68,.12); --roe-red-bd: rgba(239,68,68,.35);
	--roe-amber: #fcd34d; --roe-amber-bg: rgba(245,158,11,.12); --roe-amber-bd: rgba(245,158,11,.35);
	--roe-green: #86efac; --roe-green-bg: rgba(34,197,94,.12); --roe-green-bd: rgba(34,197,94,.35);
	--roe-blue: #93c5fd; --roe-blue-bg: rgba(59,130,246,.12); --roe-blue-bd: rgba(59,130,246,.35);
	--roe-teal: #5eead4; --roe-teal-bg: rgba(20,184,166,.12); --roe-teal-bd: rgba(20,184,166,.35);
	--roe-purple: #d8b4fe; --roe-purple-bg: rgba(168,85,247,.12); --roe-purple-bd: rgba(168,85,247,.35);
}
.roe-root .roe-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--roe-radius); padding: 18px; min-width: 0; }
.roe-root .roe-card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; flex-wrap: wrap; }
.roe-root .roe-card-title { margin: 0; font-size: 15px; font-weight: 600; color: var(--heading-color, var(--text-color)); }
.roe-root .roe-muted { color: var(--text-muted); }
.roe-root .roe-small { font-size: 12px; }
.roe-root .roe-mono { font-family: var(--font-family-monospace, monospace); }
.roe-root .roe-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.roe-root .roe-center { text-align: center; }
.roe-root .roe-nowrap { white-space: nowrap; }
.roe-root .roe-empty { padding: 32px; text-align: center; color: var(--text-muted); background: var(--card-bg); border: 1px dashed var(--border-color); border-radius: var(--roe-radius); }
.roe-root .roe-empty-inline { padding: 16px 0; color: var(--text-muted); text-align: center; }
.roe-root .roe-header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.roe-root .roe-header-badges { display: flex; gap: 8px; flex-wrap: wrap; }
.roe-root .roe-eyebrow { color: var(--text-muted); }
.roe-root .roe-title { margin: 2px 0 4px; font-size: 20px; font-weight: 700; }
.roe-root .roe-notice { padding: 12px 16px; border-radius: var(--roe-radius); border: 1px solid; }
.roe-root .roe-badge { display: inline-flex; align-items: center; font-size: 11.5px; font-weight: 600; padding: 3px 10px; border-radius: 999px; border: 1px solid transparent; white-space: nowrap; }
.roe-root .roe-tone-red { color: var(--roe-red); background: var(--roe-red-bg); border-color: var(--roe-red-bd); }
.roe-root .roe-tone-amber { color: var(--roe-amber); background: var(--roe-amber-bg); border-color: var(--roe-amber-bd); }
.roe-root .roe-tone-green { color: var(--roe-green); background: var(--roe-green-bg); border-color: var(--roe-green-bd); }
.roe-root .roe-tone-blue { color: var(--roe-blue); background: var(--roe-blue-bg); border-color: var(--roe-blue-bd); }
.roe-root .roe-tone-neutral { color: var(--text-color); background: var(--control-bg); border-color: var(--border-color); }
.roe-root .roe-tone-border-red { border-color: var(--roe-red-bd); }
.roe-root .roe-text-red, .roe-root .roe-error { color: var(--roe-red); }
.roe-root .roe-text-red { font-weight: 600; }
.roe-root .roe-grid-2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--roe-gap); align-items: stretch; }
.roe-root .roe-reqs { margin: 6px 0 0; padding-left: 18px; }
.roe-root .roe-reqs li { margin: 3px 0; }
.roe-root .roe-actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 14px; }
.roe-root .roe-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 16px; }
.roe-root .roe-fields-4 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.roe-root .roe-field-label { font-size: 12px; color: var(--text-muted); margin-bottom: 3px; }
.roe-root .roe-field-value { border: 1px solid var(--border-color); background: var(--control-bg); border-radius: 6px; padding: 7px 10px; min-height: 34px; overflow-wrap: anywhere; }
.roe-root .roe-field-value.roe-missing { border-color: var(--roe-red); background: var(--roe-red-bg); color: var(--roe-red); font-style: italic; }
.roe-root .roe-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.roe-root .roe-stat { background: var(--card-bg); border: 1px solid var(--border-color); border-top-width: 3px; border-radius: var(--roe-radius); padding: 14px 16px; }
.roe-root .roe-stat-red { border-top-color: var(--roe-red); }
.roe-root .roe-stat-amber { border-top-color: #d97706; }
.roe-root .roe-stat-green { border-top-color: #16a34a; }
.roe-root .roe-stat-label { font-size: 12px; color: var(--text-muted); }
.roe-root .roe-stat-value { font-size: 20px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.roe-root .roe-stat-value .roe-na { font-size: 13px; font-weight: 500; }
.roe-root .roe-stat-sub { font-size: 11.5px; color: var(--text-muted); }
.roe-root .roe-na { display: inline-block; font-size: 11px; font-style: italic; color: var(--text-muted); border: 1px dashed var(--border-color); border-radius: 4px; padding: 1px 6px; white-space: nowrap; }
.roe-root .roe-zero { color: var(--text-muted); }
.roe-root .roe-tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border-color); flex-wrap: wrap; }
.roe-root .roe-tab { background: none; border: 0; border-bottom: 2px solid transparent; padding: 10px 14px; font-weight: 600; color: var(--text-muted); display: inline-flex; gap: 8px; align-items: center; cursor: pointer; }
.roe-root .roe-tab.active { color: var(--text-color); border-bottom-color: var(--primary, #2490ef); }
.roe-root .roe-tab:focus-visible, .roe-root .roe-sortable:focus-visible, .roe-root .roe-cell:focus-visible { outline: 2px solid var(--primary, #2490ef); outline-offset: 2px; }
.roe-root .roe-tab-count { font-size: 11px; background: var(--control-bg); border-radius: 999px; padding: 1px 8px; }
.roe-root .roe-tab-body { display: flex; flex-direction: column; gap: var(--roe-gap); }
.roe-root .roe-toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin: 4px 0 12px; }
.roe-root .roe-search { max-width: 320px; }
.roe-root .roe-select { max-width: 260px; }
.roe-root .roe-table-wrap { overflow-x: auto; border: 1px solid var(--border-color); border-radius: 8px; }
.roe-root .roe-table { width: 100%; border-collapse: collapse; }
.roe-root .roe-table th { background: var(--subtle-fg, var(--control-bg)); color: var(--text-muted); font-size: 12px; font-weight: 600; text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
.roe-root .roe-table th.roe-num { text-align: right; }
.roe-root .roe-table th.roe-center { text-align: center; }
.roe-root .roe-table td { padding: 9px 10px; border-bottom: 1px solid var(--border-color); vertical-align: middle; }
.roe-root .roe-table tbody tr:last-child td { border-bottom: 0; }
.roe-root .roe-table tbody tr:hover td { background: var(--subtle-accent, var(--control-bg)); }
.roe-root .roe-row-review td:first-child { box-shadow: inset 3px 0 0 var(--roe-red); }
.roe-root .roe-sortable { cursor: pointer; user-select: none; }
.roe-root .roe-sort { font-size: 10px; }
.roe-root .roe-legend { margin-top: 8px; }
.roe-root .roe-link { color: var(--text-color); text-decoration: underline; text-decoration-color: var(--border-color); text-underline-offset: 3px; }
.roe-root .roe-link:hover { text-decoration-color: currentColor; }
.roe-root .roe-pager { display: flex; gap: 10px; align-items: center; justify-content: flex-end; margin-top: 10px; }
.roe-root .roe-matrix td, .roe-root .roe-matrix th { padding: 6px; }
.roe-root .roe-cell { position: relative; display: inline-flex; align-items: center; justify-content: center; min-width: 34px; height: 26px; border-radius: 6px; font-size: 11px; font-weight: 700; border: 1px solid transparent; padding: 0 4px; }
.roe-root button.roe-cell { cursor: pointer; }
.roe-root .roe-cov-blue { color: var(--roe-blue); background: var(--roe-blue-bg); border-color: var(--roe-blue-bd); }
.roe-root .roe-cov-teal { color: var(--roe-teal); background: var(--roe-teal-bg); border-color: var(--roe-teal-bd); }
.roe-root .roe-cov-purple { color: var(--roe-purple); background: var(--roe-purple-bg); border-color: var(--roe-purple-bd); }
.roe-root .roe-cov-red { color: var(--roe-red); background: var(--roe-red-bg); border-color: var(--roe-red); }
.roe-root .roe-cov-muted { color: var(--text-muted); background: var(--control-bg); }
.roe-root .roe-cov-empty { color: var(--text-muted); background: transparent; border: 1px dashed var(--border-color); }
.roe-root .roe-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; }
.roe-root .roe-cell .roe-dot { position: absolute; top: 2px; right: 2px; width: 6px; height: 6px; }
.roe-root .roe-dot-ok { background: #16a34a; }
.roe-root .roe-dot-no { background: #d97706; }
.roe-root .roe-legend-row { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 4px 0 12px; }
.roe-root .roe-legend-item { display: inline-flex; gap: 6px; align-items: center; }
.roe-root .roe-category { border: 1px solid var(--border-color); border-left-width: 4px; border-radius: 8px; margin-top: 10px; }
.roe-root .roe-cat-red { border-left-color: var(--roe-red); }
.roe-root .roe-cat-amber { border-left-color: #d97706; }
.roe-root .roe-cat-neutral { border-left-color: var(--text-muted); }
.roe-root .roe-category-summary { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px; cursor: pointer; list-style: none; }
.roe-root .roe-category-summary::-webkit-details-marker, .roe-root .roe-issue-group-head::-webkit-details-marker { display: none; }
.roe-root .roe-category-summary::before, .roe-root .roe-issue-group-head::before { content: "▸"; color: var(--text-muted); transition: transform .15s; }
.roe-root .roe-category[open] > .roe-category-summary::before, .roe-root .roe-issue-group[open] > .roe-issue-group-head::before { transform: rotate(90deg); }
.roe-root .roe-category-text { flex: 1; min-width: 0; }
.roe-root .roe-category-title { font-weight: 600; }
.roe-root .roe-category-counts { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
.roe-root .roe-category-body { padding: 0 14px 12px; display: flex; flex-direction: column; gap: 8px; }
.roe-root .roe-issue-group { background: var(--control-bg); border-radius: 6px; padding: 10px 12px; }
.roe-root .roe-issue-group-head { cursor: pointer; list-style: none; display: grid; grid-template-columns: auto 1fr; column-gap: 8px; }
.roe-root .roe-issue-group-head > :not(:first-child) { grid-column: 2; }
.roe-root .roe-record-list { margin-top: 8px; }
.roe-root .roe-record { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; padding: 6px 0; border-top: 1px solid var(--border-color); }
.roe-root .roe-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.roe-root .roe-chip { font-size: 11.5px; padding: 2px 8px; border-radius: 999px; background: var(--card-bg); border: 1px solid var(--border-color); }
.roe-root .roe-issue-line { padding: 8px 0; border-bottom: 1px solid var(--border-color); display: flex; flex-direction: column; gap: 4px; }
.roe-root .roe-technical > summary { cursor: pointer; }
.roe-root .roe-technical-body { margin-top: 10px; }
.roe-root .roe-inline-details summary { cursor: pointer; }
.roe-root .roe-kv { display: flex; flex-direction: column; }
.roe-root .roe-kv-row { display: flex; justify-content: space-between; gap: 16px; padding: 9px 0; border-bottom: 1px solid var(--border-color); }
.roe-root .roe-kv-value { text-align: right; }
.roe-root .roe-dialog-title { font-size: 13px; font-weight: 600; margin: 16px 0 8px; }
.roe-dialog.roe-root { padding: 0; }
@media (max-width: 1100px) {
	.roe-root .roe-grid-2 { grid-template-columns: minmax(0, 1fr); }
	.roe-root .roe-fields-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
	.roe-root .roe-fields, .roe-root .roe-fields-4 { grid-template-columns: minmax(0, 1fr); }
	.roe-root .roe-search, .roe-root .roe-select { max-width: none; }
}`;
		$("<style>").attr("id", "roe-page-styles").text(css).appendTo("head");
	}
}
