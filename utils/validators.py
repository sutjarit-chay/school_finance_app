from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from utils.thai_calendar import THAI_MONTHS_SHORT, parse_thai_short_date
from utils.thai_format import clean_citizen_id, to_arabic_num

# ตัวเลขและหลักสำหรับแปลงจำนวนเงินเป็นตัวอักษรไทย (บาทถ้วน / สตางค์)
_THAI_DIGITS = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
_THAI_POSITIONS = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def _int_to_thai_words(num: int) -> str:
    """แปลงจำนวนเต็มไม่ติดลบเป็นคำอ่านภาษาไทยมาตรฐาน"""
    if num == 0:
        return "ศูนย์"

    parts: list[str] = []
    # แยกทีละ 6 หลัก (ล้าน)
    groups: list[int] = []
    n = num
    while n > 0:
        groups.append(n % 1_000_000)
        n //= 1_000_000

    for g_idx in range(len(groups) - 1, -1, -1):
        val = groups[g_idx]
        if val == 0:
            continue
        digits = [int(ch) for ch in str(val)]
        length = len(digits)
        group_str = ""
        for i, d in enumerate(digits):
            pos = length - i - 1
            if d == 0:
                continue
            if pos == 0 and d == 1 and length > 1:
                group_str += "เอ็ด"
            elif pos == 1 and d == 2:
                group_str += "ยี่สิบ"
            elif pos == 1 and d == 1:
                group_str += "สิบ"
            else:
                group_str += _THAI_DIGITS[d] + _THAI_POSITIONS[pos]
        if g_idx > 0:
            group_str += "ล้าน" * g_idx
        parts.append(group_str)

    return "".join(parts)


def baht_text_thai(amount_satang: int) -> str:
    """แปลงจำนวนเงินจากหน่วยสตางค์ (INTEGER) เป็นคำอ่านภาษาไทย เช่น หนึ่งพันบาทถ้วน"""
    satang_total = int(amount_satang or 0)
    if satang_total < 0:
        raise ValueError("จำนวนเงินต้องไม่ติดลบ")
    baht = satang_total // 100
    satang = satang_total % 100

    if baht == 0 and satang == 0:
        return "ศูนย์บาทถ้วน"

    result = ""
    if baht > 0:
        result += f"{_int_to_thai_words(baht)}บาท"
    if satang == 0:
        result += "ถ้วน"
    else:
        result += f"{_int_to_thai_words(satang)}สตางค์"
    return result


def parse_money_to_satang(value: Any, allow_zero: bool = False) -> int:
    """
    แปลงจำนวนเงินด้วย Decimal อย่างเข้มงวด (Task 10):
    - รองรับเครื่องหมายคั่นหลักพัน (,) และเลขไทย (๐-๙)
    - ปฏิเสธค่าที่ไม่เป็นจำนวนจำกัด (NaN, Infinity), ศูนย์ (เว้นแต่ allow_zero=True), ค่าติดลบ และทศนิยมเกิน 2 ตำแหน่ง
    - คืนค่าเป็นหน่วยสตางค์ (INTEGER)
    """
    if value is None:
        raise ValueError("กรุณากรอกจำนวนเงิน")

    if isinstance(value, bool):
        raise ValueError("จำนวนเงินไม่ถูกต้อง")

    text = to_arabic_num(str(value)).strip().replace(",", "")
    if not text:
        raise ValueError("กรุณากรอกจำนวนเงิน")

    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"จำนวนเงินต้องเป็นตัวเลขที่ถูกต้อง: '{value}'") from exc

    if not dec.is_finite():
        raise ValueError("จำนวนเงินต้องเป็นจำนวนจำกัด (ไม่อนุญาต NaN หรือ Infinity)")

    if dec < 0:
        raise ValueError("จำนวนเงินต้องไม่ติดลบ")

    if dec == 0 and not allow_zero:
        raise ValueError("จำนวนเงินต้องมากกว่า 0 บาท")

    # ตรวจทศนิยมไม่เกิน 2 ตำแหน่ง (ตัดเลข 0 ต่อท้ายที่เกิน เช่น 500.000 -> 500 ผ่าน, แต่ 500.125 ไม่ผ่าน)
    normalized = dec.normalize()
    exp = normalized.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError(f"จำนวนเงินต้องมีทศนิยมไม่เกิน 2 ตำแหน่ง: '{value}'")

    return int(dec * Decimal("100"))


def validate_full_name(name: Any) -> str:
    """ตรวจสอบชื่อ-สกุลนักเรียน"""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    if not text:
        raise ValueError("กรุณากรอกชื่อ-สกุลนักเรียน")
    if len(text) < 2:
        raise ValueError(f"ชื่อ-สกุลนักเรียนสั้นเกินไป: '{text}'")
    if re.fullmatch(r"[\d\W_]+", text):
        raise ValueError(f"ชื่อ-สกุลนักเรียนไม่ถูกต้อง: '{text}'")
    return text


