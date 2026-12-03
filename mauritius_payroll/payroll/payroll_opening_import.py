import frappe

from frappe import _
from frappe.utils import getdate, add_days
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from mauritius_payroll.mauritius_payroll.doctype.mauritius_payroll_opening.mauritius_payroll_opening import (
    get_payroll_opening_defaults,
)


OPENING_DOCTYPE = "Mauritius Payroll Opening"

IMPORT_COLUMNS = [
    ("employee", "Employee ID"),
    ("employee_name", "Employee Name"),
    ("payroll_month", "Payroll Month"),
    ("basic_salary", "Basic Salary"),
    ("gross_cash_earnings", "Gross Cash Earnings"),
    ("taxable_emoluments", "Taxable Emoluments"),
    ("paye_deducted", "PAYE Deducted"),
    ("fsc_deducted", "FSC Deducted"),
    ("eoy_qualifying_earnings", "EOY Qualifying Earnings"),
    ("prescribed_eoy_bonus_paid", "Prescribed EOY Bonus Paid"),
    ("prescribed_eoy_bonus_csg_base", "EOY Bonus CSG Portion"),
    ("other_eoy_bonus_paid", "Other EOY Bonus Paid"),
    ("csg_employee", "CSG Employee"),
    ("csg_employer", "CSG Employer"),
    ("nsf_employee", "NSF Employee"),
    ("nsf_employer", "NSF Employer"),
    ("hrdc_levy", "HRDC Levy"),
    ("prgf_employer", "PRGF Employer"),
    ("remarks", "Remarks"),
]

AMOUNT_FIELDS = [
    fieldname
    for fieldname, label in IMPORT_COLUMNS[3:-1]
]


def check_import_permission(company):
    frappe.only_for(["HR Manager", "System Manager"])

    if not frappe.has_permission(OPENING_DOCTYPE, "create"):
        frappe.throw(
            _("Not permitted to create Payroll Openings."),
            frappe.PermissionError,
        )

    company_doc = frappe.get_doc("Company", company)
    company_doc.check_permission("read")

    if company_doc.country != "Mauritius":
        frappe.throw(_("Company must be in Mauritius."))

    if company_doc.default_currency != "MUR":
        frappe.throw(_("Company currency must be MUR."))


def get_import_context(company, go_live_date):
    check_import_permission(company)

    if not go_live_date:
        frappe.throw(_("Select a Payroll Go-Live Date."))

    go_live = getdate(go_live_date)

    if go_live.day != 1:
        frappe.throw(
            _("Payroll Go-Live Date must be the first day of a month.")
        )

    periods = frappe.get_list(
        "Payroll Period",
        filters={
            "company": company,
            "start_date": ["<=", go_live],
            "end_date": [">=", go_live],
        },
        fields=["name", "start_date", "end_date"],
        limit_page_length=2,
    )

    if len(periods) != 1:
        frappe.throw(
            _("Exactly one accessible Payroll Period must cover the Go-Live Date.")
        )

    period = periods[0]

    year = go_live.year if go_live.month >= 7 else go_live.year - 1

    if (
        getdate(period.start_date) != getdate(f"{year}-07-01")
        or getdate(period.end_date) != getdate(f"{year + 1}-06-30")
    ):
        frappe.throw(
            _("Payroll Period must cover 1 July to 30 June.")
        )

    return frappe._dict(
        company=company,
        go_live_date=go_live,
        opening_as_at=add_days(go_live, -1),
        payroll_period=period.name,
    )


