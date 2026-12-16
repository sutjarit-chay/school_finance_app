from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from typing import Any, Iterable, Optional

from database.backup_manager import auto_backup
from utils.validators import (
    make_stable_student_key,
    parse_money_to_satang,
    validate_citizen_or_student_id,
    validate_full_name,
    validate_paid_date,
    validate_payment_record,
)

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

# สถานะการรับเงินจริง (Task 11) — แยกขาดจากช่องติ๊กเลือกส่งออกเอกสาร
STATUS_DRAFT = "draft"
STATUS_PENDING = "pending"
STATUS_PAID = "paid"
STATUS_CANCELLED = "cancelled"

STATUS_LABELS: dict[str, str] = {
    STATUS_DRAFT: "เตรียมเอกสาร",
    STATUS_PENDING: "รอรับเงิน",
    STATUS_PAID: "รับเงินแล้ว",
    STATUS_CANCELLED: "ยกเลิก",
}


class DuplicatePaymentError(ValueError):
    """ข้อผิดพลาดเมื่อพบรายการจ่ายเงินซ้ำ พร้อมแนบข้อมูลรายการเดิมให้เปิดดูได้"""

    def __init__(self, message: str, existing_record: dict[str, Any]):
        super().__init__(message)
        self.existing_record = existing_record


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def baht_to_satang(amount_baht: Any, allow_zero: bool = True) -> int:
    """แปลงจำนวนเงินจากบาทเป็นหน่วยสตางค์ (INTEGER) ด้วย Decimal อย่างแม่นยำ"""
    return parse_money_to_satang(amount_baht, allow_zero=allow_zero)


def satang_to_baht(amount_satang: int) -> float:
    """แปลงจำนวนเงินจากหน่วยสตางค์ (INTEGER) เป็นบาท (float)"""
    return int(amount_satang or 0) / 100.0


def _write_audit(
    conn: sqlite3.Connection,
    action: str,
    table_name: str,
    record_id: Optional[int],
    operator: str = "",
    before_obj: Any = None,
    after_obj: Any = None,
    reason: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (action, table_name, record_id, operator, before_json, after_json, reason, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            action,
            table_name,
            record_id,
            (operator or "ผู้ใช้งานระบบ").strip(),
            json.dumps(before_obj, ensure_ascii=False) if before_obj is not None else "",
            json.dumps(after_obj, ensure_ascii=False) if after_obj is not None else "",
            (reason or "").strip(),
            _now_iso(),
        ),
    )