def validate_citizen_or_student_id(raw_id: Any, required: bool = False) -> str:
    """
    ตรวจสอบเลขประจำตัวประชาชน 13 หลัก หรือรหัส G 13 หลัก หรือรหัสนักเรียน
    คงเลข 0 นำหน้าและตัวอักษร G ไว้ครบถ้วน
    """
    cleaned = clean_citizen_id(raw_id)
    if not cleaned:
        if required:
            raise ValueError("กรุณากรอกเลขประจำตัวประชาชน 13 หลัก หรือรหัสนักเรียน")
        return ""

    # อนุญาต 3 รูปแบบมาตรฐาน:
    # 1) เลขบัตรประชาชน 13 หลัก (ตัวเลขล้วน 13 หลัก)
    # 2) รหัส G 13 หลัก (G + ตัวเลข 12 หลัก)
    # 3) รหัสนักเรียนโรงเรียน (ตัวอักษร/ตัวเลข 4-15 หลัก เช่น 01234, ST001)
    if re.fullmatch(r"\d{13}", cleaned):
        return cleaned
    if re.fullmatch(r"G\d{12}", cleaned):
        return cleaned
    if re.fullmatch(r"[A-Z0-9]{4,15}", cleaned):
        return cleaned

    raise ValueError(
        f"เลขประจำตัวไม่ถูกต้อง: '{raw_id}' "
        "(ต้องเป็นเลข 13 หลัก, รหัส G+12 หลัก หรือรหัสนักเรียน 4–15 หลัก)"
    )


def validate_paid_date(raw_date: Any) -> str:
    """
    ตรวจสอบรูปแบบวันที่รับเงิน (อนุญาตให้เว้นว่างได้)
    รองรับ: วันที่ไทยย่อ (เช่น ๑๖ ธ.ค. ๖๙ / 16 ธ.ค. 69), dd/mm/yyyy, dd-mm-yyyy, yyyy-mm-dd
    """
    text = re.sub(r"\s+", " ", str(raw_date or "").strip())
    if not text or text == "-":
        return ""

    if parse_thai_short_date(text) is not None:
        return text

    arabic = to_arabic_num(text)
    # รูปแบบ dd/mm/yy หรือ dd/mm/yyyy หรือ dd-mm-yyyy
    m_dmy = re.fullmatch(r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})", arabic)
    if m_dmy:
        d, m, _y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if 1 <= d <= 31 and 1 <= m <= 12:
            return text
        raise ValueError(f"วันที่รับเงินไม่ถูกต้อง (วัน/เดือนเกินขอบเขต): '{text}'")

    # รูปแบบ yyyy-mm-dd
    m_ymd = re.fullmatch(r"(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})", arabic)
    if m_ymd:
        m, d = int(m_ymd.group(2)), int(m_ymd.group(3))
        if 1 <= d <= 31 and 1 <= m <= 12:
            return text
        raise ValueError(f"วันที่รับเงินไม่ถูกต้อง (วัน/เดือนเกินขอบเขต): '{text}'")

    # รูปแบบวัน เดือนเต็มไทย พ.ศ. (เช่น ๑๖ ธันวาคม ๒๕๖๙)
    parts = arabic.split()
    if len(parts) == 3 and parts[0].isdigit() and parts[2].isdigit():
        day_i = int(parts[0])
        if 1 <= day_i <= 31 and (parts[1] in THAI_MONTHS_SHORT or len(parts[1]) >= 4):
            return text

    raise ValueError(
        f"รูปแบบวันที่รับเงินไม่ถูกต้อง: '{text}' "
        "(ตัวอย่างที่รองรับ: ๑๖ ธ.ค. ๖๙ หรือ 16/12/2569)"
    )


def make_stable_student_key(citizen_id: str = "", student_id: Any = None, full_name: str = "") -> str:
    """สร้างรหัสอ้างอิงนักเรียนที่คงที่สำหรับป้องกันรายการซ้ำ"""
    cid = clean_citizen_id(citizen_id)
    if cid:
        return f"ID:{cid}"
    if student_id is not None and str(student_id).strip():
        return f"ST:{str(student_id).strip()}"
    norm_name = re.sub(r"\s+", " ", (full_name or "").strip()).lower()
    return f"NAME:{norm_name}" if norm_name else ""


def validate_payment_record(rec: dict[str, Any], allow_zero_amount: bool = False) -> dict[str, Any]:
    """
    ตรวจและจัดรูปแบบข้อมูลรายการจ่ายเงินด้วยกฎมาตรฐานเดียว
    ใช้ร่วมกันทั้งการกรอกรายบุคคลและการนำเข้าหลายรายการ
    """
    full_name = validate_full_name(rec.get("full_name"))
    citizen_id = validate_citizen_or_student_id(rec.get("citizen_id"), required=False)
    amount_satang = parse_money_to_satang(rec.get("amount"), allow_zero=allow_zero_amount)
    paid_date = validate_paid_date(rec.get("paid_date"))

    expense_type = (rec.get("expense_type") or rec.get("payment_type") or "").strip()
    if not expense_type:
        raise ValueError("กรุณาระบุประเภทเงิน")

    grade_level = (rec.get("grade_level") or "").strip()
    if not grade_level:
        raise ValueError("กรุณาระบุระดับชั้น")

    semester = str(rec.get("semester") or "").strip()
    if not semester:
        raise ValueError("กรุณาระบุภาคเรียน")

    installment = str(rec.get("installment") or "1").strip() or "1"
    student_key = (rec.get("student_key") or "").strip() or make_stable_student_key(
        citizen_id=citizen_id,
        student_id=rec.get("student_id"),
        full_name=full_name,
    )
    note = (rec.get("note") if rec.get("note") is not None else rec.get("remark") or "").strip()

    return {
        "expense_type": expense_type,
        "citizen_id": citizen_id,
        "student_key": student_key,
        "full_name": full_name,
        "grade_level": grade_level,
        "semester": semester,
        "installment": installment,
        "amount_satang": amount_satang,
        "paid_date": paid_date,
        "teacher_name": (rec.get("teacher_name") or "").strip(),
        "note": note,
        "status": (rec.get("status") or "draft").strip() or "draft",
    }
