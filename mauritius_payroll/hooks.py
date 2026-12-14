app_name = "mauritius_payroll"
app_title = "Mauritius Payroll"
app_publisher = "GoTech"
app_description = "Mauritius Payroll"
app_email = "julie@gotechmu.com"
app_license = "unlicense"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "mauritius_payroll",
# 		"logo": "/assets/mauritius_payroll/logo.png",
# 		"title": "Mauritius Payroll",
# 		"route": "/mauritius_payroll",
# 		"has_permission": "mauritius_payroll.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/mauritius_payroll/css/mauritius_payroll.css"
# app_include_js = "/assets/mauritius_payroll/js/mauritius_payroll.js"

# include js, css files in header of web template
# web_include_css = "/assets/mauritius_payroll/css/mauritius_payroll.css"
# web_include_js = "/assets/mauritius_payroll/js/mauritius_payroll.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "mauritius_payroll/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
    "Additional Salary": "public/js/additional_salary.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "mauritius_payroll/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "mauritius_payroll.utils.jinja_methods",
# 	"filters": "mauritius_payroll.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "mauritius_payroll.install.before_install"
# after_install = "mauritius_payroll.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "mauritius_payroll.uninstall.before_uninstall"
# after_uninstall = "mauritius_payroll.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "mauritius_payroll.utils.before_app_install"
# after_app_install = "mauritius_payroll.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "mauritius_payroll.utils.before_app_uninstall"
# after_app_uninstall = "mauritius_payroll.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "mauritius_payroll.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "mauritius_payroll.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["mauritius_payroll.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"mauritius_payroll.tasks.all"
# 	],
# 	"daily": [
# 		"mauritius_payroll.tasks.daily"
# 	],
# 	"hourly": [
# 		"mauritius_payroll.tasks.hourly"
# 	],
# 	"weekly": [
# 		"mauritius_payroll.tasks.weekly"
# 	],
# 	"monthly": [
# 		"mauritius_payroll.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "mauritius_payroll.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "mauritius_payroll.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "mauritius_payroll.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "mauritius_payroll.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["mauritius_payroll.utils.before_request"]
# after_request = ["mauritius_payroll.utils.after_request"]

# Job Events
# ----------
# before_job = ["mauritius_payroll.utils.before_job"]
# after_job = ["mauritius_payroll.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"mauritius_payroll.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

regional_overrides = {
    "Mauritius": {
        "hrms.payroll.doctype.salary_slip.salary_slip.apply_regional_deductions":
            "mauritius_payroll.payroll.salary_slip.apply_regional_deductions"
    }
}


doc_events = {

    "Additional Salary": {
        "validate": [
            (
                "mauritius_payroll.payroll.arrears."
                "validate_mauritius_arrear"
            ),
            (
                "mauritius_payroll.payroll.arrear_snapshot."
                "protect_arrear_calculation"
            ),
        ],
        "before_submit": [
            (
                "mauritius_payroll.payroll.eoy_csg."
                "validate_eoy_csg_additional_salary"
            ),
            (
                "mauritius_payroll.payroll.arrears."
                "validate_mauritius_arrear_submission"
            ),
        ],
    },
    "File": {
        "validate_share": (
            "mauritius_payroll.payroll.payroll_file_security."
            "validate_payroll_file_sharing"
        ),
        "before_validate": (
            "mauritius_payroll.payroll.payroll_file_security."
            "protect_payroll_file_privacy"
        ),
        "validate": (
            "mauritius_payroll.payroll.payroll_file_security."
            "protect_payroll_file_privacy"
        ),
        "on_trash": (
            "mauritius_payroll.payroll.payroll_file_security."
            "validate_payroll_file_deletion"
        ),
    },
    "Salary Slip": {
        "before_submit": (
            "mauritius_payroll.payroll.statutory_snapshot."
            "validate_statutory_snapshot_submission"
        ),
        "before_update_after_submit": (
            "mauritius_payroll.payroll.statutory_snapshot."
            "protect_submitted_statutory_snapshot"
        ),
        "before_cancel": (
            "mauritius_payroll.payroll.statutory_snapshot."
            "protect_submitted_statutory_snapshot"
        ),
        "before_validate": (
            "mauritius_payroll.payroll.payroll_opening."
            "validate_salary_slip_opening_overlap"
        ),
        "validate": [
            "mauritius_payroll.payroll.salary_slip."
            "update_mauritius_income_tax_breakup",
            "mauritius_payroll.payroll.payroll_ytd."
            "update_mauritius_gross_cash_ytd",
        ],
        "on_submit": (
            "mauritius_payroll.payroll.salary_slip."
            "process_mauritius_overtime_requests"
        ),
        "on_cancel": (
            "mauritius_payroll.payroll.salary_slip."
            "release_mauritius_overtime_requests"
        ),
    },
    "Leave Encashment": {
        "on_submit": (
            "mauritius_payroll.payroll.leave_encashment."
            "sync_additional_salary_link"
        ),
        "before_cancel": (
            "mauritius_payroll.payroll.leave_encashment."
            "prepare_leave_encashment_cancel"
        ),
    },
    "Employee Tax Exemption Declaration": {
        "validate": (
            "mauritius_payroll.payroll.edf."
            "validate_edf_declaration"
        )
    },
    "Salary Structure Assignment": {
        "validate": (
            "mauritius_payroll.payroll.previous_employment."
            "validate_salary_structure_assignment"
        )
    }
}