def _find_duplicates_in_conn(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT expense_type, semester, installment, student_key, COUNT(*) AS cnt
        FROM student_payments
        WHERE status != 'cancelled' AND student_key != ''
        GROUP BY expense_type, semester, installment, student_key
        HAVING COUNT(*) > 1
        """
    ).fetchall()
    return [
        {
            "expense_type": r[0],
            "semester": r[1],
            "installment": r[2],
            "student_key": r[3],
            "count": r[4],
        }
        for r in rows
    ]


def _ensure_tables(conn: sqlite3.Connection) -> None:
    """สร้างและอัปเกรดตารางมาตรฐานทั้งหมด (รองรับไฟล์ .db เวอร์ชันก่อนหน้าอย่างปลอดภัย)"""
    cursor = conn.cursor()

    # 0. ตารางตั้งค่าระบบ (ปลายทางสำรองข้อมูล, เวลาสำรองล่าสุด, ผู้ดำเนินการ)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT DEFAULT ''
        )
    """)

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

    # 2. ตารางกำหนดครูประจำชั้นแต่ละระดับชั้น (อนุบาล 1 - ป.6)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS homeroom_teachers (
            grade_level TEXT PRIMARY KEY,
            teacher_name TEXT DEFAULT ''
        )
    """)

    # 3. ตารางทะเบียนนักเรียนกลาง
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id INTEGER PRIMARY KEY AUTOINCREMENT,
            citizen_id TEXT DEFAULT '',
            student_key TEXT DEFAULT '',
            full_name TEXT NOT NULL,
            grade_level TEXT NOT NULL,
            is_poor INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    st_cols = {row[1] for row in cursor.execute("PRAGMA table_info(students)").fetchall()}
    if "student_key" not in st_cols:
        cursor.execute("ALTER TABLE students ADD COLUMN student_key TEXT DEFAULT ''")
        for sid, cid, fname in cursor.execute("SELECT student_id, citizen_id, full_name FROM students").fetchall():
            cursor.execute(
                "UPDATE students SET student_key = ? WHERE student_id = ?",
                (make_stable_student_key(cid or "", sid, fname or ""), sid),
            )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_students_grade ON students (grade_level, is_poor)")

    # 4. ตรวจสอบและอัปเกรดตาราง student_payments รุ่นเก่ามาก
    existing_cols = {
        row[1] for row in cursor.execute("PRAGMA table_info(student_payments)").fetchall()
    }
    if existing_cols and "payment_id" not in existing_cols and "payment_type" in existing_cols:
        cursor.execute("ALTER TABLE student_payments RENAME TO _student_payments_old")
        existing_cols = set()

    # 5. ตารางหลักฐานการจ่ายเงินนักเรียน (Task 9, 10, 11)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_type TEXT NOT NULL,
            citizen_id TEXT DEFAULT '',
            student_key TEXT DEFAULT '',
            full_name TEXT NOT NULL,
            grade_level TEXT NOT NULL,
            semester TEXT NOT NULL DEFAULT '',
            installment TEXT NOT NULL DEFAULT '1',
            amount INTEGER NOT NULL DEFAULT 0,
            paid_date TEXT DEFAULT '',
            teacher_name TEXT DEFAULT '',
            note TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft',
            needs_review INTEGER NOT NULL DEFAULT 0,
            cancel_reason TEXT DEFAULT '',
            cancelled_at TEXT DEFAULT '',
            confirmed_paid_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # อัปเกรดคอลัมน์ใหม่สำหรับไฟล์ .db เดิมที่สร้างก่อน Task 10-11
    pay_cols = {row[1] for row in cursor.execute("PRAGMA table_info(student_payments)").fetchall()}
    legacy_had_no_status = "status" not in pay_cols

    migrations = [
        ("student_key", "TEXT DEFAULT ''"),
        ("installment", "TEXT NOT NULL DEFAULT '1'"),
        ("status", "TEXT NOT NULL DEFAULT 'pending'"),
        ("needs_review", "INTEGER NOT NULL DEFAULT 0"),
        ("cancel_reason", "TEXT DEFAULT ''"),
        ("cancelled_at", "TEXT DEFAULT ''"),
        ("confirmed_paid_at", "TEXT DEFAULT ''"),
        ("updated_at", "TEXT DEFAULT ''"),
        ("created_at", "TEXT DEFAULT ''"),
    ]
    for col_name, col_def in migrations:
        if col_name not in pay_cols:
            cursor.execute(f"ALTER TABLE student_payments ADD COLUMN {col_name} {col_def}")

    # หากเป็นข้อมูลเก่าก่อนมีระบบสถานะ ให้ตั้งสถานะเป็น 'pending' + needs_review=1 เพื่อให้ครูตรวจสอบก่อนนับเป็นยอดจ่ายจริง
    if legacy_had_no_status:
        cursor.execute("UPDATE student_payments SET status = 'pending', needs_review = 1")

    # เติม student_key ให้แถวที่ยังว่าง
    for pid, cid, fname in cursor.execute(
        "SELECT payment_id, citizen_id, full_name FROM student_payments WHERE COALESCE(student_key, '') = ''"
    ).fetchall():
        cursor.execute(
            "UPDATE student_payments SET student_key = ? WHERE payment_id = ?",
            (make_stable_student_key(cid or "", None, fname or ""), pid),
        )

    # โอนย้ายข้อมูลจากตารางรุ่นเก่ามากหากมี
    has_old = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='_student_payments_old'"
    ).fetchone()
    if has_old:
        old_rows = cursor.execute(
            """
            SELECT payment_type, citizen_id, full_name, grade_level,
                   semester, amount, paid_date, remark
            FROM _student_payments_old
            """
        ).fetchall()
        for r in old_rows:
            skey = make_stable_student_key(r[1] or "", None, r[2] or "")
            cursor.execute(
                """
                INSERT INTO student_payments (
                    expense_type, citizen_id, student_key, full_name, grade_level,
                    semester, installment, amount, paid_date, teacher_name, note,
                    status, needs_review
                )
                VALUES (?, ?, ?, ?, ?, ?, '1', ?, ?, '', ?, 'pending', 1)
                """,
                (r[0], r[1] or "", skey, r[2], r[3], r[4], r[5], r[6] or "", r[7] or ""),
            )
        cursor.execute("DROP TABLE _student_payments_old")

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_student_payments_filter
        ON student_payments (expense_type, grade_level, semester, status)
    """)

    # ตรวจรายการซ้ำเดิมก่อนสร้าง Unique Index (Task 10)
    if not _find_duplicates_in_conn(conn):
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS ux_student_payments_active
            ON student_payments (expense_type, semester, installment, student_key)
            WHERE status != 'cancelled' AND student_key != ''
        """)

    # 6. ตารางบันทึกประวัติการเปลี่ยนแปลง (Audit Log — Task 11)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            table_name TEXT NOT NULL,
            record_id INTEGER,
            operator TEXT DEFAULT '',
            before_json TEXT DEFAULT '',
            after_json TEXT DEFAULT '',
            reason TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 7. ตารางประวัติการส่งออกเอกสาร (Export Log — Task 11)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS export_logs (
            export_id INTEGER PRIMARY KEY AUTOINCREMENT,
            export_format TEXT NOT NULL,
            expense_type TEXT NOT NULL,
            grade_level TEXT DEFAULT '',
            semester TEXT DEFAULT '',
            record_count INTEGER NOT NULL DEFAULT 0,
            total_satang INTEGER NOT NULL DEFAULT 0,
            output_path TEXT DEFAULT '',
            options_json TEXT DEFAULT '',
            operator TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 8. ตารางตั้งอัตราเงินแยกตามปี ภาคเรียน ประเภทเงิน และระดับชั้น (Task 16)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payment_rates (
            rate_id INTEGER PRIMARY KEY AUTOINCREMENT,
            academic_year TEXT NOT NULL,
            semester TEXT NOT NULL,
            expense_type TEXT NOT NULL,
            grade_level TEXT NOT NULL,
            rate_satang INTEGER NOT NULL DEFAULT 0,
            reference_doc TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            UNIQUE (academic_year, semester, expense_type, grade_level)
        )
    """)

    # 9. ตารางวงเงินจัดสรรแยกตามปี ภาคเรียน และประเภทเงิน (Task 17)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS budget_allocations (
            budget_id INTEGER PRIMARY KEY AUTOINCREMENT,
            academic_year TEXT NOT NULL,
            semester TEXT NOT NULL,
            expense_type TEXT NOT NULL,
            allocated_satang INTEGER NOT NULL DEFAULT 0,
            eligible_quota INTEGER NOT NULL DEFAULT 0,
            reference_doc TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            UNIQUE (academic_year, semester, expense_type)
        )
    """)

    # 10. ตารางชุดเอกสารและการล็อกฉบับสมบูรณ์ (Task 19)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_batches (
            batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_number TEXT NOT NULL UNIQUE,
            academic_year TEXT NOT NULL,
            semester TEXT NOT NULL,
            expense_type TEXT NOT NULL,
            grade_scope TEXT NOT NULL DEFAULT 'ทุกชั้น',
            record_count INTEGER NOT NULL DEFAULT 0,
            total_satang INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft',
            output_path TEXT DEFAULT '',
            locked_at TEXT DEFAULT '',
            locked_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)


# ==========================================================
# 1. ข้อมูลพื้นฐานโรงเรียน (school_info)
# ==========================================================
def create_new_database(
    db_path: str,
    school_name: str,
    academic_year: str,
    director_name: str = "",
) -> None:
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


def update_school_info(db_path: str, data: dict[str, Any], operator: str = "") -> None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        before_row = conn.execute("SELECT * FROM school_info WHERE id = 1").fetchone()
        before_dict = dict(before_row) if before_row else None

        after_dict = {
            "school_name": (data.get("school_name") or "").strip(),
            "affiliation": (data.get("affiliation") or "").strip(),
            "address": (data.get("address") or "").strip(),
            "academic_year": (data.get("academic_year") or "").strip(),
            "director_name": (data.get("director_name") or "").strip(),
            "finance_officer": (data.get("finance_officer") or "").strip(),
            "bank_account": (data.get("bank_account") or "").strip(),
        }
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
                after_dict["school_name"],
                after_dict["affiliation"],
                after_dict["address"],
                after_dict["academic_year"],
                after_dict["director_name"],
                after_dict["finance_officer"],
                after_dict["bank_account"],
            ),
        )
        op_name = operator or after_dict["finance_officer"] or "ผู้ใช้งานระบบ"
        _write_audit(conn, "UPDATE_SCHOOL_INFO", "school_info", 1, op_name, before_dict, after_dict)
        conn.commit()
    finally:
        conn.close()


# ==========================================================
# 2. ครูประจำชั้นแต่ละระดับชั้น (homeroom_teachers)
# ==========================================================
def get_all_homeroom_teachers(db_path: str) -> dict[str, str]:
    if not db_path or not os.path.exists(db_path):
        return {}
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        rows = conn.execute("SELECT grade_level, teacher_name FROM homeroom_teachers").fetchall()
        return {row[0]: row[1] or "" for row in rows}
    finally:
        conn.close()


def get_homeroom_teacher(db_path: str, grade_level: str) -> str:
    if not db_path or not os.path.exists(db_path) or not grade_level:
        return ""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT teacher_name FROM homeroom_teachers WHERE grade_level = ?",
            (grade_level.strip(),),
        ).fetchone()
        return row[0] if row and row[0] else ""
    finally:
        conn.close()


def save_homeroom_teacher(db_path: str, grade_level: str, teacher_name: str) -> None:
    if not db_path or not grade_level:
        return
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute(
            "INSERT OR REPLACE INTO homeroom_teachers (grade_level, teacher_name) VALUES (?, ?)",
            (grade_level.strip(), (teacher_name or "").strip()),
        )
        conn.commit()
    finally:
        conn.close()


def save_all_homeroom_teachers(db_path: str, teachers_map: dict[str, str]) -> None:
    if not db_path:
        return
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        rows = [(g.strip(), (name or "").strip()) for g, name in teachers_map.items() if g.strip()]
        conn.executemany(
            "INSERT OR REPLACE INTO homeroom_teachers (grade_level, teacher_name) VALUES (?, ?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()


# ==========================================================
# 3. ทะเบียนนักเรียนกลาง (students — นำเข้าจาก DMC/Excel ในข้อมูลพื้นฐาน)
# ==========================================================
def bulk_save_students(
    db_path: str,
    records: Iterable[dict[str, Any]],
    replace_existing: bool = True,
    operator: str = "",
    run_auto_backup: bool = True,
) -> int:
    """นำเข้ารายชื่อนักเรียนเข้าสู่ทะเบียนกลางพร้อมตรวจข้อมูลและสำรองอัตโนมัติก่อนแทนที่"""
    valid_grades = set(GRADE_LEVELS)
    rows = []
    for idx, rec in enumerate(records, start=1):
        grade = (rec.get("grade_level") or "").strip()
        if not grade or grade not in valid_grades:
            continue
        full_name = validate_full_name(rec.get("full_name"))
        citizen_id = validate_citizen_or_student_id(rec.get("citizen_id"), required=False)
        skey = make_stable_student_key(citizen_id, None, full_name)
        rows.append(
            (
                citizen_id,
                skey,
                full_name,
                grade,
                1 if rec.get("is_poor") else 0,
                (rec.get("note") or "").strip(),
            )
        )

    if run_auto_backup and os.path.exists(db_path):
        auto_backup(db_path, reason="before_import_students")

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        old_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if replace_existing:
            conn.execute("DELETE FROM students")
        if rows:
            conn.executemany(
                """
                INSERT INTO students (citizen_id, student_key, full_name, grade_level, is_poor, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        _write_audit(
            conn,
            "IMPORT_MASTER_STUDENTS",
            "students",
            None,
            operator,
            {"previous_count": old_count},
            {"imported_count": len(rows), "replace_existing": replace_existing},
        )
        conn.commit()
        return len(rows)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_master_student(
    db_path: str,
    full_name: str,
    grade_level: str,
    citizen_id: str = "",
    is_poor: bool = False,
    note: str = "",
) -> int:
    clean_name = validate_full_name(full_name)
    clean_cid = validate_citizen_or_student_id(citizen_id, required=False)
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO students (citizen_id, student_key, full_name, grade_level, is_poor, note)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean_cid,
                make_stable_student_key(clean_cid, None, clean_name),
                clean_name,
                grade_level.strip(),
                1 if is_poor else 0,
                (note or "").strip(),
            ),
        )
        sid = int(cursor.lastrowid)
        if not clean_cid:
            cursor.execute(
                "UPDATE students SET student_key = ? WHERE student_id = ?",
                (make_stable_student_key("", sid, clean_name), sid),
            )
        conn.commit()
        return sid
    finally:
        conn.close()


