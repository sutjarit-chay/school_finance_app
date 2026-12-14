import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from utils.thai_format import to_thai_num, format_citizen_id_thai


def export_payment_word(output_path: str, school_info: dict, filter_meta: dict, records: list):
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    doc = Document()

    # ตั้งค่าหน้ากระดาษและขอบกระดาษ A4
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)

    # ตั้งค่าฟอนต์เริ่มต้น TH Sarabun New (รวม Complex Script ภาษาไทย)
    style = doc.styles["Normal"]
    style.font.name = "TH Sarabun New"
    style.font.size = Pt(16)
    r_pr = style.element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    r_fonts.set(qn("w:ascii"), "TH Sarabun New")
    r_fonts.set(qn("w:hAnsi"), "TH Sarabun New")
    r_fonts.set(qn("w:cs"), "TH Sarabun New")

    # มุมขวาบน: เอกสารหมายเลข ๑
    p_top = doc.add_paragraph("เอกสารหมายเลข ๑")
    p_top.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_top.runs[0].bold = True

    # หัวเรื่อง
    p_title = doc.add_paragraph("แบบหลักฐานการจ่ายเงิน")
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.runs[0].bold = True
    p_title.runs[0].font.size = Pt(20)

    # ภาคเรียน / ปีการศึกษา
    sem = to_thai_num(filter_meta.get("semester", "....."))
    yr = to_thai_num(school_info.get("academic_year", "........"))
    p_sem = doc.add_paragraph(f"ภาคเรียนที่  {sem}    ปีการศึกษา  {yr}")
    p_sem.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ประเภทเงิน 4 ช่อง
    sel = filter_meta.get("expense_type", "")
    chk = lambda name: "☑" if sel == name else "☐"
    doc.add_paragraph(
        f"{chk('ค่าอุปกรณ์การเรียน')} ค่าอุปกรณ์การเรียน\t\t\t"
        f"{chk('ค่าเครื่องแบบนักเรียน')} ค่าเครื่องแบบนักเรียน"
    )
    doc.add_paragraph(
        f"{chk('ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)')} ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)\t"
        f"{chk('ค่าเครื่องแบบนักเรียน (เพิ่มเติม)')} ค่าเครื่องแบบนักเรียน (เพิ่มเติม)"
    )

    # ระดับชั้น (เฉพาะอนุบาล และ ประถมศึกษา)
    grade_raw = filter_meta.get("grade_level", "")
    is_anuban = "อนุบาล" in grade_raw
    is_prathom = "ป." in grade_raw or "ประถม" in grade_raw
    anuban_num = to_thai_num(grade_raw.replace("อนุบาล", "").strip()) if is_anuban else "................"
    prathom_num = to_thai_num(grade_raw.replace("ป.", "").replace("ประถมศึกษาปีที่", "").strip()) if is_prathom else "................"

    p_grade = doc.add_paragraph()
    r_g = p_grade.add_run("ระดับชั้น   ")
    r_g.bold = True
    p_grade.add_run(
        f"{'☑' if is_anuban else '☐'} อนุบาลปีที่ {anuban_num}      "
        f"{'☑' if is_prathom else '☐'} ประถมศึกษาปีที่ {prathom_num}"
    )

    # ข้อความรับรอง
    total_st = to_thai_num(len(records))
    school_raw = (school_info.get("school_name") or "").strip()
    if school_raw.startswith("โรงเรียน"):
        school_raw = school_raw[len("โรงเรียน"):].strip()
    school_name = to_thai_num(school_raw) if school_raw else "...................."

    aff_raw = (school_info.get("affiliation") or "").strip()
    if aff_raw.startswith("สำนักงานเขตพื้นที่การศึกษา"):
        aff_raw = aff_raw[len("สำนักงานเขตพื้นที่การศึกษา"):].strip()
    aff = to_thai_num(aff_raw) if aff_raw else "...................."

    doc.add_paragraph(
        f"นักเรียนจำนวนทั้งสิ้น {total_st} คน ได้รับเงินจากโรงเรียน {school_name} "
        f"สังกัดสำนักงานเขตพื้นที่การศึกษา {aff} นักเรียน/ผู้ปกครอง "
        "ขอรับรองว่าจะนำเงินไปดำเนินการตามวัตถุประสงค์ของโครงการสนับสนุนค่าใช้จ่ายในการจัดการศึกษาตั้งแต่"
        "ระดับอนุบาลจนจบการศึกษาขั้นพื้นฐานจริง จึงได้ลงลายมือชื่อไว้เป็นหลักฐาน"
    )

    # ตาราง 7 คอลัมน์
    table = doc.add_table(rows=1, cols=7)
    table.style = "Table Grid"
    headers = [
        "ที่",
        "ชื่อ - สกุล นักเรียน",
        "เลขบัตรประจำตัวประชาชนของนักเรียน ๑๓ หลัก",
        "จำนวนเงิน (บาท)",
        "วันที่รับเงิน",
        "ลายมือชื่อผู้ปกครอง/นักเรียน",
        "หมายเหตุ",
    ]
    for i, text in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = text
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cell.paragraphs[0].runs[0].bold = True

    total_satang = 0
    for idx, rec in enumerate(records, start=1):
        row = table.add_row().cells
        amt_satang = rec.get("amount", 0) or 0
        total_satang += amt_satang
        note_text = rec.get("remark") if rec.get("remark") is not None else rec.get("note", "")

        row[0].text = to_thai_num(idx)
        row[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row[1].text = to_thai_num(rec.get("full_name", ""))
        row[2].text = format_citizen_id_thai(rec.get("citizen_id", ""))
        row[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row[3].text = to_thai_num(f"{amt_satang / 100.0:,.2f}")
        row[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        row[4].text = to_thai_num(rec.get("paid_date", ""))
        row[4].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row[6].text = to_thai_num(note_text or "")

    # แถวรวมทั้งสิ้น
    sum_row = table.add_row().cells
    sum_row[2].text = "รวมทั้งสิ้น"
    sum_row[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sum_row[2].paragraphs[0].runs[0].bold = True
    sum_row[3].text = to_thai_num(f"{total_satang / 100.0:,.2f}")
    sum_row[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sum_row[3].paragraphs[0].runs[0].bold = True

    doc.add_paragraph("")

    # ส่วนลงนาม
    payer = to_thai_num(school_info.get("finance_officer") or "........................................")
    teacher = to_thai_num(filter_meta.get("teacher_name") or "........................................")
    director = to_thai_num(school_info.get("director_name") or "........................................")

    doc.add_paragraph(
        f"ลงชื่อ.............................................ผู้จ่ายเงิน\t\t"
        f"ลงชื่อ.............................................ครูประจำชั้น\n"
        f"       ( {payer} )\t\t\t       ( {teacher} )"
    )

    p_chk_ok = doc.add_paragraph("ตรวจสอบแล้วถูกต้อง")
    p_chk_ok.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_chk_ok.runs[0].bold = True

    p_dir = doc.add_paragraph(
        f"ลงชื่อ.............................................ผู้อำนวยการโรงเรียน\n"
        f"( {director} )"
    )
    p_dir.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.save(output_path)
    return output_path
