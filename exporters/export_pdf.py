from __future__ import annotations

import os
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from database.db_manager import GRADE_LEVELS
from utils.thai_format import (
    build_cert_tokens,
    format_affiliation_formal,
    format_citizen_id,
    format_citizen_id_thai,
    split_thai_clusters,
    to_arabic_num,
    to_thai_num,
    wrap_tokens_to_lines,
)
from utils.validators import baht_text_thai

DEFAULT_PDF_OPTIONS: dict[str, Any] = {
    "numeral_mode": "thai",       # "thai" หรือ "arabic"
    "show_page_numbers": True,    # แสดงเลขหน้า (หน้า ๑ / ๒) และข้อมูลกำกับทุกหน้า
    "show_baht_text": True,       # แสดงยอดรวมเป็นตัวอักษรไทย เช่น (หนึ่งพันบาทถ้วน)
    "show_teacher_name": True,    # แสดงชื่อครูประจำชั้นใต้เส้นลงนาม
    "split_by_grade": False,      # แยกหน้าตามระดับชั้นเมื่อมีหลายชั้น
    "blank_date": False,          # เว้นช่องวันที่รับเงินให้กรอกด้วยมือ
    "draft_watermark": False,     # ใส่ลายน้ำ "ฉบับร่าง" บนทุกหน้า
}


def register_thai_fonts():
    font_dir = os.path.join("assets", "fonts")
    if not os.path.exists(os.path.join(font_dir, "THSarabunNew.ttf")):
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        font_dir = os.path.join(project_root, "assets", "fonts")

    regular_path = os.path.join(font_dir, "THSarabunNew.ttf")
    bold_path = os.path.join(font_dir, "THSarabunNew Bold.ttf")

    if not os.path.exists(regular_path):
        raise FileNotFoundError(f"ไม่พบไฟล์ฟอนต์ภาษาไทยที่: {regular_path}")

    registered = pdfmetrics.getRegisteredFontNames()
    if "THSarabun" not in registered:
        pdfmetrics.registerFont(TTFont("THSarabun", regular_path))
    if "THSarabunBold" not in registered:
        if os.path.exists(bold_path):
            pdfmetrics.registerFont(TTFont("THSarabunBold", bold_path))
        else:
            pdfmetrics.registerFont(TTFont("THSarabunBold", regular_path))


def draw_checkbox(c: canvas.Canvas, x: float, y: float, checked: bool = False):
    """วาดกล่องสี่เหลี่ยม Checkbox พร้อมเครื่องหมายถูก"""
    size = 10
    c.rect(x, y, size, size, stroke=1, fill=0)
    if checked:
        c.setLineWidth(1.3)
        c.line(x + 2, y + 5, x + 4.5, y + 2)
        c.line(x + 4.5, y + 2, x + 8.5, y + 8)
        c.setLineWidth(0.8)


def _fmt_num(val: Any, use_thai: bool) -> str:
    return to_thai_num(val) if use_thai else to_arabic_num(val)