def get_master_students(
    db_path: str,
    grade_level: Optional[str] = None,
    only_poor: bool = False,
) -> list[dict[str, Any]]:
    if not db_path or not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        clauses = []
        params: list[Any] = []
        if grade_level and grade_level.strip() not in ("", "ทั้งหมด"):
            clauses.append("grade_level = ?")
            params.append(grade_level.strip())
        if only_poor:
            clauses.append("is_poor = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT student_id, citizen_id, student_key, full_name, grade_level, is_poor, note
            FROM students
            {where_sql}
            ORDER BY student_id ASC
        """
        rows = conn.execute(sql, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["is_poor"] = bool(d["is_poor"])
            if not d.get("student_key"):
                d["student_key"] = make_stable_student_key(d.get("citizen_id", ""), d["student_id"], d["full_name"])
            result.append(d)
        return result
    finally:
        conn.close()


def delete_master_student(db_path: str, student_id: int) -> None:
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute("DELETE FROM students WHERE student_id = ?", (int(student_id),))
        conn.commit()
    finally:
        conn.close()


def update_master_student(
    db_path: str,
    student_id: int,
    full_name: str,
    grade_level: str,
    citizen_id: str = "",
    is_poor: bool = False,
    note: str = "",
) -> None:
    clean_name = validate_full_name(full_name)
    clean_cid = validate_citizen_or_student_id(citizen_id, required=False)
    skey = make_stable_student_key(clean_cid, student_id, clean_name)
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute(
            """
            UPDATE students
            SET citizen_id = ?,
                student_key = ?,
                full_name = ?,
                grade_level = ?,
                is_poor = ?,
                note = ?
            WHERE student_id = ?
            """,
            (
                clean_cid,
                skey,
                clean_name,
                grade_level.strip(),
                1 if is_poor else 0,
                (note or "").strip(),
                int(student_id),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def clear_master_students(db_path: str) -> int:
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        cur = conn.execute("DELETE FROM students")
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


# ==========================================================
# 4. หลักฐานการจ่ายเงิน + ป้องกันรายการซ้ำ + ธุรกรรม + สถานะรับเงินจริง
# ==========================================================
def find_duplicate_payments(db_path: str) -> list[dict[str, Any]]:
    """ตรวจสอบรายการซ้ำเดิมที่มีอยู่ในฐานข้อมูล"""
    if not db_path or not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        return _find_duplicates_in_conn(conn)
    finally:
        conn.close()


def find_existing_active_payment(
    db_path: str,
    expense_type: str,
    semester: str,
    student_key: str,
    installment: str = "1",
) -> Optional[dict[str, Any]]:
    """ค้นหารายการที่ยังไม่ยกเลิกซึ่งซ้ำกับ (ประเภทเงิน, ภาคเรียน, งวด, รหัสนักเรียน)"""
    if not db_path or not os.path.exists(db_path) or not student_key:
        return None
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute(
            """
            SELECT * FROM student_payments
            WHERE expense_type = ? AND semester = ? AND installment = ?
              AND student_key = ? AND status != 'cancelled'
            LIMIT 1
            """,
            (expense_type.strip(), str(semester).strip(), str(installment).strip() or "1", student_key.strip()),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def add_student_payment(db_path: str, data: dict[str, Any], operator: str = "") -> int:
    """
    เพิ่มรายการจ่ายเงินนักเรียน 1 รายการ (ใช้กฎตรวจข้อมูลมาตรฐานเดียว + ป้องกันรายการซ้ำ)
    """
    validated = validate_payment_record(data, allow_zero_amount=False)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        _assert_scope_not_locked(conn, validated["expense_type"], validated["semester"], validated["grade_level"])
        dup = conn.execute(
            """
            SELECT * FROM student_payments
            WHERE expense_type = ? AND semester = ? AND installment = ?
              AND student_key = ? AND status != 'cancelled'
            LIMIT 1
            """,
            (
                validated["expense_type"],
                validated["semester"],
                validated["installment"],
                validated["student_key"],
            ),
        ).fetchone()
        if dup:
            dup_dict = dict(dup)
            raise DuplicatePaymentError(
                f"พบรายการซ้ำของ '{validated['full_name']}' "
                f"ในประเภท '{validated['expense_type']}' ภาคเรียน {validated['semester']} งวด {validated['installment']} "
                f"(ชั้น {dup_dict['grade_level']})",
                existing_record=dup_dict,
            )

        now = _now_iso()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO student_payments (
                expense_type, citizen_id, student_key, full_name, grade_level,
                semester, installment, amount, paid_date, teacher_name, note,
                status, needs_review, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                validated["expense_type"],
                validated["citizen_id"],
                validated["student_key"],
                validated["full_name"],
                validated["grade_level"],
                validated["semester"],
                validated["installment"],
                validated["amount_satang"],
                validated["paid_date"],
                validated["teacher_name"],
                validated["note"],
                validated["status"],
                now,
            ),
        )
        new_id = int(cursor.lastrowid)
        _write_audit(conn, "ADD_PAYMENT", "student_payments", new_id, operator, None, validated)
        conn.commit()
        return new_id
    finally:
        conn.close()


def preview_pull_impact(
    db_path: str,
    expense_type: str,
    semester: str,
    grade_level: Optional[str],
    new_records: list[dict[str, Any]],
    replace_existing: bool = True,
) -> dict[str, Any]:
    """
    คำนวณผลกระทบก่อนยืนยันดึงรายชื่อใหม่ (Task 9):
    - แยกรายการที่ยังไม่จ่าย (จะถูกลบเมื่อ replace_existing=True) ออกจากรายการที่รับเงินแล้ว (ปกป้องไว้ ห้ามลบ!)
    - นับรายการนอกขอบเขตที่ไม่ได้รับผลกระทบ
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        in_scope_clauses = ["expense_type = ?", "semester = ?", "status != 'cancelled'"]
        params: list[Any] = [expense_type.strip(), str(semester).strip()]
        if grade_level and grade_level.strip() not in ("", "ทั้งหมด"):
            in_scope_clauses.append("grade_level = ?")
            params.append(grade_level.strip())

        in_scope_rows = conn.execute(
            f"SELECT * FROM student_payments WHERE {' AND '.join(in_scope_clauses)}",
            params,
        ).fetchall()

        total_all_active = conn.execute(
            "SELECT COUNT(*) FROM student_payments WHERE status != 'cancelled'"
        ).fetchone()[0]

        protected_paid = [dict(r) for r in in_scope_rows if r["status"] == STATUS_PAID]
        deletable_rows = [dict(r) for r in in_scope_rows if r["status"] != STATUS_PAID]

        # ตรวจรายการที่จะถูกข้ามเพราะซ้ำกับรายการจ่ายแล้ว (หรือซ้ำกับรายการเดิมเมื่อไม่แทนที่)
        existing_active_keys: set[tuple[str, str, str, str]] = set()
        for r in conn.execute(
            "SELECT expense_type, semester, installment, student_key, status, grade_level FROM student_payments WHERE status != 'cancelled'"
        ).fetchall():
            # หาก replace_existing=True แถวที่อยู่ใน scope และไม่ใช่ paid จะถูกลบก่อน ไม่นับเป็น key ขวาง
            in_del_scope = (
                replace_existing
                and r["expense_type"] == expense_type.strip()
                and r["semester"] == str(semester).strip()
                and (not grade_level or grade_level in ("", "ทั้งหมด") or r["grade_level"] == grade_level.strip())
                and r["status"] != STATUS_PAID
            )
            if not in_del_scope:
                existing_active_keys.add((r["expense_type"], r["semester"], r["installment"], r["student_key"]))

        will_add = 0
        will_skip_dup = 0
        seen_batch: set[tuple[str, str, str, str]] = set()
        for rec in new_records:
            skey = (rec.get("student_key") or "").strip() or make_stable_student_key(
                rec.get("citizen_id", ""), rec.get("student_id"), rec.get("full_name", "")
            )
            inst = str(rec.get("installment") or "1").strip() or "1"
            k = (expense_type.strip(), str(semester).strip(), inst, skey)
            if k in existing_active_keys or k in seen_batch:
                will_skip_dup += 1
            else:
                seen_batch.add(k)
                will_add += 1

        return {
            "expense_type": expense_type.strip(),
            "semester": str(semester).strip(),
            "grade_level": grade_level.strip() if grade_level else "ทุกชั้น (อนุบาล 1 – ป.6)",
            "will_delete_count": len(deletable_rows) if replace_existing else 0,
            "protected_paid_count": len(protected_paid),
            "will_add_count": will_add,
            "will_skip_duplicate_count": will_skip_dup,
            "outside_scope_count": max(0, int(total_all_active) - len(in_scope_rows)),
        }
    finally:
        conn.close()


def replace_payments_transactional(
    db_path: str,
    expense_type: str,
    semester: str,
    grade_level: Optional[str],
    new_records: Iterable[dict[str, Any]],
    replace_existing: bool = True,
    operator: str = "",
    run_auto_backup: bool = True,
    _fail_after_index: Optional[int] = None,
) -> dict[str, int]:
    """
    ลบ (เฉพาะรายการที่ยังไม่จ่ายภายในตัวกรอง) และเพิ่มรายชื่อใหม่ในธุรกรรมเดียว (Task 9 & 10)
    หากเกิดข้อผิดพลาดระหว่างเพิ่ม จะ ROLLBACK ข้อมูลเดิมกลับมาครบ 100%
    """
    validated_list = [validate_payment_record(rec, allow_zero_amount=False) for rec in new_records]

    if run_auto_backup and os.path.exists(db_path):
        auto_backup(db_path, reason="before_replace_payments")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        _assert_scope_not_locked(conn, expense_type, semester, grade_level)
        conn.execute("BEGIN IMMEDIATE")

        deleted_count = 0
        if replace_existing:
            if grade_level and grade_level.strip() not in ("", "ทั้งหมด"):
                cur = conn.execute(
                    """
                    DELETE FROM student_payments
                    WHERE expense_type = ? AND semester = ? AND grade_level = ?
                      AND status NOT IN ('paid', 'cancelled')
                    """,
                    (expense_type.strip(), str(semester).strip(), grade_level.strip()),
                )
            else:
                cur = conn.execute(
                    """
                    DELETE FROM student_payments
                    WHERE expense_type = ? AND semester = ?
                      AND status NOT IN ('paid', 'cancelled')
                    """,
                    (expense_type.strip(), str(semester).strip()),
                )
            deleted_count = cur.rowcount

        # ตรวจรายการที่ยังเหลืออยู่ (รวมถึงรายการที่รับเงินแล้วซึ่งถูกปกป้องไว้)
        active_keys: set[tuple[str, str, str, str]] = {
            (r[0], r[1], r[2], r[3])
            for r in conn.execute(
                "SELECT expense_type, semester, installment, student_key FROM student_payments WHERE status != 'cancelled'"
            ).fetchall()
        }

        inserted_count = 0
        skipped_count = 0
        now = _now_iso()

        for idx, v in enumerate(validated_list):
            if _fail_after_index is not None and idx == _fail_after_index:
                raise RuntimeError("จำลองความล้มเหลวระหว่างการเพิ่มข้อมูลเพื่อทดสอบ Rollback")

            k = (v["expense_type"], v["semester"], v["installment"], v["student_key"])
            if k in active_keys:
                skipped_count += 1
                continue
            active_keys.add(k)

            conn.execute(
                """
                INSERT INTO student_payments (
                    expense_type, citizen_id, student_key, full_name, grade_level,
                    semester, installment, amount, paid_date, teacher_name, note,
                    status, needs_review, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    v["expense_type"],
                    v["citizen_id"],
                    v["student_key"],
                    v["full_name"],
                    v["grade_level"],
                    v["semester"],
                    v["installment"],
                    v["amount_satang"],
                    v["paid_date"],
                    v["teacher_name"],
                    v["note"],
                    STATUS_DRAFT,
                    now,
                ),
            )
            inserted_count += 1

        _write_audit(
            conn,
            "PULL_REPLACE_PAYMENTS",
            "student_payments",
            None,
            operator,
            {"deleted_unpaid": deleted_count, "scope_grade": grade_level or "ALL"},
            {
                "expense_type": expense_type,
                "semester": semester,
                "inserted": inserted_count,
                "skipped_duplicates_or_paid": skipped_count,
            },
        )
        conn.commit()
        return {
            "deleted": deleted_count,
            "inserted": inserted_count,
            "skipped": skipped_count,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def bulk_add_student_payments(
    db_path: str,
    records: Iterable[dict[str, Any]],
    skip_duplicates: bool = True,
    operator: str = "",
) -> int:
    """เพิ่มรายการจ่ายเงินนักเรียนทีละหลายรายการแบบตรวจข้อมูลครบและอยู่ในธุรกรรมเดียว"""
    validated_list = [validate_payment_record(rec, allow_zero_amount=False) for rec in records]
    if not validated_list:
        return 0

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")

        existing_keys: set[tuple[str, str, str, str]] = {
            (r[0], r[1], r[2], r[3])
            for r in conn.execute(
                "SELECT expense_type, semester, installment, student_key FROM student_payments WHERE status != 'cancelled'"
            ).fetchall()
        }

        now = _now_iso()
        inserted = 0
        for v in validated_list:
            _assert_scope_not_locked(conn, v["expense_type"], v["semester"], v["grade_level"])
            k = (v["expense_type"], v["semester"], v["installment"], v["student_key"])
            if k in existing_keys:
                if skip_duplicates:
                    continue
                raise ValueError(f"พบรายการซ้ำ: {v['full_name']}")
            existing_keys.add(k)
            conn.execute(
                """
                INSERT INTO student_payments (
                    expense_type, citizen_id, student_key, full_name, grade_level,
                    semester, installment, amount, paid_date, teacher_name, note,
                    status, needs_review, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    v["expense_type"],
                    v["citizen_id"],
                    v["student_key"],
                    v["full_name"],
                    v["grade_level"],
                    v["semester"],
                    v["installment"],
                    v["amount_satang"],
                    v["paid_date"],
                    v["teacher_name"],
                    v["note"],
                    v["status"],
                    now,
                ),
            )
            inserted += 1

        _write_audit(conn, "BULK_ADD_PAYMENTS", "student_payments", None, operator, None, {"inserted": inserted})
        conn.commit()
        return inserted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_filtered_payments(
    db_path: str,
    expense_type: str,
    grade_level: Optional[str] = None,
    semester: Optional[str] = None,
    include_cancelled: bool = True,
) -> list[dict[str, Any]]:
    """ดึงรายการจ่ายเงินนักเรียนตามประเภทเงิน ระดับชั้น และภาคเรียน"""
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

        if not include_cancelled:
            clauses.append("status != 'cancelled'")

        sql = f"""
            SELECT payment_id, expense_type, citizen_id, student_key, full_name, grade_level,
                   semester, installment, amount, paid_date, teacher_name, note,
                   status, needs_review, cancel_reason, cancelled_at, confirmed_paid_at,
                   updated_at, created_at
            FROM student_payments
            WHERE {' AND '.join(clauses)}
            ORDER BY payment_id ASC
        """
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_student_payment(db_path: str, payment_id: int, operator: str = "") -> None:
    """
    ลบรายการจ่ายเงินนักเรียน 1 รายการ (Task 11):
    อนุญาตให้ลบได้เฉพาะสถานะ 'เตรียมเอกสาร' (draft) เท่านั้น
    รายการที่รับเงินแล้วถูกล็อก และรายการรอรับเงินต้องใช้การยกเลิกพร้อมเหตุผล
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (int(payment_id),)).fetchone()
        if not row:
            return
        before = dict(row)
        _assert_scope_not_locked(conn, before["expense_type"], before["semester"], before["grade_level"])
        status = before.get("status", STATUS_DRAFT)
        if status == STATUS_PAID:
            raise ValueError("ไม่สามารถลบรายการที่ 'รับเงินแล้ว' ได้ (ถูกล็อกเพื่อการตรวจสอบย้อนหลัง หากผิดพลาดให้ใช้ 'ยกเลิกรายการพร้อมเหตุผล')")
        if status != STATUS_DRAFT:
            label = STATUS_LABELS.get(status, status)
            raise ValueError(f"ลบได้เฉพาะรายการสถานะ 'เตรียมเอกสาร' เท่านั้น (รายการนี้อยู่ในสถานะ '{label}' กรุณาใช้ 'ยกเลิกรายการ')")

        conn.execute("DELETE FROM student_payments WHERE payment_id = ?", (int(payment_id),))
        _write_audit(conn, "DELETE_DRAFT_PAYMENT", "student_payments", int(payment_id), operator, before, None)
        conn.commit()
    finally:
        conn.close()


def delete_filtered_payments(
    db_path: str,
    expense_type: str,
    semester: str,
    grade_level: Optional[str] = None,
) -> int:
    """ล้างเฉพาะรายการที่ยังไม่จ่ายเงิน (ปกป้องรายการที่รับเงินแล้วและยกเลิกไว้เสมอ)"""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        if grade_level and grade_level.strip() not in ("", "ทั้งหมด"):
            cur = conn.execute(
                """
                DELETE FROM student_payments
                WHERE expense_type = ? AND semester = ? AND grade_level = ?
                  AND status NOT IN ('paid', 'cancelled')
                """,
                (expense_type.strip(), str(semester).strip(), grade_level.strip()),
            )
        else:
            cur = conn.execute(
                """
                DELETE FROM student_payments
                WHERE expense_type = ? AND semester = ?
                  AND status NOT IN ('paid', 'cancelled')
                """,
                (expense_type.strip(), str(semester).strip()),
            )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def confirm_payments_paid(
    db_path: str,
    payment_ids: Iterable[int],
    paid_date: str,
    operator: str = "",
) -> int:
    """ยืนยันรับเงินจริงพร้อมกันได้หลายรายพร้อมระบุวันที่ (Task 11)"""
    clean_date = validate_paid_date(paid_date)
    if not clean_date:
        raise ValueError("กรุณาระบุวันที่รับเงินก่อนยืนยันรับเงินแล้ว")

    ids = [int(pid) for pid in payment_ids]
    if not ids:
        return 0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        now = _now_iso()
        updated = 0
        for pid in ids:
            row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (pid,)).fetchone()
            if not row:
                continue
            before = dict(row)
            if before["status"] == STATUS_CANCELLED:
                continue
            conn.execute(
                """
                UPDATE student_payments
                SET status = ?, paid_date = ?, needs_review = 0,
                    confirmed_paid_at = ?, updated_at = ?
                WHERE payment_id = ?
                """,
                (STATUS_PAID, clean_date, now, now, pid),
            )
            after = dict(before)
            after.update({"status": STATUS_PAID, "paid_date": clean_date, "needs_review": 0, "confirmed_paid_at": now})
            _write_audit(conn, "CONFIRM_PAID", "student_payments", pid, operator, before, after)
            updated += 1
        conn.commit()
        return updated
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_payments_pending(
    db_path: str,
    payment_ids: Iterable[int],
    operator: str = "",
) -> int:
    """เปลี่ยนสถานะรายการเป็น 'รอรับเงิน' (และยืนยันว่าตรวจสอบข้อมูลเก่าแล้ว needs_review=0)"""
    ids = [int(pid) for pid in payment_ids]
    if not ids:
        return 0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        now = _now_iso()
        updated = 0
        for pid in ids:
            row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (pid,)).fetchone()
            if not row:
                continue
            before = dict(row)
            _assert_scope_not_locked(conn, before["expense_type"], before["semester"], before["grade_level"])
            if before["status"] in (STATUS_PAID, STATUS_CANCELLED):
                continue
            conn.execute(
                "UPDATE student_payments SET status = ?, needs_review = 0, updated_at = ? WHERE payment_id = ?",
                (STATUS_PENDING, now, pid),
            )
            after = dict(before)
            after.update({"status": STATUS_PENDING, "needs_review": 0})
            _write_audit(conn, "SET_PENDING", "student_payments", pid, operator, before, after)
            updated += 1
        conn.commit()
        return updated
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_student_payment(
    db_path: str,
    payment_id: int,
    reason: str,
    operator: str = "",
) -> None:
    """ยกเลิกรายการพร้อมระบุเหตุผล โดยเก็บข้อมูลเดิมไว้ตรวจสอบย้อนหลัง (Task 11)"""
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValueError("กรุณาระบุเหตุผลการยกเลิกรายการ")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (int(payment_id),)).fetchone()
        if not row:
            raise ValueError("ไม่พบรายการที่ต้องการยกเลิก")
        before = dict(row)
        if before["status"] == STATUS_CANCELLED:
            raise ValueError("รายการนี้ถูกยกเลิกไปแล้ว")

        now = _now_iso()
        conn.execute(
            """
            UPDATE student_payments
            SET status = ?, cancel_reason = ?, cancelled_at = ?, needs_review = 0, updated_at = ?
            WHERE payment_id = ?
            """,
            (STATUS_CANCELLED, clean_reason, now, now, int(payment_id)),
        )
        after = dict(before)
        after.update({"status": STATUS_CANCELLED, "cancel_reason": clean_reason, "cancelled_at": now})
        _write_audit(conn, "CANCEL_PAYMENT", "student_payments", int(payment_id), operator, before, after, clean_reason)
        conn.commit()
    finally:
        conn.close()


def log_export_event(
    db_path: str,
    export_format: str,
    expense_type: str,
    grade_level: str,
    semester: str,
    record_count: int,
    total_satang: int,
    output_path: str,
    options: Optional[dict[str, Any]] = None,
    operator: str = "",
) -> int:
    """บันทึกประวัติการส่งออกเอกสารลง export_logs (ไม่เปลี่ยนแปลงสถานะการรับเงินของนักเรียน)"""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO export_logs (
                export_format, expense_type, grade_level, semester,
                record_count, total_satang, output_path, options_json, operator, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                export_format.upper(),
                expense_type,
                grade_level,
                str(semester),
                int(record_count),
                int(total_satang),
                output_path,
                json.dumps(options or {}, ensure_ascii=False),
                (operator or "ผู้ใช้งานระบบ").strip(),
                _now_iso(),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def get_audit_logs(db_path: str, limit: int = 100) -> list[dict[str, Any]]:
    if not db_path or not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY log_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_export_logs(db_path: str, limit: int = 100) -> list[dict[str, Any]]:
    if not db_path or not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM export_logs ORDER BY export_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ==========================================================
# 5. แก้ไขรายแถว / แก้หลายแถว / ย้อนกลับร่าง (Task 15) และสรุป Dashboard (Task 13)
# ==========================================================
def get_payment_by_id(db_path: str, payment_id: int) -> Optional[dict[str, Any]]:
    if not db_path or not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (int(payment_id),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_student_payment(
    db_path: str,
    payment_id: int,
    updates: dict[str, Any],
    operator: str = "",
) -> dict[str, Any]:
    """
    แก้ไขรายการจ่ายเงิน 1 รายการ (ล็อกรายการที่รับเงินแล้วและยกเลิกแล้ว)
    คืนค่าข้อมูลก่อนแก้ไข (before) เพื่อใช้ย้อนกลับ (Undo) สำหรับฉบับร่างได้
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (int(payment_id),)).fetchone()
        if not row:
            raise ValueError("ไม่พบรายการที่ต้องการแก้ไข")
        before = dict(row)
        _assert_scope_not_locked(conn, before["expense_type"], before["semester"], before["grade_level"])
        if before["status"] == STATUS_PAID:
            raise ValueError("ไม่สามารถแก้ไขรายการที่ 'รับเงินแล้ว' ได้ (ถูกล็อกเพื่อการตรวจสอบย้อนหลัง)")
        if before["status"] == STATUS_CANCELLED:
            raise ValueError("ไม่สามารถแก้ไขรายการที่ 'ยกเลิก' แล้วได้")

        merged = {
            "expense_type": before["expense_type"],
            "grade_level": before["grade_level"],
            "semester": before["semester"],
            "installment": before.get("installment", "1"),
            "full_name": updates.get("full_name", before["full_name"]),
            "citizen_id": updates.get("citizen_id", before["citizen_id"]),
            "amount": updates["amount"] if "amount" in updates else (before["amount"] / 100.0),
            "paid_date": updates.get("paid_date", before["paid_date"]),
            "teacher_name": updates.get("teacher_name", before.get("teacher_name", "")),
            "note": updates.get("note", before.get("note", "")),
            "status": before["status"],
        }
        validated = validate_payment_record(merged, allow_zero_amount=False)

        # ตรวจรายการซ้ำกับรายการอื่น
        dup = conn.execute(
            """
            SELECT * FROM student_payments
            WHERE expense_type = ? AND semester = ? AND installment = ?
              AND student_key = ? AND status != 'cancelled' AND payment_id != ?
            LIMIT 1
            """,
            (
                validated["expense_type"],
                validated["semester"],
                validated["installment"],
                validated["student_key"],
                int(payment_id),
            ),
        ).fetchone()
        if dup:
            raise DuplicatePaymentError(
                f"ข้อมูลที่แก้ไขซ้ำกับรายการเดิมของ '{validated['full_name']}'",
                existing_record=dict(dup),
            )

        now = _now_iso()
        conn.execute(
            """
            UPDATE student_payments
            SET citizen_id = ?, student_key = ?, full_name = ?,
                amount = ?, paid_date = ?, teacher_name = ?, note = ?, updated_at = ?
            WHERE payment_id = ?
            """,
            (
                validated["citizen_id"],
                validated["student_key"],
                validated["full_name"],
                validated["amount_satang"],
                validated["paid_date"],
                validated["teacher_name"],
                validated["note"],
                now,
                int(payment_id),
            ),
        )
        _write_audit(conn, "UPDATE_PAYMENT", "student_payments", int(payment_id), operator, before, validated)
        conn.commit()
        return before
    finally:
        conn.close()