def prepare_template_rows(company, go_live_date):
    context = get_import_context(company, go_live_date)

    employees = frappe.get_list(
        "Employee",
        filters={
            "company": company,
            "date_of_joining": ["<", context.go_live_date],
        },
        fields=[
            "name",
            "employee_name",
            "date_of_joining",
            "relieving_date",
            "status",
        ],
        order_by="name asc",
        limit_page_length=0,
    )

    rows = []
    skipped = []

    for employee in employees:

        reason = None

        if (
            employee.relieving_date
            and getdate(employee.relieving_date) < context.go_live_date
        ):
            reason = "Employee left before go-live"

        elif employee.status != "Active":
            reason = "Employee not active - review manually"

        elif frappe.db.exists(
            OPENING_DOCTYPE,
            {
                "employee": employee.name,
                "company": company,
                "docstatus": ["<", 2],
            },
        ):
            reason = "Payroll Opening already exists"

        elif frappe.db.exists(
            "Salary Slip",
            {
                "employee": employee.name,
                "company": company,
                "docstatus": ["<", 2],
                "end_date": [">=", context.go_live_date],
            },
        ):
            reason = "Salary Slip exists after go-live"

        if reason:
            skipped.append({
                "employee": employee.name,
                "employee_name": employee.employee_name,
                "reason": reason,
            })
            continue

        defaults = get_payroll_opening_defaults(
            company,
            employee.name,
            str(context.go_live_date),
        )

        opening = frappe.new_doc(OPENING_DOCTYPE)

        opening.employee = employee.name
        opening.company = company
        opening.payroll_period = context.payroll_period
        opening.payroll_go_live_date = context.go_live_date

        opening.set_employee_details()
        opening.validate_opening_dates()

        for month in defaults["required_months"]:
            opening.append("monthly_history", {
                "payroll_month": month,
            })

        try:
            opening.validate_salary_slip_overlap()

        except frappe.ValidationError as exc:
            skipped.append({
                "employee": employee.name,
                "employee_name": employee.employee_name,
                "reason": str(exc),
            })
            continue

        if not defaults["required_months"]:
            skipped.append({
                "employee": employee.name,
                "employee_name": employee.employee_name,
                "reason": "No historical months required",
            })
            continue

        for month in defaults["required_months"]:
            rows.append({
                "employee": employee.name,
                "employee_name": employee.employee_name,
                "payroll_month": month,
            })

    return {
        "context": context,
        "rows": rows,
        "skipped": skipped,
    }


def build_opening_workbook(company, go_live_date):
    data = prepare_template_rows(company, go_live_date)
    context = data["context"]

    workbook = Workbook()

    instructions = workbook.active
    instructions.title = "Instructions"

    instructions.append(["Mauritius Payroll Opening Import"])
    instructions.append(["Company", company])
    instructions.append(["Payroll Go-Live Date", str(context.go_live_date)])
    instructions.append(["Opening As At", str(context.opening_as_at)])
    instructions.append(["Payroll Period", context.payroll_period])
    instructions.append([])
    instructions.append(["Instructions"])
    instructions.append(["1. Complete the Historical Payroll sheet."])
    instructions.append(["2. Do not change employee IDs or payroll months."])
    instructions.append(["3. Enter actual historical payroll figures in MUR."])
    instructions.append(["4. Enter zero where the actual amount is zero."])
    instructions.append(["5. Do not use formulas in financial cells."])
    instructions.append(["6. Review the Excluded Employees sheet."])
    instructions.append(["7. Imported records will be created as Drafts."])
    instructions.append(["8. Import does not generate accounting entries."])
    instructions.append(["9. EOY Bonus CSG Portion means the amount subject to CSG, not the contribution paid."])
    instructions.append(["10. If a prescribed EOY bonus was paid, enter its actual CSG qualifying portion."])
    instructions.append(["11. Enter an explicit zero if the bonus has no CSG qualifying portion."])
    instructions.append(["12. If no prescribed EOY bonus was paid, the CSG portion may be blank."])
    instructions.append(["13. Verify historical EOY CSG amounts on each Payroll Opening before EOY processing."])

    instructions.column_dimensions["A"].width = 78
    instructions.column_dimensions["B"].width = 42
    instructions["A1"].font = Font(bold=True, size=16)
    instructions["A7"].font = Font(bold=True)

    sheet = workbook.create_sheet("Historical Payroll")

    sheet.append([
        label for fieldname, label in IMPORT_COLUMNS
    ])

    for row in data["rows"]:
        sheet.append([
            row["employee"],
            row["employee_name"],
            getdate(row["payroll_month"]),
        ] + [None] * len(AMOUNT_FIELDS) + [None])

        row_number = sheet.max_row

        sheet.cell(row_number, 3).number_format = "dd-mm-yyyy"

        for column in range(4, 4 + len(AMOUNT_FIELDS)):
            sheet.cell(row_number, column).number_format = "#,##0.00"

        for column in range(1, 4):
            sheet.cell(row_number, column).fill = PatternFill(
                fill_type="solid",
                fgColor="E2E8F0",
            )

    sheet.freeze_panes = "D2"
    sheet.auto_filter.ref = sheet.dimensions

    skipped_sheet = workbook.create_sheet("Excluded Employees")
    skipped_sheet.append(["Employee ID", "Employee Name", "Reason"])

    for row in data["skipped"]:
        skipped_sheet.append([
            row["employee"],
            row["employee_name"],
            row["reason"],
        ])

    for worksheet in [sheet, skipped_sheet]:

        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")

            cell.fill = PatternFill(
                fill_type="solid",
                fgColor="1F4E78",
            )

            cell.alignment = Alignment(
                vertical="center",
                wrap_text=True,
            )

        worksheet.row_dimensions[1].height = 32

    from openpyxl.utils import get_column_letter

    for index in range(1, len(IMPORT_COLUMNS) + 1):
        sheet.column_dimensions[
            get_column_letter(index)
        ].width = 23

    sheet.column_dimensions["B"].width = 30
    sheet.column_dimensions[
        get_column_letter(len(IMPORT_COLUMNS))
    ].width = 40

    skipped_sheet.column_dimensions["A"].width = 24
    skipped_sheet.column_dimensions["B"].width = 30
    skipped_sheet.column_dimensions["C"].width = 65

    workbook.active = 1

    return workbook


