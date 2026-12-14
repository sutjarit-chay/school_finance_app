import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from utils.thai_format import to_thai_num, format_citizen_id_thai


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


def _draw_table_header(c: canvas.Canvas, margin_x: float, table_top: float, col_widths: list, col_x: list, header_h: float):
    """วาดหัวตาราง 7 คอลัมน์"""
    c.setLineWidth(0.8)
    c.rect(margin_x, table_top - header_h, sum(col_widths), header_h)
    for x in col_x[1:-1]:
        c.line(x, table_top, x, table_top - header_h)

    c.setFont("THSarabunBold", 15)
    c.drawCentredString((col_x[0] + col_x[1]) / 2, table_top - 22, "ที่")
    c.drawCentredString((col_x[1] + col_x[2]) / 2, table_top - 22, "ชื่อ - สกุล นักเรียน")

    # หัวคอลัมน์เลขบัตร 3 บรรทัด
    cid_mid = (col_x[2] + col_x[3]) / 2
    c.drawCentredString(cid_mid, table_top - 16, "เลขบัตรประจำตัว")
    c.drawCentredString(cid_mid, table_top - 31, "ประชาชนของนักเรียน")
    c.drawCentredString(cid_mid, table_top - 46, "๑๓ หลัก")

    amt_mid = (col_x[3] + col_x[4]) / 2
    c.drawCentredString(amt_mid, table_top - 20, "จำนวนเงิน")
    c.drawCentredString(amt_mid, table_top - 36, "(บาท)")

    date_mid = (col_x[4] + col_x[5]) / 2
    c.drawCentredString(date_mid, table_top - 20, "วันที่")
    c.drawCentredString(date_mid, table_top - 36, "รับเงิน")

    sign_mid = (col_x[5] + col_x[6]) / 2
    c.drawCentredString(sign_mid, table_top - 16, "ลายมือชื่อ")
    c.drawCentredString(sign_mid, table_top - 31, "ผู้ปกครอง/")
    c.drawCentredString(sign_mid, table_top - 46, "นักเรียน")

    c.drawCentredString((col_x[6] + col_x[7]) / 2, table_top - 22, "หมายเหตุ")