def bulk_update_payments(
    db_path: str,
    payment_ids: Iterable[int],
    amount: Optional[Any] = None,
    paid_date: Optional[str] = None,
    note: Optional[str] = None,
    operator: str = "",
) -> list[dict[str, Any]]:
    """
    แก้ไขหลายแถวพร้อมกัน (เฉพาะรายการที่ยังไม่รับเงินและยังไม่ยกเลิก)
    คืนค่ารายการ before snapshots เพื่อรองรับการ Undo ย้อนกลับการแก้ไขร่าง
    """
    ids = [int(pid) for pid in payment_ids]
    if not ids:
        return []

    parsed_satang = parse_money_to_satang(amount, allow_zero=False) if amount is not None and str(amount).strip() != "" else None
    parsed_date = validate_paid_date(paid_date) if paid_date is not None else None

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    snapshots: list[dict[str, Any]] = []
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        now = _now_iso()
        for pid in ids:
            row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (pid,)).fetchone()
            if not row:
                continue
            before = dict(row)
            _assert_scope_not_locked(conn, before["expense_type"], before["semester"], before["grade_level"])
            if before["status"] in (STATUS_PAID, STATUS_CANCELLED):
                continue

            new_amt = parsed_satang if parsed_satang is not None else before["amount"]
            new_date = parsed_date if parsed_date is not None else before["paid_date"]
            new_note = note.strip() if note is not None else before["note"]

            conn.execute(
                "UPDATE student_payments SET amount = ?, paid_date = ?, note = ?, updated_at = ? WHERE payment_id = ?",
                (new_amt, new_date, new_note, now, pid),
            )
            after = dict(before)
            after.update({"amount": new_amt, "paid_date": new_date, "note": new_note})
            _write_audit(conn, "BULK_UPDATE_PAYMENT", "student_payments", pid, operator, before, after)
            snapshots.append(before)
        conn.commit()
        return snapshots
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def restore_draft_snapshots(db_path: str, snapshots: list[dict[str, Any]], operator: str = "") -> int:
    """ย้อนกลับการแก้ไขหรือการลบฉบับร่างจาก snapshot เดิม (Undo — Task 15)"""
    if not snapshots:
        return 0
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        restored = 0
        now = _now_iso()
        for snap in snapshots:
            pid = int(snap["payment_id"])
            row = conn.execute("SELECT * FROM student_payments WHERE payment_id = ?", (pid,)).fetchone()
            if row:
                if row["status"] in (STATUS_PAID, STATUS_CANCELLED):
                    continue
                conn.execute(
                    """
                    UPDATE student_payments
                    SET citizen_id = ?, student_key = ?, full_name = ?, amount = ?,
                        paid_date = ?, teacher_name = ?, note = ?, status = ?, updated_at = ?
                    WHERE payment_id = ?
                    """,
                    (
                        snap.get("citizen_id", ""),
                        snap.get("student_key", ""),
                        snap.get("full_name", ""),
                        int(snap.get("amount", 0)),
                        snap.get("paid_date", ""),
                        snap.get("teacher_name", ""),
                        snap.get("note", ""),
                        snap.get("status", STATUS_DRAFT),
                        now,
                        pid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO student_payments (
                        payment_id, expense_type, citizen_id, student_key, full_name,
                        grade_level, semester, installment, amount, paid_date,
                        teacher_name, note, status, needs_review, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        pid,
                        snap.get("expense_type", ""),
                        snap.get("citizen_id", ""),
                        snap.get("student_key", ""),
                        snap.get("full_name", ""),
                        snap.get("grade_level", ""),
                        snap.get("semester", ""),
                        snap.get("installment", "1"),
                        int(snap.get("amount", 0)),
                        snap.get("paid_date", ""),
                        snap.get("teacher_name", ""),
                        snap.get("note", ""),
                        snap.get("status", STATUS_DRAFT),
                        now,
                    ),
                )
            _write_audit(conn, "UNDO_DRAFT", "student_payments", pid, operator, None, snap)
            restored += 1
        conn.commit()
        return restored
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_dashboard_summary(db_path: str, semester: Optional[str] = None) -> dict[str, Any]:
    """
    รวบรวมข้อมูลภาพรวมทั้งหมดสำหรับ Dashboard (Task 13):
    โรงเรียน, ปีการศึกษา, ภาคเรียน, จำนวนนักเรียน, ผู้มีสิทธิ, รับแล้ว, ค้างรับ,
    ยอดจ่ายจริงแยก 4 ประเภท, ข้อมูลไม่ครบ, และเวลาสำรองล่าสุด
    """
    from database.backup_manager import get_last_backup_info

    school = get_school_info(db_path) or {}
    year = school.get("academic_year") or "2569"
    sem_filter = (semester or "").strip()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)

        # 1. ทะเบียนนักเรียนกลาง
        st_rows = conn.execute("SELECT student_id, citizen_id, grade_level, is_poor FROM students").fetchall()
        total_students = len(st_rows)
        poor_students = sum(1 for r in st_rows if r["is_poor"])
        students_missing_cid = sum(1 for r in st_rows if not (r["citizen_id"] or "").strip())
        grades_with_students = {r["grade_level"] for r in st_rows if r["grade_level"]}

        # 2. ครูประจำชั้นที่ยังไม่ได้กรอก (เฉพาะชั้นที่มีนักเรียน)
        t_map = {r[0]: (r[1] or "").strip() for r in conn.execute("SELECT grade_level, teacher_name FROM homeroom_teachers").fetchall()}
        missing_teachers_grades = [g for g in GRADE_LEVELS if g in grades_with_students and not t_map.get(g)]

        # 3. ข้อมูลรายการจ่ายเงินตามภาคเรียนที่เลือก (ไม่นับรายการยกเลิกในยอดผู้มีสิทธิ)
        params: list[Any] = []
        where_sem = ""
        if sem_filter and sem_filter != "ทั้งหมด":
            where_sem = "WHERE semester = ?"
            params.append(sem_filter)

        pay_rows = conn.execute(
            f"SELECT expense_type, grade_level, semester, citizen_id, amount, status, needs_review FROM student_payments {where_sem}",
            params,
        ).fetchall()

        eligible_count = 0
        eligible_satang = 0
        paid_count = 0
        paid_satang = 0
        pending_count = 0
        pending_satang = 0
        cancelled_count = 0
        needs_review_count = 0
        pay_missing_cid = 0

        by_expense: dict[str, dict[str, int]] = {
            pt: {
                "eligible_count": 0,
                "eligible_satang": 0,
                "paid_count": 0,
                "paid_satang": 0,
                "pending_count": 0,
                "pending_satang": 0,
            }
            for pt in PAYMENT_TYPES
        }

        for r in pay_rows:
            st = r["status"] or STATUS_DRAFT
            amt = int(r["amount"] or 0)
            exp = r["expense_type"]
            if exp not in by_expense:
                by_expense[exp] = {
                    "eligible_count": 0,
                    "eligible_satang": 0,
                    "paid_count": 0,
                    "paid_satang": 0,
                    "pending_count": 0,
                    "pending_satang": 0,
                }

            if st == STATUS_CANCELLED:
                cancelled_count += 1
                continue

            eligible_count += 1
            eligible_satang += amt
            by_expense[exp]["eligible_count"] += 1
            by_expense[exp]["eligible_satang"] += amt

            if r["needs_review"]:
                needs_review_count += 1
            if not (r["citizen_id"] or "").strip():
                pay_missing_cid += 1

            if st == STATUS_PAID:
                paid_count += 1
                paid_satang += amt
                by_expense[exp]["paid_count"] += 1
                by_expense[exp]["paid_satang"] += amt
            else:
                pending_count += 1
                pending_satang += amt
                by_expense[exp]["pending_count"] += 1
                by_expense[exp]["pending_satang"] += amt

        # 4. รายการข้อมูลไม่ครบ (Incomplete Data Alerts)
        incomplete_items: list[str] = []
        if not (school.get("director_name") or "").strip():
            incomplete_items.append("ยังไม่ได้ระบุชื่อผู้อำนวยการโรงเรียน")
        if not (school.get("finance_officer") or "").strip():
            incomplete_items.append("ยังไม่ได้ระบุชื่อเจ้าหน้าที่การเงิน")
        if not (school.get("affiliation") or "").strip():
            incomplete_items.append("ยังไม่ได้ระบุสังกัด / เขตพื้นที่การศึกษา")
        if total_students == 0:
            incomplete_items.append("ยังไม่ได้นำเข้าทะเบียนนักเรียนกลาง (ไปที่เมนู ข้อมูลพื้นฐาน)")
        if students_missing_cid > 0:
            incomplete_items.append(f"ทะเบียนนักเรียนกลางไม่มีเลขประจำตัว {students_missing_cid} คน")
        if pay_missing_cid > 0:
            incomplete_items.append(f"รายการจ่ายเงินไม่มีเลขประจำตัว {pay_missing_cid} รายการ")
        if missing_teachers_grades:
            incomplete_items.append(f"ยังไม่ได้กำหนดครูประจำชั้น: {', '.join(missing_teachers_grades)}")
        if needs_review_count > 0:
            incomplete_items.append(f"มีข้อมูลเก่ารอตรวจสอบสถานะ {needs_review_count} รายการ")

        backup_info = get_last_backup_info(db_path)

        return {
            "school_info": school,
            "academic_year": year,
            "semester": sem_filter or "ทั้งหมด",
            "total_students": total_students,
            "poor_students": poor_students,
            "eligible_count": eligible_count,
            "eligible_satang": eligible_satang,
            "paid_count": paid_count,
            "paid_satang": paid_satang,
            "pending_count": pending_count,
            "pending_satang": pending_satang,
            "cancelled_count": cancelled_count,
            "by_expense": by_expense,
            "incomplete_items": incomplete_items,
            "last_backup_at": backup_info.get("last_backup_at") or "",
            "last_backup_reason": backup_info.get("last_backup_reason") or "",
        }
    finally:
        conn.close()


