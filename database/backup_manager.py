from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from typing import Any, Optional


def _ensure_settings_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT DEFAULT ''
        )
    """)


def get_setting(db_path: str, key: str, default: str = "") -> str:
    if not db_path or not os.path.exists(db_path):
        return default
    conn = sqlite3.connect(db_path)
    try:
        _ensure_settings_table(conn)
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row and row[0] is not None else default
    finally:
        conn.close()


def set_setting(db_path: str, key: str, value: str) -> None:
    if not db_path or not os.path.exists(db_path):
        return
    conn = sqlite3.connect(db_path)
    try:
        _ensure_settings_table(conn)
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
            (key, str(value or "")),
        )
        conn.commit()
    finally:
        conn.close()


def get_backup_dir(db_path: str) -> str:
    """คืนค่าโฟลเดอร์ปลายทางสำรองข้อมูล (หากยังไม่ได้ตั้ง ใช้โฟลเดอร์ backups ข้างไฟล์ .db)"""
    saved = get_setting(db_path, "backup_dir", "").strip()
    if saved:
        return saved
    db_folder = os.path.dirname(os.path.abspath(db_path))
    return os.path.join(db_folder, "backups")


def set_backup_dir(db_path: str, folder_path: str) -> None:
    set_setting(db_path, "backup_dir", os.path.abspath(folder_path))


def get_last_backup_info(db_path: str) -> dict[str, str]:
    """ดึงข้อมูลเวลาและตำแหน่งสำรองข้อมูลสำเร็จล่าสุด"""
    return {
        "last_backup_at": get_setting(db_path, "last_backup_at", ""),
        "last_backup_path": get_setting(db_path, "last_backup_path", ""),
        "last_backup_reason": get_setting(db_path, "last_backup_reason", ""),
        "backup_dir": get_backup_dir(db_path) if db_path and os.path.exists(db_path) else "",
    }


def _collect_db_metrics(db_path: str) -> dict[str, Any]:
    """สรุปจำนวนรายการและยอดเงินรวมของไฟล์ฐานข้อมูลเพื่อใช้เทียบตรวจความถูกต้องหลังสำรอง/กู้คืน"""
    conn = sqlite3.connect(db_path)
    try:
        tables = {
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        school_name = ""
        if "school_info" in tables:
            row = conn.execute("SELECT school_name FROM school_info WHERE id = 1").fetchone()
            school_name = row[0] if row else ""

        students_count = 0
        if "students" in tables:
            students_count = int(conn.execute("SELECT COUNT(*) FROM students").fetchone()[0])

        payments_count = 0
        total_amount_satang = 0
        if "student_payments" in tables:
            row = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM student_payments"
            ).fetchone()
            payments_count = int(row[0] or 0)
            total_amount_satang = int(row[1] or 0)

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        return {
            "school_name": school_name,
            "students_count": students_count,
            "payments_count": payments_count,
            "total_amount_satang": total_amount_satang,
            "integrity": integrity,
        }
    finally:
        conn.close()


def backup_database(
    src_db_path: str,
    dest_path: Optional[str] = None,
    reason: str = "manual",
    backup_dir: Optional[str] = None,
) -> dict[str, Any]:
    """
    สำรองฐานข้อมูลด้วย SQLite Online Backup API (conn.backup)
    บันทึกเวลาสำรองสำเร็จล่าสุดลง app_settings และคืนค่าผลลัพธ์พร้อม metrics
    """
    if not src_db_path or not os.path.exists(src_db_path):
        raise FileNotFoundError(f"ไม่พบไฟล์ฐานข้อมูลต้นทาง: {src_db_path}")

    now = datetime.now()
    timestamp_file = now.strftime("%Y%m%d_%H%M%S")
    timestamp_display = now.strftime("%d/%m/%Y %H:%M:%S")

    if not dest_path:
        target_dir = backup_dir or get_backup_dir(src_db_path)
        os.makedirs(target_dir, exist_ok=True)
        base_name = os.path.splitext(os.path.basename(src_db_path))[0]
        safe_reason = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in reason)
        dest_path = os.path.join(target_dir, f"{base_name}_{safe_reason}_{timestamp_file}.db")
    else:
        parent = os.path.dirname(os.path.abspath(dest_path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    # ป้องกันการสำรองทับไฟล์ต้นทางตัวเอง
    if os.path.abspath(dest_path) == os.path.abspath(src_db_path):
        raise ValueError("ปลายทางสำรองข้อมูลต้องไม่ใช่ไฟล์ฐานข้อมูลเดียวกับต้นทาง")

    src_conn = sqlite3.connect(src_db_path)
    dst_conn = sqlite3.connect(dest_path)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    # ตรวจความถูกต้องของไฟล์สำรองและบันทึกเวลาล่าสุด
    metrics = _collect_db_metrics(dest_path)
    if metrics["integrity"] != "ok":
        raise RuntimeError(f"ไฟล์สำรองไม่ผ่านการตรวจความสมบูรณ์: {metrics['integrity']}")

    set_setting(src_db_path, "last_backup_at", timestamp_display)
    set_setting(src_db_path, "last_backup_path", os.path.abspath(dest_path))
    set_setting(src_db_path, "last_backup_reason", reason)

    return {
        "backup_path": os.path.abspath(dest_path),
        "timestamp": timestamp_display,
        "reason": reason,
        "metrics": metrics,
    }


def auto_backup(src_db_path: Optional[str], reason: str) -> Optional[dict[str, Any]]:
    """สำรองอัตโนมัติ (ก่อนนำเข้า, ก่อนแทนที่ข้อมูล, หรือก่อนปิดโปรแกรม)"""
    if not src_db_path or not os.path.exists(src_db_path):
        return None
    return backup_database(src_db_path, reason=reason)


def restore_database_to_new_file(backup_path: str, target_new_db_path: str) -> dict[str, Any]:
    """
    กู้คืนฐานข้อมูลจากไฟล์สำรองลงไฟล์ใหม่ด้วย SQLite Backup API
    พร้อมเปรียบเทียบจำนวนนักเรียน จำนวนรายการจ่ายเงิน และยอดเงินรวมเพื่อยืนยันความครบถ้วน
    """
    if not backup_path or not os.path.exists(backup_path):
        raise FileNotFoundError(f"ไม่พบไฟล์สำรอง: {backup_path}")

    if os.path.abspath(backup_path) == os.path.abspath(target_new_db_path):
        raise ValueError("ไฟล์ปลายทางที่กู้คืนต้องเป็นไฟล์ใหม่ ไม่ซ้ำกับไฟล์สำรอง")

    parent = os.path.dirname(os.path.abspath(target_new_db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    src_metrics = _collect_db_metrics(backup_path)
    if src_metrics["integrity"] != "ok":
        raise ValueError(f"ไฟล์สำรองเสียหาย ไม่สามารถกู้คืนได้ ({src_metrics['integrity']})")

    src_conn = sqlite3.connect(backup_path)
    dst_conn = sqlite3.connect(target_new_db_path)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    dst_metrics = _collect_db_metrics(target_new_db_path)
    matched = (
        dst_metrics["integrity"] == "ok"
        and src_metrics["students_count"] == dst_metrics["students_count"]
        and src_metrics["payments_count"] == dst_metrics["payments_count"]
        and src_metrics["total_amount_satang"] == dst_metrics["total_amount_satang"]
    )
    if not matched:
        raise RuntimeError("ข้อมูลหลังกู้คืนไม่ตรงกับไฟล์สำรอง กรุณาตรวจสอบไฟล์ปลายทาง")

    return {
        "restored_path": os.path.abspath(target_new_db_path),
        "source_metrics": src_metrics,
        "restored_metrics": dst_metrics,
        "verified": matched,
    }