def export_payment_pdf(output_path: str, school_info: dict, filter_meta: dict, records: list):
    register_thai_fonts()

    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4  # 595.27 x 841.89 pt
    margin_x = 45

    # 1. มุมขวาบน: เอกสารหมายเลข ๑
    c.setFont("THSarabunBold", 16)
    c.drawRightString(width - margin_x, height - 40, "เอกสารหมายเลข ๑")

    # 2. หัวเรื่องกลางหน้ากระดาษ
    c.setFont("THSarabunBold", 20)
    c.drawCentredString(width / 2, height - 68, "แบบหลักฐานการจ่ายเงิน")

    # 3. ภาคเรียนที่ / ปีการศึกษา
    semester_str = to_thai_num(filter_meta.get("semester", "....."))
    year_str = to_thai_num(school_info.get("academic_year", "........"))
    c.setFont("THSarabun", 16)
    c.drawCentredString(width / 2, height - 92, f"ภาคเรียนที่   {semester_str}      ปีการศึกษา   {year_str}")

    # 4. ตัวเลือกประเภทเงิน 4 ช่อง
    selected_type = filter_meta.get("expense_type", "")
    y_chk1 = height - 120
    y_chk2 = height - 142

    draw_checkbox(c, margin_x + 10, y_chk1, selected_type == "ค่าอุปกรณ์การเรียน")
    c.drawString(margin_x + 26, y_chk1, "ค่าอุปกรณ์การเรียน")

    draw_checkbox(c, 330, y_chk1, selected_type == "ค่าเครื่องแบบนักเรียน")
    c.drawString(346, y_chk1, "ค่าเครื่องแบบนักเรียน")

    draw_checkbox(c, margin_x + 10, y_chk2, selected_type == "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)")
    c.drawString(margin_x + 26, y_chk2, "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)")

    draw_checkbox(c, 330, y_chk2, selected_type == "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)")
    c.drawString(346, y_chk2, "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)")

    # เส้นประคั่น
    c.setDash(3, 3)
    c.setLineWidth(1.5)
    c.line(margin_x, height - 155, width - margin_x, height - 155)
    c.setDash()
    c.setLineWidth(0.8)

    # 5. ระดับชั้น (เฉพาะอนุบาล และ ประถมศึกษา ตามที่กำหนด)
    grade_raw = filter_meta.get("grade_level", "")
    is_anuban = "อนุบาล" in grade_raw
    is_prathom = "ป." in grade_raw or "ประถม" in grade_raw

    anuban_num = to_thai_num(grade_raw.replace("อนุบาล", "").strip()) if is_anuban else "...................."
    prathom_num = to_thai_num(grade_raw.replace("ป.", "").replace("ประถมศึกษาปีที่", "").strip()) if is_prathom else "...................."

    y_grade = height - 178
    c.setFont("THSarabunBold", 16)
    c.drawString(margin_x + 10, y_grade, "ระดับชั้น")

    c.setFont("THSarabun", 16)
    draw_checkbox(c, margin_x + 75, y_grade, is_anuban)
    c.drawString(margin_x + 91, y_grade, f"อนุบาลปีที่  {anuban_num}")

    draw_checkbox(c, 260, y_grade, is_prathom)
    c.drawString(276, y_grade, f"ประถมศึกษาปีที่  {prathom_num}")

    # 6. ข้อความรับรองตามระเบียบราชการ
    total_students = to_thai_num(len(records))
    school_raw = (school_info.get("school_name") or "").strip()
    if school_raw.startswith("โรงเรียน"):
        school_raw = school_raw[len("โรงเรียน"):].strip()
    school_name = to_thai_num(school_raw) if school_raw else "........................................"

    aff_raw = (school_info.get("affiliation") or "").strip()
    if aff_raw.startswith("สำนักงานเขตพื้นที่การศึกษา"):
        aff_raw = aff_raw[len("สำนักงานเขตพื้นที่การศึกษา"):].strip()
    affiliation = to_thai_num(aff_raw) if aff_raw else "...................................................."

    y_text = height - 203
    c.drawString(margin_x + 10, y_text, f"นักเรียนจำนวนทั้งสิ้น      {total_students}      คน ได้รับเงินจากโรงเรียน  {school_name}")
    c.drawString(margin_x + 10, y_text - 22, f"สังกัดสำนักงานเขตพื้นที่การศึกษา  {affiliation}  นักเรียน/ผู้ปกครอง")
    c.drawString(margin_x + 10, y_text - 44, "ขอรับรองว่าจะนำเงินไปดำเนินการตามวัตถุประสงค์ของโครงการสนับสนุนค่าใช้จ่ายในการจัดการศึกษาตั้งแต่")
    c.drawString(margin_x + 10, y_text - 66, "ระดับอนุบาลจนจบการศึกษาขั้นพื้นฐานจริง จึงได้ลงลายมือชื่อไว้เป็นหลักฐาน")

    # 7. วาดตาราง 7 คอลัมน์
    table_top = y_text - 82
    col_widths = [32, 138, 122, 62, 58, 65, 38]  # รวม 515 pt
    col_x = [margin_x]
    for w in col_widths:
        col_x.append(col_x[-1] + w)

    header_h = 52
    row_h = 22
    cid_mid = (col_x[2] + col_x[3]) / 2
    date_mid = (col_x[4] + col_x[5]) / 2

    _draw_table_header(c, margin_x, table_top, col_widths, col_x, header_h)

    # แถวข้อมูลนักเรียน
    curr_y = table_top - header_h
    total_satang = 0
    c.setFont("THSarabun", 15)

    for idx, rec in enumerate(records, start=1):
        # ขึ้นหน้าใหม่อัตโนมัติหากรายชื่อล้นหน้ากระดาษ
        if curr_y - row_h < 55:
            c.showPage()
            new_table_top = height - 45
            _draw_table_header(c, margin_x, new_table_top, col_widths, col_x, header_h)
            curr_y = new_table_top - header_h
            c.setFont("THSarabun", 15)

        c.rect(margin_x, curr_y - row_h, sum(col_widths), row_h)
        for x in col_x[1:-1]:
            c.line(x, curr_y, x, curr_y - row_h)

        amt_satang = rec.get("amount", 0) or 0
        total_satang += amt_satang
        amt_str = to_thai_num(f"{amt_satang / 100.0:,.2f}")
        note_text = rec.get("remark") if rec.get("remark") is not None else rec.get("note", "")

        text_y = curr_y - 16
        c.drawCentredString((col_x[0] + col_x[1]) / 2, text_y, to_thai_num(idx))
        c.drawString(col_x[1] + 5, text_y, to_thai_num(rec.get("full_name", "")))
        c.drawCentredString(cid_mid, text_y, format_citizen_id_thai(rec.get("citizen_id", "")))
        c.drawRightString(col_x[4] - 5, text_y, amt_str)
        c.drawCentredString(date_mid, text_y, to_thai_num(rec.get("paid_date", "")))
        c.drawCentredString((col_x[6] + col_x[7]) / 2, text_y, to_thai_num(note_text or ""))

        curr_y -= row_h

    # แถวรวมทั้งสิ้น (กล่องสี่เหลี่ยมใต้คอลัมน์จำนวนเงิน)
    if curr_y - row_h < 45:
        c.showPage()
        curr_y = height - 55

    c.setFont("THSarabunBold", 16)
    c.drawRightString(col_x[3] - 8, curr_y - 16, "รวมทั้งสิ้น")
    c.rect(col_x[3], curr_y - row_h, col_widths[3], row_h)
    total_str = to_thai_num(f"{total_satang / 100.0:,.2f}")
    c.drawRightString(col_x[4] - 5, curr_y - 16, total_str)

    # 8. ส่วนลงนามท้ายกระดาษ 3 ตำแหน่ง
    sign_y = curr_y - 65
    if sign_y - 116 < 35:
        c.showPage()
        sign_y = height - 80

    payer_name = to_thai_num(school_info.get("finance_officer") or "..........................................")
    teacher_name = to_thai_num(filter_meta.get("teacher_name") or "..........................................")
    director_name = to_thai_num(school_info.get("director_name") or "..........................................")

    c.setFont("THSarabun", 16)
    # ซ้าย: ผู้จ่ายเงิน
    c.drawString(margin_x + 15, sign_y, "ลงชื่อ....................................................ผู้จ่ายเงิน")
    c.drawCentredString(margin_x + 115, sign_y - 22, f"( {payer_name} )")

    # ขวา: ครูประจำชั้น
    c.drawString(305, sign_y, "ลงชื่อ....................................................ครูประจำชั้น")
    c.drawCentredString(405, sign_y - 22, f"( {teacher_name} )")

    # ล่างกลาง: ผู้อำนวยการโรงเรียน
    dir_y = sign_y - 62
    c.setFont("THSarabunBold", 16)
    c.drawCentredString(width / 2, dir_y, "ตรวจสอบแล้วถูกต้อง")

    c.setFont("THSarabun", 16)
    c.drawCentredString(width / 2, dir_y - 32, "ลงชื่อ....................................................ผู้อำนวยการโรงเรียน")
    c.drawCentredString(width / 2 - 25, dir_y - 54, f"( {director_name} )")

    c.save()
    return output_path