fixtures = [
    {
        "dt": "Custom Field",
        "filters": [
            [
                "name",
                "in",
                [
                    "Additional Salary-custom_mauritius_eoy_generated",
                    "Additional Salary-custom_mauritius_eoy_year",
                    "Additional Salary-custom_mauritius_arrear_type",
                    "Additional Salary-custom_mauritius_arrear_from",
                    "Additional Salary-custom_mauritius_arrear_to",
                    "Additional Salary-custom_mauritius_arrear_reason",
                    "Additional Salary-custom_mauritius_arrear_details",
                    "Additional Salary-custom_mauritius_arrear_review_status",
                    "Additional Salary-custom_mauritius_arrear_calculation_status",
                    "Additional Salary-custom_mauritius_arrear_employee_adjustment",
                    "Additional Salary-custom_mauritius_arrear_employer_adjustment",
                    "Additional Salary-custom_mauritius_arrear_calculated_by",
                    "Additional Salary-custom_mauritius_arrear_calculated_on",
                    "Additional Salary-custom_mauritius_arrear_calculation_snapshot",
                    "Additional Salary-custom_mauritius_eoy_csg_base_verified",
                    "Additional Salary-custom_mauritius_eoy_csg_base",
                    "Salary Slip-custom_mauritius_eoy_csg_base",
                    "Salary Slip-custom_mauritius_eoy_csg_base_verified",
                    "Employee-custom_mauritius_prgf_exemption",
                    "Employee-custom_mauritius_transport_method",
                    "Employee-custom_mauritius_monthly_bus_fare",
                    "Employee-custom_mauritius_mra_contribution_code",
                    "Employee-custom_mauritius_mra_employment_type",
                    "Employee-custom_mauritius_mra_employee_id",
                    "Employee-custom_mauritius_mra_id_type",
                    "Employee-custom_mauritius_reporting_section",
                    "Employee-custom_mauritius_no_edf_paye_rate",
                    "File-custom_mauritius_payroll_import_file",
                    "Employee Tax Exemption Declaration-custom_mauritius_edf_effective_from",
                    "Salary Component-custom_mauritius_csg_treatment",
                    "Salary Component-custom_mauritius_nsf_base",
                    "Salary Component-custom_mauritius_hrdc_levy_base",
                    "Salary Component-custom_mauritius_prgf_base",
                    "Salary Component-custom_mauritius_eoy_bonus_qualifying_earning",
                    "Salary Component-custom_mauritius_transport_treatment",
                    "Salary Component-custom_mauritius_classification_reviewed",
                    "Salary Component-custom_mauritius_mra_reporting_classification",
                    "Salary Component-custom_mauritius_mra_reporting_reviewed",
                    "Salary Slip-custom_mauritius_mra_reporting_snapshot",
                    "Salary Component-custom_mauritius_roe_classification",
                    "Salary Component-custom_mauritius_roe_reviewed",
                    "Salary Component-custom_mauritius_soe_classification",
                    "Salary Component-custom_mauritius_soe_reviewed",
                    "Salary Slip-custom_mauritius_annual_reporting_snapshot",
                    "Salary Slip-custom_mauritius_overtime_request_names",
                    "Salary Slip-custom_mauritius_manual_overtime_reason",
                    "Salary Slip-custom_mauritius_overtime_authorized_by",
                    "Salary Slip-custom_mauritius_overtime_authorized_on",
                    "Salary Structure Assignment-custom_mauritius_private_car_transport_eligible",
                    "Salary Structure Assignment-custom_mauritius_private_car_registration",
                    "Salary Slip-custom_mauritius_transport_allowance_total",
                    "Salary Slip-custom_mauritius_gross_cash_ytd",
                    "Salary Slip-custom_mauritius_historical_gross_cash",
                    "Salary Slip-custom_mauritius_gross_cash_earnings",
                    "Salary Slip-custom_mauritius_transport_exempt_amount",
                    "Salary Slip-custom_mauritius_transport_taxable_amount",
                    "Salary Structure Assignment-custom_mauritius_overtime_category",
                    "Salary Slip-custom_mauritius_overtime_weekday_hours",
                "Salary Slip-custom_mauritius_overtime_tab",
                "Salary Slip-custom_mauritius_overtime_input_section",
                "Salary Slip-custom_mauritius_overtime_authorization_section",
                "Salary Slip-custom_mauritius_overtime_calculation_section",
                    "Salary Slip-custom_mauritius_overtime_public_holiday_normal_hours",
                    "Salary Slip-custom_mauritius_overtime_public_holiday_overtime_hours",
                    "Salary Slip-custom_mauritius_overtime_category",
                    "Salary Slip-custom_mauritius_overtime_divisor",
                    "Salary Slip-custom_mauritius_overtime_hourly_rate",
                    "Salary Slip-custom_mauritius_overtime_weekday_amount",
                    "Salary Slip-custom_mauritius_overtime_public_holiday_normal_amount",
                    "Salary Slip-custom_mauritius_overtime_public_holiday_overtime_amount",
                    "Salary Slip-custom_mauritius_overtime_total",
                    "Salary Structure Assignment-custom_mauritius_fringe_benefits",
                    "Salary Structure Assignment-custom_mauritius_previous_employment_section",
                    "Salary Structure Assignment-custom_mauritius_has_previous_employment",
                    "Salary Structure Assignment-custom_mauritius_previous_employer",
                    "Salary Structure Assignment-custom_mauritius_previous_employment_from",
                    "Salary Structure Assignment-custom_mauritius_previous_employment_to",
                    "Salary Structure Assignment-custom_mauritius_previous_cash_emoluments",
                    "Salary Structure Assignment-custom_mauritius_previous_fringe_benefits",
                    "Salary Structure Assignment-custom_mauritius_previous_other_taxable_emoluments",
                    "Salary Structure Assignment-custom_mauritius_previous_taxable_emoluments_total",
                    "Salary Structure Assignment-custom_mauritius_previous_paye_deducted",
                    "Salary Structure Assignment-custom_mauritius_previous_fsc_deducted",
                    "Salary Structure Assignment-custom_mauritius_previous_statement_reference",
                    "Salary Structure Assignment-custom_mauritius_previous_statement_attachment",
                    "Salary Slip-custom_mauritius_fringe_benefit_snapshot",
                    "Salary Slip-custom_mauritius_fringe_benefit_total",
                    "Salary Slip-custom_mauritius_loan_fringe_benefits",
                    "Salary Slip-custom_mauritius_statutory_snapshot",
                    'Employee-custom_mauritius_director_capacity',
                    'Employee-custom_mauritius_director_employment_status',
                    'Salary Slip-custom_mauritius_director_recognition_date',
                    'Salary Slip-custom_mauritius_director_fees_accrued',
                    'Salary Slip-custom_mauritius_director_recognition_confirmed',
                    'Salary Structure-custom_mauritius_structure_type',
                ],
            ]
        ],
    }
]



