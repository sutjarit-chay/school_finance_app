from __future__ import annotations

import json
import os
from typing import Any

_PREFS_DIR = os.path.join(os.path.expanduser("~"), ".school_finance_app")
_PREFS_FILE = os.path.join(_PREFS_DIR, "prefs.json")


def _load_prefs() -> dict[str, Any]:
    if not os.path.exists(_PREFS_FILE):
        return {}
    try:
        with open(_PREFS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_prefs(data: dict[str, Any]) -> None:
    try:
        os.makedirs(_PREFS_DIR, exist_ok=True)
        with open(_PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def get_recent_databases() -> list[str]:
    """คืนรายการพาธไฟล์ฐานข้อมูล .db ที่เปิดล่าสุด (กรองเฉพาะไฟล์ที่ยังมีอยู่จริง)"""
    prefs = _load_prefs()
    paths = prefs.get("recent_dbs", [])
    if not isinstance(paths, list):
        return []
    return [p for p in paths if isinstance(p, str) and os.path.exists(p)]


def get_last_database() -> str:
    recents = get_recent_databases()
    return recents[0] if recents else ""


def add_recent_database(db_path: str) -> None:
    if not db_path:
        return
    abs_p = os.path.abspath(db_path)
    prefs = _load_prefs()
    recents = [p for p in get_recent_databases() if os.path.abspath(p) != abs_p]
    recents.insert(0, abs_p)
    prefs["recent_dbs"] = recents[:5]
    _save_prefs(prefs)


def get_mask_id_pref() -> bool:
    return bool(_load_prefs().get("mask_citizen_id", False))


def set_mask_id_pref(enabled: bool) -> None:
    prefs = _load_prefs()
    prefs["mask_citizen_id"] = bool(enabled)
    _save_prefs(prefs)