# ==========================================================
# 6. ระยะที่ 3 — อัตราเงิน (Task 16), ตรวจวงเงิน (Task 17), รายงานทั้งโรงเรียน (Task 18), ชุดเอกสาร (Task 19)
# ==========================================================
def _assert_scope_not_locked(
    conn: sqlite3.Connection,
    expense_type: str,
    semester: str,
    grade_level: Optional[str] = None,
) -> None:
    """ป้องกันการแก้ไข/ลบรายการที่อยู่ในชุดเอกสารซึ่งถูกล็อกฉบับสมบูรณ์แล้ว (Task 19)"""
    rows = conn.execute(
        """
        SELECT doc_number, grade_scope FROM document_batches
        WHERE status = 'locked' AND expense_type = ? AND semester = ?
        """,
        (expense_type.strip(), str(semester).strip()),
    ).fetchall()
    for r in rows:
        doc_no, g_scope = r[0], r[1]
        if g_scope in ("", "ทุกชั้น", "ทั้งหมด") or not grade_level or g_scope == grade_level.strip():
            raise ValueError(
                f"ไม่สามารถแก้ไขหรือลบได้ เนื่องจากชุดเอกสารเลขที่ '{doc_no}' "
                f"({expense_type} / {semester} / {g_scope}) ถูกล็อกฉบับสมบูรณ์แล้ว"
            )


