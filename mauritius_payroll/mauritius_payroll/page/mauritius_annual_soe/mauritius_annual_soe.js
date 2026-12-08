/**
 * Statement of Emoluments (SOE) — annual review page and draft A4 preview
 *
 * Read-only review of
 *   mauritius_payroll.payroll.mra_soe_api.get_soe_preview(company, income_year)
 *
 * Safeguards (do not remove):
 *   - Issuance, export, e-mail and bulk generation are not implemented. The only print
 *     function prints a DRAFT preview whose watermark and warnings are always rendered.
 *   - null means unavailable / not verified and is shown as an em dash, never as 0.
 *     A confirmed zero is shown as 0.00. No amount is calculated in JavaScript.
 *   - Recorded values are shown separately from statement fields. Partial classified
 *     subtotals never appear on the statement. Recorded PAYE is never shown as tax remitted.
 *   - Masked identifiers are shown as returned. No other document is read to unmask them.
 *     Signatory, signature, seal and declaration date are never filled in.
 *   - Dynamic text is inserted only through jQuery .text() / .attr(); never as HTML.
 *   - No browser storage. Filter changes drop the report; stale responses are ignored.
 *   - Opening an employee uses the already loaded response: no extra API call.
 */

frappe.pages["mauritius-annual-soe"].on_page_load = function (wrapper) {
	wrapper.mauritius_annual_soe = new MauritiusAnnualSOE(wrapper);
};

const SOE_PAGE_SIZE = 50;
const SOE_DRAFT_LABEL = "DRAFT — NOT FOR ISSUE";
const SOE_ANNUAL_VERIFICATION = "Mauritius Historical Annual Reporting Verification";
const SOE_VERIFICATION = "Mauritius Historical SOE Verification";
const SOE_COMPANY_SETUP = "Mauritius Payroll Company Setup";
const SOE_OPENING = "Mauritius Payroll Opening";

// Statement wording and order follow the MRA specimen (Seventh Schedule, regulation 22(1)(a)).
const SOE_LINES = {
	salary_wages_remuneration: {
		label: __("Salary, wages, remuneration and overtime"),
		statement: "Salary, wages leave pay, fee, overtime pay, perquisite, allowance, gratuity, commission or other reward or remuneration",
	},
	bonuses: { label: __("Bonuses"), statement: "Bonus including end-of-year bonus" },
	housing_allowance: { label: __("Rent or housing allowance"), statement: "Rent or housing allowance" },
	entertainment_allowance: { label: __("Entertainment allowance"), statement: "Entertainment allowance" },
	transport_allowance: {
		label: __("Transport and travelling allowance"),
		statement: "Transport, travelling, petrol or driver’s allowance, travel grant, commuted travelling allowance (please specify)",
	},
	travelling_expense_reimbursement: { label: __("Travelling expense reimbursement"), statement: "Reimbursement of travelling expenses" },
	other_allowances: { label: __("Other allowances"), statement: "Any other allowance or sum by whatever name called (please specify)" },
	personal_expense_reimbursement: {
		label: __("Personal or private expense reimbursement"),
		statement: "Reimbursement of the cost or payment of personal and private expenses (please specify)",
	},
	overseas_passage_benefit: {
		label: __("Overseas passage benefit"),
		statement: "Reimbursement of the cost or payment of passages, by sea, air or land between Mauritius and another country on behalf of the employee, his spouse and dependents",
	},
	fringe_benefits: { label: __("Fringe benefits"), statement: "Fringe benefits (please specify)" },
	lump_sum: {
		label: __("Lump sum"),
		statement: "Lump sum by way of commutation of pension, death gratuity, consolidated compensation for death or injury, retiring allowance, severance allowance, compensation for loss of office, superannuation",
	},
	retirement_pension_annuity: { label: __("Retirement pension or annuity"), statement: "Retirement pension, annuity or other reward (please specify)" },
};

const SOE_COVERAGE = {
	"Salary Slip": { short: "SS", tone: "blue", label: __("Submitted Salary Slip") },
	"Payroll Opening": { short: "PO", tone: "teal", label: __("Payroll Opening") },
	"Multiple Sources": { short: "MS", tone: "purple", label: __("Multiple Sources") },
	"Missing Payroll": { short: "!", tone: "red", label: __("Missing Payroll") },
	"Outside Employment": { short: "–", tone: "muted", label: __("Outside Employment") },
	"Period Not Completed": { short: "·", tone: "empty", label: __("Period Not Completed") },
};

// Readable labels for backend issue codes. Presentation only; unknown codes keep the API message.
const SOE_ISSUE_LABELS = {
	SOE_PREVIEW_ONLY: __("Recorded figures are not approved statutory statement amounts"),
	SOE_ISSUANCE_NOT_ENABLED: __("Production SOE issuance is not enabled"),
	SOE_MASTER_DATA_REVIEW: __("SOE identification and signatory information require review"),
	SOE_INCOME_YEAR_INCOMPLETE: __("Income year incomplete — interim figures"),
	ANNUAL_YEAR_INCOMPLETE: __("Income year incomplete"),
	ANNUAL_SOURCE_AFTER_CUTOFF: __("Payroll source after the cutoff — excluded from totals"),
	ANNUAL_PAYMENT_ATTRIBUTION_REVIEW: __("Payment date attribution not verified"),
	ANNUAL_OPENING_BREAKDOWN_REQUIRED: __("Payroll Opening needs a financial breakdown"),
	ANNUAL_OPENING_GROSS_REVIEW: __("Payroll Opening gross amount needs review"),
	ARREAR_REPORTING_REVIEW: __("Arrears need reporting review"),
	MISSING_PAYROLL_MONTH: __("Payroll month missing"),
	REQUIRED_FIELD: __("Required field missing"),
	CONTACT_NUMBER_REQUIRED: __("Reporting contact number missing"),
	ROE_EMPLOYEE_ID_TYPE_REQUIRED: __("MRA identification type missing"),
	ROE_HISTORICAL_APPROVAL_REQUIRED: __("Historical annual verification not approved"),
	SOE_ANNUAL_EVIDENCE_REQUIRED: __("SOE verification evidence required"),
	ROE_EXEMPTION_EVIDENCE_REQUIRED: __("Exempt income evidence required"),
	ROE_HISTORICAL_PAYE_REVIEW: __("Historical PAYE needs review"),
	ROE_OPENING_PAYE_REVIEW: __("Opening PAYE needs review"),
	ROE_PAYE_PAYMENT_UNVERIFIED: __("PAYE payment not verified"),
	ROE_PAYE_REMITTANCE_UNVERIFIED: __("PAYE remittance to MRA not verified"),
	PAYE_SNAPSHOT_MISSING: __("PAYE calculation snapshot missing"),
	PAYMENT_NOT_VERIFIED: __("Salary payment not verified"),
	MRA_REPORTING_SNAPSHOT_MISSING: __("MRA reporting snapshot missing"),
	STATUTORY_SNAPSHOT_MISSING: __("Statutory calculation snapshot missing"),
	OPENING_STATUTORY_HISTORY_UNVERIFIED: __("Opening statutory history not verified"),
	OPENING_FILING_STATUS_UNKNOWN: __("Opening filing status unknown"),
	OPENING_PAYMENT_EVIDENCE_UNKNOWN: __("Opening payment evidence unknown"),
	SOE_PRGF_OPENING_REVIEW_REQUIRED: __("Opening PRGF needs review"),
	SOE_PRGF_STATUTORY_REVIEW_REQUIRED: __("PRGF contribution needs statutory review"),
	ROE_EDF_ABSENCE_UNVERIFIED: __("Absence of an EDF not confirmed"),
	ROE_EDF_YEAR_INCOMPLETE: __("EDF covers an incomplete year"),
	ROE_EDF_MRA_VERIFICATION_REQUIRED: __("EDF needs MRA verification"),
	SOE_EARNING_UNALLOCATED: __("Earning not allocated to an SOE category"),
	SOE_CLASSIFICATION_EVIDENCE_MISMATCH: __("Salary component classification does not match evidence"),
};

// Review Centre: first matching category wins (explicit code, then pattern on code/doctype/field).
const SOE_REVIEW_CATEGORIES = [
	{ key: "issuance", label: __("Issuance and reporting period"), action: __("Conditions that block issuance until the year closes and the statement is approved."),
		codes: ["SOE_PREVIEW_ONLY", "SOE_ISSUANCE_NOT_ENABLED", "SOE_INCOME_YEAR_INCOMPLETE", "ANNUAL_YEAR_INCOMPLETE", "ROE_PREVIEW_ONLY", "ROE_INTERIM_COVERAGE_REVIEW"], pattern: /ISSUANCE|PREVIEW_ONLY|YEAR_INCOMPLETE/ },
	{ key: "payment", label: __("Payment and remittance verification"), action: __("Match salary payments, PAYE postings and MRA remittances."),
		codes: [], pattern: /PAYMENT|REMITTANCE|BANK|_GL_|ATTRIBUTION/ },
	{ key: "prgf", label: __("PRGF evidence"), action: __("Review PRGF contributions and eligibility for each source."), codes: [], pattern: /PRGF/ },
	{ key: "edf", label: __("EDF evidence"), action: __("Confirm each employee's EDF, or confirm that none was filed."), codes: [], pattern: /EDF/ },
	{ key: "exempt", label: __("Exemption evidence"), action: __("Provide evidence for exempt income in the historical verification."), codes: [], pattern: /EXEMPT/ },
	{ key: "paye", label: __("PAYE evidence"), action: __("Confirm historical and imported PAYE."), codes: [], pattern: /PAYE/ },
	{ key: "identification", label: __("Employee identification"), action: __("Complete MRA identification, NIC / TAN and names on each Employee."),
		codes: ["ROE_EMPLOYEE_ID_TYPE_REQUIRED", "ROE_DUPLICATE_EMPLOYEE_ID"], pattern: /EMPLOYEE_ID|ID_TYPE|IDENTITY/ },
	{ key: "employer", label: __("Employer configuration"), action: __("Complete employer identification and signatory details in Company Setup."),
		codes: ["SOE_MASTER_DATA_REVIEW", "ROE_COMPANY_SETUP_REVIEW", "CONTACT_NUMBER_REQUIRED"], pattern: /COMPANY_SETUP|EMPLOYER_/ },
	{ key: "missing", label: __("Missing payroll"), action: __("Record missing months through Salary Slips or a Payroll Opening; sources after the cutoff are excluded."),
		codes: ["ANNUAL_SOURCE_AFTER_CUTOFF"], pattern: /MISSING_PAYROLL|FUTURE_PAYROLL|AFTER_CUTOFF/ },
	{ key: "classification", label: __("Salary component classification"), action: __("Classify each salary component into an SOE category."),
		codes: ["SOE_EARNING_UNALLOCATED", "SOE_CLASSIFICATION_EVIDENCE_MISMATCH", "SOE_EARNINGS_INVALID", "SOE_INVALID_EARNING_AMOUNT"], pattern: /CLASSIF/ },
	{ key: "historical", label: __("Historical evidence"), action: __("Complete and approve the historical annual and SOE verifications."),
		codes: [], pattern: /HISTOR|SNAPSHOT|OPENING_STATUTORY|OPENING_FILING|APPROVAL|ANNUAL_EVIDENCE|ORIGINAL|LEGACY/ },
	{ key: "breakdown", label: __("SOE financial breakdown"), action: __("Complete the SOE category breakdown and detailed disclosures."),
		codes: [], pattern: /BREAKDOWN|FINANCIAL|FRINGE|DETAIL|UNALLOCATED|LOAN|ARREAR|GROSS|EXCEED|MISMATCH|RECONCILIATION/ },
	{ key: "other", label: __("Other issues"), action: __("Review the individual issues."), codes: [], pattern: null },
];

const SOE_FILTERS = {
	all: __("All employees"),
	review: __("Requires review"),
	master: __("Missing identification"),
	missing: __("Missing payroll"),
	unallocated: __("Unallocated sources"),
	excluded: __("Sources after cutoff"),
};

class MauritiusAnnualSOE {
	constructor(wrapper) {
		this.wrapper = $(wrapper).addClass("soe-page");
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Statement of Emoluments"), single_column: true });
		this.request_id = 0;
		this.report = null;
		this.tab = "statements";
		this.view = this.default_view();

		this.add_styles();
		this.setup_filters();
		this.body = $("<div>").addClass("soe-root").appendTo(this.page.main);
		this.message(__("Select a company and income year, then click Refresh."));

		this.page.set_primary_action(__("Refresh"), () => this.load(), "refresh");
		this.page.add_inner_button(__("Company Setup"), () => this.open_company_setup());
		this.page.add_inner_button(__("Return of Employees"), () => frappe.set_route("mauritius-annual-roe"));
	}

	default_view() {
		return { search: "", filter: "all", sort: "employee", dir: 1, page: 0, cov_page: 0 };
	}

	// ------------------------------------------------------------------ filters

	current_income_year() {
		const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
		return today.getMonth() >= 6 ? today.getFullYear() + 1 : today.getFullYear();
	}

	year_range(year) {
		const y = Number(year);
		return y ? __("1 July {0} – 30 June {1}", [y - 1, y]) : "";
	}

	setup_filters() {
		const invalidate = () => {
			this.request_id++;
			this.report = null;
			this.update_range_label();
			if (this.body) this.message(__("Filters changed. Click Refresh to load the preview."));
		};
		this.company = this.page.add_field({
			label: __("Company"), fieldname: "company", fieldtype: "Link", options: "Company",
			default: frappe.defaults.get_user_default("Company"), reqd: 1,
			get_query: () => ({ filters: { country: "Mauritius" } }), change: invalidate,
		});
		const current = this.current_income_year();
		const years = [];
		for (let y = current; y >= 2025; y--) years.push(String(y));
		this.income_year = this.page.add_field({
			label: __("Income Year (ending)"), fieldname: "income_year", fieldtype: "Select",
			options: years.join("\n"), default: String(current), reqd: 1, change: invalidate,
		});
		this.range_label = $('<div class="soe-range-label text-muted small"></div>').appendTo(this.page.page_form || this.page.wrapper);
		this.update_range_label();
	}