@frappe.whitelist()
def download_opening_template(company, go_live_date):
    workbook = build_opening_workbook(
        company,
        go_live_date,
    )

    output = BytesIO()
    workbook.save(output)

    filename = (
        "Mauritius_Payroll_Opening_"
        + str(getdate(go_live_date))
        + ".xlsx"
    )

    frappe.response["filename"] = filename
    frappe.response["filecontent"] = output.getvalue()
    frappe.response["type"] = "binary"


# ==========================================================
# HISTORICAL PAYROLL IMPORT VALIDATION
# ==========================================================

import csv

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import StringIO
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook


MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
MAX_IMPORT_ROWS = 20000


def parse_import_date(value):

    if isinstance(value, datetime):
        value = value.date()

    if isinstance(value, date):
        result = value

    else:
        result = None

        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):

            try:
                result = datetime.strptime(
                    str(value).strip(), fmt
                ).date()

                break

            except ValueError:
                continue

    if result is None:
        raise ValueError("Invalid payroll month.")

    if result.day != 1:
        raise ValueError(
            "Payroll month must be the first day of the month."
        )

    return result


def parse_import_amount(value, label):

    if value is None or str(value).strip() == "":
        raise ValueError(
            f"{label}: amount is missing. Enter zero if applicable."
        )

    if isinstance(value, bool):
        raise ValueError(f"{label}: invalid financial amount.")

    try:
        amount = Decimal(str(value).strip())

    except InvalidOperation:
        raise ValueError(f"{label}: invalid financial amount.")

    if not amount.is_finite():
        raise ValueError(f"{label}: invalid financial amount.")

    if amount < 0:
        raise ValueError(f"{label}: negative amounts are not allowed.")

    if amount > Decimal("999999999999"):
        raise ValueError(f"{label}: amount exceeds import limit.")

    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError(
            f"{label}: maximum two decimal places allowed."
        )

    return float(amount)