after_sync = "mauritius_payroll.setup.setup_mauritius_payroll"
after_migrate = "mauritius_payroll.setup.setup_mauritius_payroll"


# Desktop / Apps Screen
add_to_apps_screen = [
    {
        "name": "mauritius_payroll",
        "title": "Mauritius Payroll",
        "route": "/desk/mauritius-eoy-processing",
        "sequence_id": 30,
    }
]


extend_doctype_class = {
    "Salary Structure Assignment": [
        "mauritius_payroll.payroll.salary_structure_assignment."
        "MauritiusSalaryStructureAssignmentMixin"
    ],
}


# MAURITIUS ARREAR SALARY SLIP CONTROLS

_arrear_salary_slip_hooks = doc_events.setdefault(
    "Salary Slip", {}
)

for _event, _handler in (
    (
        "before_submit",
        "mauritius_payroll.payroll.arrear_salary_slip."
        "validate_salary_slip_arrear_submission",
    ),
    (
        "before_update_after_submit",
        "mauritius_payroll.payroll.arrear_salary_slip."
        "protect_submitted_arrear_snapshot",
    ),
    (
        "before_cancel",
        "mauritius_payroll.payroll.arrear_salary_slip."
        "protect_submitted_arrear_snapshot",
    ),
):

    _existing_handlers = _arrear_salary_slip_hooks.get(
        _event, []
    )

    if isinstance(_existing_handlers, str):
        _existing_handlers = [_existing_handlers]

    _existing_handlers = list(_existing_handlers)

    if _handler not in _existing_handlers:
        _existing_handlers.append(_handler)

    _arrear_salary_slip_hooks[_event] = _existing_handlers