	update_range_label() {
		if (this.range_label) this.range_label.text(this.year_range(this.income_year && this.income_year.get_value()));
	}

	open_company_setup(name) {
		if (name) frappe.set_route("Form", SOE_COMPANY_SETUP, name);
		else frappe.set_route("List", SOE_COMPANY_SETUP, { company: this.company.get_value() || undefined });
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
		this.message(__("Preparing the Statement of Emoluments preview…"));
		try {
			// as_of_date is deliberately omitted: retrospective cutoffs are not supported.
			const response = await frappe.call({
				method: "mauritius_payroll.payroll.mra_soe_api.get_soe_preview",
				args: { company, income_year },
				freeze: true,
				freeze_message: __("Preparing SOE preview"),
			});
			if (request_id !== this.request_id) return;
			if (!response || !response.message) throw new Error("No preview returned");
			this.report = this.prepare(response.message);
			this.view = this.default_view();
			this.tab = "statements";
			this.render();
		} catch (error) {
			if (request_id === this.request_id) {
				const status = error && (error.status || (error.xhr && error.xhr.status));
				this.message(
					status === 403
						? __("You do not have permission to view the SOE preview for this company.")
						: __("Unable to prepare the SOE preview. See the error message for details, then check the filters and reporting configuration."),
					"error"
				);
			}
			console.error(error);
		}
	}

	prepare(raw) {
		const r = Object.assign({}, raw);
		r.summary = raw.summary || {};
		r.employer = Object.assign({}, raw.employer || {});
		r.employer.values = r.employer.values || {};
		r.employer.issues = this.issues(r.employer.issues);
		r.reconciliation = raw.reconciliation || {};
		r.prgf_totals = raw.prgf_totals || {};
		r.financial_fields = Array.isArray(raw.financial_fields) && raw.financial_fields.length ? raw.financial_fields : Object.keys(SOE_LINES);
		r.detail_fields = Array.isArray(raw.detail_fields) ? raw.detail_fields : [];
		r.financial_category_totals = raw.financial_category_totals || {};
		r.issue_summary = raw.issue_summary || {};
		r.rows = (Array.isArray(raw.rows) ? raw.rows : []).map((row) => this.prepare_row(row));
		r.review = this.build_review(r);
		return r;
	}

	prepare_row(raw) {
		const row = Object.assign({}, raw);
		row.identity = Object.assign({}, raw.identity || {});
		row.identity.issues = this.issues(row.identity.issues);
		row.employment = raw.employment || {};
		row.months = Array.isArray(raw.months) ? raw.months.slice().sort((a, b) => String(a.month).localeCompare(String(b.month))) : [];
		row.months.forEach((m) => (m.sources = Array.isArray(m.sources) ? m.sources : []));
		row.sources = Array.isArray(raw.sources) ? raw.sources : [];
		row.sources.forEach((s) => (s.issues = this.issues(s.issues)));
		row.issues = this.issues(raw.issues);
		row.coverage_summary = raw.coverage_summary || {};
		row.financial_category_totals = raw.financial_category_totals || {};
		row.financial_details = raw.financial_details || {};
		row.prgf_totals = raw.prgf_totals || {};
		row.tax_summary = raw.tax_summary || {};
		row.reviewed_exemption_totals = raw.reviewed_exemption_totals || {};
		// Sources listed in coverage but excluded from totals by the cutoff.
		row.excluded = [];
		row.months.forEach((m) => m.sources.forEach((s) => s.included_in_totals === false && row.excluded.push(Object.assign({ month: m.month }, s))));
		row._search = [row.employee, row.employee_name, row.identity.surname, row.identity.other_names]
			.filter((x) => !this.is_missing(x)).join(" ").toLowerCase();
		return row;
	}

	issues(list) {
		return (Array.isArray(list) ? list : []).map((i) =>
			i === null || i === undefined ? { message: __("Review required"), severity: "Blocking" } : typeof i === "string" ? { message: i, severity: "Blocking" } : i
		);
	}

	category_of(issue) {
		const code = String(issue.code || "").toUpperCase();
		for (const c of SOE_REVIEW_CATEGORIES) if (c.codes.includes(code)) return c.key;
		if (issue.source_doctype === "Employee") return "identification";
		if (issue.source_doctype === SOE_COMPANY_SETUP || issue.source_doctype === "Company") return "employer";
		const hay = [code, issue.source_doctype, issue.field].filter(Boolean).join(" ").toUpperCase();
		for (const c of SOE_REVIEW_CATEGORIES) if (c.pattern && c.pattern.test(hay)) return c.key;
		return "other";
	}

	/** rows[].issues already contains identity and source issues; sources are not counted again. */
	build_review(r) {
		const cats = new Map(SOE_REVIEW_CATEGORIES.map((c) => [c.key, { def: c, codes: new Map(), employees: new Set(), occurrences: 0, employer: 0 }]));
		const add = (issue, row) => {
			const cat = cats.get(this.category_of(issue));
			const key = (issue.code || issue.message) + (issue.code === "REQUIRED_FIELD" ? ":" + (issue.field || "") : "");
			if (!cat.codes.has(key)) cat.codes.set(key, { code: issue.code, message: this.issue_text(issue), severity: issue.severity, items: [], employees: new Set() });
			const g = cat.codes.get(key);
			g.items.push({ issue, row });
			cat.occurrences++;
			if (row) {
				g.employees.add(row.employee);
				cat.employees.add(row.employee);
			} else cat.employer++;
		};
		r.employer.issues.forEach((i) => add(i, null));
		r.rows.forEach((row) => row.issues.forEach((i) => add(i, row)));
		return Array.from(cats.values())
			.filter((c) => c.occurrences)
			.map((c) => Object.assign({}, c, { codes: Array.from(c.codes.values()).sort((a, b) => b.items.length - a.items.length) }));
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
		const base = (i.code && SOE_ISSUE_LABELS[i.code]) || i.message || i.code || __("Review required");
		return i.code === "REQUIRED_FIELD" && i.field ? `${base}: ${i.field}` : base;
	}

	money(value) {
		return format_currency(flt(value), (this.report && this.report.currency) || "MUR", 2);
	}

