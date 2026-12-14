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
    if not raw:
        result = "สำนักงานเขตพื้นที่การศึกษา ..........................................................."
    elif raw.startswith("สำนักงานเขตพื้นที่การศึกษา"):
        result = raw
    elif raw.startswith("สพป."):
        rest = raw[len("สพป."):].strip()
        result = f"สำนักงานเขตพื้นที่การศึกษาประถมศึกษา{rest}"
    elif raw.startswith("สพม."):
        rest = raw[len("สพม."):].strip()
        result = f"สำนักงานเขตพื้นที่การศึกษามัธยมศึกษา{rest}"
    else:
        result = f"สำนักงานเขตพื้นที่การศึกษา {raw}"
    return to_thai_num(result) if thai_digits else result