# MAURITIUS SALARY SLIP PROJECTION EXTENSION

if "extend_doctype_class" not in globals():
    extend_doctype_class = {}

_salary_slip_extensions = extend_doctype_class.get(
    "Salary Slip", []
)

if isinstance(_salary_slip_extensions, str):
    _salary_slip_extensions = [_salary_slip_extensions]

_salary_slip_extensions = list(_salary_slip_extensions)

_projection_extension = (
    "mauritius_payroll.payroll.salary_slip_extension."
    "MauritiusSalarySlipExtension"
)

if _projection_extension not in _salary_slip_extensions:

    _salary_slip_extensions.append(
        _projection_extension
    )

extend_doctype_class["Salary Slip"] = (
    _salary_slip_extensions
)


# MAURITIUS AUTHORISED ARREAR PROTECTION

_arrear_additional_salary_hooks = doc_events.setdefault(
    "Additional Salary", {}
)

for _event in (
    "before_cancel",
    "before_update_after_submit",
):

    _handler = (
        "mauritius_payroll.payroll.arrear_authorisation."
        "protect_authorised_arrear"
    )

    _handlers = _arrear_additional_salary_hooks.get(
        _event, []
    )

    if isinstance(_handlers, str):
        _handlers = [_handlers]

    _handlers = list(_handlers)

    if _handler not in _handlers:
        _handlers.append(_handler)

    _arrear_additional_salary_hooks[_event] = _handlers



# MAURITIUS PAYE SNAPSHOT PROTECTION

_paye_slip_hooks = doc_events.setdefault(
    "Salary Slip", {}
)

for _paye_event in (
    "before_cancel",
    "before_update_after_submit",
):

    _paye_handlers = _paye_slip_hooks.get(
        _paye_event, []
    )

    if isinstance(_paye_handlers, str):
        _paye_handlers = [_paye_handlers]
    else:
        _paye_handlers = list(_paye_handlers)

    _paye_handler = (
        "mauritius_payroll.payroll.paye_snapshot."
        "protect_submitted_paye_snapshot"
    )

    if _paye_handler not in _paye_handlers:
        _paye_handlers.append(_paye_handler)

    _paye_slip_hooks[_paye_event] = _paye_handlers



# MAURITIUS PAYE BREAKDOWN UI

if "doctype_js" not in globals():
    doctype_js = {}

doctype_js["Salary Slip"] = "public/js/salary_slip.js"



# MAURITIUS PAYE SUBMISSION VALIDATION

_paye_submit_handlers = doc_events.setdefault(
    "Salary Slip", {}
).get("before_submit", [])

if isinstance(_paye_submit_handlers, str):
    _paye_submit_handlers = [_paye_submit_handlers]