def _wrap_cell_text(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    """
    วัดความกว้างข้อความชื่อและหมายเหตุ ตัดบรรทัดตามช่องว่างและกลุ่มอักขระไทย (ไม่ให้สระ/วรรณยุกต์แยก)
    """
    raw = (text or "").strip()
    if not raw:
        return [""]
    if pdfmetrics.stringWidth(raw, font_name, font_size) <= max_width:
        return [raw]

    lines: list[str] = []
    words = raw.split(" ")
    current = ""

    def flush_long_word(word: str) -> str:
        """กรณีคำเดี่ยวภาษาไทยยาวเกินความกว้างคอลัมน์ ให้ตัดทีละกลุ่มพยัญชนะ+สระ"""
        clusters = split_thai_clusters(word)
        buf = ""
        for cl in clusters:
            if not buf or pdfmetrics.stringWidth(buf + cl, font_name, font_size) <= max_width:
                buf += cl
            else:
                lines.append(buf)
                buf = cl
        return buf

    for w in words:
        if not w:
            continue
        candidate = f"{current} {w}".strip() if current else w
        if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
                current = ""
            if pdfmetrics.stringWidth(w, font_name, font_size) <= max_width:
                current = w
            else:
                current = flush_long_word(w)

    if current:
        lines.append(current)
    return lines or [""]


def _draw_draft_watermark(c: canvas.Canvas, width: float, height: float) -> None:
    """วาดลายน้ำ 'ฉบับร่าง' สีเทาอ่อนเฉียงกลางหน้ากระดาษ"""
    c.saveState()
    c.translate(width / 2.0, height / 2.0)
    c.rotate(38)
    c.setFillColor(colors.HexColor("#E2E8F0"))
    c.setFont("THSarabunBold", 92)
    c.drawCentredString(0, -20, "ฉบับร่าง")
    c.restoreState()


def _draw_page_footer(
    c: canvas.Canvas,
    width: float,
    margin_x: float,
    page_num: int,
    total_pages: int,
    school_name: str,
    expense_type: str,
    grade_level: str,
    use_thai: bool,
) -> None:
    """วาดข้อมูลกำกับและเลขหน้าจากจำนวนหน้าทั้งหมดด้านล่างทุกหน้า"""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setLineWidth(0.5)
    c.line(margin_x, 34, width - margin_x, 34)

    c.setFillColor(colors.HexColor("#475569"))
    c.setFont("THSarabun", 12)
    left_meta = _fmt_num(f"โรงเรียน{school_name}  |  {expense_type}  |  ชั้น {grade_level}", use_thai)
    c.drawString(margin_x, 20, left_meta)

    page_txt = f"หน้า {_fmt_num(page_num, use_thai)} / {_fmt_num(total_pages, use_thai)}"
    c.drawRightString(width - margin_x, 20, page_txt)
    c.restoreState()


def _draw_table_header(
    c: canvas.Canvas,
    margin_x: float,
    table_top: float,
    col_widths: list[float],
    col_x: list[float],
    header_h: float,
    use_thai: bool,
) -> None:
    """วาดหัวตาราง 7 คอลัมน์ (จัดข้อความกึ่งกลางทุกคอลัมน์)"""
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.black)
    c.setLineWidth(0.8)
    c.rect(margin_x, table_top - header_h, sum(col_widths), header_h)
    for x in col_x[1:-1]:
        c.line(x, table_top, x, table_top - header_h)

    c.setFont("THSarabunBold", 15)
    c.drawCentredString((col_x[0] + col_x[1]) / 2, table_top - 30, "ที่")
    c.drawCentredString((col_x[1] + col_x[2]) / 2, table_top - 30, "ชื่อ - สกุล นักเรียน")

    cid_mid = (col_x[2] + col_x[3]) / 2
    c.drawCentredString(cid_mid, table_top - 16, "เลขบัตรประจำตัว")
    c.drawCentredString(cid_mid, table_top - 31, "ประชาชนของนักเรียน")
    c.drawCentredString(cid_mid, table_top - 46, _fmt_num("13 หลัก", use_thai))

    amt_mid = (col_x[3] + col_x[4]) / 2
    c.drawCentredString(amt_mid, table_top - 22, "จำนวนเงิน")
    c.drawCentredString(amt_mid, table_top - 38, "(บาท)")

    date_mid = (col_x[4] + col_x[5]) / 2
    c.drawCentredString(date_mid, table_top - 22, "วันที่")
    c.drawCentredString(date_mid, table_top - 38, "รับเงิน")

    sign_mid = (col_x[5] + col_x[6]) / 2
    c.drawCentredString(sign_mid, table_top - 16, "ลายมือชื่อ")
    c.drawCentredString(sign_mid, table_top - 31, "ผู้ปกครอง/")
    c.drawCentredString(sign_mid, table_top - 46, "นักเรียน")

    c.drawCentredString((col_x[6] + col_x[7]) / 2, table_top - 30, "หมายเหตุ")


