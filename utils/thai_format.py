from __future__ import annotations

import re
from typing import Any

_ARABIC_TO_THAI = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")
_THAI_TO_ARABIC = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def to_thai_num(value: Any) -> str:
    """แปลงตัวเลขอารบิกทั้งหมดในข้อความหรือตัวเลขให้เป็นเลขไทย (๐๑๒๓๔๕๖๗๘๙)"""
    if value is None:
        return ""
    return str(value).translate(_ARABIC_TO_THAI)


def to_arabic_num(value: Any) -> str:
    """แปลงเลขไทยทั้งหมดให้เป็นเลขอารบิก"""
    if value is None:
        return ""
    return str(value).translate(_THAI_TO_ARABIC)


def clean_citizen_id(citizen_id: Any) -> str:
    """ทำความสะอาดเลขบัตรประจำตัวประชาชน 13 หลัก หรือรหัส G โดยคงเลข 0 นำหน้าและตัวอักษร G ไว้ครบถ้วน"""
    if citizen_id is None:
        return ""
    text = to_arabic_num(str(citizen_id)).strip()
    if not text or text == "-":
        return ""
    # กรณี Excel อ่านเป็น float เช่น '1234567890123.0'
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    # ตัดช่องว่างและขีดกลางออก คงตัวอักษรและตัวเลขไว้ (เช่น G123456789012 หรือ 0123456789012)
    cleaned = re.sub(r"[\s\-]+", "", text).upper()
    return cleaned


def format_citizen_id(citizen_id: Any) -> str:
    """จัดรูปแบบเลขบัตร 13 หลัก (หรือรหัส G 13 หลัก) เป็น X XXXX XXXXX XX X (เลขอารบิก)"""
    cleaned = clean_citizen_id(citizen_id)
    if len(cleaned) == 13:
        return f"{cleaned[0]} {cleaned[1:5]} {cleaned[5:10]} {cleaned[10:12]} {cleaned[12]}"
    return cleaned


def format_citizen_id_thai(citizen_id: Any) -> str:
    """จัดรูปแบบเลขบัตรประชาชน 13 หลักเป็น X XXXX XXXXX XX X และแสดงตัวเลขเป็นเลขไทย"""
    return to_thai_num(format_citizen_id(citizen_id))


def mask_citizen_id(citizen_id: Any) -> str:
    """ซ่อนเลขประจำตัวบนหน้าจอเพื่อคุ้มครองข้อมูลส่วนบุคคล (เช่น 1 6299 XXXXX 56 6)"""
    cleaned = clean_citizen_id(citizen_id)
    if not cleaned:
        return ""
    if len(cleaned) == 13:
        return f"{cleaned[0]} {cleaned[1:5]} XXXXX {cleaned[10:12]} {cleaned[12]}"
    if len(cleaned) > 4:
        return cleaned[:2] + ("X" * (len(cleaned) - 4)) + cleaned[-2:]
    return "X" * len(cleaned)


def format_amount_baht(amount_satang: int, thai_digits: bool = False) -> str:
    """จัดรูปแบบจำนวนเงินจากหน่วยสตางค์ (INTEGER) เป็น #,##0.00 (รองรับทั้งอารบิกและเลขไทย)"""
    baht = int(amount_satang or 0) / 100.0
    formatted = f"{baht:,.2f}"
    return to_thai_num(formatted) if thai_digits else formatted


def parse_grade_for_doc(grade_level: str) -> tuple[str, str]:
    """
    แยกระดับชั้นสำหรับติ๊กในแบบฟอร์มเอกสารหมายเลข ๑ (เฉพาะอนุบาลและประถมศึกษา)
    คืนค่า (category, level_num_str) โดย category คือ 'kindergarten', 'primary', หรือ ''
    """
    if not grade_level:
        return ("", "")
    text = to_arabic_num(grade_level).strip()

    # อนุบาล 1 - อนุบาล 3 หรือ อ.1 - อ.3
    m_k = re.match(r"^(?:อนุบาล|อ\.?)\s*([1-3])$", text)
    if m_k:
        return ("kindergarten", m_k.group(1))

    # ป.1 - ป.6 หรือ ประถมศึกษาปีที่ 1 - 6
    m_p = re.match(r"^(?:ประถมศึกษา(?:ปีที่)?|ป\.?)\s*([1-6])$", text)
    if m_p:
        return ("primary", m_p.group(1))

    return ("", "")


