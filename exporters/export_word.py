import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from utils.thai_format import format_affiliation_formal, format_citizen_id_thai, to_thai_num


def _set_cell_borders(cell, top="single", bottom="single", left="single", right="single", sz=4):
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:tcBorders"))
    if existing is not None:
        tc_pr.remove(existing)
    xml = parse_xml(
        f"""
        <w:tcBorders {nsdecls('w')}>
            <w:top w:val="{top}" w:sz="{sz}" w:space="0" w:color="000000"/>
            <w:left w:val="{left}" w:sz="{sz}" w:space="0" w:color="000000"/>
            <w:bottom w:val="{bottom}" w:sz="{sz}" w:space="0" w:color="000000"/>
            <w:right w:val="{right}" w:sz="{sz}" w:space="0" w:color="000000"/>
        </w:tcBorders>
        """
    )
    tc_pr.append(xml)


def _set_table_no_borders(table):
    tbl_pr = table._tbl.tblPr
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    tbl_pr.append(
        parse_xml(
            f"""
            <w:tblBorders {nsdecls('w')}>
                <w:top w:val="none"/><w:left w:val="none"/>
                <w:bottom w:val="none"/><w:right w:val="none"/>
                <w:insideH w:val="none"/><w:insideV w:val="none"/>
            </w:tblBorders>
            """
        )
    )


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

    # 1. หัวเรื่อง (จัดกึ่งกลาง — นำ 'เอกสารหมายเลข ๑' ออก)
    p_title = doc.add_paragraph("แบบหลักฐานการจ่ายเงิน")
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(2)
    p_title.runs[0].bold = True
    p_title.runs[0].font.size = Pt(20)

    # 2. ภาคเรียน / ปีการศึกษา (จัดกึ่งกลาง)
    sem = to_thai_num(filter_meta.get("semester", "....."))
    yr = to_thai_num(school_info.get("academic_year", "........"))
    p_sem = doc.add_paragraph(f"ภาคเรียนที่   {sem}      ปีการศึกษา   {yr}")
    p_sem.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sem.paragraph_format.space_before = Pt(0)
    p_sem.paragraph_format.space_after = Pt(6)

    # 3. ประเภทเงิน 4 ช่อง (จัดเป็นตารางไร้เส้น 2 คอลัมน์เพื่อให้ตรงแนวสวยงาม)
    sel = filter_meta.get("expense_type", "")
    chk = lambda name: "☑" if sel == name else "☐"
    cb_tbl = doc.add_table(rows=2, cols=2)
    cb_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cb_tbl.autofit = False
    _set_table_no_borders(cb_tbl)

    cb_widths = [Cm(10.8), Cm(6.6)]
    cb_data = [
        (0, 0, f"{chk('ค่าอุปกรณ์การเรียน')} ค่าอุปกรณ์การเรียน"),
        (0, 1, f"{chk('ค่าเครื่องแบบนักเรียน')} ค่าเครื่องแบบนักเรียน"),
        (1, 0, f"{chk('ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)')} ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)"),
        (1, 1, f"{chk('ค่าเครื่องแบบนักเรียน (เพิ่มเติม)')} ค่าเครื่องแบบนักเรียน (เพิ่มเติม)"),
    ]
    for r_i, c_i, txt in cb_data:
        cell = cb_tbl.cell(r_i, c_i)
        cell.width = cb_widths[c_i]
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.add_run(txt)

    # 4. ระดับชั้น (เฉพาะอนุบาล และ ประถมศึกษา)
    grade_raw = filter_meta.get("grade_level", "")
    is_anuban = "อนุบาล" in grade_raw
    is_prathom = "ป." in grade_raw or "ประถม" in grade_raw
    anuban_num = to_thai_num(grade_raw.replace("อนุบาล", "").strip()) if is_anuban else "................"
    prathom_num = to_thai_num(grade_raw.replace("ป.", "").replace("ประถมศึกษาปีที่", "").strip()) if is_prathom else "................"

    p_grade = doc.add_paragraph()
    p_grade.paragraph_format.space_before = Pt(6)
    p_grade.paragraph_format.space_after = Pt(4)
    r_g = p_grade.add_run("ระดับชั้น   ")
    r_g.bold = True
    p_grade.add_run(
        f"{'☑' if is_anuban else '☐'} อนุบาลปีที่ {anuban_num}      "
        f"{'☑' if is_prathom else '☐'} ประถมศึกษาปีที่ {prathom_num}"
    )

    # 5. ข้อความรับรองตามหลักหนังสือราชการ (ย่อหน้าบรรทัดแรก 2.5 ซม.)
    total_st = to_thai_num(len(records))
    school_raw = (school_info.get("school_name") or "").strip()
    if school_raw.startswith("โรงเรียน"):
        school_raw = school_raw[len("โรงเรียน"):].strip()
    school_name = to_thai_num(school_raw) if school_raw else "...................."
    aff_formal = format_affiliation_formal(school_info.get("affiliation", ""), thai_digits=True)

    p_cert = doc.add_paragraph(
        f"นักเรียนจำนวนทั้งสิ้น {total_st} คน ได้รับเงินจากโรงเรียน{school_name} "
        f"สังกัด{aff_formal} นักเรียน/ผู้ปกครอง "
        "ขอรับรองว่าจะนำเงินไปดำเนินการตามวัตถุประสงค์ของโครงการสนับสนุนค่าใช้จ่ายในการจัดการศึกษาตั้งแต่"
        "ระดับอนุบาลจนจบการศึกษาขั้นพื้นฐานจริง จึงได้ลงลายมือชื่อไว้เป็นหลักฐาน"
    )
    # ตั้งค่ากระจายแบบไทย (thaiDistribute) ตามมาตรฐาน OOXML ของ Microsoft Word
    p_pr = p_cert._p.get_or_add_pPr()
    jc = p_pr.find(qn("w:jc"))
    if jc is None:
        jc = OxmlElement("w:jc")
        p_pr.append(jc)
    jc.set(qn("w:val"), "thaiDistribute")
    p_cert.paragraph_format.first_line_indent = Cm(2.5)
    p_cert.paragraph_format.space_before = Pt(2)
    p_cert.paragraph_format.space_after = Pt(8)

    # 6. ตาราง 7 คอลัมน์ (กำหนดความกว้างคงที่ให้ตรงแนวทุกแถวรวมถึงแถวรวมทั้งสิ้น)
    col_widths = [Cm(1.0), Cm(4.6), Cm(3.9), Cm(2.2), Cm(2.0), Cm(2.3), Cm(1.4)]  # รวม 17.4 cm
    table = doc.add_table(rows=1, cols=7)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.style = "Table Grid"

    headers = [
        "ที่",
        "ชื่อ - สกุล นักเรียน",
        "เลขบัตรประจำตัวประชาชน\nของนักเรียน ๑๓ หลัก",
        "จำนวนเงิน\n(บาท)",
        "วันที่รับเงิน",
        "ลายมือชื่อ\nผู้ปกครอง/นักเรียน",
        "หมายเหตุ",
    ]
    for i, text in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.width = col_widths[i]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        cell.text = text
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cell.paragraphs[0].runs[0].bold = True

    total_satang = 0
    for idx, rec in enumerate(records, start=1):
        row = table.add_row().cells
        amt_satang = rec.get("amount", 0) or 0
        total_satang += amt_satang
        note_text = rec.get("remark") if rec.get("remark") is not None else rec.get("note", "")

        vals = [
            (to_thai_num(idx), WD_ALIGN_PARAGRAPH.CENTER),
            (to_thai_num(rec.get("full_name", "")), WD_ALIGN_PARAGRAPH.LEFT),
            (format_citizen_id_thai(rec.get("citizen_id", "")), WD_ALIGN_PARAGRAPH.CENTER),
            (to_thai_num(f"{amt_satang / 100.0:,.2f}"), WD_ALIGN_PARAGRAPH.RIGHT),
            (to_thai_num(rec.get("paid_date", "")), WD_ALIGN_PARAGRAPH.CENTER),
            ("", WD_ALIGN_PARAGRAPH.CENTER),
            (to_thai_num(note_text or ""), WD_ALIGN_PARAGRAPH.CENTER),
        ]
        for i, (txt, align) in enumerate(vals):
            row[i].width = col_widths[i]
            row[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            row[i].text = txt
            row[i].paragraphs[0].alignment = align

    # 7. แถวรวมทั้งสิ้น — กรอบสี่เหลี่ยมและตัวเลขตรงคอลัมน์จำนวนเงิน (คอลัมน์ที่ 4) เป๊ะ
    sum_row = table.add_row().cells
    for i in range(7):
        sum_row[i].width = col_widths[i]
        sum_row[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    merged_lbl = sum_row[0].merge(sum_row[2])
    _set_cell_borders(merged_lbl, top="single", bottom="none", left="none", right="single", sz=4)
    merged_lbl.text = "รวมทั้งสิ้น"
    merged_lbl.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    merged_lbl.paragraphs[0].runs[0].bold = True

    _set_cell_borders(sum_row[3], top="single", bottom="single", left="single", right="single", sz=8)
    sum_row[3].text = to_thai_num(f"{total_satang / 100.0:,.2f}")
    sum_row[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sum_row[3].paragraphs[0].runs[0].bold = True

    for i in (4, 5, 6):
        _set_cell_borders(sum_row[i], top="single", bottom="none", left="single" if i == 4 else "none", right="none", sz=4)

    doc.add_paragraph("")

    # 8. ส่วนลงนาม 3 ตำแหน่ง (ตารางไร้เส้นจัดกึ่งกลางสมมาตร)
    payer = to_thai_num(school_info.get("finance_officer") or "........................................")
    teacher = to_thai_num(filter_meta.get("teacher_name") or "........................................")
    director = to_thai_num(school_info.get("director_name") or "........................................")

    sig_tbl = doc.add_table(rows=1, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_tbl.autofit = False
    _set_table_no_borders(sig_tbl)

    sig_left = sig_tbl.cell(0, 0)
    sig_left.width = Cm(8.7)
    sig_left.text = f"ลงชื่อ.............................................ผู้จ่ายเงิน\n( {payer} )"
    sig_left.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    sig_right = sig_tbl.cell(0, 1)
    sig_right.width = Cm(8.7)
    sig_right.text = f"ลงชื่อ.............................................ครูประจำชั้น\n( {teacher} )"
    sig_right.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    p_chk_ok = doc.add_paragraph("ตรวจสอบแล้วถูกต้อง")
    p_chk_ok.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_chk_ok.paragraph_format.space_before = Pt(14)
    p_chk_ok.paragraph_format.space_after = Pt(12)
    p_chk_ok.runs[0].bold = True

    p_dir = doc.add_paragraph(
        f"ลงชื่อ.............................................ผู้อำนวยการโรงเรียน\n"
        f"( {director} )"
    )
    p_dir.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.save(output_path)
    return output_path