def _prepare_section_layout(
    school_info: dict,
    expense_type: str,
    semester_raw: str,
    grade_raw: str,
    teacher_name: str,
    records: list[dict],
    opts: dict[str, Any],
    col_widths: list[float],
    height: float,
) -> dict[str, Any]:
    """คำนวณการตัดบรรทัด ความสูงแถว และการแบ่งหน้าล่วงหน้า (เพื่อให้ได้เลขหน้าทั้งหมดที่แม่นยำ)"""
    use_thai = opts["numeral_mode"] == "thai"
    table_total_w = sum(col_widths)
    indent_pt = 70.0
    header_h = 52.0
    bottom_limit = 54.0 if opts["show_page_numbers"] else 40.0

    # เตรียมข้อความรับรอง (ย่อหน้า 2.5 ซม. + กระจายแบบไทย)
    total_students = _fmt_num(len(records), use_thai)
    school_raw = (school_info.get("school_name") or "").strip()
    if school_raw.startswith("โรงเรียน"):
        school_raw = school_raw[len("โรงเรียน"):].strip()
    school_name = _fmt_num(school_raw, use_thai) if school_raw else "........................................"

    affiliation_formal = format_affiliation_formal(school_info.get("affiliation", ""), thai_digits=use_thai)
    tokens = build_cert_tokens(total_students, school_name, affiliation_formal)
    measure16 = lambda s: pdfmetrics.stringWidth(s, "THSarabun", 16)
    cert_lines = wrap_tokens_to_lines(tokens, measure16, table_total_w - indent_pt, table_total_w)

    y_text_start = height - 194
    cert_line_step = 22.0
    first_table_top = y_text_start - (len(cert_lines) * cert_line_step) - 14.0
    cont_table_top = height - 68.0  # พื้นที่สำหรับหัวกระดาษกำกับหน้าต่อ

    # เตรียมแถวข้อมูลพร้อมตัดบรรทัดชื่อ-สกุลและหมายเหตุ
    name_max_w = col_widths[1] - 10.0
    note_max_w = col_widths[6] - 8.0
    line_h_cell = 15.0

    prepared_rows: list[dict[str, Any]] = []
    total_satang = 0
    for idx, rec in enumerate(records, start=1):
        amt_satang = int(rec.get("amount", 0) or 0)
        total_satang += amt_satang
        raw_name = _fmt_num(rec.get("full_name", ""), use_thai)
        raw_note = rec.get("remark") if rec.get("remark") is not None else rec.get("note", "")
        raw_note = _fmt_num(raw_note or "", use_thai)

        name_lines = _wrap_cell_text(raw_name, "THSarabun", 15, name_max_w)
        note_lines = _wrap_cell_text(raw_note, "THSarabun", 13.5, note_max_w)
        max_lines = max(len(name_lines), len(note_lines), 1)
        row_h = max(22.0, max_lines * line_h_cell + 7.0)

        cid_str = (
            format_citizen_id_thai(rec.get("citizen_id", ""))
            if use_thai
            else format_citizen_id(rec.get("citizen_id", ""))
        )
        paid_date_str = "" if opts["blank_date"] else _fmt_num(rec.get("paid_date", ""), use_thai)

        prepared_rows.append(
            {
                "no": _fmt_num(idx, use_thai),
                "name_lines": name_lines,
                "cid": cid_str,
                "amount_str": _fmt_num(f"{amt_satang / 100.0:,.2f}", use_thai),
                "paid_date": paid_date_str,
                "note_lines": note_lines,
                "row_h": row_h,
            }
        )

    # คำนวณความสูงบล็อกสรุปยอด + ตัวอักษรไทย + ส่วนลงนาม 3 ตำแหน่ง (เพื่อจัดให้อยู่ด้วยกันเมื่อพื้นที่พอ)
    sum_row_h = 24.0
    baht_text_h = 22.0 if opts["show_baht_text"] else 0.0
    sig_block_h = 150.0
    closing_block_h = sum_row_h + baht_text_h + sig_block_h

    # แบ่งแถวลงหน้ากระดาษ
    pages: list[dict[str, Any]] = []
    curr_page_rows: list[dict[str, Any]] = []
    is_first_page = True
    curr_y = first_table_top - header_h

    for row in prepared_rows:
        if curr_y - row["row_h"] < bottom_limit and curr_page_rows:
            pages.append(
                {
                    "is_first": is_first_page,
                    "table_top": first_table_top if is_first_page else cont_table_top,
                    "rows": curr_page_rows,
                    "has_closing": False,
                }
            )
            curr_page_rows = []
            is_first_page = False
            curr_y = cont_table_top - header_h

        curr_page_rows.append(row)
        curr_y -= row["row_h"]

    # ตรวจสอบว่าส่วนสรุปยอด+ตัวอักษร+ส่วนลงนามอยู่หน้าสุดท้ายพร้อมแถวสุดท้ายได้ไหม
    if curr_y - closing_block_h >= bottom_limit:
        pages.append(
            {
                "is_first": is_first_page,
                "table_top": first_table_top if is_first_page else cont_table_top,
                "rows": curr_page_rows,
                "has_closing": True,
            }
        )
    else:
        # ถ้าแถวมีอยู่บนหน้านี้ ให้ปิดหน้านี้ก่อน แล้ววางยอดรวม+ตัวอักษร+ลงนามรวมกันไว้หน้าถัดไป (ไม่แยกชิ้น)
        if curr_page_rows or is_first_page:
            pages.append(
                {
                    "is_first": is_first_page,
                    "table_top": first_table_top if is_first_page else cont_table_top,
                    "rows": curr_page_rows,
                    "has_closing": False,
                }
            )
        pages.append(
            {
                "is_first": False,
                "table_top": cont_table_top,
                "rows": [],
                "has_closing": True,
                "closing_only": True,
            }
        )

    return {
        "expense_type": expense_type,
        "semester_raw": semester_raw,
        "grade_raw": grade_raw,
        "teacher_name": teacher_name,
        "school_name": school_name,
        "cert_lines": cert_lines,
        "y_text_start": y_text_start,
        "cert_line_step": cert_line_step,
        "total_satang": total_satang,
        "pages": pages,
    }