	plain_number(value) {
		return typeof format_number === "function"
			? format_number(flt(value), null, 2)
			: flt(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
	}

	/** null → em dash (unavailable / not verified). Zero → 0.00. Never converts null to zero. */
	amount(value, title) {
		if (this.is_missing(value)) return this.el("span", "soe-dash", "—").attr("title", title || __("Unavailable or not verified. This is not zero."));
		return this.el("span", "soe-num", this.money(value));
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
		return this.el("span", `soe-badge soe-tone-${tone || "neutral"}`, text);
	}

	form_url(doctype, name) {
		if (frappe.utils && typeof frappe.utils.get_form_link === "function") return frappe.utils.get_form_link(doctype, name);
		const slug = frappe.router && frappe.router.slug ? frappe.router.slug(doctype) : doctype.toLowerCase().replace(/ /g, "-");
		return `/app/${slug}/${encodeURIComponent(name)}`;
	}

	link(doctype, name, label) {
		if (!doctype || !name) return this.el("span", "soe-muted", label || "—");
		return this.el("a", "soe-link", label || name)
			.attr("href", this.form_url(doctype, name))
			.on("click", (e) => {
				if (e.ctrlKey || e.metaKey || e.shiftKey || e.button === 1) return;
				e.preventDefault();
				frappe.set_route("Form", doctype, name);
			});
	}

	source_doctype(type) {
		if (type === "Salary Slip") return "Salary Slip";
		if (type === "Payroll Opening" || type === SOE_OPENING) return SOE_OPENING;
		return null;
	}

	source_label(type) {
		return type === SOE_OPENING ? __("Payroll Opening") : type || "—";
	}

	issue_doctype(issue, row) {
		if (issue.source_doctype) return issue.source_doctype;
		const src = row && row.sources.find((s) => s.source_name === issue.source_name);
		if (src) return this.source_doctype(src.source_type);
		if (issue.source_name && /^Sal Slip\//.test(issue.source_name)) return "Salary Slip";
		return null;
	}

	card(cls) {
		return this.el("section", `soe-card ${cls || ""}`);
	}

	heading($p, title, aside) {
		const $h = this.el("div", "soe-card-head").appendTo($p);
		this.el("h3", "soe-card-title", title).appendTo($h);
		if (aside) $h.append(aside);
		return $h;
	}

	message(text, tone) {
		this.body.empty();
		this.$body_tab = null;
		this.el("div", `soe-empty ${tone === "error" ? "soe-tone-red" : ""}`, text).appendTo(this.body);
	}

	pager($parent, total, page, on_change) {
		const pages = Math.max(1, Math.ceil(total / SOE_PAGE_SIZE));
		if (pages <= 1) return;
		const $p = this.el("div", "soe-pager").appendTo($parent);
		this.el("button", "btn btn-xs btn-default", __("Previous")).attr({ type: "button", disabled: page <= 0 }).on("click", () => on_change(page - 1)).appendTo($p);
		this.el("span", "soe-muted soe-small", __("Page {0} of {1}", [page + 1, pages])).appendTo($p);
		this.el("button", "btn btn-xs btn-default", __("Next")).attr({ type: "button", disabled: page >= pages - 1 }).on("click", () => on_change(page + 1)).appendTo($p);
	}

	kv($parent, label, node, note) {
		const $r = this.el("div", "soe-kv-row").appendTo($parent);
		const $l = this.el("div", "soe-kv-label", label).appendTo($r);
		if (note) this.el("div", "soe-muted soe-small", note).appendTo($l);
		this.el("div", "soe-kv-value").append(node).appendTo($r);
	}

	needs_review(row) {
		return row.status === "Review Required" || Number(row.blocking_issue_count) > 0;
	}

	disabled_button(label, title) {
		// Intentionally inert: no click handler is attached.
		return this.el("button", "btn btn-default btn-sm", label).attr({ type: "button", disabled: true, "aria-disabled": "true", title });
	}

	// ------------------------------------------------------------------ render

	render() {
		const r = this.report;
		this.body.empty();
		this.render_header(r);
		this.render_notices(r);
		const $top = this.el("div", "soe-grid-2").appendTo(this.body);
		this.render_issuance(r, $top);
		this.render_employer(r, $top);
		this.render_summary(r);
		this.render_tabs();
	}

	render_header(r) {
		const $h = this.el("div", "soe-header").appendTo(this.body);
		const $l = this.el("div").appendTo($h);
		this.el("div", "soe-eyebrow", `${r.company || ""} · ${__("Income year {0}", [r.income_year])}`).appendTo($l);
		this.el("h2", "soe-title", __("Statement of Emoluments — {0}", [this.year_range(r.income_year)])).appendTo($l);
		this.el("div", "soe-muted soe-small",
			__("Payroll period cutoff: {0}.", [this.date(r.as_of_date)]) + " " +
			(r.completed_period_filtering ? __("Payroll periods ending after the cutoff are excluded from totals.") : "") + " " +
			(r.strict_as_of_filtering ? "" : __("Actual payment dates are not verified."))
		).appendTo($l);
		const $b = this.el("div", "soe-header-badges").appendTo($h);
		this.badge(__("Issuance: {0}", [r.issuance_status || __("Blocked")]), "red").appendTo($b);
		if (r.preview_only) this.badge(__("Preview only"), "blue").appendTo($b);
		this.badge(r.year_complete ? __("Year complete") : __("Year in progress"), r.year_complete ? "neutral" : "amber").appendTo($b);
	}

	render_notices(r) {
		const $p = this.el("div", "soe-notice soe-tone-red").appendTo(this.body);
		this.el("strong", "", __("Preview only.")).appendTo($p);
		this.el("span", "", " " + __("Figures are recorded payroll values, not approved statutory statement amounts. Statements cannot be issued, exported or e-mailed from this page.")).appendTo($p);
		if (!r.year_complete) {
			const $n = this.el("div", "soe-notice soe-tone-amber").appendTo(this.body);
			this.el("strong", "", __("Interim figures.")).appendTo($n);
			this.el("span", "", " " + __("The income year ends on {0}. Payroll sources for periods after the cutoff remain visible but are excluded from totals.", [this.date(r.end_date)])).appendTo($n);
		}
	}

	render_issuance(r, $grid) {
		const s = r.summary;
		const $c = this.card("soe-tone-border-red").appendTo($grid);
		this.heading($c, __("Issuance status"), this.badge(__("NOT READY TO ISSUE"), "red"));
		const reqs = [];
		if (!r.year_complete) reqs.push(__("The income year has not ended."));
		if (r.employer.identity_complete === false || r.employer.soe_identity_complete === false) reqs.push(__("Employer identification and signatory details require configuration."));
		if (Number(s.incomplete_employee_identity_count)) reqs.push(__("{0} employee identification records are incomplete.", [s.incomplete_employee_identity_count]));
		if (Number(s.missing_payroll_months)) reqs.push(__("{0} payroll months are missing.", [s.missing_payroll_months]));
		if (Number(s.unallocated_source_count)) reqs.push(__("{0} of {1} payroll sources are not allocated to SOE categories.", [s.unallocated_source_count, s.source_record_count]));
		if (Number(s.cutoff_excluded_source_count)) reqs.push(__("{0} payroll sources after the cutoff are excluded from totals.", [s.cutoff_excluded_source_count]));
		if (Number(s.edf_missing_count)) reqs.push(__("{0} employees have no confirmed EDF.", [s.edf_missing_count]));
		if (r.prgf_totals.payment_verified === false || r.prgf_totals.remittance_verified === false) reqs.push(__("PRGF payment and remittance are not verified."));
		if (r.reconciliation.mra_remittance_reconciled === false) reqs.push(__("PAYE remittance to the MRA is not verified."));
		this.el("div", "soe-muted soe-small", __("Outstanding before statements can be issued:")).appendTo($c);
		const $ul = this.el("ul", "soe-reqs").appendTo($c);
		(reqs.length ? reqs : [__("Statement approval is not yet available in this release.")]).forEach((t) => this.el("li", "", t).appendTo($ul));
		const $a = this.el("div", "soe-actions").appendTo($c);
		this.disabled_button(__("Issue statements"), __("SOE issuance is not enabled")).appendTo($a);
		this.disabled_button(__("Export"), __("SOE export is not enabled")).appendTo($a);
		this.el("span", "soe-muted soe-small", __("Issuance, export and e-mail distribution are disabled in this release.")).appendTo($a);
	}

	render_employer(r, $grid) {
		const v = r.employer.values;
		const $c = this.card().appendTo($grid);
		const ok = r.employer.identity_complete && r.employer.soe_identity_complete;
		this.heading($c, __("Employer identification"), this.badge(ok ? __("Complete") : __("Requires review"), ok ? "green" : "red"));
		const $g = this.el("div", "soe-fields").appendTo($c);
		const field = (label, value, fallback) => {
			const $f = this.el("div", "soe-field").appendTo($g);
			this.el("div", "soe-field-label", label).appendTo($f);
			if (this.is_missing(value)) this.el("div", "soe-field-value soe-missing", fallback || __("Requires configuration")).appendTo($f);
			else this.el("div", "soe-field-value", value).appendTo($f);
		};
		field(__("Employer name"), v.employer_name);
		field(__("PAYE Employer Registration Number (masked)"), v.ern);
		field(__("Business Registration Number (masked)"), v.brn);
		field(__("Declarant"), v.declarant);
		field(__("Signatory capacity"), null, __("Not provided by the preview — requires configuration"));
		this.el("div", "soe-muted soe-small", __("Identifiers are masked by the backend and are not retrieved from other records.")).appendTo($c);
		const $a = this.el("div", "soe-actions").appendTo($c);
		this.el("button", "btn btn-default btn-sm", __("Open Company Setup")).attr("type", "button").on("click", () => this.open_company_setup(r.employer.company_setup)).appendTo($a);
	}

	render_summary(r) {
		const s = r.summary;
		const review = r.rows.filter((row) => this.needs_review(row)).length;
		const has_sources = Number(s.source_record_count) > 0;
		const rec = (v) => (has_sources ? this.amount(v) : this.amount(null, __("No payroll sources")));
		const cards = [
			{ label: __("Employees"), value: s.employee_count, sub: __("in this preview") },
			{ label: __("Payroll sources"), value: s.source_record_count,
				sub: Number(s.cutoff_excluded_source_count) ? __("included · {0} after cutoff excluded", [s.cutoff_excluded_source_count]) : __("included in totals"),
				tone: Number(s.cutoff_excluded_source_count) ? "amber" : "neutral" },
			{ label: __("Recorded gross earnings"), node: rec(s.recorded_gross), sub: __("Recorded, not verified") },
			{ label: __("Recorded PAYE"), node: rec(s.recorded_paye), sub: __("Withheld per payroll — not verified as remitted") },
			{ label: __("Recorded PRGF"), node: rec(s.recorded_prgf),
				sub: this.is_missing(s.reviewed_prgf) ? __("Reviewed: —") : __("Reviewed: {0}", [this.money(s.reviewed_prgf)]) },
			{ label: __("Recorded EDF declarations"), node: Number(s.edf_known_count) ? this.amount(s.recorded_edf) : this.amount(null, __("No EDF recorded")),
				sub: __("{0} known · {1} missing", [s.edf_known_count || 0, s.edf_missing_count || 0]), tone: Number(s.edf_missing_count) ? "amber" : "neutral" },
			{ label: __("Allocated sources"), value: `${s.allocated_source_count ?? "—"} / ${s.source_record_count ?? "—"}`,
				sub: __("{0} unallocated to SOE categories", [s.unallocated_source_count ?? "—"]), tone: Number(s.unallocated_source_count) ? "red" : "green" },
			{ label: __("Employees requiring review"), value: review, sub: __("of {0} employees", [r.rows.length]), tone: review ? "red" : "green" },
		];
		const $g = this.el("div", "soe-summary").appendTo(this.body);
		cards.forEach((k) => {
			const $c = this.el("div", `soe-stat soe-stat-${k.tone || "neutral"}`).appendTo($g);
			this.el("div", "soe-stat-label", k.label).appendTo($c);
			const $v = this.el("div", "soe-stat-value").appendTo($c);
			if (k.node) $v.append(k.node);
			else $v.text(this.is_missing(k.value) ? "—" : String(k.value));
			if (k.sub) this.el("div", "soe-stat-sub", k.sub).appendTo($c);
		});
	}

	// ------------------------------------------------------------------ page tabs

	render_tabs() {
		const r = this.report;
		const tabs = [
			["statements", __("Employee Statements"), r.rows.length],
			["coverage", __("Payroll Coverage"), null],
			["review", __("Review Centre"), r.review.reduce((a, c) => a + c.occurrences, 0)],
			["totals", __("Employer Totals"), null],
		];
		const $nav = this.tab_nav(tabs, this.tab, (key) => {
			this.tab = key;
			this.render_tab();
		}).appendTo(this.body);
		this.$tab_nav = $nav;
		this.$body_tab = this.el("div", "soe-tab-body").appendTo(this.body);
		this.render_tab();
	}

	tab_nav(tabs, active, on_change) {
		const $nav = this.el("div", "soe-tabs").attr("role", "tablist");
		tabs.forEach(([key, label, count]) => {
			const $t = this.el("button", `soe-tab ${active === key ? "active" : ""}`)
				.attr({ type: "button", role: "tab", "aria-selected": active === key ? "true" : "false", "data-tab": key })
				.on("click", () => {
					$nav.find(".soe-tab").removeClass("active").attr("aria-selected", "false");
					$t.addClass("active").attr("aria-selected", "true");
					on_change(key);
				})
				.appendTo($nav);
			this.el("span", "", label).appendTo($t);
			if (count !== null && count !== undefined) this.el("span", "soe-tab-count", count).appendTo($t);
		});
		return $nav;
	}

	render_tab() {
		if (!this.report || !this.$body_tab) return;
		this.$body_tab.empty();
		if (this.tab === "statements") this.render_statements();
		else if (this.tab === "coverage") this.render_coverage();
		else if (this.tab === "review") this.render_review(this.$body_tab, this.report.review, true);
		else this.render_totals();
	}

	// ------------------------------------------------------------------ employee list

	row_matches(row) {
		const v = this.view;
		const term = v.search.toLowerCase().trim();
		if (term && !row._search.includes(term)) return false;
		if (v.filter === "review") return this.needs_review(row);
		if (v.filter === "master") return row.identity.identity_complete === false;
		if (v.filter === "missing") return Number(row.coverage_summary["Missing Payroll"]) > 0;
		if (v.filter === "unallocated") return Number(row.unallocated_source_count) > 0;
		if (v.filter === "excluded") return row.excluded.length > 0;
		return true;
	}

	sort_value(row, key) {
		const num = (x) => (this.is_missing(x) ? null : Number(x));
		switch (key) {
			case "name": return String(row.employee_name || "").toLowerCase();
			case "gross": return num(row.recorded_gross_subtotal);
			case "classified": return Number(row.allocated_source_count) ? num(row.classified_subtotal) : null;
			case "prgf": return num(row.recorded_prgf);
			case "paye": return num(row.recorded_paye);
			case "edf": return num(row.recorded_edf);
			case "sources": return Number(row.source_record_count) || 0;
			case "allocated": return Number(row.allocated_source_count) || 0;
			case "status": return Number(row.blocking_issue_count) || 0;
			default: return String(row.employee || "");
		}
	}

	classified_node(row) {
		if (!Number(row.allocated_source_count)) return this.amount(null, __("No sources allocated — classified subtotal not available"));
		const $w = this.el("span").append(this.amount(row.classified_subtotal));
		if (Number(row.unallocated_source_count)) $w.append(" ").append(this.badge(__("partial"), "amber").attr("title", __("Subtotal of allocated sources only — not complete annual emoluments")));
		return $w;
	}

	render_statements() {
		const r = this.report;
		const $c = this.card().appendTo(this.$body_tab);
		const $count = this.el("span", "soe-muted soe-small");
		this.heading($c, __("Employee statements"), $count);
		if (!r.rows.length) {
			this.el("div", "soe-empty-inline", __("No employees with payroll in this income year.")).appendTo($c);
			return;
		}
		const $bar = this.el("div", "soe-toolbar").appendTo($c);
		const $search = this.el("input", "form-control soe-search")
			.attr({ type: "search", placeholder: __("Search employee or name"), autocomplete: "off", "aria-label": __("Search employees") })
			.val(this.view.search).appendTo($bar);
		const $filter = this.el("select", "form-control soe-select").attr("aria-label", __("Filter employees")).appendTo($bar);
		Object.entries(SOE_FILTERS).forEach(([k, v]) => this.el("option", "", v).attr("value", k).appendTo($filter));
		$filter.val(this.view.filter);

		const $wrap = this.el("div", "soe-table-wrap").appendTo($c);
		const $table = this.el("table", "soe-table").appendTo($wrap);
		const $thead = this.el("thead").appendTo($table);
		const $tbody = this.el("tbody").appendTo($table);
		const $foot = this.el("div").appendTo($c);
		this.el("div", "soe-muted soe-small soe-legend", __("Recorded amounts are payroll values, not verified statement amounts. — means unavailable or not verified; 0.00 is a confirmed zero.")).appendTo($c);

		const cols = [
			["employee", __("Employee"), ""], ["name", __("Name"), ""],
			["gross", __("Recorded gross"), "soe-num"], ["classified", __("Classified subtotal"), "soe-num"],
			["prgf", __("Recorded PRGF"), "soe-num"], ["paye", __("Recorded PAYE"), "soe-num"], ["edf", __("Recorded EDF"), "soe-num"],
			["sources", __("Sources"), "soe-num"], ["allocated", __("Allocated"), "soe-num"], ["status", __("Review status"), ""], [null, "", ""],
		];

		const draw = () => {
			$thead.empty();
			const $hr = this.el("tr").appendTo($thead);
			cols.forEach(([key, label, cls]) => {
				const $th = this.el("th", cls, label).appendTo($hr);
				if (!key) return;
				const active = this.view.sort === key;
				$th.addClass("soe-sortable")
					.attr({ tabindex: 0, "aria-sort": active ? (this.view.dir > 0 ? "ascending" : "descending") : "none" })
					.on("click keydown", (e) => {
						if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
						e.preventDefault();
						this.view.dir = this.view.sort === key ? -this.view.dir : 1;
						this.view.sort = key;
						draw();
					});
				if (active) this.el("span", "soe-sort", this.view.dir > 0 ? " ▲" : " ▼").appendTo($th);
			});
			const rows = r.rows.filter((row) => this.row_matches(row));
			const key = this.view.sort, dir = this.view.dir;
			rows.sort((a, b) => {
				const x = this.sort_value(a, key), y = this.sort_value(b, key);
				if (x === null && y === null) return 0;
				if (x === null) return 1;
				if (y === null) return -1;
				return (x > y ? 1 : x < y ? -1 : 0) * dir;
			});
			const pages = Math.max(1, Math.ceil(rows.length / SOE_PAGE_SIZE));
			this.view.page = Math.min(this.view.page, pages - 1);
			const start = this.view.page * SOE_PAGE_SIZE;
			$count.text(__("{0} of {1} employees", [rows.length, r.rows.length]));
			$tbody.empty();
			if (!rows.length) this.el("td", "soe-empty-inline", __("No employees match the current search or filter.")).attr("colspan", cols.length).appendTo(this.el("tr").appendTo($tbody));
			rows.slice(start, start + SOE_PAGE_SIZE).forEach((row) => {
				const blocking = Number(row.blocking_issue_count) || 0;
				const no_src = !Number(row.source_record_count);
				const rec = (v) => (no_src ? this.amount(null, __("No payroll sources")) : this.amount(v));
				const $tr = this.el("tr", blocking ? "soe-row-review" : "").appendTo($tbody);
				this.link("Employee", row.employee, row.employee).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
				this.el("td", "", row.employee_name || "—").appendTo($tr);
				this.el("td", "soe-num").append(rec(row.recorded_gross_subtotal)).appendTo($tr);
				this.el("td", "soe-num").append(this.classified_node(row)).appendTo($tr);
				this.el("td", "soe-num").append(rec(row.recorded_prgf)).appendTo($tr);
				this.el("td", "soe-num").append(rec(row.recorded_paye)).appendTo($tr);
				this.el("td", "soe-num").append(this.amount(row.recorded_edf, row.edf_status || undefined)).appendTo($tr);
				const $src = this.el("td", "soe-num", row.source_record_count ?? "—").appendTo($tr);
				if (row.excluded.length) this.el("div", "soe-muted soe-small", __("+{0} excluded", [row.excluded.length])).appendTo($src);
				this.el("td", `soe-num ${Number(row.unallocated_source_count) ? "soe-text-red" : ""}`, `${row.allocated_source_count ?? "—"} / ${row.source_record_count ?? "—"}`).appendTo($tr);
				const $st = this.el("td").appendTo($tr);
				this.badge(row.status || "—", this.needs_review(row) ? "red" : "amber").appendTo($st);
				if (blocking) this.el("div", "soe-muted soe-small", __("{0} blocking", [blocking])).appendTo($st);
				this.el("button", "btn btn-xs btn-default", __("Preview"))
					.attr("type", "button").on("click", () => this.show_employee(row)).appendTo(this.el("td").appendTo($tr));
			});
			$foot.empty();
			this.pager($foot, rows.length, this.view.page, (p) => { this.view.page = p; draw(); });
		};
		$search.on("input", frappe.utils.debounce(() => {
			if (!this.report) return;
			this.view.search = String($search.val() || "");
			this.view.page = 0;
			draw();
		}, 200));
		$filter.on("change", () => { this.view.filter = String($filter.val() || "all"); this.view.page = 0; draw(); });
		draw();
	}

	// ------------------------------------------------------------------ employee detail (no API calls)

	show_employee(row) {
		if (!this.report) return;
		const d = new frappe.ui.Dialog({
			title: __("{0} — {1}", [row.employee, row.employee_name || row.employee]),
			size: "extra-large",
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});
		const $b = $(d.fields_dict.body.wrapper).addClass("soe-root soe-dialog");
		const issues = row.issues.length;
		const tabs = [
			["statement", __("Statement preview"), null],
			["breakdown", __("Financial breakdown"), null],
			["coverage", __("Payroll coverage"), null],
			["details", __("Financial details"), null],
			["evidence", __("Statutory evidence"), null],
			["review", __("Review Centre"), issues],
		];
		const $content = this.el("div", "soe-tab-body");
		const show = (key) => {
			$content.empty();
			if (key === "statement") this.render_statement_tab($content, row);
			else if (key === "breakdown") this.render_breakdown_tab($content, row);
			else if (key === "coverage") this.render_employee_coverage($content, row);
			else if (key === "details") this.render_details_tab($content, row);
			else if (key === "evidence") this.render_evidence_tab($content, row);
			else this.render_review($content, this.build_review({ employer: { issues: [] }, rows: [row] }), false);
		};
		this.tab_nav(tabs, "statement", show).appendTo($b);
		$content.appendTo($b);
		show("statement");
		d.show();
		return d;
	}

	// ----- statement values: verified first, then complete source total marked as draft, else —

	line(verified, draft) {
		if (!this.is_missing(verified)) return { value: verified, kind: "verified" };
		if (!this.is_missing(draft)) return { value: draft, kind: "draft" };
		return { value: null, kind: "na" };
	}

	statement_values(row) {
		const ts = row.tax_summary, ex = row.reviewed_exemption_totals, pg = row.prgf_totals;
		const lines = {};
		this.report.financial_fields.forEach((f) => {
			const t = row.financial_category_totals[f] || {};
			lines[f] = this.line(t.verified_annual_total, t.complete_source_total);
		});
		const total = this.line(row.verified_annual_total, row.complete_source_total);
		const exempt = this.line(ts.verified_annual_exempt_emoluments, ex.complete_source_total);
		// Net emoluments: backend figure is shown only when both its inputs are complete.
		const net = this.line(null, !this.is_missing(row.complete_source_total) && !this.is_missing(ex.complete_source_total) ? ts.emoluments_after_exemptions : null);
		const edf = this.line(ts.verified_annual_edf, null); // recorded EDF is not a verified relief
		const prgf = this.line(row.verified_annual_prgf ?? pg.verified_annual_prgf, pg.complete_reviewed_source_total);
		const tax = this.line(ts.paye_remitted, null); // recorded PAYE is never shown as remitted
		return { lines, total, exempt, net, edf, prgf, tax };
	}

	render_statement_tab($c, row) {
		const $bar = this.el("div", "soe-actions soe-statement-actions").appendTo($c);
		this.el("button", "btn btn-default btn-sm", __("Print draft"))
			.attr({ type: "button", title: __("Prints the draft preview with its watermark and warnings") })
			.on("click", () => this.print_statement(row)).appendTo($bar);
		this.disabled_button(__("Issue statement"), __("SOE issuance is not enabled")).appendTo($bar);
		this.disabled_button(__("E-mail to employee"), __("SOE distribution is not enabled")).appendTo($bar);
		this.el("span", "soe-muted soe-small", __("The draft watermark and warnings are always printed.")).appendTo($bar);

		const $grid = this.el("div", "soe-statement-grid").appendTo($c);
		const $paper = this.el("div", "soe-paper-wrap").appendTo($grid);
		this.build_statement(row).appendTo($paper);

		const $side = this.card("soe-side").appendTo($grid);
		this.heading($side, __("Recorded values"), this.badge(__("Not statement amounts"), "amber"));
		this.el("p", "soe-muted soe-small", __("Recorded payroll values are shown for review only. They are not printed on the statement.")).appendTo($side);
		const $kv = this.el("div", "soe-kv").appendTo($side);
		this.kv($kv, __("Recorded gross earnings"), this.amount(row.recorded_gross_subtotal));
		this.kv($kv, __("Classified subtotal"), this.classified_node(row), __("{0} of {1} sources allocated", [row.allocated_source_count ?? "—", row.source_record_count ?? "—"]));
		this.kv($kv, __("Recorded PAYE"), this.amount(row.recorded_paye), __("Not verified as remitted to the MRA"));
		this.kv($kv, __("Recorded PRGF"), this.amount(row.recorded_prgf));
		this.kv($kv, __("Reviewed PRGF"), this.amount(row.reviewed_prgf), __("{0} of {1} sources reviewed", [row.prgf_totals.reviewed_source_count ?? "—", row.prgf_totals.source_count ?? "—"]));
		this.kv($kv, __("Recorded EDF"), this.amount(row.recorded_edf), row.edf_status || "");
		this.kv($kv, __("Reviewed exempt income"), Number(row.reviewed_exemption_totals.known_records) ? this.amount(row.reviewed_exemption_totals.known_subtotal) : this.amount(null),
			__("{0} known · {1} missing", [row.reviewed_exemption_totals.known_records ?? "—", row.reviewed_exemption_totals.missing_records ?? "—"]));
		this.kv($kv, __("Blocking issues"), this.el("span", Number(row.blocking_issue_count) ? "soe-text-red" : "", row.blocking_issue_count ?? "—"));
	}

	/** Builds the A4 draft. Every sheet carries the draft label; the watermark is part of each sheet. */
	build_statement(row) {
		const r = this.report;
		const v = this.statement_values(row);
		const emp = r.employer.values;
		const id = row.identity;
		const details = r.detail_fields.filter((f) => (row.financial_details[f] || []).length);
		const sheets = details.length ? 2 : 1;
		const $doc = this.el("div", "soe-doc");
		let used_draft = false;

		const sheet = (n) => {
			const $s = this.el("div", "soe-sheet").appendTo($doc);
			this.el("div", "soe-watermark", SOE_DRAFT_LABEL).attr("aria-hidden", "true").appendTo($s);
			this.el("div", "soe-draft-banner", SOE_DRAFT_LABEL).appendTo($s);
			const $body = this.el("div", "soe-sheet-body").appendTo($s);
			const $f = this.el("div", "soe-sheet-foot").appendTo($s);
			this.el("span", "", SOE_DRAFT_LABEL).appendTo($f);
			this.el("span", "", __("{0} · {1} · Page {2} of {3}", [row.employee, __("Income year ended 30 June {0}", [r.income_year]), n, sheets])).appendTo($f);
			return $body;
		};
		const dotted = ($p, label, value, fallback) => {
			const $l = this.el("div", "soe-line").appendTo($p);
			this.el("span", "soe-line-label", label).appendTo($l);
			const missing = this.is_missing(value);
			this.el("span", `soe-line-value ${missing ? "soe-line-missing" : ""}`, missing ? fallback || "" : value).appendTo($l);
			return $l;
		};
		const value_cell = (line) => {
			const $td = this.el("td", "soe-rs");
			if (line.kind === "na") $td.text("—").attr("title", __("Unavailable or not verified"));
			else {
				$td.text(this.plain_number(line.value) + (line.kind === "draft" ? " †" : ""));
				if (line.kind === "draft") { $td.addClass("soe-rs-draft"); used_draft = true; }
			}
			return $td;
		};

		// ---- sheet 1
		const $p = sheet(1);
		this.el("div", "soe-form-ref", "SEVENTH SCHEDULE (regulation 22(1)(a))").appendTo($p);
		this.el("div", "soe-form-title", `STATEMENT OF EMOLUMENTS AND TAX DEDUCTION FOR INCOME YEAR ENDED 30 June ${r.income_year}`).appendTo($p);
		this.el("div", "soe-form-sub", "(To be given in duplicate by an employer to his employee not later than 15 August in the year of assessment)").appendTo($p);

		this.el("div", "soe-sec", "1. IDENTIFICATION OF EMPLOYER").appendTo($p);
		dotted($p, "Full Name", emp.employer_name, __("Requires configuration"));
		dotted($p, "PAYE Employer Registration Number", emp.ern, __("Requires configuration"));
		dotted($p, "Business Registration Number", emp.brn, __("Requires configuration"));

		this.el("div", "soe-sec", "2. IDENTIFICATION OF EMPLOYEE").appendTo($p);
		dotted($p, "Full Name of employee", row.employee_name, __("Requires review"));
		const doj = this.is_missing(row.employment.date_of_joining) ? null
			: this.date(row.employment.date_of_joining) + (row.employment.historical_dates_verified ? "" : " " + __("(not verified)"));
		dotted($p, "Start Date of Employment", doj, __("Requires review"));
		const $ids = this.el("div", "soe-line-pair").appendTo($p);
		// The preview returns one masked identifier with its type; separate NIC and TAN are not returned.
		const nic = String(id.id_type || "").toUpperCase().includes("NIC") ? id.employee_id_masked : null;
		dotted($ids, "National Identity Card No.", nic, __("Requires configuration"));
		dotted($ids, "Tax Account No.", null, __("Requires configuration"));

		const $t = this.el("table", "soe-em-table").appendTo($p);
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		this.el("th", "", "EMOLUMENTS").appendTo($h);
		this.el("th", "soe-rs", "Rs").appendTo($h);
		const $tb = this.el("tbody").appendTo($t);
		r.financial_fields.forEach((f) => {
			const $tr = this.el("tr").appendTo($tb);
			const $l = this.el("td", "", (SOE_LINES[f] || { statement: f }).statement).appendTo($tr);
			if (details.includes(f)) this.el("span", "soe-see", " — " + __("see Schedule A")).appendTo($l);
			value_cell(v.lines[f]).appendTo($tr);
		});
		const total_row = (label, line, cls) => {
			const $tr = this.el("tr", cls || "").appendTo($tb);
			this.el("td", "", label).appendTo($tr);
			value_cell(line).appendTo($tr);
		};
		total_row("TOTAL", v.total, "soe-em-total");
		total_row("Deduct: Exempt income in accordance with Sub-Part A of Part II of the Second Schedule to the Act (please specify)", v.exempt);
		total_row("EMOLUMENTS NET OF EXEMPT INCOME", v.net, "soe-em-total");
		total_row("Reliefs, deductions and allowances claimed by employee in his/her Employee Declaration Form", v.edf, "soe-em-gap");
		total_row("Contributions to Portable Retirement Gratuity Fund (PRGF)", v.prgf);

		this.el("div", "soe-sec soe-center", "TAX DEDUCTION").appendTo($p);
		const $tax = this.el("table", "soe-em-table").appendTo($p);
		const $trx = this.el("tr").appendTo(this.el("tbody").appendTo($tax));
		this.el("td", "", "Tax withheld and remitted to the Mauritius Revenue Authority").appendTo($trx);
		value_cell(v.tax).appendTo($trx);

		this.el("div", "soe-sec soe-center", "DECLARATION BY EMPLOYER").appendTo($p);
		// Signatory, date, signature, seal and capacity are deliberately left blank.
		this.el("div", "soe-sign-line").appendTo($p);
		this.el("div", "soe-sign-caption", "(Full name of signatory in BLOCK LETTERS)").appendTo($p);
		this.el("div", "soe-declare", "do hereby declare that the information I have given in this statement is true and correct.").appendTo($p);
		const $sig = this.el("div", "soe-sign-grid").appendTo($p);
		dotted($sig, "Date:", null);
		dotted($sig, "Signature", null);
		this.el("div", "soe-seal", "SEAL").appendTo($sig);
		dotted($sig, "Capacity in which acting", null);

		const $warn = this.el("div", "soe-draft-box").appendTo($p);
		this.el("strong", "", __("Draft — incomplete data")).appendTo($warn);
		const $wl = this.el("ul").appendTo($warn);
		[
			__("Issuance status: {0}. This draft is not an approved Statement of Emoluments and must not be given to the employee.", [r.issuance_status || __("Blocked")]),
			__("— means the amount is unavailable or not verified. It is not zero."),
			used_draft ? __("† Complete classified source total — not verified as an annual statutory amount.") : null,
			Number(row.blocking_issue_count) ? __("{0} blocking review issues remain for this employee.", [row.blocking_issue_count]) : null,
			r.year_complete ? null : __("The income year is incomplete; figures are interim."),
			__("Employer and employee identification, signatory and declaration details require configuration or review."),
		].filter(Boolean).forEach((t) => this.el("li", "", t).appendTo($wl));

		// ---- sheet 2: detailed disclosures
		if (details.length) {
			const $q = sheet(2);
			this.el("div", "soe-form-title", __("Schedule A — Detailed disclosures (continuation)")).appendTo($q);
			this.el("div", "soe-form-sub", __("Details recorded on allocated payroll sources. They are not verified annual totals.")).appendTo($q);
			details.forEach((f) => {
				this.el("div", "soe-sec", (SOE_LINES[f] || { label: f }).label).appendTo($q);
				const $dt = this.el("table", "soe-em-table soe-detail-table").appendTo($q);
				const $dh = this.el("tr").appendTo(this.el("thead").appendTo($dt));
				["Description", "Month", "Source", "Rs"].forEach((x, i) => this.el("th", i === 3 ? "soe-rs" : "", x).appendTo($dh));
				const $db = this.el("tbody").appendTo($dt);
				row.financial_details[f].forEach((x) => {
					const $tr = this.el("tr").appendTo($db);
					this.el("td", "", x.description || "—").appendTo($tr);
					this.el("td", "", this.month_label(x.payroll_month, true)).appendTo($tr);
					this.el("td", "", x.source_name || x.source || "—").appendTo($tr);
					this.el("td", "soe-rs", this.is_missing(x.amount) ? "—" : this.plain_number(x.amount)).appendTo($tr);
				});
			});
		}
		return $doc;
	}

	/** Prints the same draft in an isolated frame. No HTML strings with dynamic content are written. */
	print_statement(row) {
		const $doc = this.build_statement(row);
		const iframe = document.createElement("iframe");
		iframe.setAttribute("title", "SOE draft print");
		iframe.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;";
		document.body.appendChild(iframe);
		const idoc = iframe.contentDocument;
		idoc.open();
		idoc.write("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>SOE draft</title></head><body></body></html>");
		idoc.close();
		const style = idoc.createElement("style");
		style.textContent = this.print_css();
		idoc.head.appendChild(style);
		const fixed = idoc.createElement("div");
		fixed.className = "soe-print-mark";
		fixed.textContent = SOE_DRAFT_LABEL;
		idoc.body.appendChild(fixed);
		idoc.body.appendChild(idoc.importNode($doc[0], true));
		const win = iframe.contentWindow;
		const cleanup = () => setTimeout(() => iframe.remove(), 1000);
		win.onafterprint = cleanup;
		setTimeout(() => { try { win.focus(); win.print(); } finally { if (!("onafterprint" in win)) cleanup(); } }, 50);
		return iframe;
	}

	print_css() {
		return `@page { size: A4 portrait; margin: 10mm 13mm 10mm; }
body { margin: 0; font-family: "Times New Roman", Georgia, serif; color: #000; }
.soe-print-mark { position: fixed; top: 45%; left: -20%; right: -20%; white-space: nowrap; text-align: center; transform: rotate(-30deg); font: 700 44pt Arial, sans-serif; color: rgba(200,0,0,.14); z-index: 10; pointer-events: none; }
${this.sheet_css(".soe-doc")}
.soe-doc .soe-sheet { width: auto; min-height: 0; box-shadow: none; margin: 0; padding: 0; border: 0; background: transparent; display: block; }
.soe-doc .soe-sheet + .soe-sheet { break-before: page; page-break-before: always; }
.soe-doc .soe-watermark { display: none; }`;
	}

	/** Shared A4 sheet styles, used on screen (scoped to .soe-root) and in the print frame. */
	sheet_css(scope) {
		const s = scope;
		return `${s} { font-family: "Times New Roman", Georgia, serif; color: #000; font-size: 9pt; line-height: 1.22; }
${s} .soe-sheet { position: relative; background: #fff; width: 210mm; min-height: 297mm; box-sizing: border-box; padding: 12mm 14mm 12mm; margin: 0 auto 16px; overflow: hidden; display: flex; flex-direction: column; }
${s} .soe-sheet-body { position: relative; z-index: 1; flex: 1; }
${s} .soe-watermark { position: absolute; top: 45%; left: -10%; right: -10%; text-align: center; transform: rotate(-30deg); font: 700 44pt Arial, sans-serif; color: rgba(200,0,0,.14); z-index: 2; pointer-events: none; white-space: nowrap; }
${s} .soe-draft-banner { position: relative; z-index: 1; text-align: center; font: 700 10pt Arial, sans-serif; letter-spacing: .08em; color: #b00; border: 1.5px solid #b00; padding: 2px; margin-bottom: 3mm; }
${s} .soe-sheet-foot { position: relative; z-index: 1; display: flex; justify-content: space-between; font: 600 8pt Arial, sans-serif; color: #b00; border-top: 1px solid #b00; padding-top: 2px; margin-top: 3mm; }
${s} .soe-form-ref { text-align: center; font-size: 9pt; }
${s} .soe-form-title { text-align: center; font-weight: 700; font-size: 11pt; margin: 2mm 0 1mm; }
${s} .soe-form-sub { text-align: center; font-style: italic; font-size: 8.5pt; margin-bottom: 2mm; }
${s} .soe-sec { font-weight: 700; margin: 2.5mm 0 1mm; break-after: avoid; page-break-after: avoid; }
${s} .soe-center { text-align: center; }
${s} .soe-line { display: flex; gap: 6px; align-items: baseline; margin: 0.8mm 0 0.8mm 4mm; }
${s} .soe-line-label { white-space: nowrap; }
${s} .soe-line-value { flex: 1; border-bottom: 1px dotted #000; min-height: 1.2em; padding: 0 4px; }
${s} .soe-line-missing { color: #8a5a00; font-style: italic; font-family: Arial, sans-serif; font-size: 8.5pt; }
${s} .soe-line-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 8mm; }
${s} .soe-em-table { width: 100%; border-collapse: collapse; margin-top: 2mm; }
${s} .soe-em-table th { text-align: left; font-weight: 700; border-bottom: 1px solid #000; padding: 1mm; }
${s} .soe-em-table td { padding: 0.45mm 1mm; vertical-align: bottom; border-bottom: 1px solid #ddd; }
${s} .soe-em-table tr { break-inside: avoid; page-break-inside: avoid; }
${s} .soe-rs { width: 28mm; text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
${s} td.soe-rs { border-bottom: 1px dotted #000; }
${s} .soe-rs-draft { font-style: italic; color: #444; }
${s} .soe-em-total td { font-weight: 700; }
${s} .soe-em-gap td { padding-top: 2.5mm; }
${s} .soe-see { font-style: italic; font-size: 9pt; }
${s} .soe-sign-line { border-bottom: 1px dotted #000; height: 6mm; margin: 1mm 4mm 0; }
${s} .soe-sign-caption { text-align: center; font-size: 9pt; }
${s} .soe-declare { margin: 1.5mm 4mm; }
${s} .soe-sign-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 2mm 10mm; align-items: center; break-inside: avoid; page-break-inside: avoid; }
${s} .soe-seal { text-align: center; font-weight: 700; padding: 1mm; }
${s} .soe-draft-box { margin-top: 3mm; border: 1.5px solid #b00; padding: 1.5mm 3mm; font: 7.5pt/1.3 Arial, sans-serif; color: #600; break-inside: avoid; page-break-inside: avoid; }
${s} .soe-draft-box ul { margin: 1mm 0 0; padding-left: 5mm; }
${s} .soe-detail-table td { font-size: 9.5pt; }`;
	}

	render_breakdown_tab($c, row) {
		const r = this.report;
		const $k = this.card().appendTo($c);
		this.heading($k, __("SOE financial breakdown"));
		this.el("p", "soe-muted soe-small", __("A classified subtotal covers allocated sources only. A complete source total exists only when every source is allocated. A verified annual total exists only after approval.")).appendTo($k);
		const $t = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($k));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[[__("SOE category"), ""], [__("Classified subtotal"), "soe-num"], [__("Allocated"), "soe-num"], [__("Missing"), "soe-num"], [__("Complete source total"), "soe-num"], [__("Verified annual total"), "soe-num"]]
			.forEach(([x, cls]) => this.el("th", cls, x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const add = (label, t, key) => {
			t = t || {};
			const known = Number(t.known_records) || 0;
			const $tr = this.el("tr", Number(t.missing_records) ? "soe-row-review" : "").appendTo($tb);
			this.el("td", "", label).appendTo($tr);
			const $sub = this.el("td", "soe-num").append(known ? this.amount(t[key]) : this.amount(null, __("No allocated sources"))).appendTo($tr);
			if (known && Number(t.missing_records)) $sub.append(" ").append(this.badge(__("partial"), "amber"));
			this.el("td", "soe-num", t.known_records ?? "—").appendTo($tr);
			this.el("td", `soe-num ${Number(t.missing_records) ? "soe-text-red" : ""}`, t.missing_records ?? "—").appendTo($tr);
			this.el("td", "soe-num").append(this.amount(t.complete_source_total)).appendTo($tr);
			this.el("td", "soe-num").append(this.amount(t.verified_annual_total)).appendTo($tr);
		};
		r.financial_fields.forEach((f) => add((SOE_LINES[f] || { label: f }).label, row.financial_category_totals[f], "classified_subtotal"));
		add(__("Exempt income (reviewed)"), row.reviewed_exemption_totals, "known_subtotal");

		const $s = this.card().appendTo($c);
		this.heading($s, __("Allocation by payroll source"), this.el("span", "soe-muted soe-small", __("{0} of {1} allocated", [row.allocated_source_count ?? "—", row.source_record_count ?? "—"])));
		if (!row.sources.length) { this.el("div", "soe-empty-inline", __("No payroll sources included in totals.")).appendTo($s); return; }
		const $st = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($s));
		const $sh = this.el("tr").appendTo(this.el("thead").appendTo($st));
		[[__("Month"), ""], [__("Source"), ""], [__("Allocation"), ""], [__("Classified total"), "soe-num"], [__("Categories"), ""]].forEach(([x, cls]) => this.el("th", cls, x).appendTo($sh));
		const $sb = this.el("tbody").appendTo($st);
		this.sorted_sources(row).forEach((s) => {
			const $tr = this.el("tr").appendTo($sb);
			this.el("td", "soe-nowrap", this.month_label(s.payroll_month, true)).appendTo($tr);
			this.link(this.source_doctype(s.source_type), s.source_name, s.source_name).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
			this.badge(s.allocation_complete ? __("Allocated") : __("Not allocated"), s.allocation_complete ? "green" : "amber").appendTo(this.el("td").appendTo($tr));
			this.el("td", "soe-num").append(this.amount(s.classified_total)).appendTo($tr);
			const $cat = this.el("td").appendTo($tr);
			const known = Object.entries(s.financial_breakdown || {}).filter(([, x]) => !this.is_missing(x));
			if (!known.length) this.el("span", "soe-muted", "—").appendTo($cat);
			else {
				const $d = this.el("details", "soe-inline-details").appendTo($cat);
				this.el("summary", "", __("{0} categories", [known.length])).appendTo($d);
				known.forEach(([f, x]) => {
					const $l = this.el("div", "soe-small soe-split").appendTo($d);
					this.el("span", "", (SOE_LINES[f] || { label: f }).label).appendTo($l);
					this.amount(x).appendTo($l);
				});
			}
		});
	}

	sorted_sources(row) {
		return row.sources.slice().sort((a, b) => String(a.payroll_month).localeCompare(String(b.payroll_month)));
	}

	month_axis() {
		const start = frappe.datetime.str_to_obj(this.report.start_date || `${this.report.income_year - 1}-07-01`);
		const axis = [];
		for (let i = 0; i < 12; i++) {
			const d = new Date(start.getFullYear(), start.getMonth() + i, 1);
			axis.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`);
		}
		return axis;
	}

	coverage_legend($c) {
		const r = this.report;
		const $legend = this.el("div", "soe-legend-row").appendTo($c);
		Object.entries(SOE_COVERAGE).forEach(([status, m]) => {
			const $l = this.el("span", "soe-legend-item").appendTo($legend);
			this.el("span", `soe-cell soe-cov-${m.tone}`, m.short).attr("aria-hidden", "true").appendTo($l);
			this.el("span", "", m.label).appendTo($l);
			const n = (r.summary.coverage_summary || {})[status];
			if (n !== undefined) this.el("span", "soe-muted", `(${n})`).appendTo($l);
		});
		const $x = this.el("span", "soe-legend-item").appendTo($legend);
		this.el("span", "soe-cell soe-cov-blue soe-cell-excluded", "EX").appendTo($x);
		this.el("span", "", __("Excluded from totals (after cutoff)")).appendTo($x);
		const $ok = this.el("span", "soe-legend-item").appendTo($legend);
		this.el("span", "soe-dot soe-dot-ok").appendTo($ok);
		this.el("span", "", __("Evidence verified")).appendTo($ok);
		const $no = this.el("span", "soe-legend-item").appendTo($legend);
		this.el("span", "soe-dot soe-dot-no").appendTo($no);
		this.el("span", "", __("Not verified")).appendTo($no);
	}

	/** One coverage cell. Excluded sources are hatched and marked EX. */
	coverage_cell(row, month, m) {
		if (!m) return this.el("span", "soe-muted", "—").attr("title", __("No coverage information"));
		const meta = SOE_COVERAGE[m.status] || { short: "?", tone: "muted", label: m.status };
		const srcs = row.sources.filter((s) => String(s.payroll_month).slice(0, 10) === month);
		const excluded = m.sources.some((s) => s.included_in_totals === false);
		const has = m.sources.length > 0 || srcs.length > 0;
		const verified = srcs.length > 0 && srcs.every((s) => s.evidence_available);
		const title = `${this.month_label(month, true)}: ${meta.label}` + (excluded ? " · " + __("excluded from totals (after cutoff)") : "") + (srcs.length ? " · " + (verified ? __("evidence verified") : __("not verified")) : "");
		const $cell = this.el(has ? "button" : "span", `soe-cell soe-cov-${meta.tone} ${excluded ? "soe-cell-excluded" : ""}`, excluded ? "EX" : meta.short).attr("title", title);
		if (has) {
			$cell.attr({ type: "button", "aria-label": `${row.employee_name || row.employee}, ${title}` });
			if (srcs.length) this.el("span", `soe-dot ${verified ? "soe-dot-ok" : "soe-dot-no"}`).appendTo($cell);
			$cell.on("click", () => this.show_month(row, m, srcs));
		}
		return $cell;
	}

	render_coverage() {
		const r = this.report;
		const $c = this.card().appendTo(this.$body_tab);
		this.heading($c, __("Payroll coverage — July to June"), this.el("span", "soe-muted soe-small", this.year_range(r.income_year)));
		this.el("p", "soe-muted soe-small", __("A month shows which payroll source exists. The dot shows whether its annual evidence is verified. EX marks sources after the cutoff that are excluded from totals.")).appendTo($c);
		this.coverage_legend($c);
		if (!r.rows.length) { this.el("div", "soe-empty-inline", __("No employees with payroll in this income year.")).appendTo($c); return; }
		const axis = this.month_axis();
		const $t = this.el("table", "soe-table soe-matrix").appendTo(this.el("div", "soe-table-wrap").appendTo($c));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		this.el("th", "", __("Employee")).appendTo($h);
		axis.forEach((m) => this.el("th", "soe-center", this.month_label(m)).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const $foot = this.el("div").appendTo($c);
		const draw = () => {
			$tb.empty();
			const start = this.view.cov_page * SOE_PAGE_SIZE;
			r.rows.slice(start, start + SOE_PAGE_SIZE).forEach((row) => {
				const $tr = this.el("tr").appendTo($tb);
				const $n = this.el("td", "soe-nowrap").appendTo($tr);
				this.el("div", "", row.employee_name || row.employee).appendTo($n);
				this.el("div", "soe-muted soe-small", row.employee).appendTo($n);
				const by = Object.create(null);
				row.months.forEach((m) => (by[String(m.month).slice(0, 10)] = m));
				axis.forEach((month) => this.coverage_cell(row, month, by[month]).appendTo(this.el("td", "soe-center").appendTo($tr)));
			});
			$foot.empty();
			this.pager($foot, r.rows.length, this.view.cov_page, (p) => { this.view.cov_page = p; draw(); });
		};
		draw();
	}

	render_employee_coverage($c, row) {
		const $k = this.card().appendTo($c);
		this.heading($k, __("Payroll coverage — July to June"));
		this.coverage_legend($k);
		const by = Object.create(null);
		row.months.forEach((m) => (by[String(m.month).slice(0, 10)] = m));
		const $t = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($k));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[__("Month"), __("Status"), __("Sources"), __("In totals"), __("Annual evidence")].forEach((x) => this.el("th", "", x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		this.month_axis().forEach((month) => {
			const m = by[month];
			const $tr = this.el("tr").appendTo($tb);
			this.el("td", "soe-nowrap", this.month_label(month, true)).appendTo($tr);
			const $st = this.el("td", "soe-nowrap").appendTo($tr);
			this.coverage_cell(row, month, m).appendTo($st);
			if (m) this.el("span", "soe-small", " " + ((SOE_COVERAGE[m.status] || {}).label || m.status)).appendTo($st);
			const $src = this.el("td").appendTo($tr);
			const $inc = this.el("td").appendTo($tr);
			if (!m || !m.sources.length) { this.el("span", "soe-muted", "—").appendTo($src); this.el("span", "soe-muted", "—").appendTo($inc); }
			else m.sources.forEach((s) => {
				this.el("div").append(this.link(this.source_doctype(s.source_type), s.source_name, s.source_name)).appendTo($src);
				this.el("div").append(s.included_in_totals === false ? this.badge(__("Excluded — after cutoff"), "amber") : s.included_in_totals === true ? this.badge(__("Included"), "green") : this.el("span", "soe-muted", "—")).appendTo($inc);
			});
			const srcs = row.sources.filter((s) => String(s.payroll_month).slice(0, 10) === month);
			const $ev = this.el("td").appendTo($tr);
			if (!srcs.length) this.el("span", "soe-muted", "—").appendTo($ev);
			srcs.forEach((s) => this.badge(s.evidence_available ? __("Verified") : s.evidence_type || __("Unverified"), s.evidence_available ? "green" : "amber").appendTo(this.el("div").appendTo($ev)));
		});
	}

	show_month(row, m, srcs) {
		const d = new frappe.ui.Dialog({ title: __("{0} — {1}", [row.employee_name || row.employee, this.month_label(m.month, true)]), size: "large", fields: [{ fieldname: "body", fieldtype: "HTML" }] });
		const $b = $(d.fields_dict.body.wrapper).addClass("soe-root soe-dialog");
		const meta = SOE_COVERAGE[m.status] || { tone: "neutral", label: m.status };
		this.badge(meta.label, meta.tone === "red" ? "red" : "neutral").appendTo($b);
		m.sources.forEach((s) => {
			const $s = this.el("div", "soe-issue-line").appendTo($b);
			this.link(this.source_doctype(s.source_type), s.source_name, `${this.source_label(s.source_type)}: ${s.source_name}`).appendTo($s);
			if (s.source_row) this.el("div", "soe-muted soe-small soe-mono", __("Row {0}", [s.source_row])).appendTo($s);
			if (s.included_in_totals === false) this.el("div", "soe-text-amber soe-small", __("Excluded from financial totals: the payroll period ends after the reporting cutoff.")).appendTo($s);
		});
		if (srcs.length) this.source_table(row, srcs).appendTo($b);
		d.show();
	}

	render_details_tab($c, row) {
		const r = this.report;
		const $k = this.card().appendTo($c);
		this.heading($k, __("Detailed disclosures"));
		this.el("p", "soe-muted soe-small", __("Disclosures for categories the statement requires to be specified (transport, other allowances, personal expenses, passages, fringe benefits such as company car, housing or loans, and pensions). Details are only available for allocated sources and are shown exactly as recorded.")).appendTo($k);
		const unallocated = Number(row.unallocated_source_count);
		r.detail_fields.forEach((f) => {
			const list = row.financial_details[f] || [];
			const t = row.financial_category_totals[f] || {};
			const $d = this.el("details", "soe-category soe-cat-neutral").appendTo($k);
			if (list.length) $d.attr("open", true);
			const $s = this.el("summary", "soe-category-summary").appendTo($d);
			this.el("div", "soe-category-title", (SOE_LINES[f] || { label: f }).label).appendTo(this.el("div", "soe-category-text").appendTo($s));
			const $n = this.el("div", "soe-category-counts").appendTo($s);
			this.el("span", "soe-muted soe-small", __("{0} disclosure(s)", [list.length])).appendTo($n);
			if (Number(t.missing_records)) this.badge(__("{0} sources not allocated", [t.missing_records]), "amber").appendTo($n);
			const $body = this.el("div", "soe-category-body").appendTo($d);
			if (!list.length) {
				this.el("div", "soe-muted soe-small", unallocated ? __("No disclosures available — sources for this employee are not yet allocated. This does not mean the amount is zero.") : __("No disclosures recorded for this category.")).appendTo($body);
				return;
			}
			const $t = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($body));
			const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
			[[__("Description"), ""], [__("Month"), ""], [__("Payroll source"), ""], [__("Detail source"), ""], [__("Amount"), "soe-num"]].forEach(([x, cls]) => this.el("th", cls, x).appendTo($h));
			const $tb = this.el("tbody").appendTo($t);
			list.forEach((x) => {
				const $tr = this.el("tr").appendTo($tb);
				this.el("td", "", x.description || "—").appendTo($tr);
				this.el("td", "soe-nowrap", this.month_label(x.payroll_month, true)).appendTo($tr);
				const src = row.sources.find((s) => s.source_name === x.source_name);
				this.link(src ? this.source_doctype(src.source_type) : null, x.source_name, x.source_name).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
				this.el("td", "soe-muted soe-small", x.source || "—").appendTo($tr);
				this.el("td", "soe-num").append(this.amount(x.amount)).appendTo($tr);
			});
		});
	}

	render_evidence_tab($c, row) {
		const pg = row.prgf_totals, ts = row.tax_summary, ex = row.reviewed_exemption_totals;
		const $grid = this.el("div", "soe-grid-2").appendTo($c);

		const $id = this.card().appendTo($grid);
		this.heading($id, __("Employee identification"), this.badge(row.identity.identity_complete ? __("Complete") : __("Incomplete"), row.identity.identity_complete ? "green" : "red"));
		const $ik = this.el("div", "soe-kv").appendTo($id);
		const val = (v, fb) => (this.is_missing(v) ? this.el("span", "soe-error", fb || __("Missing")) : this.el("span", "", v));
		this.kv($ik, __("Surname"), val(row.identity.surname));
		this.kv($ik, __("Other names"), val(row.identity.other_names));
		this.kv($ik, __("MRA identifier (masked)"), val(row.identity.employee_id_masked), row.identity.id_type || __("Identification type missing"));
		this.kv($ik, __("National Identity Card No."), this.el("span", "soe-error", __("Requires configuration")), __("Separate NIC field is not returned by the preview"));
		this.kv($ik, __("Tax Account No."), this.el("span", "soe-error", __("Requires configuration")), __("TAN is not returned by the preview"));
		this.kv($ik, __("Start date of employment"), val(this.is_missing(row.employment.date_of_joining) ? null : this.date(row.employment.date_of_joining)), row.employment.historical_dates_verified ? __("Verified") : __("From Employee record — not verified"));
		if (!this.is_missing(row.employment.relieving_date)) this.kv($ik, __("Relieving date"), val(this.date(row.employment.relieving_date)));
		this.link("Employee", row.employee, __("Open Employee")).addClass("btn btn-default btn-sm soe-mt").appendTo($id);

		const $tax = this.card().appendTo($grid);
		this.heading($tax, __("Tax and reliefs"), this.badge(__("Not verified"), "amber"));
		const $tk = this.el("div", "soe-kv").appendTo($tax);
		this.kv($tk, __("Recorded PAYE (withheld per payroll)"), this.amount(ts.recorded_paye ?? row.recorded_paye));
		this.kv($tk, __("Verified annual PAYE"), this.amount(ts.verified_annual_paye ?? row.verified_annual_paye));
		this.kv($tk, __("PAYE remitted to the MRA"), this.amount(ts.paye_remitted), __("Remittance is not verified by this preview"));
		this.kv($tk, __("Recorded EDF"), this.amount(row.recorded_edf), row.edf_status || "");
		this.kv($tk, __("Verified EDF relief"), this.amount(ts.verified_annual_edf));
		this.kv($tk, __("Reviewed exempt income"), Number(ex.known_records) ? this.amount(ex.known_subtotal) : this.amount(null), __("{0} known · {1} missing", [ex.known_records ?? "—", ex.missing_records ?? "—"]));
		this.kv($tk, __("Emoluments after exemptions (backend)"), this.amount(ts.emoluments_after_exemptions));

		const $p = this.card().appendTo($c);
		this.heading($p, __("PRGF evidence"), this.badge(pg.payment_verified && pg.remittance_verified ? __("Verified") : __("Not verified"), pg.payment_verified && pg.remittance_verified ? "green" : "amber"));
		const $pk = this.el("div", "soe-kv soe-kv-2").appendTo($p);
		this.kv($pk, __("Recorded PRGF"), this.amount(pg.recorded_subtotal), __("{0} of {1} sources recorded", [pg.recorded_source_count ?? "—", pg.source_count ?? "—"]));
		this.kv($pk, __("Reviewed PRGF"), this.amount(pg.reviewed_subtotal), __("{0} reviewed · {1} unreviewed", [pg.reviewed_source_count ?? "—", pg.unreviewed_source_count ?? "—"]));
		this.kv($pk, __("Complete recorded total"), this.amount(pg.complete_recorded_source_total));
		this.kv($pk, __("Complete reviewed total"), this.amount(pg.complete_reviewed_source_total));
		this.kv($pk, __("Verified annual PRGF"), this.amount(row.verified_annual_prgf ?? pg.verified_annual_prgf));
		this.kv($pk, __("Payment / remittance"), this.el("span", "", `${pg.payment_verified ? __("Paid: verified") : __("Paid: not verified")} · ${pg.remittance_verified ? __("Remitted: verified") : __("Remitted: not verified")}`));

		const $s = this.card().appendTo($c);
		this.heading($s, __("Payroll sources and verification documents"), this.el("span", "soe-muted soe-small", __("{0} included", [row.sources.length])));
		if (row.sources.length) this.source_table(row, this.sorted_sources(row)).appendTo($s);
		else this.el("div", "soe-empty-inline", __("No payroll sources included in totals.")).appendTo($s);

		if (row.excluded.length) {
			const $x = this.card("soe-tone-border-amber").appendTo($c);
			this.heading($x, __("Payroll sources excluded from financial totals"), this.badge(__("After cutoff"), "amber"));
			this.el("p", "soe-muted soe-small", __("These payroll periods end after the reporting cutoff. They are listed for review and are not included in any amount on this page.")).appendTo($x);
			const $ul = this.el("ul", "soe-reqs").appendTo($x);
			row.excluded.forEach((s) => {
				const $li = this.el("li").appendTo($ul);
				this.el("span", "", this.month_label(s.month, true) + " · ").appendTo($li);
				this.link(this.source_doctype(s.source_type), s.source_name, s.source_name).appendTo($li);
			});
		}
	}

	source_table(row, sources) {
		const $wrap = this.el("div", "soe-table-wrap");
		const $t = this.el("table", "soe-table").appendTo($wrap);
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[[__("Month"), ""], [__("Source"), ""], [__("Evidence"), ""], [__("Annual verification"), ""], [__("SOE verification"), ""],
			[__("Recorded PRGF"), "soe-num"], [__("Reviewed PRGF"), "soe-num"], [__("Recorded PAYE"), "soe-num"], [__("Reviewed exempt"), "soe-num"], [__("Issues"), ""], ["", ""]]
			.forEach(([x, cls]) => this.el("th", cls, x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		sources.forEach((s) => {
			const $tr = this.el("tr", s.evidence_available ? "" : "soe-row-review").appendTo($tb);
			this.el("td", "soe-nowrap", this.month_label(s.payroll_month, true)).appendTo($tr);
			const $d = this.el("td", "soe-nowrap").appendTo($tr);
			this.link(this.source_doctype(s.source_type), s.source_name, s.source_name).appendTo($d);
			this.el("div", "soe-muted soe-small", this.source_label(s.source_type)).appendTo($d);
			this.badge(s.evidence_available ? __("Verified") : s.evidence_type || __("Unverified"), s.evidence_available ? "green" : "amber").appendTo(this.el("td").appendTo($tr));
			this.link(SOE_ANNUAL_VERIFICATION, s.verification_document, s.verification_document || __("None")).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
			this.link(SOE_VERIFICATION, s.soe_verification_document, s.soe_verification_document || __("None")).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
			this.el("td", "soe-num").append(this.amount(s.recorded_prgf)).appendTo($tr);
			this.el("td", "soe-num").append(this.amount(s.reviewed_prgf)).appendTo($tr);
			this.el("td", "soe-num").append(this.amount(s.recorded_paye)).appendTo($tr);
			this.el("td", "soe-num").append(this.amount(s.reviewed_exempt_amount)).appendTo($tr);
			const $i = this.el("td").appendTo($tr);
			if (s.issues.length) {
				const $det = this.el("details", "soe-inline-details").appendTo($i);
				this.el("summary", "soe-text-red", __("{0} issue(s)", [s.issues.length])).appendTo($det);
				s.issues.forEach((x) => this.el("div", "soe-small", this.issue_text(x)).appendTo($det));
			} else this.el("span", "soe-muted", "—").appendTo($i);
			this.verification_action(s).appendTo(this.el("td", "soe-nowrap").appendTo($tr));
		});
		return $wrap;
	}

	/** Opens existing documents or starts an unsaved draft. Never saves, submits or approves. */
	verification_action(s) {
		if (s.soe_verification_document) return this.link(SOE_VERIFICATION, s.soe_verification_document, __("Open SOE verification")).addClass("btn btn-xs btn-default");
		if (s.verification_document) {
			if (!frappe.model.can_create(SOE_VERIFICATION) && !frappe.model.can_read(SOE_VERIFICATION)) return this.el("span", "soe-muted soe-small", __("No permission"));
			return this.el("button", "btn btn-xs btn-primary", __("SOE verification"))
				.attr({ type: "button", title: __("Open or start an SOE verification from the approved annual verification") })
				.on("click", () => this.open_soe_verification(s));
		}
		const doctype = this.source_doctype(s.source_type);
		if (!doctype) return this.el("span", "soe-muted", "—");
		if (!frappe.model.can_create(SOE_ANNUAL_VERIFICATION) && !frappe.model.can_read(SOE_ANNUAL_VERIFICATION)) return this.el("span", "soe-muted soe-small", __("No permission"));
		return this.el("button", "btn btn-xs btn-default", __("Annual verification"))
			.attr({ type: "button", title: __("An approved annual verification is required before SOE verification") })
			.on("click", () => this.open_annual_verification(s, doctype === "Salary Slip"));
	}

	async find_existing(doctype, filters) {
		try {
			const res = await frappe.db.get_list(doctype, { filters: Object.assign({ docstatus: ["<", 2] }, filters), fields: ["name"], order_by: "modified desc", limit: 1 });
			return res && res.length ? res[0].name : null;
		} catch (e) {
			return null;
		}
	}

	async open_soe_verification(s) {
		const existing = await this.find_existing(SOE_VERIFICATION, { annual_verification: s.verification_document });
		if (existing) return frappe.set_route("Form", SOE_VERIFICATION, existing);
		if (!frappe.model.can_create(SOE_VERIFICATION)) return frappe.msgprint(__("You do not have permission to create a {0}.", [__(SOE_VERIFICATION)]));
		// Only the approved annual verification is set; the DocType resolves employee, company and month.
		frappe.new_doc(SOE_VERIFICATION, { annual_verification: s.verification_document });
	}

	async open_annual_verification(s, is_slip) {
		const link_field = is_slip ? "salary_slip" : "payroll_opening";
		const existing = await this.find_existing(SOE_ANNUAL_VERIFICATION, { [link_field]: s.source_name, payroll_month: s.payroll_month });
		if (existing) return frappe.set_route("Form", SOE_ANNUAL_VERIFICATION, existing);
		if (!frappe.model.can_create(SOE_ANNUAL_VERIFICATION)) return frappe.msgprint(__("You do not have permission to create a {0}.", [__(SOE_ANNUAL_VERIFICATION)]));
		frappe.new_doc(SOE_ANNUAL_VERIFICATION, { source_type: is_slip ? "Salary Slip" : "Payroll Opening", [link_field]: s.source_name, payroll_month: s.payroll_month });
	}

	// ------------------------------------------------------------------ Review Centre

	render_review($parent, review, company_level) {
		const r = this.report;
		const $c = this.card().appendTo($parent);
		const is = r.issue_summary || {};
		this.heading($c, __("Review Centre"), company_level
			? this.el("span", "soe-muted soe-small", __("{0} issue occurrences · {1} distinct issues · {2} employees with blocking issues", [is.issue_occurrence_count ?? "—", is.distinct_issue_count ?? "—", is.employees_with_blocking_issues ?? "—"]))
			: null);
		this.el("p", "soe-muted soe-small", __("Issues are grouped by the action that resolves them. Nothing here resolves or dismisses an issue; correct the source record and refresh the preview.")).appendTo($c);
		if (!review.length) { this.el("div", "soe-empty-inline", __("No review issues were returned.")).appendTo($c); return; }
		review.forEach((cat) => {
			const tone = cat.def.key === "other" ? "neutral" : ["identification", "employer", "missing", "issuance"].includes(cat.def.key) ? "red" : "amber";
			const $d = this.el("details", `soe-category soe-cat-${tone}`).appendTo($c);
			const $s = this.el("summary", "soe-category-summary").appendTo($d);
			const $t = this.el("div", "soe-category-text").appendTo($s);
			this.el("div", "soe-category-title", cat.def.label).appendTo($t);
			this.el("div", "soe-muted soe-small", cat.def.action).appendTo($t);
			const $n = this.el("div", "soe-category-counts").appendTo($s);
			if (cat.employees.size && company_level) this.badge(__("{0} employee(s)", [cat.employees.size]), tone).appendTo($n);
			if (cat.employer) this.badge(__("Employer"), tone).appendTo($n);
			this.el("span", "soe-muted soe-small", __("{0} occurrence(s) · {1} issue type(s)", [cat.occurrences, cat.codes.length])).appendTo($n);
			const $body = this.el("div", "soe-category-body").appendTo($d);
			let rendered = false;
			$d.on("toggle", () => {
				if (!$d.prop("open") || rendered) return;
				rendered = true;
				cat.codes.forEach((g) => this.review_group(g, company_level).appendTo($body));
				if (cat.def.key === "employer") this.el("button", "btn btn-xs btn-default", __("Open Company Setup")).attr("type", "button").on("click", () => this.open_company_setup(r.employer.company_setup)).appendTo($body);
			});
		});
	}

	review_group(g, company_level) {
		const $g = this.el("details", "soe-issue-group");
		const $s = this.el("summary", "soe-issue-group-head").appendTo($g);
		this.el("strong", "", g.message).appendTo($s);
		this.el("div", "soe-muted soe-small soe-mono", [g.code, g.severity, __("{0} occurrence(s)", [g.items.length]), g.employees.size ? __("{0} employee(s)", [g.employees.size]) : __("employer")].filter(Boolean).join(" · ")).appendTo($s);
		const $list = this.el("div", "soe-record-list").appendTo($g);
		let shown = false;
		$g.on("toggle", () => {
			if (!$g.prop("open") || shown) return;
			shown = true;
			const by = new Map();
			g.items.forEach(({ issue, row }) => {
				const k = row ? row.employee : "__employer__";
				if (!by.has(k)) by.set(k, { row, issues: [] });
				by.get(k).issues.push(issue);
			});
			by.forEach(({ row, issues }) => {
				const $rec = this.el("div", "soe-record").appendTo($list);
				if (row && company_level) {
					this.link("Employee", row.employee, `${row.employee} · ${row.employee_name || ""}`).appendTo($rec);
					this.el("button", "btn btn-xs btn-default", __("Preview")).attr("type", "button").on("click", () => this.show_employee(row)).appendTo($rec);
				} else if (!row) this.el("span", "", __("Employer")).appendTo($rec);
				const $chips = this.el("div", "soe-chips").appendTo($rec);
				issues.forEach((i) => {
					if (!i.month && !i.source_name && !i.source_field) return;
					const $chip = this.el("span", "soe-chip").appendTo($chips);
					if (i.month) this.el("span", "", this.month_label(i.month)).appendTo($chip);
					if (i.source_name) $chip.append(" ").append(this.link(this.issue_doctype(i, row), i.source_name, i.source_name));
					if (i.source_field) this.el("span", "soe-muted soe-mono", ` ${i.source_field}`).appendTo($chip);
				});
			});
		});
		return $g;
	}

	// ------------------------------------------------------------------ employer totals

	render_totals() {
		const r = this.report, s = r.summary, pg = r.prgf_totals, rec = r.reconciliation;
		const $c = this.card().appendTo(this.$body_tab);
		this.heading($c, __("Recorded payroll totals"), this.badge(__("Recorded, not verified"), "amber"));
		const $kv = this.el("div", "soe-kv").appendTo($c);
		const has = Number(s.source_record_count) > 0;
		const recv = (v) => (has ? this.amount(v) : this.amount(null, __("No payroll sources")));
		this.kv($kv, __("Recorded gross earnings"), recv(s.recorded_gross));
		this.kv($kv, __("Classified subtotal"), Number(s.allocated_source_count) ? this.amount(s.classified_subtotal) : this.amount(null, __("No sources allocated")), __("Allocated sources only — not complete annual emoluments"));
		this.kv($kv, __("Recorded PAYE"), recv(s.recorded_paye), __("Withheld per payroll — not verified as remitted"));
		this.kv($kv, __("Recorded PRGF"), recv(s.recorded_prgf));
		this.kv($kv, __("Reviewed PRGF"), this.amount(s.reviewed_prgf), __("{0} of {1} sources reviewed", [pg.reviewed_source_count ?? "—", pg.source_count ?? "—"]));
		this.kv($kv, __("Recorded EDF"), Number(s.edf_known_count) ? this.amount(s.recorded_edf) : this.amount(null), __("{0} known · {1} missing", [s.edf_known_count || 0, s.edf_missing_count || 0]));
		this.kv($kv, __("Verified annual total"), this.amount(s.verified_annual_total));
		this.kv($kv, __("Verified annual PAYE"), this.amount(s.verified_annual_paye));
		this.kv($kv, __("Verified annual PRGF"), this.amount(s.verified_annual_prgf));

		const $st = this.card().appendTo(this.$body_tab);
		this.heading($st, __("Verification status"));
		this.el("p", "soe-muted soe-small", __("None of these checks is performed by the preview. Recorded PAYE and PRGF are not evidence that amounts were paid or remitted.")).appendTo($st);
		const $t = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($st));
		const $h = this.el("tr").appendTo(this.el("thead").appendTo($t));
		[__("Check"), __("Status")].forEach((x) => this.el("th", "", x).appendTo($h));
		const $tb = this.el("tbody").appendTo($t);
		const status = (label, ok) => {
			const $tr = this.el("tr").appendTo($tb);
			this.el("td", "", label).appendTo($tr);
			this.badge(ok === true ? __("Verified") : ok === false ? __("Not verified") : __("Not reported"), ok === true ? "green" : ok === false ? "red" : "neutral").appendTo(this.el("td").appendTo($tr));
		};
		status(__("General ledger"), rec.gl_reconciled);
		status(__("Bank payments"), rec.bank_reconciled);
		status(__("PAYE remittance to the MRA"), rec.mra_remittance_reconciled);
		status(__("PRGF payment"), pg.payment_verified);
		status(__("PRGF remittance"), pg.remittance_verified);
		status(__("Actual payment date attribution"), r.actual_payment_attribution_verified);

		const $fc = this.card().appendTo(this.$body_tab);
		this.heading($fc, __("SOE financial categories — employer totals"));
		const $ft = this.el("table", "soe-table").appendTo(this.el("div", "soe-table-wrap").appendTo($fc));
		const $fh = this.el("tr").appendTo(this.el("thead").appendTo($ft));
		[[__("Category"), ""], [__("Classified subtotal"), "soe-num"], [__("Allocated"), "soe-num"], [__("Missing"), "soe-num"], [__("Complete source total"), "soe-num"], [__("Verified annual total"), "soe-num"]].forEach(([x, cls]) => this.el("th", cls, x).appendTo($fh));
		const $fb = this.el("tbody").appendTo($ft);
		r.financial_fields.forEach((f) => {
			const t = r.financial_category_totals[f] || {};
			const $tr = this.el("tr", Number(t.missing_records) ? "soe-row-review" : "").appendTo($fb);
			this.el("td", "", (SOE_LINES[f] || { label: f }).label).appendTo($tr);
			this.el("td", "soe-num").append(Number(t.known_records) ? this.amount(t.classified_subtotal) : this.amount(null, __("No allocated sources"))).appendTo($tr);
			this.el("td", "soe-num", t.known_records ?? "—").appendTo($tr);
			this.el("td", `soe-num ${Number(t.missing_records) ? "soe-text-red" : ""}`, t.missing_records ?? "—").appendTo($tr);
			this.el("td", "soe-num").append(this.amount(t.complete_source_total)).appendTo($tr);
			this.el("td", "soe-num").append(this.amount(t.verified_annual_total)).appendTo($tr);
		});

		const $ei = this.card().appendTo(this.$body_tab);
		this.heading($ei, __("Employer issues"), this.el("span", "soe-muted soe-small", r.employer.issues.length));
		if (!r.employer.issues.length) this.el("div", "soe-empty-inline", __("None.")).appendTo($ei);
		r.employer.issues.forEach((i) => {
			const $l = this.el("div", "soe-issue-line").appendTo($ei);
			this.el("strong", "", this.issue_text(i)).appendTo($l);
			this.el("div", "soe-muted soe-small soe-mono", [i.code, i.severity, i.source_field].filter(Boolean).join(" · ")).appendTo($l);
		});
	}

	// ------------------------------------------------------------------ styles

	add_styles() {
		if (document.getElementById("soe-page-styles")) return;
		const css = `.soe-page .container { max-width: 100% !important; width: 100% !important; }
.soe-page .soe-range-label { align-self: center; padding: 0 8px; white-space: nowrap; }
.soe-root {
	--soe-gap: 16px; --soe-radius: 10px;
	--soe-red: #b91c1c; --soe-red-bg: #fef2f2; --soe-red-bd: #fecaca;
	--soe-amber: #92400e; --soe-amber-bg: #fffbeb; --soe-amber-bd: #fde68a;
	--soe-green: #166534; --soe-green-bg: #f0fdf4; --soe-green-bd: #bbf7d0;
	--soe-blue: #1e40af; --soe-blue-bg: #eff6ff; --soe-blue-bd: #bfdbfe;
	--soe-teal: #115e59; --soe-teal-bg: #f0fdfa; --soe-teal-bd: #99f6e4;
	--soe-purple: #6b21a8; --soe-purple-bg: #faf5ff; --soe-purple-bd: #e9d5ff;
	display: flex; flex-direction: column; gap: var(--soe-gap); padding: 8px 0 40px; color: var(--text-color); font-size: 13px;
}
html[data-theme="dark"] .soe-root {
	--soe-red: #fca5a5; --soe-red-bg: rgba(239,68,68,.12); --soe-red-bd: rgba(239,68,68,.35);
	--soe-amber: #fcd34d; --soe-amber-bg: rgba(245,158,11,.12); --soe-amber-bd: rgba(245,158,11,.35);
	--soe-green: #86efac; --soe-green-bg: rgba(34,197,94,.12); --soe-green-bd: rgba(34,197,94,.35);
	--soe-blue: #93c5fd; --soe-blue-bg: rgba(59,130,246,.12); --soe-blue-bd: rgba(59,130,246,.35);
	--soe-teal: #5eead4; --soe-teal-bg: rgba(20,184,166,.12); --soe-teal-bd: rgba(20,184,166,.35);
	--soe-purple: #d8b4fe; --soe-purple-bg: rgba(168,85,247,.12); --soe-purple-bd: rgba(168,85,247,.35);
}
.soe-root .soe-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--soe-radius); padding: 18px; min-width: 0; }
.soe-root .soe-card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; flex-wrap: wrap; }
.soe-root .soe-card-title { margin: 0; font-size: 15px; font-weight: 600; color: var(--heading-color, var(--text-color)); }
.soe-root .soe-muted { color: var(--text-muted); }
.soe-root .soe-small { font-size: 12px; }
.soe-root .soe-mono { font-family: var(--font-family-monospace, monospace); }
.soe-root .soe-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.soe-root .soe-center { text-align: center; }
.soe-root .soe-nowrap { white-space: nowrap; }
.soe-root .soe-empty { padding: 32px; text-align: center; color: var(--text-muted); background: var(--card-bg); border: 1px dashed var(--border-color); border-radius: var(--soe-radius); }
.soe-root .soe-empty-inline { padding: 16px 0; color: var(--text-muted); text-align: center; }
.soe-root .soe-header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.soe-root .soe-header-badges { display: flex; gap: 8px; flex-wrap: wrap; }
.soe-root .soe-eyebrow { color: var(--text-muted); }
.soe-root .soe-title { margin: 2px 0 4px; font-size: 20px; font-weight: 700; }
.soe-root .soe-notice { padding: 12px 16px; border-radius: var(--soe-radius); border: 1px solid; }
.soe-root .soe-badge { display: inline-flex; align-items: center; font-size: 11.5px; font-weight: 600; padding: 3px 10px; border-radius: 999px; border: 1px solid transparent; white-space: nowrap; }
.soe-root .soe-tone-red { color: var(--soe-red); background: var(--soe-red-bg); border-color: var(--soe-red-bd); }
.soe-root .soe-tone-amber { color: var(--soe-amber); background: var(--soe-amber-bg); border-color: var(--soe-amber-bd); }
.soe-root .soe-tone-green { color: var(--soe-green); background: var(--soe-green-bg); border-color: var(--soe-green-bd); }
.soe-root .soe-tone-blue { color: var(--soe-blue); background: var(--soe-blue-bg); border-color: var(--soe-blue-bd); }
.soe-root .soe-tone-neutral { color: var(--text-color); background: var(--control-bg); border-color: var(--border-color); }
.soe-root .soe-tone-border-red { border-color: var(--soe-red-bd); }
.soe-root .soe-text-red, .soe-root .soe-error { color: var(--soe-red); }
.soe-root .soe-text-red { font-weight: 600; }
.soe-root .soe-grid-2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--soe-gap); align-items: stretch; }
.soe-root .soe-reqs { margin: 6px 0 0; padding-left: 18px; }
.soe-root .soe-reqs li { margin: 3px 0; }
.soe-root .soe-actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 14px; }
.soe-root .soe-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 16px; }
.soe-root .soe-fields-4 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.soe-root .soe-field-label { font-size: 12px; color: var(--text-muted); margin-bottom: 3px; }
.soe-root .soe-field-value { border: 1px solid var(--border-color); background: var(--control-bg); border-radius: 6px; padding: 7px 10px; min-height: 34px; overflow-wrap: anywhere; }
.soe-root .soe-field-value.soe-missing { border-color: var(--soe-red); background: var(--soe-red-bg); color: var(--soe-red); font-style: italic; }
.soe-root .soe-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.soe-root .soe-stat { background: var(--card-bg); border: 1px solid var(--border-color); border-top-width: 3px; border-radius: var(--soe-radius); padding: 14px 16px; }
.soe-root .soe-stat-red { border-top-color: var(--soe-red); }
.soe-root .soe-stat-amber { border-top-color: #d97706; }
.soe-root .soe-stat-green { border-top-color: #16a34a; }
.soe-root .soe-stat-label { font-size: 12px; color: var(--text-muted); }
.soe-root .soe-stat-value { font-size: 20px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.soe-root .soe-stat-value .soe-na { font-size: 13px; font-weight: 500; }
.soe-root .soe-stat-sub { font-size: 11.5px; color: var(--text-muted); }
.soe-root .soe-na { display: inline-block; font-size: 11px; font-style: italic; color: var(--text-muted); border: 1px dashed var(--border-color); border-radius: 4px; padding: 1px 6px; white-space: nowrap; }
.soe-root .soe-zero { color: var(--text-muted); }
.soe-root .soe-tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border-color); flex-wrap: wrap; }
.soe-root .soe-tab { background: none; border: 0; border-bottom: 2px solid transparent; padding: 10px 14px; font-weight: 600; color: var(--text-muted); display: inline-flex; gap: 8px; align-items: center; cursor: pointer; }
.soe-root .soe-tab.active { color: var(--text-color); border-bottom-color: var(--primary, #2490ef); }
.soe-root .soe-tab:focus-visible, .soe-root .soe-sortable:focus-visible, .soe-root .soe-cell:focus-visible { outline: 2px solid var(--primary, #2490ef); outline-offset: 2px; }
.soe-root .soe-tab-count { font-size: 11px; background: var(--control-bg); border-radius: 999px; padding: 1px 8px; }
.soe-root .soe-tab-body { display: flex; flex-direction: column; gap: var(--soe-gap); }
.soe-root .soe-toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin: 4px 0 12px; }
.soe-root .soe-search { max-width: 320px; }
.soe-root .soe-select { max-width: 260px; }
.soe-root .soe-table-wrap { overflow-x: auto; border: 1px solid var(--border-color); border-radius: 8px; }
.soe-root .soe-table { width: 100%; border-collapse: collapse; }
.soe-root .soe-table th { background: var(--subtle-fg, var(--control-bg)); color: var(--text-muted); font-size: 12px; font-weight: 600; text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
.soe-root .soe-table th.soe-num { text-align: right; }
.soe-root .soe-table th.soe-center { text-align: center; }
.soe-root .soe-table td { padding: 9px 10px; border-bottom: 1px solid var(--border-color); vertical-align: middle; }
.soe-root .soe-table tbody tr:last-child td { border-bottom: 0; }
.soe-root .soe-table tbody tr:hover td { background: var(--subtle-accent, var(--control-bg)); }
.soe-root .soe-row-review td:first-child { box-shadow: inset 3px 0 0 var(--soe-red); }
.soe-root .soe-sortable { cursor: pointer; user-select: none; }
.soe-root .soe-sort { font-size: 10px; }
.soe-root .soe-legend { margin-top: 8px; }
.soe-root .soe-link { color: var(--text-color); text-decoration: underline; text-decoration-color: var(--border-color); text-underline-offset: 3px; }
.soe-root .soe-link:hover { text-decoration-color: currentColor; }
.soe-root .soe-pager { display: flex; gap: 10px; align-items: center; justify-content: flex-end; margin-top: 10px; }
.soe-root .soe-matrix td, .soe-root .soe-matrix th { padding: 6px; }
.soe-root .soe-cell { position: relative; display: inline-flex; align-items: center; justify-content: center; min-width: 34px; height: 26px; border-radius: 6px; font-size: 11px; font-weight: 700; border: 1px solid transparent; padding: 0 4px; }
.soe-root button.soe-cell { cursor: pointer; }
.soe-root .soe-cov-blue { color: var(--soe-blue); background: var(--soe-blue-bg); border-color: var(--soe-blue-bd); }
.soe-root .soe-cov-teal { color: var(--soe-teal); background: var(--soe-teal-bg); border-color: var(--soe-teal-bd); }
.soe-root .soe-cov-purple { color: var(--soe-purple); background: var(--soe-purple-bg); border-color: var(--soe-purple-bd); }
.soe-root .soe-cov-red { color: var(--soe-red); background: var(--soe-red-bg); border-color: var(--soe-red); }
.soe-root .soe-cov-muted { color: var(--text-muted); background: var(--control-bg); }
.soe-root .soe-cov-empty { color: var(--text-muted); background: transparent; border: 1px dashed var(--border-color); }
.soe-root .soe-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; }
.soe-root .soe-cell .soe-dot { position: absolute; top: 2px; right: 2px; width: 6px; height: 6px; }
.soe-root .soe-dot-ok { background: #16a34a; }
.soe-root .soe-dot-no { background: #d97706; }
.soe-root .soe-legend-row { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 4px 0 12px; }
.soe-root .soe-legend-item { display: inline-flex; gap: 6px; align-items: center; }
.soe-root .soe-category { border: 1px solid var(--border-color); border-left-width: 4px; border-radius: 8px; margin-top: 10px; }
.soe-root .soe-cat-red { border-left-color: var(--soe-red); }
.soe-root .soe-cat-amber { border-left-color: #d97706; }
.soe-root .soe-cat-neutral { border-left-color: var(--text-muted); }
.soe-root .soe-category-summary { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px; cursor: pointer; list-style: none; }
.soe-root .soe-category-summary::-webkit-details-marker, .soe-root .soe-issue-group-head::-webkit-details-marker { display: none; }
.soe-root .soe-category-summary::before, .soe-root .soe-issue-group-head::before { content: "▸"; color: var(--text-muted); transition: transform .15s; }
.soe-root .soe-category[open] > .soe-category-summary::before, .soe-root .soe-issue-group[open] > .soe-issue-group-head::before { transform: rotate(90deg); }
.soe-root .soe-category-text { flex: 1; min-width: 0; }
.soe-root .soe-category-title { font-weight: 600; }
.soe-root .soe-category-counts { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
.soe-root .soe-category-body { padding: 0 14px 12px; display: flex; flex-direction: column; gap: 8px; }
.soe-root .soe-issue-group { background: var(--control-bg); border-radius: 6px; padding: 10px 12px; }
.soe-root .soe-issue-group-head { cursor: pointer; list-style: none; display: grid; grid-template-columns: auto 1fr; column-gap: 8px; }
.soe-root .soe-issue-group-head > :not(:first-child) { grid-column: 2; }
.soe-root .soe-record-list { margin-top: 8px; }
.soe-root .soe-record { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; padding: 6px 0; border-top: 1px solid var(--border-color); }
.soe-root .soe-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.soe-root .soe-chip { font-size: 11.5px; padding: 2px 8px; border-radius: 999px; background: var(--card-bg); border: 1px solid var(--border-color); }
.soe-root .soe-issue-line { padding: 8px 0; border-bottom: 1px solid var(--border-color); display: flex; flex-direction: column; gap: 4px; }
.soe-root .soe-technical > summary { cursor: pointer; }
.soe-root .soe-technical-body { margin-top: 10px; }
.soe-root .soe-inline-details summary { cursor: pointer; }
.soe-root .soe-kv { display: flex; flex-direction: column; }
.soe-root .soe-kv-row { display: flex; justify-content: space-between; gap: 16px; padding: 9px 0; border-bottom: 1px solid var(--border-color); }
.soe-root .soe-kv-value { text-align: right; }
.soe-root .soe-dialog-title { font-size: 13px; font-weight: 600; margin: 16px 0 8px; }
.soe-dialog.soe-root { padding: 0; }
@media (max-width: 1100px) {
	.soe-root .soe-grid-2 { grid-template-columns: minmax(0, 1fr); }
	.soe-root .soe-fields-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
	.soe-root .soe-fields, .soe-root .soe-fields-4 { grid-template-columns: minmax(0, 1fr); }
	.soe-root .soe-search, .soe-root .soe-select { max-width: none; }
}
.soe-root .soe-dash { color: var(--text-muted); font-variant-numeric: tabular-nums; cursor: help; }
.soe-root .soe-text-amber { color: var(--soe-amber); }
.soe-root .soe-tone-border-amber { border-color: var(--soe-amber-bd); }
.soe-root .soe-cell-excluded { background-image: repeating-linear-gradient(135deg, transparent 0 4px, rgba(217,119,6,.25) 4px 6px); border-style: dashed; border-color: #d97706; }
.soe-root .soe-statement-actions { margin: 0 0 12px; }
.soe-root .soe-statement-grid { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 16px; align-items: start; }
.soe-root .soe-paper-wrap { overflow: auto; background: var(--control-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; max-height: 75vh; }
.soe-root .soe-paper-wrap .soe-sheet { box-shadow: 0 1px 6px rgba(0,0,0,.18); }
.soe-root .soe-side { position: sticky; top: 0; }
.soe-root .soe-kv-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 24px; }
.soe-root .soe-split { display: flex; justify-content: space-between; gap: 12px; }
.soe-root .soe-mt { margin-top: 12px; }
@media (max-width: 1100px) { .soe-root .soe-statement-grid { grid-template-columns: minmax(0, 1fr); } .soe-root .soe-side { position: static; } }
@media (max-width: 640px) { .soe-root .soe-kv-2 { grid-template-columns: minmax(0, 1fr); } }
${this.sheet_css(".soe-root .soe-doc")}`;
		$("<style>").attr("id", "soe-page-styles").text(css).appendTo("head");
	}
}