def save_payment_rates(
    db_path: str,
    academic_year: str,
    semester: str,
    expense_type: str,
    rates_by_grade: dict[str, Any],
    reference_doc: str = "",
    operator: str = "",
) -> int:
    """
    ตั้งอัตราเงินแยกตามปี ภาคเรียน ประเภทเงิน และระดับชั้น (Task 16)
    คงยอดรายการจ่ายเงินเดิมที่บันทึกไปแล้วไว้ไม่เปลี่ยนแปลง
    """
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        now = _now_iso()
        saved = 0
        for grade, raw_amt in rates_by_grade.items():
            if grade not in GRADE_LEVELS:
                continue
            satang = parse_money_to_satang(raw_amt, allow_zero=True)
            conn.execute(
                """
                INSERT INTO payment_rates (
                    academic_year, semester, expense_type, grade_level,
                    rate_satang, reference_doc, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(academic_year, semester, expense_type, grade_level)
                DO UPDATE SET
                    rate_satang = excluded.rate_satang,
                    reference_doc = excluded.reference_doc,
                    updated_at = excluded.updated_at
                """,
                (
                    str(academic_year).strip(),
                    str(semester).strip(),
                    expense_type.strip(),
                    grade.strip(),
                    satang,
                    (reference_doc or "").strip(),
                    now,
                ),
            )
            saved += 1
        _write_audit(
            conn,
            "SAVE_PAYMENT_RATES",
            "payment_rates",
            None,
            operator,
            None,
            {"year": academic_year, "semester": semester, "expense_type": expense_type, "reference_doc": reference_doc},
        )
        conn.commit()
        return saved
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_payment_rates(
    db_path: str,
    academic_year: str,
    semester: str,
    expense_type: str,
) -> dict[str, dict[str, Any]]:
    """ดึงอัตราเงินทุกชั้นในรูปแบบ {grade_level: {'rate_satang': int, 'reference_doc': str}}"""
    if not db_path or not os.path.exists(db_path):
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        rows = conn.execute(
            """
            SELECT grade_level, rate_satang, reference_doc, updated_at
            FROM payment_rates
            WHERE academic_year = ? AND semester = ? AND expense_type = ?
            """,
            (str(academic_year).strip(), str(semester).strip(), expense_type.strip()),
        ).fetchall()
        return {r["grade_level"]: dict(r) for r in rows}
    finally:
        conn.close()