def export_payment_pdf(
    output_path: str,
    school_info: dict,
    filter_meta: dict,
    records: list,
    pdf_options: Optional[dict[str, Any]] = None,
) -> str:
    """
    สร้างเอกสาร PDF แบบหลักฐานการจ่ายเงินขนาด A4 แนวตั้ง (รองรับ Task 12 เต็มรูปแบบ):
    - ตัดบรรทัดชื่อและหมายเหตุยาวพร้อมปรับความสูงแถวอัตโนมัติ
    - เลขหน้าจากจำนวนหน้าทั้งหมด (หน้า ๑ / ๒) และข้อมูลกำกับทุกหน้า
    - จัดยอดรวม + ยอดเงินตัวอักษรไทย + ส่วนลงนามให้อยู่ด้วยกันเมื่อพื้นที่พอ
    - ตัวเลือก: เลขไทย/อารบิก, เลขหน้า, ยอดตัวอักษร, ชื่อครู, แยกหน้าตามชั้น, เว้นวันที่, ลายน้ำฉบับร่าง
    """
    register_thai_fonts()

    opts = dict(DEFAULT_PDF_OPTIONS)
    if pdf_options:
        opts.update(pdf_options)

    use_thai = opts["numeral_mode"] == "thai"

    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4  # 595.27 x 841.89 pt
    col_widths = [30.0, 134.0, 118.0, 62.0, 56.0, 63.0, 42.0]  # รวม 505 pt
    table_total_w = sum(col_widths)
    margin_x = (width - table_total_w) / 2.0
    col_x = [margin_x]
    for w in col_widths:
        col_x.append(col_x[-1] + w)
    header_h = 52.0
    indent_pt = 70.0

    expense_type = filter_meta.get("expense_type", "")
    semester_raw = str(filter_meta.get("semester", "....."))
    teachers_map = filter_meta.get("teachers_map") or {}

    # จัดกลุ่มตามชั้นหากเปิด split_by_grade=True
    grade_groups: list[tuple[str, list[dict], str]] = []
    if opts["split_by_grade"] and records:
        grouped: dict[str, list[dict]] = {}
        for r in records:
            g = (r.get("grade_level") or filter_meta.get("grade_level") or "").strip()
            grouped.setdefault(g, []).append(r)
        ordered_grades = [g for g in GRADE_LEVELS if g in grouped] + [
            g for g in grouped.keys() if g not in GRADE_LEVELS
        ]
        for g in ordered_grades:
            t_name = teachers_map.get(g) or filter_meta.get("teacher_name", "")
            grade_groups.append((g, grouped[g], t_name))
    else:
        g = filter_meta.get("grade_level", "")
        grade_groups.append((g, list(records), filter_meta.get("teacher_name", "")))

    # Phase 1: เตรียม layout ทุก section เพื่อคำนวณจำนวนหน้าทั้งหมดที่แท้จริง
    sections = [
        _prepare_section_layout(
            school_info=school_info,
            expense_type=expense_type,
            semester_raw=semester_raw,
            grade_raw=g,
            teacher_name=t_name,
            records=grp_recs,
            opts=opts,
            col_widths=col_widths,
            height=height,
        )
        for g, grp_recs, t_name in grade_groups
    ]
    total_pages = sum(len(sec["pages"]) for sec in sections)

    cid_mid = (col_x[2] + col_x[3]) / 2.0
    date_mid = (col_x[4] + col_x[5]) / 2.0
    measure16 = lambda s: pdfmetrics.stringWidth(s, "THSarabun", 16)

    # Phase 2: วาดทีละหน้าพร้อมเลขหน้า 1..total_pages
    global_page_no = 0
    for sec in sections:
        grade_raw = sec["grade_raw"]
        school_name = sec["school_name"]
        year_str = _fmt_num(school_info.get("academic_year", "........"), use_thai)
        semester_str = _fmt_num(sec["semester_raw"], use_thai)

        for p_info in sec["pages"]:
            if global_page_no > 0:
                c.showPage()
            global_page_no += 1

            # ลายน้ำฉบับร่าง (ถ้าเปิดใช้งาน)
            if opts["draft_watermark"]:
                _draw_draft_watermark(c, width, height)

            c.setFillColor(colors.black)
            c.setStrokeColor(colors.black)

            if p_info["is_first"]:
                # 1. หัวเรื่องกลางหน้ากระดาษ (ไม่มี 'เอกสารหมายเลข ๑')
                c.setFont("THSarabunBold", 20)
                c.drawCentredString(width / 2, height - 50, "แบบหลักฐานการจ่ายเงิน")

                # 2. ภาคเรียนที่ / ปีการศึกษา
                c.setFont("THSarabun", 16)
                c.drawCentredString(
                    width / 2,
                    height - 76,
                    f"ภาคเรียนที่   {semester_str}      ปีการศึกษา   {year_str}",
                )

                # 3. ตัวเลือกประเภทเงิน 4 ช่อง
                y_chk1 = height - 106
                y_chk2 = height - 128

                draw_checkbox(c, margin_x + 8, y_chk1, expense_type == "ค่าอุปกรณ์การเรียน")
                c.drawString(margin_x + 24, y_chk1, "ค่าอุปกรณ์การเรียน")

                draw_checkbox(c, 330, y_chk1, expense_type == "ค่าเครื่องแบบนักเรียน")
                c.drawString(346, y_chk1, "ค่าเครื่องแบบนักเรียน")

                draw_checkbox(
                    c,
                    margin_x + 8,
                    y_chk2,
                    expense_type == "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)",
                )
                c.drawString(margin_x + 24, y_chk2, "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)")

                draw_checkbox(c, 330, y_chk2, expense_type == "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)")
                c.drawString(346, y_chk2, "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)")

                # เส้นประคั่น
                c.setDash(3, 3)
                c.setLineWidth(1.4)
                c.line(margin_x, height - 142, width - margin_x, height - 142)
                c.setDash()
                c.setLineWidth(0.8)

                # 4. ระดับชั้น (เฉพาะอนุบาล และ ประถมศึกษา)
                is_anuban = "อนุบาล" in grade_raw
                is_prathom = "ป." in grade_raw or "ประถม" in grade_raw
                anuban_num = (
                    _fmt_num(grade_raw.replace("อนุบาล", "").strip(), use_thai)
                    if is_anuban
                    else "...................."
                )
                prathom_num = (
                    _fmt_num(grade_raw.replace("ป.", "").replace("ประถมศึกษาปีที่", "").strip(), use_thai)
                    if is_prathom
                    else "...................."
                )

                y_grade = height - 166
                c.setFont("THSarabunBold", 16)
                c.drawString(margin_x, y_grade, "ระดับชั้น")

                c.setFont("THSarabun", 16)
                draw_checkbox(c, margin_x + 70, y_grade, is_anuban)
                c.drawString(margin_x + 86, y_grade, f"อนุบาลปีที่  {anuban_num}")

                draw_checkbox(c, 265, y_grade, is_prathom)
                c.drawString(281, y_grade, f"ประถมศึกษาปีที่  {prathom_num}")

                # 5. ข้อความรับรอง (ย่อหน้า 2.5 ซม. + กระจายแบบไทยเต็มบรรทัด)
                cert_lines = sec["cert_lines"]
                y_text = sec["y_text_start"]
                line_step = sec["cert_line_step"]
                for idx_line, line_txt in enumerate(cert_lines):
                    draw_x = (margin_x + indent_pt) if idx_line == 0 else margin_x
                    draw_y = y_text - (idx_line * line_step)
                    target_w = (table_total_w - indent_pt) if idx_line == 0 else table_total_w
                    is_last = idx_line == len(cert_lines) - 1

                    if is_last:
                        c.drawString(draw_x, draw_y, line_txt)
                    else:
                        clusters = split_thai_clusters(line_txt)
                        cl_widths = [measure16(cl) for cl in clusters]
                        extra = target_w - sum(cl_widths)
                        if len(clusters) > 1 and extra > 0:
                            step_extra = extra / (len(clusters) - 1)
                            cur_x = draw_x
                            for cl, cw in zip(clusters, cl_widths):
                                c.drawString(cur_x, draw_y, cl)
                                cur_x += cw + step_extra
                        else:
                            c.drawString(draw_x, draw_y, line_txt)
            else:
                # ข้อมูลกำกับหน้าต่อ (หน้า 2+)
                c.setFont("THSarabunBold", 15)
                cont_title = _fmt_num(
                    f"แบบหลักฐานการจ่ายเงิน (ต่อ) — {expense_type}  |  ชั้น {grade_raw}  ภาคเรียนที่ {semester_str}/{year_str}",
                    use_thai,
                )
                c.drawString(margin_x, height - 48, cont_title)

            # วาดตารางและแถวข้อมูลของหน้านี้ (หากไม่ใช่หน้าปิดอย่างเดียว)
            table_top = p_info["table_top"]
            curr_y = table_top
            if not p_info.get("closing_only"):
                _draw_table_header(c, margin_x, table_top, col_widths, col_x, header_h, use_thai)
                curr_y = table_top - header_h

                for row in p_info["rows"]:
                    row_h = row["row_h"]
                    c.setLineWidth(0.8)
                    c.rect(margin_x, curr_y - row_h, table_total_w, row_h)
                    for x in col_x[1:-1]:
                        c.line(x, curr_y, x, curr_y - row_h)

                    # แสดงเลขลำดับ เลขบัตร จำนวนเงิน วันที่รับ ให้อยู่ระดับบรรทัดแรกของแถว (หรือกึ่งกลางแถว)
                    mid_y = curr_y - (row_h / 2.0) - 4.0
                    c.setFont("THSarabun", 15)
                    c.drawCentredString((col_x[0] + col_x[1]) / 2, mid_y, row["no"])
                    c.drawCentredString(cid_mid, mid_y, row["cid"])
                    c.drawRightString(col_x[4] - 5, mid_y, row["amount_str"])
                    c.drawCentredString(date_mid, mid_y, row["paid_date"])

                    # วาดชื่อ-สกุล (รองรับหลายบรรทัดเมื่อชื่อยาว)
                    name_lines = row["name_lines"]
                    name_top_y = curr_y - 15.0
                    for li, n_line in enumerate(name_lines):
                        c.drawString(col_x[1] + 5, name_top_y - (li * 15.0), n_line)

                    # วาดหมายเหตุ (รองรับหลายบรรทัด)
                    c.setFont("THSarabun", 13.5)
                    note_lines = row["note_lines"]
                    note_top_y = curr_y - 14.5
                    for li, nt_line in enumerate(note_lines):
                        c.drawCentredString((col_x[6] + col_x[7]) / 2, note_top_y - (li * 14.5), nt_line)

                    curr_y -= row_h

            # บล็อกปิดท้าย: ยอดรวม (ตรงคอลัมน์จำนวนเงิน) + ยอดเงินตัวอักษรไทย + ส่วนลงนาม 3 ตำแหน่ง
            if p_info["has_closing"]:
                sum_row_h = 24.0
                c.setFont("THSarabunBold", 16)
                c.drawRightString(col_x[3] - 8, curr_y - 17, "รวมทั้งสิ้น")
                c.setLineWidth(0.9)
                c.rect(col_x[3], curr_y - sum_row_h, col_widths[3], sum_row_h)
                total_str = _fmt_num(f"{sec['total_satang'] / 100.0:,.2f}", use_thai)
                c.drawRightString(col_x[4] - 5, curr_y - 17, total_str)
                curr_y -= sum_row_h

                # จำนวนเงินตัวอักษรไทย (ถ้าเปิดใช้งาน)
                if opts["show_baht_text"]:
                    baht_words = f"({baht_text_thai(sec['total_satang'])})"
                    c.setFont("THSarabunBold", 15)
                    c.drawCentredString(width / 2.0, curr_y - 20, baht_words)
                    curr_y -= 24.0

                # ส่วนลงนามท้ายกระดาษ 3 ตำแหน่ง (จัดกึ่งกลางสมดุล)
                sign_y = curr_y - 48.0
                payer_name = _fmt_num(
                    (school_info.get("finance_officer") or "").strip() or "..........................................",
                    use_thai,
                )
                raw_teacher = sec["teacher_name"].strip() if opts["show_teacher_name"] else ""
                teacher_disp = _fmt_num(raw_teacher, use_thai) if raw_teacher else ".........................................."
                director_name = _fmt_num(
                    (school_info.get("director_name") or "").strip() or "..........................................",
                    use_thai,
                )

                left_center = margin_x + table_total_w * 0.25
                right_center = margin_x + table_total_w * 0.75

                c.setFont("THSarabun", 16)
                c.drawCentredString(left_center, sign_y, "ลงชื่อ.............................................ผู้จ่ายเงิน")
                c.drawCentredString(left_center - 8, sign_y - 22, f"( {payer_name} )")

                c.drawCentredString(right_center, sign_y, "ลงชื่อ.............................................ครูประจำชั้น")
                c.drawCentredString(right_center - 12, sign_y - 22, f"( {teacher_disp} )")

                dir_y = sign_y - 60.0
                c.setFont("THSarabunBold", 16)
                c.drawCentredString(width / 2, dir_y, "ตรวจสอบแล้วถูกต้อง")

                c.setFont("THSarabun", 16)
                c.drawCentredString(width / 2, dir_y - 32, "ลงชื่อ.............................................ผู้อำนวยการโรงเรียน")
                c.drawCentredString(width / 2 - 22, dir_y - 54, f"( {director_name} )")

            # เลขหน้าและข้อมูลกำกับด้านล่างทุกหน้า
            if opts["show_page_numbers"]:
                _draw_page_footer(
                    c,
                    width,
                    margin_x,
                    global_page_no,
                    total_pages,
                    school_name,
                    expense_type,
                    grade_raw,
                    use_thai,
                )

    c.save()
    return output_path
