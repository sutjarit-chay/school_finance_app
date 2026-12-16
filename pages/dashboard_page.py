from __future__ import annotations

from tkinter import messagebox, ttk
from typing import Callable, Optional

import customtkinter as ctk

from database.backup_manager import backup_database
from database.db_manager import PAYMENT_TYPES, get_dashboard_summary, get_school_info
from utils.ui_theme import COLORS, configure_glass_treeview_style, expense_label, font


class DashboardPage(ctk.CTkScrollableFrame):
    """หน้าภาพรวมระบบการเงินโรงเรียน (Task 13 — Dashboard)"""

    def __init__(
        self,
        master,
        db_path: str,
        on_open_expense: Optional[Callable[[str], None]] = None,
        on_open_basic_info: Optional[Callable[[], None]] = None,
        on_backup_updated: Optional[Callable[[], None]] = None,
    ):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.on_open_expense = on_open_expense
        self.on_open_basic_info = on_open_basic_info
        self.on_backup_updated = on_backup_updated

        info = get_school_info(db_path) or {}
        self.default_year = info.get("academic_year") or "2569"
        self.semester_var = ctk.StringVar(value="ทั้งหมด")

        self._build_ui()
        self.refresh_dashboard()

    def _build_ui(self) -> None:
        # 1. การ์ดหัวเรื่อง + ตัวกรองภาคเรียน + เวลาสำรองล่าสุด
        hero = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        hero.pack(fill="x", padx=12, pady=(8, 12))

        hero_top = ctk.CTkFrame(hero, fg_color="transparent")
        hero_top.pack(fill="x", padx=18, pady=(14, 12))

        left_box = ctk.CTkFrame(hero_top, fg_color="transparent")


        self.lbl_school = ctk.CTkLabel(
            left_box,
            text="ภาพรวมระบบการเงินโรงเรียน",
            font=font(21, "bold"), wraplength=320, justify="left",
            text_color=COLORS["text_primary"],
            anchor="w",
        )
        self.lbl_school.pack(anchor="w")

        self.lbl_meta = ctk.CTkLabel(
            left_box,
            text="",
            font=font(13), wraplength=320, justify="left",
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.lbl_meta.pack(anchor="w", pady=(2, 0))

        right_box = ctk.CTkFrame(hero_top, fg_color="transparent")
        right_box.pack(side="right")
        left_box.pack(side="left", fill="x", expand=True)

        sem_row = ctk.CTkFrame(right_box, fg_color="transparent")
        sem_row.pack(anchor="e", pady=(0, 6))
        ctk.CTkLabel(sem_row, text="ภาคเรียน:", font=font(12, "bold"), text_color=COLORS["text_secondary"]).pack(
            side="left", padx=(0, 6)
        )
        self.combo_sem = ctk.CTkComboBox(
            sem_row,
            values=["ทั้งหมด", f"1/{self.default_year}", f"2/{self.default_year}"],
            variable=self.semester_var,
            width=115,
            height=32,
            corner_radius=9,
            fg_color=COLORS["glass_card"],
            border_color=COLORS["border_accent"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(12),
            dropdown_font=font(12),
            command=lambda _: self.refresh_dashboard(),
        )
        self.combo_sem.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            sem_row,
            text="สำรองทันที",
            width=95,
            height=32,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self._quick_backup,
        ).pack(side="left")

        self.lbl_backup = ctk.CTkLabel(
            right_box,
            text="สำรองล่าสุด: ยังไม่เคยสำรอง",
            font=font(11, "bold"),
            text_color=COLORS["text_emerald"],
            anchor="e",
        )
        self.lbl_backup.pack(anchor="e")

        # 2. แถวการ์ดสรุป 4 KPI หลัก
        kpi_grid = ctk.CTkFrame(self, fg_color="transparent")
        kpi_grid.pack(fill="x", padx=12, pady=(0, 12))
        kpi_grid.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="kpi")

        self.kpi_labels: dict[str, tuple[ctk.CTkLabel, ctk.CTkLabel]] = {}
        kpi_defs = [
            ("students", "นักเรียนในทะเบียน", COLORS["text_primary"], COLORS["glass_subtle"]),
            ("eligible", "รายการที่มีสิทธิ", COLORS["text_accent"], COLORS["glass_accent"]),
            ("paid", "รับเงินแล้ว", COLORS["text_emerald"], COLORS["glass_emerald"]),
            ("pending", "ค้างรับเงิน", ("#B45309", "#FBBF24"), ("#FFFBEB", "#3B2D14")),
        ]
        for idx, (key, title, val_color, bg_color) in enumerate(kpi_defs):
            card = ctk.CTkFrame(
                kpi_grid,
                corner_radius=14,
                fg_color=bg_color,
                border_width=1,
                border_color=COLORS["border_subtle"],
            )
            pad_l = 0 if idx == 0 else 5
            pad_r = 0 if idx == 3 else 5
            card.grid(row=0, column=idx, sticky="nsew", padx=(pad_l, pad_r))

            ctk.CTkLabel(card, text=title, font=font(14, "bold"), text_color=val_color).pack(
                anchor="w", padx=14, pady=(12, 2)
            )
            val_lbl = ctk.CTkLabel(card, text="0", font=font(22, "bold"), text_color=val_color)
            val_lbl.pack(anchor="w", padx=14, pady=(0, 2))
            sub_lbl = ctk.CTkLabel(card, text="", font=font(13), text_color=COLORS["text_secondary"])
            sub_lbl.pack(anchor="w", padx=14, pady=(0, 12))
            self.kpi_labels[key] = (val_lbl, sub_lbl)

        # 3. ตารางสรุปยอดจ่ายจริงแยก 4 ประเภทเงิน (ยอดชิดขวาสองตำแหน่ง)
        tbl_card = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        tbl_card.pack(fill="x", padx=12, pady=(0, 12))

        tbl_hdr = ctk.CTkFrame(tbl_card, fg_color="transparent")
        tbl_hdr.pack(fill="x", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            tbl_hdr,
            text="สรุปการจ่ายเงินแยกตามประเภท (บาท)",
            font=font(14, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        ctk.CTkLabel(tbl_hdr, text="ดับเบิลคลิกแถวเพื่อเปิดรายการ", font=font(12),
                     text_color=COLORS["text_secondary"]).pack(side="right")
        configure_glass_treeview_style()
        cols = ("expense", "eligible", "paid_n", "pending_n", "total_baht", "paid_baht", "pending_baht")
        self.tree_summary = ttk.Treeview(
            tbl_card,
            columns=cols,
            show="headings",
            height=5,
            style="Glass.Treeview",
        )
        self.tree_summary.tag_configure("odd", background="#FFFFFF")
        self.tree_summary.tag_configure("even", background="#F8FBFF")
        self.tree_summary.tag_configure("total", background="#EBF3FE", font=(font(11, "bold")[0], 11, "bold"))

        col_cfg = {
            "expense": ("ประเภทเงิน", 220, "w"),
            "eligible": ("มีสิทธิ", 75, "e"),
            "paid_n": ("รับแล้ว", 75, "e"),
            "pending_n": ("ค้างรับ", 75, "e"),
            "total_baht": ("ตามรายชื่อ", 125, "e"),
            "paid_baht": ("จ่ายจริง", 125, "e"),
            "pending_baht": ("ยอดค้างรับ", 120, "e"),
        }
        for cid, (txt, w, anc) in col_cfg.items():
            self.tree_summary.heading(cid, text=txt)
            self.tree_summary.column(cid, width=w, minwidth=w, anchor=anc, stretch=(cid == "expense"))

        self.tree_summary.pack(fill="x", padx=12, pady=(4, 0))
        scroll = ttk.Scrollbar(tbl_card, orient="horizontal", command=self.tree_summary.xview)
        scroll.pack(fill="x", padx=12, pady=(0, 8))
        self.tree_summary.configure(xscrollcommand=scroll.set)
        self.tree_summary.bind("<Double-1>", self._on_row_double_click)

        # 4. การ์ดตรวจสอบข้อมูลไม่ครบ
        self.alert_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        self.alert_card.pack(fill="x", padx=12, pady=(0, 12))

        alert_hdr = ctk.CTkFrame(self.alert_card, fg_color="transparent")
        alert_hdr.pack(fill="x", padx=16, pady=(12, 4))

        self.lbl_alert_title = ctk.CTkLabel(
            alert_hdr,
            text="ตรวจสอบความครบถ้วนของข้อมูล",
            font=font(14, "bold"),
            text_color=COLORS["text_primary"],
        )
        self.lbl_alert_title.pack(side="left")

        if self.on_open_basic_info:
            ctk.CTkButton(
                alert_hdr,
                text="ไปจัดการข้อมูลพื้นฐาน  →",
                width=165,
                height=30,
                corner_radius=8,
                fg_color=COLORS["glass_accent"],
                hover_color=COLORS["border_accent"],
                text_color=COLORS["text_accent"],
                border_width=1,
                border_color=COLORS["border_accent"],
                font=font(12, "bold"),
                command=self.on_open_basic_info,
            ).pack(side="right")

        self.lbl_alerts_body = ctk.CTkLabel(
            self.alert_card,
            text="",
            font=font(12),
            text_color=COLORS["text_secondary"],
            justify="left",
            anchor="w",
        )
        self.lbl_alerts_body.pack(fill="x", padx=16, pady=(2, 12))

    def _quick_backup(self) -> None:
        try:
            res = backup_database(self.db_path, reason="manual_dashboard")
        except Exception as exc:
            messagebox.showerror("สำรองไม่สำเร็จ", str(exc))
            return
        self.refresh_dashboard()
        if self.on_backup_updated:
            self.on_backup_updated()
        messagebox.showinfo("สำรองข้อมูลสำเร็จ", f"บันทึกไฟล์สำรองเรียบร้อยแล้ว:\n{res['backup_path']}")

    def _on_row_double_click(self, _event) -> None:
        if not self.on_open_expense:
            return
        sel = self.tree_summary.selection()
        if not sel:
            return
        if sel[0] in PAYMENT_TYPES:
            self.on_open_expense(sel[0])

    def refresh_dashboard(self) -> None:
        data = get_dashboard_summary(self.db_path, semester=self.semester_var.get())
        school = data["school_info"]

        self.lbl_school.configure(text=school.get("school_name") or "ยังไม่ได้ระบุชื่อโรงเรียน")
        aff = (school.get("affiliation") or "").strip()
        meta_parts = [f"ปีการศึกษา {data['academic_year']}", f"ภาคเรียน: {data['semester']}"]
        if aff:
            meta_parts.append(f"สังกัด {aff}")
        self.lbl_meta.configure(text="   •   ".join(meta_parts))

        if data["last_backup_at"]:
            self.lbl_backup.configure(text=f"สำรองล่าสุด: {data['last_backup_at']}")
        else:
            self.lbl_backup.configure(text="สำรองล่าสุด: ยังไม่เคยสำรอง")

        # อัปเดต 4 การ์ด KPI
        self.kpi_labels["students"][0].configure(text=f"{data['total_students']:,} คน")
        self.kpi_labels["students"][1].configure(text=f"เด็กยากจน {data['poor_students']:,} คน")

        self.kpi_labels["eligible"][0].configure(text=f"{data['eligible_count']:,} รายการ")
        self.kpi_labels["eligible"][1].configure(text=f"รวม {data['eligible_satang'] / 100.0:,.2f} บาท")

        self.kpi_labels["paid"][0].configure(text=f"{data['paid_count']:,} รายการ")
        self.kpi_labels["paid"][1].configure(text=f"จ่ายจริง {data['paid_satang'] / 100.0:,.2f} บาท")

        self.kpi_labels["pending"][0].configure(text=f"{data['pending_count']:,} รายการ")
        self.kpi_labels["pending"][1].configure(text=f"ค้างรับ {data['pending_satang'] / 100.0:,.2f} บาท")

        # อัปเดตตารางสรุป 4 ประเภทเงิน
        for item in self.tree_summary.get_children():
            self.tree_summary.delete(item)

        for idx, pt in enumerate(PAYMENT_TYPES, start=1):
            row = data["by_expense"].get(pt, {})
            stripe = "odd" if idx % 2 == 1 else "even"
            self.tree_summary.insert(
                "",
                "end",
                iid=pt,
                values=(
                    expense_label(pt),
                    f"{row.get('eligible_count', 0):,}",
                    f"{row.get('paid_count', 0):,}",
                    f"{row.get('pending_count', 0):,}",
                    f"{row.get('eligible_satang', 0) / 100.0:,.2f}",
                    f"{row.get('paid_satang', 0) / 100.0:,.2f}",
                    f"{row.get('pending_satang', 0) / 100.0:,.2f}",
                ),
                tags=(stripe,),
            )

        self.tree_summary.insert(
            "",
            "end",
            values=(
                "รวมทั้งหมดทุกประเภท",
                f"{data['eligible_count']:,}",
                f"{data['paid_count']:,}",
                f"{data['pending_count']:,}",
                f"{data['eligible_satang'] / 100.0:,.2f}",
                f"{data['paid_satang'] / 100.0:,.2f}",
                f"{data['pending_satang'] / 100.0:,.2f}",
            ),
            tags=("total",),
        )

        # อัปเดตกล่องแจ้งเตือนข้อมูลไม่ครบ
        alerts = data["incomplete_items"]
        if alerts:
            self.alert_card.configure(
                fg_color=("#FFFBEB", "#3B2D14"),
                border_color=("#FDE68A", "#785B1E"),
            )
            self.lbl_alert_title.configure(
                text=f"รายการข้อมูลไม่ครบ / รอตรวจสอบ ({len(alerts)} รายการ)",
                text_color=("#92400E", "#FDE68A"),
            )
            self.lbl_alerts_body.configure(
                text="\n".join(f"• {a}" for a in alerts),
                text_color=("#92400E", "#FDE68A"),
            )
        else:
            self.alert_card.configure(
                fg_color=COLORS["glass_emerald"],
                border_color=COLORS["border_subtle"],
            )
            self.lbl_alert_title.configure(
                text="✓ ความครบถ้วนของข้อมูลสมบูรณ์",
                text_color=COLORS["text_emerald"],
            )
            self.lbl_alerts_body.configure(
                text="ข้อมูลโรงเรียน ผู้ลงนาม ครูประจำชั้น และทะเบียนนักเรียนครบถ้วน พร้อมใช้งานและออกเอกสาร",
                text_color=COLORS["text_emerald"],
            )
