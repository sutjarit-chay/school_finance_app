from __future__ import annotations

import os
import sqlite3
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Iterable, Optional

PAYMENT_TYPES: list[str] = [
    "ค่าอุปกรณ์การเรียน",
    "ค่าเครื่องแบบนักเรียน",
    "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)",
    "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)",
]

GRADE_LEVELS: list[str] = [
    "อนุบาล 1",
    "อนุบาล 2",
    "อนุบาล 3",
    "ป.1",
    "ป.2",
    "ป.3",
    "ป.4",
    "ป.5",
    "ป.6",
]


def baht_to_satang(amount_baht: int | float | str | Decimal) -> int:
    """แปลงจำนวนเงินจากบาทเป็นหน่วยสตางค์ (INTEGER) อย่างแม่นยำ"""
    if amount_baht is None:
        return 0
    text = str(amount_baht).strip().replace(",", "")
    if not text:
        return 0
    thai_to_arabic = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
    text = text.translate(thai_to_arabic)
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"จำนวนเงินไม่ถูกต้อง: {amount_baht}") from exc
    if dec < 0:
        raise ValueError("จำนวนเงินต้องไม่ติดลบ")
    return int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def satang_to_baht(amount_satang: int) -> float:
    """แปลงจำนวนเงินจากหน่วยสตางค์ (INTEGER) เป็นบาท (float)"""
    return int(amount_satang or 0) / 100.0


def _ensure_tables(conn: sqlite3.Connection) -> None:
    """สร้างและอัปเกรดตารางมาตรฐานทั้งหมด (รองรับไฟล์ .db เวอร์ชันก่อนหน้าอัตโนมัติ)"""
    cursor = conn.cursor()

    # 1. ตารางข้อมูลพื้นฐานโรงเรียน
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS school_info (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            school_name TEXT NOT NULL,
            affiliation TEXT DEFAULT '',
            address TEXT DEFAULT '',
            academic_year TEXT NOT NULL,
            director_name TEXT DEFAULT '',
            finance_officer TEXT DEFAULT '',
            bank_account TEXT DEFAULT ''
        )
    """)

    # 2. ตรวจสอบและอัปเกรดตาราง student_payments หากมีโครงสร้างรุ่นก่อนหน้า
    existing_cols = {
        row[1] for row in cursor.execute("PRAGMA table_info(student_payments)").fetchall()
    }
    if existing_cols and "payment_id" not in existing_cols and "payment_type" in existing_cols:
        cursor.execute("ALTER TABLE student_payments RENAME TO _student_payments_old")
        existing_cols = set()

    # 3. ตารางหลักฐานการจ่ายเงินนักเรียน (เก็บ amount เป็นหน่วยสตางค์ INTEGER)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_type TEXT NOT NULL,
            citizen_id TEXT DEFAULT '',
            full_name TEXT NOT NULL,
            grade_level TEXT NOT NULL,
            semester TEXT NOT NULL DEFAULT '',
            amount INTEGER NOT NULL DEFAULT 0,
            paid_date TEXT DEFAULT '',
            teacher_name TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # โอนย้ายข้อมูลจากตารางเก่าหากมี
    has_old = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='_student_payments_old'"
    ).fetchone()
    if has_old:
        cursor.execute("""
            INSERT INTO student_payments (
                expense_type, citizen_id, full_name, grade_level,
                semester, amount, paid_date, teacher_name, note
            )
            SELECT payment_type, citizen_id, full_name, grade_level,
                   semester, amount, paid_date, '', remark
            FROM _student_payments_old
        """)
        cursor.execute("DROP TABLE _student_payments_old")

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_student_payments_filter
        ON student_payments (expense_type, grade_level, semester)
    """)


