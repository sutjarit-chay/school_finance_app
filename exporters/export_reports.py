from __future__ import annotations

import os
import re
from typing import Any, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from database.db_manager import (
    GRADE_LEVELS,
    create_document_batch,
    get_all_homeroom_teachers,
    get_filtered_payments,
    get_school_info,
    log_export_event,
)
from exporters.export_excel import export_payment_excel
from exporters.export_pdf import export_payment_pdf
from exporters.export_word import export_payment_word


def export_school_summary_excel(
    output_path: str,
    school_info: dict[str, Any],
    report_data: dict[str, Any],
) -> str:
    """ส่งออกรายงานสรุปทั้งโรงเรียน (รายชั้น อนุบาล 1 – ป.6) เป็นไฟล์ Excel พร้อมสูตร =SUM(...)"""
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "รายงานสรุปทั้งโรงเรียน"

    f_title = Font(name="TH Sarabun New", size=18, bold=True)
    f_hdr = Font(name="TH Sarabun New", size=14, bold=True)
    f_body = Font(name="TH Sarabun New", size=14)
    fill_hdr = PatternFill(start_color="EBF3FE", end_color="EBF3FE", fill_type="solid")
    fill_sum = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")
    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    school_name = (school_info.get("school_name") or "").strip()
    ws.merge_cells("A1:G1")
    ws["A1"] = f"รายงานสรุปการจ่ายเงินทั้งโรงเรียน — {school_name}"
    ws["A1"].font = f_title
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A2:G2")
    ws["A2"] = (
        f"ภาคเรียน: {report_data.get('semester', 'ทั้งหมด')}  |  "
        f"ประเภทเงิน: {report_data.get('expense_type', 'ทั้งหมด')}  (ไม่นับรายการยกเลิก)"
    )
    ws["A2"].font = f_hdr
    ws["A2"].alignment = Alignment(horizontal="center")

    headers = [
        "ระดับชั้น",
        "ผู้มีสิทธิ (คน)",
        "รับแล้ว (คน)",
        "ค้างรับ (คน)",
        "ยอดตามรายชื่อ (บาท)",
        "ยอดจ่ายจริง (บาท)",
        "ยอดค้างรับ (บาท)",
    ]
    ws.append([])
    ws.append(headers)
    for col_i in range(1, 8):
        c = ws.cell(row=4, column=col_i)
        c.font = f_hdr
        c.fill = fill_hdr
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center")

    start_r = 5
    for idx, g_row in enumerate(report_data.get("by_grade", [])):
        r = start_r + idx
        ws.append([
            g_row["grade_level"],
            g_row["eligible_count"],
            g_row["paid_count"],
            g_row["pending_count"],
            g_row["eligible_satang"] / 100.0,
            g_row["paid_satang"] / 100.0,
            g_row["pending_satang"] / 100.0,
        ])
        for col_i in range(1, 8):
            c = ws.cell(row=r, column=col_i)
            c.font = f_body
            c.border = border
            if col_i == 1:
                c.alignment = Alignment(horizontal="center")
            elif col_i in (2, 3, 4):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            else:
                c.number_format = "#,##0.00"
                c.alignment = Alignment(horizontal="right")

    end_r = start_r + len(report_data.get("by_grade", [])) - 1
    sum_r = end_r + 1
    ws.cell(row=sum_r, column=1, value="รวมทั้งโรงเรียน").alignment = Alignment(horizontal="center")
    for col_i in range(2, 8):
        col_ltr = openpyxl.utils.get_column_letter(col_i)
        c = ws.cell(row=sum_r, column=col_i, value=f"=SUM({col_ltr}{start_r}:{col_ltr}{end_r})")
        c.number_format = "#,##0" if col_i in (2, 3, 4) else "#,##0.00"
        c.alignment = Alignment(horizontal="right")
    for col_i in range(1, 8):
        c = ws.cell(row=sum_r, column=col_i)
        c.font = f_hdr
        c.fill = fill_sum
        c.border = border

    for i, w in enumerate([16, 15, 15, 15, 22, 22, 22], start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    wb.save(output_path)
    return output_path


def export_all_grades_batch(
    db_path: str,
    expense_type: str,
    semester: str,
    output_target: str,
    export_mode: str = "pdf_combined",
    doc_number: str = "",
    lock_immediately: bool = False,
    operator: str = "",
    pdf_options: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    ส่งออกเอกสารครบทุกชั้นที่มีข้อมูลในครั้งเดียว พร้อมออกเลขที่ชุดเอกสารและเลือกส่งล็อกได้ (Task 19)
    export_mode:
      - 'pdf_combined': ไฟล์ PDF รวมเล่มเดียว แยกหน้าตามชั้นอัตโนมัติ (output_target = ไฟล์ .pdf)
      - 'pdf_per_grade': ไฟล์ PDF แยกตามระดับชั้นลงในโฟลเดอร์ (output_target = โฟลเดอร์)
      - 'word_per_grade': ไฟล์ Word แยกตามระดับชั้นลงในโฟลเดอร์ (output_target = โฟลเดอร์)
      - 'excel_per_grade': ไฟล์ Excel แยกตามระดับชั้นลงในโฟลเดอร์ (output_target = โฟลเดอร์)
    """
    school_info = get_school_info(db_path) or {}
    academic_year = school_info.get("academic_year") or "2569"
    sem_only = semester.split("/")[0] if "/" in str(semester) else str(semester)
    teachers_map = get_all_homeroom_teachers(db_path)

    all_active = get_filtered_payments(
        db_path,
        expense_type=expense_type,
        grade_level=None,
        semester=semester,
        include_cancelled=False,
    )
    if not all_active:
        raise ValueError(f"ไม่พบรายการนักเรียนที่ใช้งานอยู่สำหรับ '{expense_type}' ภาคเรียน {semester}")

    # เรียงตามลำดับชั้นมาตรฐาน อนุบาล 1 - ป.6
    grouped: dict[str, list[dict[str, Any]]] = {}
    for rec in all_active:
        grouped.setdefault(rec["grade_level"], []).append(rec)
    ordered_grades = [g for g in GRADE_LEVELS if g in grouped] + [g for g in grouped if g not in GRADE_LEVELS]
    ordered_records = [rec for g in ordered_grades for rec in grouped[g]]
    total_satang = sum(int(r.get("amount", 0) or 0) for r in ordered_records)

    safe_doc = re.sub(r'[\\/:*?"<>|\s]+', "_", (doc_number or "batch")).strip("_")
    created_files: list[str] = []

    if export_mode == "pdf_combined":
        opts = dict(pdf_options or {})
        opts["split_by_grade"] = True
        opts["draft_watermark"] = not lock_immediately and bool(opts.get("draft_watermark", False))
        export_payment_pdf(
            output_target,
            school_info,
            {
                "expense_type": expense_type,
                "grade_level": ordered_grades[0],
                "semester": sem_only,
                "teacher_name": teachers_map.get(ordered_grades[0], ""),
                "teachers_map": teachers_map,
            },
            ordered_records,
            pdf_options=opts,
        )
        created_files.append(output_target)
        fmt_label = "PDF_BATCH"
    else:
        os.makedirs(output_target, exist_ok=True)
        for g in ordered_grades:
            recs_g = grouped[g]
            safe_g = g.replace(" ", "")
            meta_g = {
                "expense_type": expense_type,
                "grade_level": g,
                "semester": sem_only,
                "teacher_name": teachers_map.get(g, ""),
                "teachers_map": teachers_map,
            }
            if export_mode == "pdf_per_grade":
                f_path = os.path.join(output_target, f"{safe_doc}_{safe_g}.pdf")
                export_payment_pdf(f_path, school_info, meta_g, recs_g, pdf_options=pdf_options)
                fmt_label = "PDF_BATCH"
            elif export_mode == "word_per_grade":
                f_path = os.path.join(output_target, f"{safe_doc}_{safe_g}.docx")
                export_payment_word(f_path, school_info, meta_g, recs_g)
                fmt_label = "WORD_BATCH"
            elif export_mode == "excel_per_grade":
                f_path = os.path.join(output_target, f"{safe_doc}_{safe_g}.xlsx")
                export_payment_excel(f_path, school_info, meta_g, recs_g)
                fmt_label = "EXCEL_BATCH"
            else:
                raise ValueError(f"รูปแบบการส่งออกไม่ถูกต้อง: {export_mode}")
            created_files.append(f_path)

    batch_id = create_document_batch(
        db_path,
        doc_number=doc_number,
        academic_year=academic_year,
        semester=semester,
        expense_type=expense_type,
        grade_scope="ทุกชั้น",
        record_count=len(ordered_records),
        total_satang=total_satang,
        output_path=output_target,
        lock_immediately=lock_immediately,
        operator=operator,
    )
    log_export_event(
        db_path,
        export_format=fmt_label,
        expense_type=expense_type,
        grade_level="ทุกชั้น",
        semester=semester,
        record_count=len(ordered_records),
        total_satang=total_satang,
        output_path=output_target,
        options={"doc_number": doc_number, "mode": export_mode, "grades": ordered_grades},
        operator=operator,
    )

    return {
        "batch_id": batch_id,
        "doc_number": doc_number,
        "grades": ordered_grades,
        "record_count": len(ordered_records),
        "total_satang": total_satang,
        "files": created_files,
        "locked": lock_immediately,
    }
