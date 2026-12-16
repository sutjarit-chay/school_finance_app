from __future__ import annotations

import calendar
from datetime import date
from typing import Callable, Optional

import customtkinter as ctk

from utils.thai_format import to_arabic_num, to_thai_num
from utils.ui_theme import COLORS, font

THAI_MONTHS_FULL = [
    "",
    "มกราคม",
    "กุมภาพันธ์",
    "มีนาคม",
    "เมษายน",
    "พฤษภาคม",
    "มิถุนายน",
    "กรกฎาคม",
    "สิงหาคม",
    "กันยายน",
    "ตุลาคม",
    "พฤศจิกายน",
    "ธันวาคม",
]

THAI_MONTHS_SHORT = [
    "",
    "ม.ค.",
    "ก.พ.",
    "มี.ค.",
    "เม.ย.",
    "พ.ค.",
    "มิ.ย.",
    "ก.ค.",
    "ส.ค.",
    "ก.ย.",
    "ต.ค.",
    "พ.ย.",
    "ธ.ค.",
]

THAI_WEEKDAYS = ["อา", "จ", "อ", "พ", "พฤ", "ศ", "ส"]


def format_thai_short_date(d: date) -> str:
    """แปลงวันที่เป็นรูปแบบราชการย่อเลขไทย เช่น ๑๖ ธ.ค. ๖๙"""
    be_year_2 = (d.year + 543) % 100
    return f"{to_thai_num(d.day)} {THAI_MONTHS_SHORT[d.month]} {to_thai_num(f'{be_year_2:02d}')}"


def parse_thai_short_date(text: str) -> Optional[date]:
    """แปลงข้อความวันที่ไทยย่อ (เช่น ๑๔ พ.ค. ๖๙) กลับเป็น date หากแปลงได้"""
    raw = to_arabic_num(text or "").strip()
    if not raw:
        return None
    parts = raw.split()
    if len(parts) != 3:
        return None
    try:
        day = int(parts[0])
        month = THAI_MONTHS_SHORT.index(parts[1])
        yr_num = int(parts[2])
        be_year = yr_num if yr_num >= 2400 else 2500 + yr_num
        ad_year = be_year - 543
        return date(ad_year, month, day)
    except (ValueError, IndexError):
        return None