def format_affiliation_formal(affiliation: str, thai_digits: bool = True) -> str:
    """จัดรูปแบบชื่อสังกัดสำนักงานเขตพื้นที่การศึกษาให้เป็นทางการและไม่ซ้ำซ้อน"""
    raw = (affiliation or "").strip()
    # ตัดคำว่า 'สังกัด' ที่ผู้ใช้อาจพิมพ์นำหน้ามาออกก่อน เพื่อไม่ให้ซ้ำกับข้อความรับรอง
    raw = re.sub(r"^สังกัด\s*", "", raw).strip()

    if not raw:
        result = "สำนักงานเขตพื้นที่การศึกษา ..........................................................."
    elif re.match(r"^สำนัก(?:งาน)?เขตพื้นที่การศึกษา", raw):
        rest = re.sub(r"^สำนัก(?:งาน)?เขตพื้นที่การศึกษา\s*", "", raw).strip()
        if rest.startswith(("ประถมศึกษา", "มัธยมศึกษา")):
            result = f"สำนักงานเขตพื้นที่การศึกษา{rest}"
        elif rest:
            result = f"สำนักงานเขตพื้นที่การศึกษา {rest}"
        else:
            result = "สำนักงานเขตพื้นที่การศึกษา"
    elif raw.startswith("เขตพื้นที่การศึกษา"):
        rest = raw[len("เขตพื้นที่การศึกษา"):].strip()
        if rest.startswith(("ประถมศึกษา", "มัธยมศึกษา")):
            result = f"สำนักงานเขตพื้นที่การศึกษา{rest}"
        else:
            result = f"สำนักงานเขตพื้นที่การศึกษา {rest}".strip()
    elif re.match(r"^สพป\.?\s*", raw):
        rest = re.sub(r"^สพป\.?\s*", "", raw).strip()
        result = f"สำนักงานเขตพื้นที่การศึกษาประถมศึกษา{rest}"
    elif re.match(r"^สพม\.?\s*", raw):
        rest = re.sub(r"^สพม\.?\s*", "", raw).strip()
        result = f"สำนักงานเขตพื้นที่การศึกษามัธยมศึกษา{rest}"
    elif raw.startswith(("ประถมศึกษา", "มัธยมศึกษา")):
        result = f"สำนักงานเขตพื้นที่การศึกษา{raw}"
    else:
        result = f"สำนักงานเขตพื้นที่การศึกษา {raw}"
    return to_thai_num(result) if thai_digits else result


# อักขระสระบน/ล่าง วรรณยุกต์ และสระอำ (\u0e33) ที่ต้องติดกับพยัญชนะตัวหน้าเสมอ (ห้ามแยกตอนกระจายช่องไฟ)
_THAI_COMBINING_CHARS = set(
    "\u0e31\u0e33\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a"
    "\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e"
)


def split_thai_clusters(text: str) -> list[str]:
    """แบ่งข้อความไทยเป็นกลุ่มพยัญชนะ+สระ/วรรณยุกต์ (Grapheme Clusters) เพื่อจัดกระจายแบบไทยไม่ให้สระลอย"""
    clusters: list[str] = []
    for ch in text:
        if ch in _THAI_COMBINING_CHARS and clusters:
            clusters[-1] += ch
        else:
            clusters.append(ch)
    return clusters


def build_cert_tokens(total_students: str, school_name: str, affiliation_formal: str) -> list[str]:
    """สร้างรายการคำภาษาไทยสำหรับข้อความรับรอง เพื่อให้ตัดบรรทัดได้เต็มแนวและเว้นวรรคถูกต้อง"""
    # แตกชื่อสังกัดยาวๆ ตามคำหลักของ สพฐ. เพื่อให้บรรทัดแรกไหลต่อได้เต็มบรรทัด
    aff_parts: list[str] = []
    aff_rem = affiliation_formal
    for prefix in ("สำนักงานเขตพื้นที่การศึกษาประถมศึกษา", "สำนักงานเขตพื้นที่การศึกษามัธยมศึกษา", "สำนักงานเขตพื้นที่การศึกษา"):
        if aff_rem.startswith(prefix):
            aff_parts.extend(["สำนักงาน", "เขตพื้นที่", "การศึกษา"])
            if "ประถมศึกษา" in prefix:
                aff_parts.append("ประถมศึกษา")
            elif "มัธยมศึกษา" in prefix:
                aff_parts.append("มัธยมศึกษา")
            aff_rem = aff_rem[len(prefix):]
            break

    if aff_rem:
        # แยกตามช่องว่างโดยคงช่องว่างท้ายคำไว้ครบถ้วน
        sub = aff_rem.split(" ")
        for idx, part in enumerate(sub):
            if part:
                aff_parts.append(part + (" " if idx < len(sub) - 1 else ""))
    if aff_parts:
        aff_parts[-1] = aff_parts[-1].rstrip() + " "

    tokens = [
        "นักเรียน",
        "จำนวนทั้งสิ้น ",
        f"{total_students} ",
        "คน ",
        "ได้รับเงินจาก",
        f"โรงเรียน{school_name} ",
        "สังกัด",
        *aff_parts,
        "นักเรียน/ผู้ปกครอง ",
        "ขอรับรองว่า",
        "จะนำเงิน",
        "ไปดำเนินการ",
        "ตามวัตถุประสงค์",
        "ของโครงการ",
        "สนับสนุน",
        "ค่าใช้จ่าย",
        "ในการจัดการศึกษา",
        "ตั้งแต่",
        "ระดับอนุบาล",
        "จนจบการศึกษา",
        "ขั้นพื้นฐานจริง ",
        "จึงได้ลงลายมือชื่อ",
        "ไว้เป็นหลักฐาน",
    ]
    return tokens


def wrap_tokens_to_lines(tokens: list[str], measure_fn, first_line_w: float, full_line_w: float) -> list[str]:
    """ตัดบรรทัดรายการคำภาษาไทยให้เต็มความกว้างบรรทัดแรก (หักย่อหน้า) และบรรทัดถัดไป"""
    lines: list[str] = []
    cur = ""
    for tok in tokens:
        max_w = first_line_w if not lines else full_line_w
        candidate = (cur + tok).rstrip()
        if not cur or measure_fn(candidate) <= max_w:
            cur += tok
        else:
            lines.append(cur.rstrip())
            cur = tok.lstrip()
    if cur.strip():
        lines.append(cur.rstrip())
    return lines