def get_rate_for_grade(
    db_path: str,
    academic_year: str,
    semester: str,
    expense_type: str,
    grade_level: str,
) -> Optional[int]:
    """คืนค่าอัตราเงิน (สตางค์) สำหรับชั้นที่ระบุ หรือ None หากยังไม่ได้ตั้งค่า (หรือตั้งเป็น 0)"""
    rates = get_payment_rates(db_path, academic_year, semester, expense_type)
    entry = rates.get(grade_level.strip())
    if entry and int(entry.get("rate_satang", 0)) > 0:
        return int(entry["rate_satang"])
    return None


def save_budget_allocation(
    db_path: str,
    academic_year: str,
    semester: str,
    expense_type: str,
    allocated_baht: Any,
    eligible_quota: int = 0,
    reference_doc: str = "",
    operator: str = "",
) -> None:
    """บันทึกวงเงินจัดสรรและจำนวนผู้มีสิทธิแยกตามปี ภาคเรียน และประเภทเงิน (Task 17)"""
    allocated_satang = parse_money_to_satang(allocated_baht, allow_zero=True)
    quota = max(0, int(eligible_quota or 0))
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        now = _now_iso()
        conn.execute(
            """
            INSERT INTO budget_allocations (
                academic_year, semester, expense_type,
                allocated_satang, eligible_quota, reference_doc, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(academic_year, semester, expense_type)
            DO UPDATE SET
                allocated_satang = excluded.allocated_satang,
                eligible_quota = excluded.eligible_quota,
                reference_doc = excluded.reference_doc,
                updated_at = excluded.updated_at
            """,
            (
                str(academic_year).strip(),
                str(semester).strip(),
                expense_type.strip(),
                allocated_satang,
                quota,
                (reference_doc or "").strip(),
                now,
            ),
        )
        _write_audit(
            conn,
            "SAVE_BUDGET",
            "budget_allocations",
            None,
            operator,
            None,
            {
                "semester": semester,
                "expense_type": expense_type,
                "allocated_satang": allocated_satang,
                "eligible_quota": quota,
            },
        )
        conn.commit()
    finally:
        conn.close()