else:
    _paye_submit_handlers = list(_paye_submit_handlers)

_paye_submit_handler = (
    "mauritius_payroll.payroll.paye_snapshot."
    "validate_paye_snapshot_submission"
)

if _paye_submit_handler not in _paye_submit_handlers:
    _paye_submit_handlers.append(_paye_submit_handler)

doc_events["Salary Slip"]["before_submit"] = (
    _paye_submit_handlers
)


# Mauritius PAYE authorisation validation.
_employee_events = doc_events.setdefault("Employee", {})
_employee_validate = _employee_events.get("validate", [])

if isinstance(_employee_validate, str):
    _employee_validate = [_employee_validate]
else:
    _employee_validate = list(_employee_validate)

_employee_validate.append(
    "mauritius_payroll.payroll.paye_employee_authorisation.validate_employee_paye_authorisation"
)

_employee_events["validate"] = _employee_validate


# MAURITIUS DIRECTOR SALARY STRUCTURE CONTROLS

for _doctype, _handler in (
    (
        "Salary Structure",
        "mauritius_payroll.payroll.director_salary_structure."
        "validate_director_salary_structure",
    ),
    (
        "Salary Structure Assignment",
        "mauritius_payroll.payroll.director_salary_structure."
        "validate_director_salary_structure_assignment",
    ),
):

    _events = doc_events.setdefault(_doctype, {})

    _existing = _events.get("validate")

    if not _existing:
        _events["validate"] = [_handler]

    elif isinstance(_existing, str):
        _events["validate"] = [_existing, _handler]

    elif isinstance(_existing, (list, tuple)):
        _events["validate"] = list(_existing)

        if _handler not in _events["validate"]:
            _events["validate"].append(_handler)

    else:
        raise RuntimeError(
            "Unexpected director validation hook configuration."
        )


# MAURITIUS FINAL DIRECTOR SAFEGUARDS

for _doctype, _event, _handler in (
    (
        "Employee",
        "validate",
        "mauritius_payroll.payroll.director_safeguards."
        "validate_employee_director_classification",
    ),
    (
        "Salary Slip",
        "before_submit",
        "mauritius_payroll.payroll.director_safeguards."
        "validate_final_director_payroll",
    ),
):

    _events = doc_events.setdefault(_doctype, {})

    _existing = _events.get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]

    _events[_event] = list(_existing)

    if _handler not in _events[_event]:
        _events[_event].insert(0, _handler)


# MAURITIUS EDF LIFECYCLE CONTROLS

_edf_events = doc_events.setdefault(
    "Employee Tax Exemption Declaration",
    {},
)

for _event, _function in (
    ("validate", "validate_edf_identity"),
    ("before_submit", "validate_edf_submission"),
    ("before_cancel", "lock_edf_cancellation"),
    (
        "before_update_after_submit",
        "protect_submitted_edf",
    ),
    ("on_trash", "protect_historical_edf_deletion"),
):

    _handler = (
        "mauritius_payroll.payroll.edf_lifecycle."
        + _function
    )

    _existing = _edf_events.get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]

    _edf_events[_event] = list(_existing)

    if _handler not in _edf_events[_event]:

        _edf_events[_event].append(_handler)


# Mauritius payment evidence protection

_payment_evidence_hooks = {
    "validate": [
        "mauritius_payroll.payroll.payment_evidence.protect_payment_evidence",
    ],
    "before_submit": [
        "mauritius_payroll.payroll.payment_evidence.protect_payment_evidence",
    ],
    "before_update_after_submit": [
        "mauritius_payroll.payroll.payment_evidence.protect_payment_evidence",
    ],
    "before_cancel": [
        "mauritius_payroll.payroll.payment_evidence.protect_payment_evidence",
        "mauritius_payroll.payroll.payment_evidence.protect_verified_payment_cancellation",
    ],
}

for _event, _handlers in _payment_evidence_hooks.items():

    _existing = doc_events.setdefault(
        "Salary Slip", {}
    ).get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]

    _existing = list(_existing)

    for _handler in _handlers:

        if _handler not in _existing:
            _existing.append(_handler)

    doc_events["Salary Slip"][_event] = _existing



# Automatic payment evidence field installation