def read_import_file(filename, content, context):

    if not content:
        frappe.throw(_("The uploaded file is empty."))

    if len(content) > MAX_IMPORT_BYTES:
        frappe.throw(_("Import file exceeds the 10 MB limit."))

    filename = filename.lower()

    if filename.endswith(".csv"):

        try:
            decoded = content.decode("utf-8-sig")

            reader = csv.reader(StringIO(decoded))

            rows = []

            for number, values in enumerate(reader, start=1):

                if number > MAX_IMPORT_ROWS + 1:
                    frappe.throw(_("Too many import rows."))

                rows.append((number, values))

            return rows

        except (UnicodeDecodeError, csv.Error):
            frappe.throw(_("Invalid CSV file. Use UTF-8 encoding."))

    if not filename.endswith(".xlsx"):
        frappe.throw(_("Only XLSX and CSV files are supported."))

    try:
        with ZipFile(BytesIO(content)) as archive:

            total_size = sum(
                item.file_size for item in archive.infolist()
            )

            if total_size > MAX_UNCOMPRESSED_BYTES:
                frappe.throw(_("Excel file exceeds processing limit."))

    except BadZipFile:
        frappe.throw(_("Invalid Excel file."))

    workbook = load_workbook(
        BytesIO(content),
        read_only=True,
        data_only=False,
        keep_links=False,
    )

    try:

        if "Historical Payroll" not in workbook.sheetnames:
            frappe.throw(
                _("Historical Payroll worksheet is missing.")
            )

        if "Instructions" not in workbook.sheetnames:
            frappe.throw(
                _("Instructions worksheet is missing.")
            )

        instructions = workbook["Instructions"]

        if str(instructions["B2"].value) != context.company:
            frappe.throw(
                _("Workbook company does not match selected company.")
            )

        file_date = parse_import_date(
            instructions["B3"].value
        )

        if file_date != context.go_live_date:
            frappe.throw(
                _("Workbook go-live date does not match selected date.")
            )

        if instructions["B5"].value != context.payroll_period:
            frappe.throw(
                _("Workbook Payroll Period does not match.")
            )

        sheet = workbook["Historical Payroll"]

        if sheet.max_column and sheet.max_column > len(IMPORT_COLUMNS):
            frappe.throw(_("Unexpected Excel columns found."))

        rows = []

        for number, cells in enumerate(
            sheet.iter_rows(),
            start=1,
        ):

            if number > MAX_IMPORT_ROWS + 1:
                frappe.throw(_("Too many import rows."))

            values = []

            for cell in cells:

                if cell.data_type == "f":
                    frappe.throw(
                        _("Excel row {0}: formulas are not allowed.")
                        .format(number)
                    )

                values.append(cell.value)

            rows.append((number, values))

        return rows

    finally:
        workbook.close()


