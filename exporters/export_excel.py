import os
import openpyxl
from openpyxl.styles import Font, Alignment, Border, Side


def export_payment_excel(output_path: str, school_info: dict, filter_meta: dict, records: list):
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "หลักฐานการจ่ายเงิน"

    font_title = Font(name="TH Sarabun New", size=18, bold=True)
    font_header = Font(name="TH Sarabun New", size=14, bold=True)
    font_body = Font(name="TH Sarabun New", size=14)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # หัวเอกสาร
    ws.merge_cells("A1:G1")
    ws["A1"] = f"แบบหลักฐานการจ่ายเงิน - {filter_meta.get('expense_type', '')}"
    ws["A1"].font = font_title
    ws["A1"].alignment = Alignment(horizontal="center")

    school_raw = (school_info.get("school_name") or "").strip()
    school_disp = school_raw if school_raw.startswith("โรงเรียน") else f"โรงเรียน {school_raw}"
    ws.merge_cells("A2:G2")
    ws["A2"] = (
        f"{school_disp} | "
        f"ระดับชั้น {filter_meta.get('grade_level', '')} | "
        f"ภาคเรียนที่ {filter_meta.get('semester', '')}"
    )
    ws["A2"].font = font_header
    ws["A2"].alignment = Alignment(horizontal="center")

    # หัวตารางแถวที่ 4
    headers = [
        "ที่",
        "ชื่อ - สกุล นักเรียน",
        "เลขบัตรประจำตัวประชาชน 13 หลัก",
        "จำนวนเงิน (บาท)",
        "วันที่รับเงิน",
        "ลายมือชื่อผู้ปกครอง/นักเรียน",
        "หมายเหตุ",
    ]
    ws.append([])
    ws.append(headers)

    for col_idx in range(1, 8):
        cell = ws.cell(row=4, column=col_idx)
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # ข้อมูลนักเรียน
    start_row = 5
    for idx, rec in enumerate(records, start=1):
        r = start_row + idx - 1
        amt_baht = (rec.get("amount", 0) or 0) / 100.0
        note_text = rec.get("remark") if rec.get("remark") is not None else rec.get("note", "")
        ws.append([
            idx,
            rec.get("full_name", ""),
            str(rec.get("citizen_id", "") or ""),
            amt_baht,
            rec.get("paid_date", ""),
            "",
            note_text or "",
        ])
        for c_i in range(1, 8):
            cell = ws.cell(row=r, column=c_i)
            cell.font = font_body
            cell.border = thin_border
            if c_i == 3:
                cell.number_format = "@"
            elif c_i == 4:
                cell.number_format = "#,##0.00"

    # แถวรวมยอดด้วยสูตร Excel =SUM(...)
    end_row = start_row + len(records) - 1
    sum_row = end_row + 1
    ws.cell(row=sum_row, column=3, value="รวมทั้งสิ้น").font = font_header
    ws.cell(row=sum_row, column=3).alignment = Alignment(horizontal="right")

    sum_cell = ws.cell(row=sum_row, column=4, value=f"=SUM(D{start_row}:D{end_row})" if records else 0)
    sum_cell.font = font_header
    sum_cell.number_format = "#,##0.00"
    sum_cell.border = thin_border

    # ปรับความกว้างคอลัมน์อัตโนมัติ
    widths = [8, 28, 25, 18, 16, 24, 18]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    wb.save(output_path)
    return output_path