def create_new_database(
    db_path: str,
    school_name: str,
    academic_year: str,
    director_name: str = "",
) -> None:
    """สร้างไฟล์ฐานข้อมูล .db ใหม่ พร้อมตารางมาตรฐานทั้งหมด"""
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO school_info (id, school_name, academic_year, director_name)
            VALUES (1, ?, ?, ?)
            """,
            (school_name.strip(), academic_year.strip(), (director_name or "").strip()),
        )
        conn.commit()
    finally:
        conn.close()


def get_school_info(db_path: str) -> Optional[dict[str, Any]]:
    """ดึงข้อมูลพื้นฐานโรงเรียนทั้งหมดออกมาเป็น Dictionary"""
    if not db_path or not os.path.exists(db_path):
        return None

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM school_info WHERE id = 1")
        row = cursor.fetchone()
        if not row:
            return None
        _ensure_tables(conn)
        conn.commit()
        return dict(row)
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def update_school_info(db_path: str, data: dict[str, Any]) -> None:
    """บันทึกการแก้ไขข้อมูลพื้นฐานโรงเรียน"""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute(
            """
            UPDATE school_info
            SET school_name = ?,
                affiliation = ?,
                address = ?,
                academic_year = ?,
                director_name = ?,
                finance_officer = ?,
                bank_account = ?
            WHERE id = 1
            """,
            (
                (data.get("school_name") or "").strip(),
                (data.get("affiliation") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("academic_year") or "").strip(),
                (data.get("director_name") or "").strip(),
                (data.get("finance_officer") or "").strip(),
                (data.get("bank_account") or "").strip(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def add_student_payment(db_path: str, data: dict[str, Any]) -> int:
    """
    เพิ่มรายการจ่ายเงินนักเรียน 1 รายการ
    รับจำนวนเงิน data['amount'] เป็นบาท แล้วแปลงเก็บเป็นหน่วยสตางค์ (INTEGER)
    """
    expense_type = (data.get("expense_type") or data.get("payment_type") or "").strip()
    citizen_id = (data.get("citizen_id") or "").strip()
    full_name = (data.get("full_name") or "").strip()
    grade_level = (data.get("grade_level") or "").strip()
    semester = str(data.get("semester") or "").strip()
    amount_satang = baht_to_satang(data.get("amount", 0))
    paid_date = (data.get("paid_date") or "").strip()
    teacher_name = (data.get("teacher_name") or "").strip()
    note = (data.get("note") if data.get("note") is not None else data.get("remark") or "").strip()

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO student_payments (
                expense_type, citizen_id, full_name, grade_level,
                semester, amount, paid_date, teacher_name, note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                expense_type,
                citizen_id,
                full_name,
                grade_level,
                semester,
                amount_satang,
                paid_date,
                teacher_name,
                note,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def bulk_add_student_payments(db_path: str, records: Iterable[dict[str, Any]]) -> int:
    """
    เพิ่มรายการจ่ายเงินนักเรียนทีละหลายรายการ
    รับ amount ในแต่ละ record เป็นบาท แล้วแปลงเก็บเป็นหน่วยสตางค์ (INTEGER)
    """
    rows = []
    for rec in records:
        full_name = (rec.get("full_name") or "").strip()
        if not full_name:
            continue
        expense_type = (rec.get("expense_type") or rec.get("payment_type") or "").strip()
        note = (rec.get("note") if rec.get("note") is not None else rec.get("remark") or "").strip()
        rows.append(
            (
                expense_type,
                (rec.get("citizen_id") or "").strip(),
                full_name,
                (rec.get("grade_level") or "").strip(),
                str(rec.get("semester") or "").strip(),
                baht_to_satang(rec.get("amount", 0)),
                (rec.get("paid_date") or "").strip(),
                (rec.get("teacher_name") or "").strip(),
                note,
            )
        )

    if not rows:
        return 0

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.executemany(
            """
            INSERT INTO student_payments (
                expense_type, citizen_id, full_name, grade_level,
                semester, amount, paid_date, teacher_name, note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def get_filtered_payments(
    db_path: str,
    expense_type: str,
    grade_level: Optional[str] = None,
    semester: Optional[str] = None,
) -> list[dict[str, Any]]:
    """ดึงรายการจ่ายเงินนักเรียนตามประเภทเงิน ระดับชั้น และภาคเรียน (amount เป็นหน่วยสตางค์ INTEGER)"""
    if not db_path or not os.path.exists(db_path):
        return []

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        clauses = ["expense_type = ?"]
        params: list[Any] = [expense_type.strip()]

        if grade_level and grade_level.strip() not in ("", "ทั้งหมด"):
            clauses.append("grade_level = ?")
            params.append(grade_level.strip())

        if semester and str(semester).strip() not in ("", "ทั้งหมด"):
            clauses.append("semester = ?")
            params.append(str(semester).strip())

        sql = f"""
            SELECT payment_id, expense_type, citizen_id, full_name, grade_level,
                   semester, amount, paid_date, teacher_name, note, created_at
            FROM student_payments
            WHERE {' AND '.join(clauses)}
            ORDER BY payment_id ASC
        """
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_student_payment(db_path: str, payment_id: int) -> None:
    """ลบรายการจ่ายเงินนักเรียน 1 รายการตาม payment_id"""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute("DELETE FROM student_payments WHERE payment_id = ?", (int(payment_id),))
        conn.commit()
    finally:
        conn.close()