_payment_evidence_installer = (
    "mauritius_payroll.payroll.payment_evidence_fields."
    "ensure_payment_evidence_fields"
)

for _hook_name in ("after_install", "after_migrate"):

    _existing = globals().get(_hook_name, [])

    if isinstance(_existing, str):
        _existing = [_existing]

    _existing = list(_existing or [])

    if _payment_evidence_installer not in _existing:

        _existing.append(_payment_evidence_installer)

    globals()[_hook_name] = _existing


# Supplementary payroll integration safeguards

_supplementary_integration_hooks = {
    "Salary Slip": {
        "before_submit": [
            "mauritius_payroll.payroll.supplementary_integration.protect_regular_payroll_sources",
            "mauritius_payroll.payroll.supplementary_recognition.protect_unreconciled_supplementary_history",
        ],
        "before_update_after_submit": [
            "mauritius_payroll.payroll.supplementary_integration.protect_regular_payroll_sources",
        ],
    },
    "Additional Salary": {
        "before_cancel": [
            "mauritius_payroll.payroll.supplementary_integration.protect_supplementary_source_cancellation",
        ],
        "before_update_after_submit": [
            "mauritius_payroll.payroll.supplementary_integration.protect_supplementary_source_cancellation",
        ],
    },
}

for _doctype, _events in _supplementary_integration_hooks.items():

    for _event, _handlers in _events.items():

        _existing = doc_events.setdefault(
            _doctype, {}
        ).get(_event, [])

        if isinstance(_existing, str):
            _existing = [_existing]

        _existing = list(_existing or [])

        for _handler in _handlers:

            if _handler not in _existing:
                _existing.append(_handler)

        doc_events[_doctype][_event] = _existing


# Mauritius Salary Component classification validation
doc_events.setdefault("Salary Component", {})

doc_events["Salary Component"]["validate"] = (
    "mauritius_payroll.payroll.salary_component."
    "validate_mauritius_salary_component"
)


# Mauritius statutory classification review safeguard

_classification_review_handler = (
    "mauritius_payroll.payroll.salary_component."
    "validate_salary_slip_classification_review"
)

for _classification_event in ("validate", "before_submit"):
    _classification_handlers = doc_events.setdefault(
        "Salary Slip", {}
    ).get(_classification_event, [])

    if isinstance(_classification_handlers, str):
        _classification_handlers = [
            _classification_handlers
        ]
    else:
        _classification_handlers = list(
            _classification_handlers
        )

    if _classification_review_handler not in _classification_handlers:
        _classification_handlers.append(
            _classification_review_handler
        )

    doc_events["Salary Slip"][_classification_event] = (
        _classification_handlers
    )

# Mauritius MRA reporting snapshot hooks

_mra_snapshot_hooks = {
    "before_submit": (
        "mauritius_payroll.payroll.mra_reporting_snapshot."
        "capture_mra_reporting_snapshot"
    ),
    "validate": (
        "mauritius_payroll.payroll.mra_reporting_snapshot."
        "protect_mra_reporting_snapshot"
    ),
    "before_update_after_submit": (
        "mauritius_payroll.payroll.mra_reporting_snapshot."
        "protect_mra_reporting_snapshot"
    ),
    "before_cancel": (
        "mauritius_payroll.payroll.mra_reporting_snapshot."
        "protect_mra_reporting_snapshot"
    ),
}

for _event, _handler in _mra_snapshot_hooks.items():

    _existing = doc_events["Salary Slip"].get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]
    else:
        _existing = list(_existing)

    if _handler not in _existing:
        _existing.append(_handler)

    doc_events["Salary Slip"][_event] = _existing

del _mra_snapshot_hooks
del _event
del _handler
del _existing


# Mauritius annual ROE and SOE reporting snapshot hooks

_annual_reporting_snapshot_hooks = {
    "before_submit": (
        "mauritius_payroll.payroll.annual_reporting_snapshot."
        "capture_annual_reporting_snapshot"
    ),
    "validate": (
        "mauritius_payroll.payroll.annual_reporting_snapshot."
        "protect_annual_reporting_snapshot"
    ),
    "before_update_after_submit": (
        "mauritius_payroll.payroll.annual_reporting_snapshot."
        "protect_annual_reporting_snapshot"
    ),
    "before_cancel": (
        "mauritius_payroll.payroll.annual_reporting_snapshot."
        "protect_annual_reporting_snapshot"
    ),
}