def validate_opening_import(
    company,
    go_live_date,
    filename,
    content,
):

    template = prepare_template_rows(
        company, go_live_date
    )

    context = template["context"]

    expected = defaultdict(set)
    employee_names = {}

    for row in template["rows"]:

        employee = row["employee"]

        expected[employee].add(
            getdate(row["payroll_month"])
        )

        employee_names[employee] = row["employee_name"]

    errors = []
    grouped = defaultdict(list)
    seen = set()

    raw_rows = read_import_file(
        filename,
        content,
        context,
    )

    expected_headers = [
        label for fieldname, label in IMPORT_COLUMNS
    ]

    if not raw_rows:
        frappe.throw(_("No import rows found."))

    actual_headers = [
        str(value or "").strip()
        for value in raw_rows[0][1]
    ]

    legacy_headers = [
        label
        for fieldname, label in IMPORT_COLUMNS
        if fieldname != "prescribed_eoy_bonus_csg_base"
    ]

    legacy_format = actual_headers == legacy_headers

    if actual_headers != expected_headers and not legacy_format:
        frappe.throw(
            _("Invalid column headers. Use the original import template.")
        )

    csg_column_index = next(
        index
        for index, (fieldname, label)
        in enumerate(IMPORT_COLUMNS)
        if fieldname == "prescribed_eoy_bonus_csg_base"
    )

    for row_number, values in raw_rows[1:]:

        if all(
            value is None or str(value).strip() == ""
            for value in values
        ):
            continue

        employee = str(values[0] or "").strip()

        try:

            if len(values) != len(actual_headers):
                raise ValueError("Incorrect number of columns.")

            if legacy_format:
                values = list(values)
                values.insert(csg_column_index, None)

            if employee not in expected:
                raise ValueError(
                    "Employee is not eligible for this import."
                )

            employee_name = str(values[1] or "").strip()

            if employee_name != employee_names[employee]:
                raise ValueError(
                    "Employee name does not match Employee ID."
                )

            month = parse_import_date(values[2])

            if month not in expected[employee]:
                raise ValueError(
                    "Month is outside the required historical period."
                )

            key = (employee, month)

            if key in seen:
                raise ValueError("Duplicate employee and payroll month.")

            seen.add(key)

            detail = {
                "payroll_month": month,
                "history_confirmed": 0,
            }

            for index, (fieldname, label) in enumerate(
                IMPORT_COLUMNS[3:-1],
                start=3,
            ):

                value = values[index]

                if fieldname == "prescribed_eoy_bonus_csg_base":

                    bonus_paid = detail.get(
                        "prescribed_eoy_bonus_paid", 0
                    )

                    if value is None or str(value).strip() == "":

                        if bonus_paid > 0:
                            raise ValueError(
                                "EOY Bonus CSG Portion is missing. "
                                "Enter the actual qualifying portion "
                                "or an explicit zero."
                            )

                        value = 0

                    base = parse_import_amount(value, label)

                    if base > bonus_paid:
                        raise ValueError(
                            "EOY Bonus CSG Portion cannot exceed "
                            "Prescribed EOY Bonus Paid."
                        )

                    detail[fieldname] = base

                    # Import is not verification.
                    detail["eoy_csg_history_verified"] = 0

                else:

                    detail[fieldname] = parse_import_amount(
                        value,
                        label,
                    )

            remarks = str(values[-1] or "").strip()

            if len(remarks) > 2000:
                raise ValueError("Remarks exceed 2000 characters.")

            detail["remarks"] = remarks

            grouped[employee].append(detail)

        except ValueError as exc:

            errors.append({
                "row": row_number,
                "employee": employee,
                "error": str(exc),
            })

    documents = []
    preview = []

    for employee, required_months in expected.items():

        details = grouped.get(employee, [])

        actual_months = {
            row["payroll_month"] for row in details
        }

        missing = sorted(
            required_months - actual_months
        )

        if missing:

            errors.append({
                "row": None,
                "employee": employee,
                "error": "Missing or invalid months: " + ", ".join(
                    month.strftime("%Y-%m")
                    for month in missing
                ),
            })

            continue

        opening = frappe.new_doc(OPENING_DOCTYPE)

        opening.company = company
        opening.employee = employee
        opening.payroll_period = context.payroll_period
        opening.payroll_go_live_date = context.go_live_date
        opening.history_verified = 0

        for detail in sorted(
            details,
            key=lambda row: row["payroll_month"],
        ):
            opening.append("monthly_history", detail)

        try:

            opening.check_permission("create")

            opening.validate()

            opening.validate_submission_dependencies()

        except frappe.ValidationError as exc:

            errors.append({
                "row": None,
                "employee": employee,
                "error": str(exc),
            })

            continue

        documents.append(opening)

        preview.append({
            "employee": employee,
            "employee_name": opening.employee_name,
            "historical_months": len(opening.monthly_history),
            "taxable_emoluments":
                opening.total_opening_taxable_emoluments,
            "paye": opening.total_opening_paye,
            "fsc": opening.total_opening_fsc,
            "eoy_qualifying_earnings":
                opening.total_eoy_qualifying_earnings,
            "eoy_bonus_paid": opening.total_eoy_bonus_paid,
            "eoy_csg_base": sum(
                float(row.prescribed_eoy_bonus_csg_base or 0)
                for row in opening.monthly_history
                if getdate(row.payroll_month).year
                == getdate(opening.payroll_go_live_date).year
            ),
            "eoy_csg_unverified_months": sum(
                1 for row in opening.monthly_history
                if float(row.prescribed_eoy_bonus_paid or 0) > 0
                and not row.eoy_csg_history_verified
            ),
            "status": "Ready",
        })

    if not expected:

        errors.append({
            "row": None,
            "employee": None,
            "error": "No eligible employees found for this migration.",
        })

    return {
        "context": context,
        "documents": documents,
        "preview": preview,
        "errors": errors,
        "excluded": template["skipped"],
        "ready": not errors and bool(documents),
    }


def preview_opening_import(
    company,
    go_live_date,
    filename,
    content,
):

    result = validate_opening_import(
        company,
        go_live_date,
        filename,
        content,
    )

    result.pop("documents")

    return result


def create_opening_import_drafts(
    company,
    go_live_date,
    filename,
    content,
    source_file_id=None,
):

    result = validate_opening_import(
        company,
        go_live_date,
        filename,
        content,
    )

    if not result["ready"]:
        return {
            "created": [],
            "errors": result["errors"],
        }

    created = []

    frappe.db.savepoint("payroll_opening_bulk_import")

    try:

        for opening in sorted(
            result["documents"],
            key=lambda doc: doc.employee,
        ):

            opening.insert()

            if source_file_id:
                from frappe.utils import now_datetime

                frappe.db.set_value(
                    OPENING_DOCTYPE,
                    opening.name,
                    {
                        "import_source_file": source_file_id,
                        "import_source_filename": filename,
                        "import_source_sha256": hashlib.sha256(
                            content
                        ).hexdigest(),
                        "imported_by": frappe.session.user,
                        "imported_on": now_datetime(),
                    },
                    update_modified=False,
                )

            created.append({
                "name": opening.name,
                "employee": opening.employee,
                "historical_months": len(opening.monthly_history),
                "docstatus": opening.docstatus,
            })

    except Exception:

        frappe.db.rollback(
            save_point="payroll_opening_bulk_import"
        )

        raise

    return {
        "created": created,
        "errors": [],
    }