class ThaiCalendarDialog(ctk.CTkToplevel):
    """ป๊อปอัปปฏิทินภาษาไทย (พ.ศ.) นำทางโดยใช้วันที่ปัจจุบันจากคอมพิวเตอร์"""

    def __init__(
        self,
        master,
        on_select: Callable[[str], None],
        initial_text: str = "",
    ):
        super().__init__(master)
        self.on_select = on_select
        self.today = date.today()  # ใช้วันที่ปัจจุบันจากคอมพิวเตอร์เป็นหลัก

        parsed = parse_thai_short_date(initial_text)
        self.selected_date = parsed or self.today
        self.view_year = self.selected_date.year
        self.view_month = self.selected_date.month

        self.title("เลือกวันที่รับเงิน (ปฏิทิน พ.ศ.)")
        self.geometry("360x410")
        self.configure(fg_color=COLORS["bg_canvas"])
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()
        self._render_calendar()

    def _build_ui(self) -> None:
        outer = ctk.CTkFrame(
            self,
            corner_radius=18,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        outer.pack(fill="both", expand=True, padx=14, pady=14)

        # แถบหัวเดือน/ปี พร้อมปุ่มเลื่อนเดือนและปี
        nav = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        nav.pack(fill="x", padx=12, pady=(12, 10))

        nav_inner = ctk.CTkFrame(nav, fg_color="transparent")
        nav_inner.pack(fill="x", padx=8, pady=6)

        nav_btn_kw = dict(
            width=30,
            height=30,
            corner_radius=8,
            fg_color=COLORS["glass_card"],
            hover_color=COLORS["menu_hover"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(13, "bold"),
        )

        ctk.CTkButton(nav_inner, text="«", command=lambda: self._shift_year(-1), **nav_btn_kw).pack(side="left", padx=(0, 3))
        ctk.CTkButton(nav_inner, text="‹", command=lambda: self._shift_month(-1), **nav_btn_kw).pack(side="left")

        self.lbl_month_year = ctk.CTkLabel(
            nav_inner,
            text="",
            font=font(15, "bold"),
            text_color=COLORS["text_primary"],
        )
        self.lbl_month_year.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(nav_inner, text="›", command=lambda: self._shift_month(1), **nav_btn_kw).pack(side="right")
        ctk.CTkButton(nav_inner, text="»", command=lambda: self._shift_year(1), **nav_btn_kw).pack(side="right", padx=(0, 3))

        # หัววัน อา - ส
        wk_row = ctk.CTkFrame(outer, fg_color="transparent")
        wk_row.pack(fill="x", padx=12, pady=(0, 4))
        wk_row.grid_columnconfigure(tuple(range(7)), weight=1, uniform="cal")

        for idx, day_lbl in enumerate(THAI_WEEKDAYS):
            day_color = COLORS["danger_text"] if idx == 0 else COLORS["text_secondary"]
            ctk.CTkLabel(
                wk_row,
                text=day_lbl,
                font=font(12, "bold"),
                text_color=day_color,
            ).grid(row=0, column=idx, sticky="ew")

        # พื้นที่ตารางวันที่
        self.days_frame = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        self.days_frame.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.days_frame.grid_columnconfigure(tuple(range(7)), weight=1, uniform="cal")

        # แถบล่าง: ปุ่ม "วันนี้" (จากนาฬิกาคอมพิวเตอร์) + ยกเลิก
        footer = ctk.CTkFrame(outer, fg_color="transparent")
        footer.pack(fill="x", padx=12, pady=(0, 12))

        today_str = format_thai_short_date(self.today)
        ctk.CTkButton(
            footer,
            text=f"วันนี้ ({today_str})",
            height=34,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=lambda: self._pick_date(self.today),
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            footer,
            text="ยกเลิก",
            width=76,
            height=34,
            corner_radius=9,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(12),
            command=self.destroy,
        ).pack(side="right")

    def _shift_month(self, delta: int) -> None:
        m = self.view_month + delta
        y = self.view_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        self.view_year, self.view_month = y, m
        self._render_calendar()

    def _shift_year(self, delta: int) -> None:
        self.view_year += delta
        self._render_calendar()

    def _render_calendar(self) -> None:
        for w in self.days_frame.winfo_children():
            w.destroy()

        be_year = self.view_year + 543
        self.lbl_month_year.configure(text=f"{THAI_MONTHS_FULL[self.view_month]} {be_year}")

        cal = calendar.Calendar(firstweekday=6)  # เริ่มสัปดาห์วันอาทิตย์
        weeks = cal.monthdatescalendar(self.view_year, self.view_month)

        for r_i, week in enumerate(weeks):
            self.days_frame.grid_rowconfigure(r_i, weight=1)
            for c_i, d in enumerate(week):
                in_month = d.month == self.view_month
                is_today = d == self.today
                is_selected = d == self.selected_date

                if is_selected:
                    fg = COLORS["primary"]
                    hover = COLORS["primary_hover"]
                    txt_c = COLORS["text_on_accent"]
                    b_w = 0
                    b_c = COLORS["primary"]
                elif is_today:
                    fg = COLORS["glass_accent"]
                    hover = COLORS["border_accent"]
                    txt_c = COLORS["text_accent"]
                    b_w = 1
                    b_c = COLORS["primary"]
                elif in_month:
                    fg = COLORS["glass_card"]
                    hover = COLORS["menu_hover"]
                    txt_c = COLORS["danger_text"] if c_i == 0 else COLORS["text_primary"]
                    b_w = 0
                    b_c = COLORS["border_subtle"]
                else:
                    fg = "transparent"
                    hover = COLORS["glass_card"]
                    txt_c = COLORS["text_muted"]
                    b_w = 0
                    b_c = COLORS["border_subtle"]

                btn = ctk.CTkButton(
                    self.days_frame,
                    text=str(d.day),
                    width=36,
                    height=32,
                    corner_radius=8,
                    fg_color=fg,
                    hover_color=hover,
                    text_color=txt_c,
                    border_width=b_w,
                    border_color=b_c,
                    font=font(12, "bold" if (is_today or is_selected) else "normal"),
                    command=lambda chosen=d: self._pick_date(chosen),
                )
                btn.grid(row=r_i, column=c_i, padx=2, pady=2, sticky="nsew")

    def _pick_date(self, chosen: date) -> None:
        formatted = format_thai_short_date(chosen)
        self.on_select(formatted)
        self.destroy()


def bind_thai_calendar(entry: ctk.CTkEntry, parent_widget) -> None:
    """ผูกเหตุการณ์ดับเบิลคลิก (<Double-1>) ให้ช่องกรอกวันที่เพื่อเปิดปฏิทิน พ.ศ."""
    def _open(_event=None):
        def _apply(date_str: str):
            entry.delete(0, "end")
            entry.insert(0, date_str)

        ThaiCalendarDialog(parent_widget, on_select=_apply, initial_text=entry.get().strip())
        return "break"

    entry.bind("<Double-1>", _open)
    try:
        # ผูกกับ internal tk.Entry ของ CTkEntry เพื่อให้รับ Double-Click แม่นยำทุกจุดในช่องกรอก
        entry._entry.bind("<Double-1>", _open)
    except Exception:
        pass