for _event, _handler in _annual_reporting_snapshot_hooks.items():

    _existing = doc_events.setdefault(
        "Salary Slip", {}
    ).get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]
    else:
        _existing = list(_existing)

    if _handler not in _existing:
        _existing.append(_handler)

    doc_events["Salary Slip"][_event] = _existing

del _annual_reporting_snapshot_hooks
del _event
del _handler
del _existing


# Historical annual source protection hooks

_annual_source_protection_handler = (
    "mauritius_payroll.payroll."
    "historical_annual_source_protection."
    "protect_verified_annual_source"
)

for _doctype in (
    "Salary Slip",
    "Mauritius Payroll Opening",
):

    for _event in (
        "before_cancel",
        "before_update_after_submit",
    ):

        _existing = doc_events.setdefault(
            _doctype, {}
        ).get(_event, [])

        if isinstance(_existing, str):
            _existing = [_existing]
        else:
            _existing = list(_existing or [])

        if _annual_source_protection_handler not in _existing:

            _existing.insert(
                0,
                _annual_source_protection_handler
            )

        doc_events[_doctype][_event] = _existing

del _annual_source_protection_handler
del _doctype
del _event
del _existing


# MAURITIUS MONTHLY PAYROLL ENFORCEMENT

_frequency_handlers = (
    (
        "Salary Structure",
        "validate",
        "validate_salary_structure",
    ),
    (
        "Salary Structure",
        "before_submit",
        "validate_salary_structure",
    ),
    (
        "Salary Structure Assignment",
        "before_validate",
        "validate_salary_structure_assignment",
    ),
    (
        "Salary Structure Assignment",
        "before_submit",
        "validate_salary_structure_assignment",
    ),
    (
        "Payroll Entry",
        "validate",
        "validate_payroll_entry",
    ),
    (
        "Payroll Entry",
        "before_submit",
        "validate_payroll_entry",
    ),
    (
        "Salary Slip",
        "before_validate",
        "prepare_salary_slip_frequency",
    ),
    (
        "Salary Slip",
        "validate",
        "validate_salary_slip_frequency",
    ),
    (
        "Salary Slip",
        "before_submit",
        "validate_salary_slip_frequency",
    ),
)

for _doctype, _event, _function in _frequency_handlers:

    _handler = (
        "mauritius_payroll.payroll.payroll_frequency."
        + _function
    )

    _events = doc_events.setdefault(_doctype, {})
    _existing = _events.get(_event, [])

    if isinstance(_existing, str):
        _existing = [_existing]
    else:
        _existing = list(_existing or [])

    if _handler not in _existing:
        _existing.insert(0, _handler)

    _events[_event] = _existing

del _frequency_handlers
del _doctype
del _event
del _function
del _handler
del _events
del _existing


# MAURITIUS PAYROLL ENTRY GENERATION SAFEGUARD

_payroll_entry_extension = (
    "mauritius_payroll.payroll.payroll_entry_extension."
    "MauritiusPayrollEntryExtension"
)

_payroll_entry_extensions = extend_doctype_class.get(
    "Payroll Entry", []
)

if isinstance(_payroll_entry_extensions, str):
    _payroll_entry_extensions = [_payroll_entry_extensions]
else:
    _payroll_entry_extensions = list(
        _payroll_entry_extensions or []
    )

if _payroll_entry_extension not in _payroll_entry_extensions:
    _payroll_entry_extensions.append(
        _payroll_entry_extension
    )

extend_doctype_class["Payroll Entry"] = (
    _payroll_entry_extensions
)

del _payroll_entry_extension
del _payroll_entry_extensions


# Mauritius overtime record permissions
permission_query_conditions = globals().get(
    "permission_query_conditions", {}
)
permission_query_conditions["Mauritius Overtime Request"] = (
    "mauritius_payroll.overtime_permissions.overtime_query_conditions"
)

has_permission = globals().get("has_permission", {})
has_permission["Mauritius Overtime Request"] = (
    "mauritius_payroll.overtime_permissions.overtime_has_permission"
)