# ==========================================================
# BROWSER IMPORT API
# ==========================================================

import hashlib
import hmac


@frappe.whitelist(methods=["POST"])
def upload_private_payroll_opening_file():
    from pathlib import PurePath

    frappe.only_for(["HR Manager", "System Manager"])

    if not frappe.has_permission(OPENING_DOCTYPE, "create"):
        frappe.throw(
            _("Not permitted to upload payroll history."),
            frappe.PermissionError,
        )

    if not frappe.request or "file" not in frappe.request.files:
        frappe.throw(
            _("Upload a local XLSX or CSV file.")
        )

    uploaded = frappe.request.files["file"]

    filename = str(uploaded.filename or "")
    filename = filename.replace(chr(92), "/")
    filename = PurePath(filename).name

    if not filename or not filename.lower().endswith(
        (".xlsx", ".csv")
    ):
        frappe.throw(
            _("Only XLSX and CSV files are supported.")
        )

    content = frappe.local.uploaded_file

    if not isinstance(content, bytes) or not content:
        frappe.throw(
            _("The uploaded file is empty or invalid.")
        )

    if len(content) > MAX_IMPORT_BYTES:
        frappe.throw(
            _("Import file exceeds the 10 MB limit.")
        )

    if filename.lower().endswith(".xlsx"):
        if not content.startswith(b"PK"):
            frappe.throw(
                _("The uploaded file is not a valid XLSX file.")
            )

    if filename.lower().endswith(".csv"):
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError:
            frappe.throw(
                _("CSV files must use UTF-8 encoding.")
            )

    file_doc = frappe.get_doc({
        "doctype": "File",
        "file_name": filename,
        "is_private": 1,
        "custom_mauritius_payroll_import_file": 1,
        "folder": "Home",
        "content": content,
    })

    file_doc.insert()

    if (
        not file_doc.is_private
        or not file_doc.file_url
        or not file_doc.file_url.startswith("/private/files/")
        or file_doc.owner != frappe.session.user
    ):
        frappe.throw(
            _("Secure payroll file storage could not be verified."),
            frappe.PermissionError,
        )

    return file_doc.as_dict()


def get_private_import_file(
    file_url, include_file_id=False
):

    if not file_url or not file_url.startswith("/private/files/"):
        frappe.throw(
            _("Payroll import files must be uploaded as private files.")
        )

    files = frappe.get_list(
        "File",
        filters={
            "file_url": file_url,
            "is_private": 1,
            "owner": frappe.session.user,
        },
        fields=["name"],
        order_by="creation desc, name desc",
        limit_page_length=1,
    )

    if not files:
        frappe.throw(
            _("Import file not found. Upload your own private file."),
            frappe.PermissionError,
        )

    file_doc = frappe.get_doc(
        "File", files[0].name
    )

    file_doc.check_permission("read")

    if file_doc.is_folder:
        frappe.throw(_("Select a file, not a folder."))

    if not file_doc.file_name.lower().endswith(
        (".xlsx", ".csv")
    ):
        frappe.throw(_("Only XLSX and CSV files are supported."))

    if int(file_doc.file_size or 0) > MAX_IMPORT_BYTES:
        frappe.throw(_("Import file exceeds the 10 MB limit."))

    content = file_doc.get_content()

    if isinstance(content, str):
        content = content.encode("utf-8")

    if len(content) > MAX_IMPORT_BYTES:
        frappe.throw(_("Import file exceeds the 10 MB limit."))

    if include_file_id:
        return file_doc.file_name, content, file_doc.name

    return file_doc.file_name, content