def get_budget_check_summary(
    db_path: str,
    academic_year: str,
    semester: str,
) -> dict[str, Any]:
    """
    ตรวจวงเงินครบทั้ง 4 ประเภทเงิน (Task 17):
    - ยอดจัดสรร, ยอดตามรายชื่อ, จ่ายจริง, รอจ่าย, คงเหลือปัจจุบัน (จัดสรร-จ่ายจริง), คงเหลือหลังจ่ายครบ (จัดสรร-ตามรายชื่อ)
    - แจ้งเตือน: เกินวงเงิน, เกินจำนวนผู้มีสิทธิ, และรายการที่ผิดอัตราที่ตั้งไว้
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        alloc_rows = conn.execute(
            "SELECT * FROM budget_allocations WHERE academic_year = ? AND semester = ?",
            (str(academic_year).strip(), str(semester).strip()),
        ).fetchall()
        alloc_map = {r["expense_type"]: dict(r) for r in alloc_rows}

        rate_rows = conn.execute(
            "SELECT expense_type, grade_level, rate_satang FROM payment_rates WHERE academic_year = ? AND semester = ? AND rate_satang > 0",
            (str(academic_year).strip(), str(semester).strip()),
        ).fetchall()
        rate_map = {(r["expense_type"], r["grade_level"]): int(r["rate_satang"]) for r in rate_rows}

        pay_rows = conn.execute(
            """
            SELECT payment_id, expense_type, grade_level, full_name, amount, status
            FROM student_payments
            WHERE semester = ? AND status != 'cancelled'
            """,
            (str(semester).strip(),),
        ).fetchall()

        by_type: dict[str, dict[str, Any]] = {}
        warnings: list[str] = []

        for pt in PAYMENT_TYPES:
            al = alloc_map.get(pt, {})
            by_type[pt] = {
                "expense_type": pt,
                "allocated_satang": int(al.get("allocated_satang", 0) or 0),
                "eligible_quota": int(al.get("eligible_quota", 0) or 0),
                "reference_doc": al.get("reference_doc", ""),
                "listed_count": 0,
                "listed_satang": 0,
                "paid_count": 0,
                "paid_satang": 0,
                "pending_count": 0,
                "pending_satang": 0,
                "rate_mismatch_count": 0,
                "rate_mismatches": [],
            }

        for r in pay_rows:
            pt = r["expense_type"]
            if pt not in by_type:
                continue
            item = by_type[pt]
            amt = int(r["amount"] or 0)
            item["listed_count"] += 1
            item["listed_satang"] += amt
            if r["status"] == STATUS_PAID:
                item["paid_count"] += 1
                item["paid_satang"] += amt
            else:
                item["pending_count"] += 1
                item["pending_satang"] += amt

            expected_rate = rate_map.get((pt, r["grade_level"]))
            if expected_rate is not None and amt != expected_rate:
                item["rate_mismatch_count"] += 1
                item["rate_mismatches"].append(
                    {
                        "payment_id": r["payment_id"],
                        "full_name": r["full_name"],
                        "grade_level": r["grade_level"],
                        "actual_satang": amt,
                        "expected_satang": expected_rate,
                    }
                )

        rows_out = []
        for pt in PAYMENT_TYPES:
            it = by_type[pt]
            it["remaining_now_satang"] = it["allocated_satang"] - it["paid_satang"]
            it["remaining_after_all_satang"] = it["allocated_satang"] - it["listed_satang"]

            if it["allocated_satang"] > 0 and it["listed_satang"] > it["allocated_satang"]:
                over = (it["listed_satang"] - it["allocated_satang"]) / 100.0
                warnings.append(f"[เกินวงเงิน] {pt}: ยอดตามรายชื่อเกินวงเงินจัดสรร {over:,.2f} บาท")
            if it["eligible_quota"] > 0 and it["listed_count"] > it["eligible_quota"]:
                warnings.append(
                    f"[เกินจำนวนผู้มีสิทธิ] {pt}: มีรายชื่อ {it['listed_count']} คน (โควตาที่จัดสรร {it['eligible_quota']} คน)"
                )
            if it["rate_mismatch_count"] > 0:
                warnings.append(
                    f"[ผิดอัตรา] {pt}: พบรายการที่ยอดเงินไม่ตรงอัตราที่กำหนดจำนวน {it['rate_mismatch_count']} รายการ"
                )
            rows_out.append(it)

        return {"semester": semester, "rows": rows_out, "warnings": warnings}
    finally:
        conn.close()


def get_school_report(
    db_path: str,
    semester: Optional[str] = None,
    expense_type: Optional[str] = None,
) -> dict[str, Any]:
    """
    รายงานสรุปทั้งโรงเรียน แยกรายชั้น ภาคเรียน และปีการศึกษา (Task 18)
    ไม่นับรายการที่ยกเลิก ยอดรวมตรงกับ Dashboard 100%
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        clauses = ["status != 'cancelled'"]
        params: list[Any] = []
        if semester and semester not in ("", "ทั้งหมด", "รายปีการศึกษา"):
            clauses.append("semester = ?")
            params.append(semester.strip())
        if expense_type and expense_type not in ("", "ทั้งหมด"):
            clauses.append("expense_type = ?")
            params.append(expense_type.strip())

        rows = conn.execute(
            f"SELECT grade_level, semester, expense_type, amount, status FROM student_payments WHERE {' AND '.join(clauses)}",
            params,
        ).fetchall()

        by_grade: dict[str, dict[str, int]] = {
            g: {
                "eligible_count": 0,
                "eligible_satang": 0,
                "paid_count": 0,
                "paid_satang": 0,
                "pending_count": 0,
                "pending_satang": 0,
            }
            for g in GRADE_LEVELS
        }

        totals = {
            "eligible_count": 0,
            "eligible_satang": 0,
            "paid_count": 0,
            "paid_satang": 0,
            "pending_count": 0,
            "pending_satang": 0,
        }

        for r in rows:
            g = r["grade_level"]
            if g not in by_grade:
                by_grade[g] = {
                    "eligible_count": 0,
                    "eligible_satang": 0,
                    "paid_count": 0,
                    "paid_satang": 0,
                    "pending_count": 0,
                    "pending_satang": 0,
                }
            amt = int(r["amount"] or 0)
            by_grade[g]["eligible_count"] += 1
            by_grade[g]["eligible_satang"] += amt
            totals["eligible_count"] += 1
            totals["eligible_satang"] += amt

            if r["status"] == STATUS_PAID:
                by_grade[g]["paid_count"] += 1
                by_grade[g]["paid_satang"] += amt
                totals["paid_count"] += 1
                totals["paid_satang"] += amt
            else:
                by_grade[g]["pending_count"] += 1
                by_grade[g]["pending_satang"] += amt
                totals["pending_count"] += 1
                totals["pending_satang"] += amt

        grade_list = [{"grade_level": g, **by_grade[g]} for g in GRADE_LEVELS]
        return {
            "semester": semester or "ทั้งหมด",
            "expense_type": expense_type or "ทั้งหมด",
            "by_grade": grade_list,
            "totals": totals,
        }
    finally:
        conn.close()


def get_unpaid_students_for_report(
    db_path: str,
    semester: Optional[str] = None,
    expense_type: Optional[str] = None,
    grade_level: Optional[str] = None,
) -> list[dict[str, Any]]:
    """ดึงรายชื่อนักเรียนค้างรับ (draft/pending ไม่รวมยกเลิก) เพื่อเปิดดูจากหน้าสรุปรายงาน (Task 18)"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        clauses = ["status NOT IN ('paid', 'cancelled')"]
        params: list[Any] = []
        if semester and semester not in ("", "ทั้งหมด", "รายปีการศึกษา"):
            clauses.append("semester = ?")
            params.append(semester.strip())
        if expense_type and expense_type not in ("", "ทั้งหมด"):
            clauses.append("expense_type = ?")
            params.append(expense_type.strip())
        if grade_level and grade_level not in ("", "ทั้งหมด", "รวมทั้งโรงเรียน"):
            clauses.append("grade_level = ?")
            params.append(grade_level.strip())

        rows = conn.execute(
            f"""
            SELECT payment_id, expense_type, grade_level, semester, full_name,
                   citizen_id, amount, status, paid_date, note
            FROM student_payments
            WHERE {' AND '.join(clauses)}
            ORDER BY grade_level ASC, payment_id ASC
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def generate_next_doc_number(db_path: str, academic_year: str) -> str:
    """สร้างเลขที่ชุดเอกสารอัตโนมัติ เช่น กง.001/2569 (Task 19)"""
    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        count = conn.execute(
            "SELECT COUNT(*) FROM document_batches WHERE academic_year = ?",
            (str(academic_year).strip(),),
        ).fetchone()[0]
        seq = int(count) + 1
        while True:
            candidate = f"กง.{seq:03d}/{str(academic_year).strip()}"
            exists = conn.execute(
                "SELECT 1 FROM document_batches WHERE doc_number = ?", (candidate,)
            ).fetchone()
            if not exists:
                return candidate
            seq += 1
    finally:
        conn.close()


def create_document_batch(
    db_path: str,
    doc_number: str,
    academic_year: str,
    semester: str,
    expense_type: str,
    grade_scope: str,
    record_count: int,
    total_satang: int,
    output_path: str = "",
    lock_immediately: bool = False,
    operator: str = "",
) -> int:
    """ออกเลขที่ชุดเอกสารและบันทึกประวัติ (สามารถล็อกฉบับสมบูรณ์ทันทีหรือล็อกภายหลังได้ — Task 19)"""
    clean_doc = (doc_number or "").strip()
    if not clean_doc:
        raise ValueError("กรุณาระบุเลขที่ชุดเอกสาร")

    conn = sqlite3.connect(db_path)
    try:
        _ensure_tables(conn)
        now = _now_iso()
        status = "locked" if lock_immediately else "draft"
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO document_batches (
                    doc_number, academic_year, semester, expense_type, grade_scope,
                    record_count, total_satang, status, output_path, locked_at, locked_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_doc,
                    str(academic_year).strip(),
                    str(semester).strip(),
                    expense_type.strip(),
                    (grade_scope or "ทุกชั้น").strip(),
                    int(record_count),
                    int(total_satang),
                    status,
                    output_path,
                    now if lock_immediately else "",
                    (operator or "ผู้ใช้งานระบบ") if lock_immediately else "",
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"เลขที่เอกสาร '{clean_doc}' ถูกใช้งานไปแล้ว กรุณาใช้เลขที่อื่น") from exc

        bid = int(cursor.lastrowid)
        _write_audit(
            conn,
            "CREATE_DOC_BATCH",
            "document_batches",
            bid,
            operator,
            None,
            {"doc_number": clean_doc, "status": status, "record_count": record_count, "total_satang": total_satang},
        )
        conn.commit()
        return bid
    finally:
        conn.close()


def lock_document_batch(db_path: str, batch_id: int, operator: str = "") -> None:
    """ล็อกชุดเอกสารเป็นฉบับสมบูรณ์ ป้องกันการแก้ไข/ลบรายการในชุดนั้น (Task 19)"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM document_batches WHERE batch_id = ?", (int(batch_id),)).fetchone()
        if not row:
            raise ValueError("ไม่พบชุดเอกสารที่ต้องการล็อก")
        before = dict(row)
        if before["status"] == "locked":
            return
        now = _now_iso()
        conn.execute(
            "UPDATE document_batches SET status = 'locked', locked_at = ?, locked_by = ? WHERE batch_id = ?",
            (now, (operator or "ผู้ใช้งานระบบ").strip(), int(batch_id)),
        )
        _write_audit(conn, "LOCK_DOC_BATCH", "document_batches", int(batch_id), operator, before, {"status": "locked", "locked_at": now})
        conn.commit()
    finally:
        conn.close()


def get_document_batches(db_path: str, limit: int = 100) -> list[dict[str, Any]]:
    if not db_path or not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM document_batches ORDER BY batch_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