def get_import_digest(company, go_live_date, content):

    digest = hashlib.sha256()

    digest.update(company.encode("utf-8"))
    digest.update(b"\x00")
    digest.update(str(getdate(go_live_date)).encode("utf-8"))
    digest.update(b"\x00")
    digest.update(content)

    return digest.hexdigest()


@frappe.whitelist()
def preview_uploaded_opening_import(
    company, go_live_date, file_url
):

    check_import_permission(company)

    filename, content = get_private_import_file(
        file_url
    )

    result = preview_opening_import(
        company,
        go_live_date,
        filename,
        content,
    )

    result["file_digest"] = get_import_digest(
        company, go_live_date, content
    )

    return result


@frappe.whitelist(methods=["POST"])
def generate_uploaded_opening_drafts(
    company,
    go_live_date,
    file_url,
    file_digest,
):

    check_import_permission(company)

    filename, content, source_file_id = get_private_import_file(
        file_url,
        include_file_id=True,
    )

    actual_digest = get_import_digest(
        company, go_live_date, content
    )

    if not hmac.compare_digest(
        actual_digest, str(file_digest or "")
    ):
        frappe.throw(
            _("The import file or migration settings have changed. Run Preview again.")
        )

    return create_opening_import_drafts(
        company,
        go_live_date,
        filename,
        content,
        source_file_id=source_file_id,
    )


# ==========================================================
# BULK REVIEW, VERIFICATION AND SUBMISSION
# ==========================================================

def check_opening_review_permission(company):

    frappe.only_for(["HR Manager", "System Manager"])

    company_doc = frappe.get_doc("Company", company)
    company_doc.check_permission("read")

    if not frappe.has_permission(OPENING_DOCTYPE, "read"):
        frappe.throw(_("Not permitted."), frappe.PermissionError)


def get_opening_review_digest(opening):

    import json

    rows = []

    for row in opening.monthly_history:

        detail = {
            "payroll_month": str(getdate(row.payroll_month)),
            "history_confirmed": int(row.history_confirmed or 0),
            "eoy_csg_history_verified": int(
                row.eoy_csg_history_verified or 0
            ),
            "remarks": row.remarks or "",
        }

        for fieldname in AMOUNT_FIELDS:
            detail[fieldname] = float(row.get(fieldname) or 0)

        rows.append(detail)

    payload = {
        "name": opening.name,
        "employee": opening.employee,
        "company": opening.company,
        "payroll_period": opening.payroll_period,
        "payroll_go_live_date": str(opening.payroll_go_live_date),
        "modified": str(opening.modified),
        "history_verified": int(opening.history_verified or 0),
        "rows": sorted(
            rows,
            key=lambda row: row["payroll_month"],
        ),
    }

    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()


@frappe.whitelist()
def review_opening_drafts(company, go_live_date):

    check_opening_review_permission(company)

    go_live = getdate(go_live_date)

    names = frappe.get_list(
        OPENING_DOCTYPE,
        filters={
            "company": company,
            "payroll_go_live_date": go_live,
            "docstatus": 0,
        },
        fields=["name"],
        order_by="employee asc",
        limit_page_length=0,
    )

    results = []

    for record in names:

        opening = frappe.get_doc(
            OPENING_DOCTYPE,
            record.name,
        )

        opening.check_permission("read")

        confirmed = sum(
            int(row.history_confirmed or 0)
            for row in opening.monthly_history
        )

        status = "Awaiting Verification"
        error = None

        try:

            opening.validate()
            opening.validate_submission_dependencies()

            expected = set(opening.get_expected_months())

            actual = {
                getdate(row.payroll_month)
                for row in opening.monthly_history
            }

            if expected != actual:
                frappe.throw(_("Historical months are incomplete."))

            if (
                opening.history_verified
                and confirmed == len(opening.monthly_history)
            ):
                status = "Ready to Submit"

        except frappe.ValidationError as exc:
            status = "Validation Error"
            error = str(exc)

        results.append({
            "name": opening.name,
            "employee": opening.employee,
            "employee_name": opening.employee_name,
            "historical_months": len(opening.monthly_history),
            "confirmed_months": confirmed,
            "history_verified": int(opening.history_verified or 0),
            "taxable_emoluments":
                opening.total_opening_taxable_emoluments,
            "paye": opening.total_opening_paye,
            "fsc": opening.total_opening_fsc,
            "eoy_qualifying_earnings":
                opening.total_eoy_qualifying_earnings,
            "eoy_bonus_paid": opening.total_eoy_bonus_paid,
            "eoy_csg_base": sum(
                float(row.prescribed_eoy_bonus_csg_base or 0)
                for row in opening.monthly_history
                if getdate(row.payroll_month).year
                == getdate(opening.payroll_go_live_date).year
            ),
            "eoy_csg_unverified_months": sum(
                1 for row in opening.monthly_history
                if float(row.prescribed_eoy_bonus_paid or 0) > 0
                and not row.eoy_csg_history_verified
            ),
            "status": status,
            "error": error,
            "review_digest": get_opening_review_digest(opening),
        })

    return results


def load_selected_openings(
    company,
    go_live_date,
    selected,
    permission,
):

    check_opening_review_permission(company)

    selected = frappe.parse_json(selected)

    if not isinstance(selected, list) or not selected:
        frappe.throw(_("Select at least one Payroll Opening."))

    if len(selected) > 500:
        frappe.throw(_("Select a maximum of 500 openings per operation."))

    documents = []
    seen = set()

    if any(
        not isinstance(item, dict)
        or not isinstance(item.get("name"), str)
        or not item.get("name")
        for item in selected
    ):
        frappe.throw(_("Invalid selection."))

    selected = sorted(
        selected,
        key=lambda item: item["name"],
    )

    for item in selected:

        if not isinstance(item, dict):
            frappe.throw(_("Invalid selection."))

        name = item.get("name")

        if not name or name in seen:
            frappe.throw(_("Invalid or duplicate selection."))

        seen.add(name)

        opening = frappe.get_doc(
            OPENING_DOCTYPE,
            name,
            for_update=True,
        )

        opening.check_permission("read")
        opening.check_permission(permission)

        if (
            opening.company != company
            or getdate(opening.payroll_go_live_date)
                != getdate(go_live_date)
            or opening.docstatus != 0
        ):
            frappe.throw(
                _("Opening {0} does not match the selected migration.")
                .format(name)
            )

        actual_digest = get_opening_review_digest(opening)

        if not hmac.compare_digest(
            actual_digest,
            str(item.get("review_digest") or ""),
        ):
            frappe.throw(
                _("Opening {0} has changed. Review the drafts again.")
                .format(name)
            )

        opening.validate()
        opening.validate_submission_dependencies()

        documents.append(opening)

    return documents


@frappe.whitelist(methods=["POST"])
def verify_selected_openings(
    company,
    go_live_date,
    selected,
    reconciliation_confirmed=0,
):

    if str(reconciliation_confirmed) != "1":
        frappe.throw(
            _("Confirm reconciliation before verifying the openings.")
        )

    documents = load_selected_openings(
        company,
        go_live_date,
        selected,
        "write",
    )

    frappe.db.savepoint("bulk_opening_verification")

    verified = []

    try:

        for opening in documents:

            for row in opening.monthly_history:
                row.history_confirmed = 1

            opening.history_verified = 1

            opening.validate_history_completeness()

            opening.save()

            if not opening.history_verified:
                frappe.throw(
                    _("Opening {0} requires renewed verification.")
                    .format(opening.name)
                )

            opening.validate_history_completeness()

            verified.append(opening.name)

    except Exception:

        frappe.db.rollback(
            save_point="bulk_opening_verification"
        )

        raise

    return {
        "verified": verified,
        "count": len(verified),
    }


@frappe.whitelist(methods=["POST"])
def submit_verified_openings(
    company,
    go_live_date,
    selected,
    submission_confirmed=0,
):

    if str(submission_confirmed) != "1":
        frappe.throw(_("Confirm submission first."))

    documents = load_selected_openings(
        company,
        go_live_date,
        selected,
        "submit",
    )

    for opening in documents:

        opening.validate_history_completeness()

        if not opening.history_verified:
            frappe.throw(
                _("Opening {0} has not been verified.")
                .format(opening.name)
            )

    frappe.db.savepoint("bulk_opening_submission")

    submitted = []

    try:

        for opening in documents:

            opening.submit()

            submitted.append(opening.name)

    except Exception:

        frappe.db.rollback(
            save_point="bulk_opening_submission"
        )

        raise

    return {
        "submitted": submitted,
        "count": len(submitted),
    }
