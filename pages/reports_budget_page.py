from __future__ import annotations

import os
from tkinter import filedialog, messagebox, ttk
from typing import Any

import customtkinter as ctk

from database.db_manager import (
    GRADE_LEVELS,
    PAYMENT_TYPES,
    STATUS_LABELS,
    generate_next_doc_number,
    get_budget_check_summary,
    get_document_batches,
    get_payment_rates,
    get_school_info,
    get_school_report,
    get_unpaid_students_for_report,
    lock_document_batch,
    save_budget_allocation,
    save_payment_rates,
)
from exporters.export_reports import export_all_grades_batch, export_school_summary_excel
from utils.ui_theme import COLORS, configure_glass_treeview_style, font


class ReportsBudgetPage(ctk.CTkFrame):
    """หน้าจอคุมวงเงิน ตั้งอัตราเงิน รายงานทั้งโรงเรียน และจัดการชุดเอกสาร (Tasks 16–19)"""

    def __init__(self, master, db_path: str):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.school_info = get_school_info(db_path) or {}
        self.default_year = self.school_info.get("academic_year") or "2569"
        self.sem_options = [f"1/{self.default_year}", f"2/{self.default_year}"]

        self.rate_entries: dict[str, ctk.CTkEntry] = {}
        self._last_report_data: dict[str, Any] = {}

        self._build_ui()
        self.refresh_rates_tab()
        self.refresh_budget_tab()
        self.refresh_school_report_tab()
        self.refresh_batches_tab()

    def _operator(self) -> str:
        info = get_school_info(self.db_path) or {}
        return (info.get("finance_officer") or info.get("director_name") or "ผู้ใช้งานระบบ").strip()

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        header.pack(fill="x", padx=10, pady=(6, 8))

        ctk.CTkLabel(
            header,
            text="คุมวงเงิน ตั้งอัตราเงิน รายงานทั้งโรงเรียน และชุดเอกสาร",
            font=font(18, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=18, pady=(10, 2))
        ctk.CTkLabel(
            header,
            text=f"{self.school_info.get('school_name', '')}  •  ปีการศึกษา {self.default_year}",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=18, pady=(0, 10))

        self.tabview = ctk.CTkTabview(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
            segmented_button_fg_color=COLORS["glass_subtle"],
            segmented_button_selected_color=COLORS["primary"],
            segmented_button_selected_hover_color=COLORS["primary_hover"],
            segmented_button_unselected_color=COLORS["glass_subtle"],
            segmented_button_unselected_hover_color=COLORS["menu_hover"],
            text_color=COLORS["text_primary"],
        )
        self.tabview.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        try:
            self.tabview._segmented_button.configure(font=font(12, "bold"), height=34)
        except Exception:
            pass

        self.tab_rates = self.tabview.add("ตั้งอัตราเงิน")
        self.tab_budget = self.tabview.add("ตรวจวงเงิน")
        self.tab_report = self.tabview.add("รายงานทั้งโรงเรียน")
        self.tab_batch = self.tabview.add("ชุดเอกสาร & ส่งออกทุกชั้น")

        self._build_rates_tab()
        self._build_budget_tab()
        self._build_school_report_tab()
        self._build_batches_tab()

    # ==========================================================
    # แท็บ 1: ตั้งอัตราเงิน (Task 16)
    # ==========================================================
    def _build_rates_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_rates, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=4, pady=4)

        top = ctk.CTkFrame(scroll, corner_radius=12, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        top.pack(fill="x", padx=6, pady=(4, 10))

        r1 = ctk.CTkFrame(top, fg_color="transparent")
        r1.pack(fill="x", padx=14, pady=(10, 6))
        ctk.CTkLabel(r1, text="ภาคเรียน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_rate_sem = ctk.CTkComboBox(r1, values=self.sem_options, width=105, height=32, corner_radius=8, font=font(12), command=lambda _: self.refresh_rates_tab())
        self.combo_rate_sem.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(r1, text="ประเภทเงิน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_rate_exp = ctk.CTkComboBox(r1, values=PAYMENT_TYPES, width=360, height=32, corner_radius=8, font=font(12), command=lambda _: self.refresh_rates_tab())
        self.combo_rate_exp.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(top, fg_color="transparent")
        r2.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkLabel(r2, text="เอกสารอ้างอิง:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.ent_rate_ref = ctk.CTkEntry(r2, placeholder_text="เช่น หนังสือ สพฐ. ที่ ศธ 04006/ว... (แนวทางจัดสรรอัตราเงิน)", height=32, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(12))
        self.ent_rate_ref.pack(side="left", fill="x", expand=True)

        grid_card = ctk.CTkFrame(scroll, corner_radius=12, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        grid_card.pack(fill="x", padx=6, pady=(0, 10))

        ctk.CTkLabel(
            grid_card,
            text="กำหนดอัตราเงินต่อคน (บาท) แยกรายชั้น — การเปลี่ยนอัตราจะไม่กระทบยอดรายการเดิมที่บันทึกไปแล้ว",
            font=font(12, "bold"),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=14, pady=(10, 6))

        g_box = ctk.CTkFrame(grid_card, fg_color="transparent")
        g_box.pack(fill="x", padx=14, pady=(0, 12))
        g_box.grid_columnconfigure((0, 1, 2), weight=1, uniform="rcol")

        ikw = dict(height=34, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))
        for idx, grade in enumerate(GRADE_LEVELS):
            r_i, c_i = divmod(idx, 3)
            cell = ctk.CTkFrame(g_box, fg_color="transparent")
            cell.grid(row=r_i, column=c_i, sticky="ew", padx=6, pady=4)
            ctk.CTkLabel(cell, text=f"{grade}", width=70, anchor="w", font=font(13, "bold")).pack(side="left")
            ent = ctk.CTkEntry(cell, placeholder_text="0.00", **ikw)
            ent.pack(side="left", fill="x", expand=True)
            self.rate_entries[grade] = ent

        ctk.CTkButton(
            scroll,
            text="บันทึกอัตราเงิน (เติมอัตโนมัติในเมนูจ่ายเงิน)",
            width=260,
            height=40,
            corner_radius=10,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self._save_rates,
        ).pack(anchor="e", padx=6, pady=(2, 8))

    def refresh_rates_tab(self) -> None:
        sem = self.combo_rate_sem.get()
        exp = self.combo_rate_exp.get()
        rates = get_payment_rates(self.db_path, self.default_year, sem, exp)
        ref_doc = ""
        for grade, ent in self.rate_entries.items():
            ent.delete(0, "end")
            info = rates.get(grade)
            if info:
                if info.get("rate_satang", 0) > 0:
                    ent.insert(0, f"{info['rate_satang'] / 100.0:.2f}")
                if not ref_doc and info.get("reference_doc"):
                    ref_doc = info["reference_doc"]
        self.ent_rate_ref.delete(0, "end")
        if ref_doc:
            self.ent_rate_ref.insert(0, ref_doc)

    def _save_rates(self) -> None:
        rates_map = {g: (e.get().strip() or "0") for g, e in self.rate_entries.items()}
        try:
            save_payment_rates(
                self.db_path,
                academic_year=self.default_year,
                semester=self.combo_rate_sem.get(),
                expense_type=self.combo_rate_exp.get(),
                rates_by_grade=rates_map,
                reference_doc=self.ent_rate_ref.get().strip(),
                operator=self._operator(),
            )
        except ValueError as exc:
            messagebox.showerror("อัตราเงินไม่ถูกต้อง", str(exc))
            return
        self.refresh_budget_tab()
        messagebox.showinfo("บันทึกสำเร็จ", "บันทึกอัตราเงินเรียบร้อยแล้ว (รายการที่บันทึกไว้ก่อนหน้ายังคงยอดเดิม)")

    # ==========================================================
    # แท็บ 2: ตรวจวงเงิน (Task 17)
    # ==========================================================
    def _build_budget_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_budget, corner_radius=12, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        top.pack(fill="x", padx=6, pady=(4, 8))

        r1 = ctk.CTkFrame(top, fg_color="transparent")
        r1.pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(r1, text="ภาคเรียน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_b_sem = ctk.CTkComboBox(r1, values=self.sem_options, width=102, height=30, corner_radius=8, font=font(12), command=lambda _: self.refresh_budget_tab())
        self.combo_b_sem.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r1, text="ประเภทเงิน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_b_exp = ctk.CTkComboBox(r1, values=PAYMENT_TYPES, width=320, height=30, corner_radius=8, font=font(12))
        self.combo_b_exp.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(top, fg_color="transparent")
        r2.pack(fill="x", padx=12, pady=(2, 8))
        ikw = dict(height=30, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(12))
        ctk.CTkLabel(r2, text="วงเงินจัดสรร (บาท):", font=font(12, "bold")).pack(side="left", padx=(0, 4))
        self.ent_b_alloc = ctk.CTkEntry(r2, width=120, placeholder_text="เช่น 50000", **ikw)
        self.ent_b_alloc.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r2, text="โควตาผู้มีสิทธิ (คน):", font=font(12, "bold")).pack(side="left", padx=(0, 4))
        self.ent_b_quota = ctk.CTkEntry(r2, width=75, placeholder_text="เช่น 100", **ikw)
        self.ent_b_quota.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r2, text="เอกสารอ้างอิง:", font=font(12)).pack(side="left", padx=(0, 4))
        self.ent_b_ref = ctk.CTkEntry(r2, placeholder_text="เลขที่หนังสือจัดสรร", **ikw)
        self.ent_b_ref.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(r2, text="บันทึกวงเงิน", width=100, height=30, corner_radius=8, fg_color=COLORS["emerald"], hover_color=COLORS["emerald_hover"], text_color=COLORS["text_on_accent"], font=font(12, "bold"), command=self._save_budget).pack(side="left")

        # ตารางตรวจวงเงิน
        tbl_wrap = ctk.CTkFrame(self.tab_budget, corner_radius=12, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        tbl_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        configure_glass_treeview_style()
        cols = ("exp", "alloc", "listed", "paid", "pending", "rem_now", "rem_all", "mismatch")
        self.tree_budget = ttk.Treeview(tbl_wrap, columns=cols, show="headings", height=6, style="Glass.Treeview")
        cfg = {
            "exp": ("ประเภทเงิน", 210, "w"),
            "alloc": ("ยอดจัดสรร", 95, "e"),
            "listed": ("ยอดตามรายชื่อ", 100, "e"),
            "paid": ("จ่ายจริง", 90, "e"),
            "pending": ("รอจ่าย", 90, "e"),
            "rem_now": ("คงเหลือปัจจุบัน", 102, "e"),
            "rem_all": ("คงเหลือหลังจ่ายครบ", 112, "e"),
            "mismatch": ("ผิดอัตรา", 68, "center"),
        }
        for c, (t, w, a) in cfg.items():
            self.tree_budget.heading(c, text=t)
            self.tree_budget.column(c, width=w, anchor=a, stretch=(c == "exp"))
        self.tree_budget.pack(fill="both", expand=True, padx=8, pady=8)

        # กล่องแจ้งเตือนวงเงิน / โควตา / ผิดอัตรา
        self.budget_warn_box = ctk.CTkFrame(self.tab_budget, corner_radius=12, fg_color=COLORS["glass_emerald"], border_width=1, border_color=COLORS["border_subtle"])
        self.budget_warn_box.pack(fill="x", padx=6, pady=(0, 4))
        self.lbl_budget_warn = ctk.CTkLabel(self.budget_warn_box, text="", font=font(12, "bold"), justify="left", anchor="w")
        self.lbl_budget_warn.pack(fill="x", padx=14, pady=8)

    def _save_budget(self) -> None:
        try:
            quota = int(self.ent_b_quota.get().strip() or "0")
            save_budget_allocation(
                self.db_path,
                academic_year=self.default_year,
                semester=self.combo_b_sem.get(),
                expense_type=self.combo_b_exp.get(),
                allocated_baht=self.ent_b_alloc.get().strip() or "0",
                eligible_quota=quota,
                reference_doc=self.ent_b_ref.get().strip(),
                operator=self._operator(),
            )
        except ValueError as exc:
            messagebox.showerror("ข้อมูลไม่ถูกต้อง", str(exc))
            return
        self.refresh_budget_tab()
        messagebox.showinfo("บันทึกสำเร็จ", "บันทึกวงเงินจัดสรรเรียบร้อยแล้ว")

    def refresh_budget_tab(self) -> None:
        data = get_budget_check_summary(self.db_path, self.default_year, self.combo_b_sem.get())
        for i in self.tree_budget.get_children():
            self.tree_budget.delete(i)

        for r in data["rows"]:
            self.tree_budget.insert(
                "",
                "end",
                values=(
                    r["expense_type"],
                    f"{r['allocated_satang'] / 100.0:,.2f}",
                    f"{r['listed_satang'] / 100.0:,.2f}",
                    f"{r['paid_satang'] / 100.0:,.2f}",
                    f"{r['pending_satang'] / 100.0:,.2f}",
                    f"{r['remaining_now_satang'] / 100.0:,.2f}",
                    f"{r['remaining_after_all_satang'] / 100.0:,.2f}",
                    f"{r['rate_mismatch_count']} ราย" if r["rate_mismatch_count"] > 0 else "ปกติ",
                ),
            )

        warns = data["warnings"]
        if warns:
            self.budget_warn_box.configure(fg_color=("#FEF2F2", "#3B1720"), border_color=("#FECACA", "#6E2636"))
            self.lbl_budget_warn.configure(text="\n".join(warns), text_color=COLORS["danger_text"])
        else:
            self.budget_warn_box.configure(fg_color=COLORS["glass_emerald"], border_color=COLORS["border_subtle"])
            self.lbl_budget_warn.configure(
                text="✓ การตรวจวงเงิน โควตาผู้มีสิทธิ และอัตราเงินอยู่ในเกณฑ์ปกติทั้งหมด",
                text_color=COLORS["text_emerald"],
            )

    # ==========================================================
    # แท็บ 3: รายงานทั้งโรงเรียน (Task 18)
    # ==========================================================
    def _build_school_report_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_report, corner_radius=12, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        top.pack(fill="x", padx=6, pady=(4, 8))

        r = ctk.CTkFrame(top, fg_color="transparent")
        r.pack(fill="x", padx=12, pady=8)

        ctk.CTkLabel(r, text="ช่วงเวลา:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_rep_sem = ctk.CTkComboBox(r, values=["รายปีการศึกษา"] + self.sem_options, width=130, height=32, corner_radius=8, font=font(12), command=lambda _: self.refresh_school_report_tab())
        self.combo_rep_sem.set("รายปีการศึกษา")
        self.combo_rep_sem.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(r, text="ประเภทเงิน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_rep_exp = ctk.CTkComboBox(r, values=["ทั้งหมด"] + PAYMENT_TYPES, width=290, height=32, corner_radius=8, font=font(12), command=lambda _: self.refresh_school_report_tab())
        self.combo_rep_exp.set("ทั้งหมด")
        self.combo_rep_exp.pack(side="left", padx=(0, 10))

        ctk.CTkButton(r, text="ส่งออก Excel", width=105, height=32, corner_radius=8, fg_color=COLORS["excel_green"], hover_color=COLORS["excel_green_hover"], text_color=COLORS["text_on_accent"], font=font(12, "bold"), command=self._export_school_report_excel).pack(side="right")
        ctk.CTkButton(r, text="ดูรายชื่อค้างรับ", width=115, height=32, corner_radius=8, fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"], text_color=COLORS["text_on_accent"], font=font(12, "bold"), command=self._open_unpaid_drilldown).pack(side="right", padx=(0, 6))

        tbl_wrap = ctk.CTkFrame(self.tab_report, corner_radius=12, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        tbl_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        cols = ("grade", "elig_n", "paid_n", "pend_n", "elig_b", "paid_b", "pend_b")
        self.tree_report = ttk.Treeview(tbl_wrap, columns=cols, show="headings", style="Glass.Treeview")
        self.tree_report.tag_configure("odd", background="#FFFFFF")
        self.tree_report.tag_configure("even", background="#F8FBFF")
        self.tree_report.tag_configure("total", background="#EBF3FE", font=(font(11, "bold")[0], 11, "bold"))

        cfg = {
            "grade": ("ระดับชั้น", 120, "center"),
            "elig_n": ("ผู้มีสิทธิ (คน)", 95, "e"),
            "paid_n": ("รับแล้ว (คน)", 95, "e"),
            "pend_n": ("ค้างรับ (คน)", 95, "e"),
            "elig_b": ("ยอดตามรายชื่อ (บาท)", 135, "e"),
            "paid_b": ("ยอดจ่ายจริง (บาท)", 135, "e"),
            "pend_b": ("ยอดค้างรับ (บาท)", 135, "e"),
        }
        for c, (t, w, a) in cfg.items():
            self.tree_report.heading(c, text=t)
            self.tree_report.column(c, width=w, anchor=a)
        self.tree_report.pack(fill="both", expand=True, padx=8, pady=8)
        self.tree_report.bind("<Double-1>", lambda _e: self._open_unpaid_drilldown())

        ctk.CTkLabel(
            self.tab_report,
            text="ดับเบิลคลิกที่แถวระดับชั้น (หรือแถวรวมทั้งโรงเรียน) เพื่อเปิดดูรายชื่อนักเรียนค้างรับได้ทันที — ไม่นับรายการที่ยกเลิก",
            font=font(11),
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", padx=10, pady=(0, 4))

    def refresh_school_report_tab(self) -> None:
        sem = self.combo_rep_sem.get()
        exp = self.combo_rep_exp.get()
        rep = get_school_report(self.db_path, semester=sem, expense_type=exp)
        self._last_report_data = rep

        for i in self.tree_report.get_children():
            self.tree_report.delete(i)

        for idx, r in enumerate(rep["by_grade"], start=1):
            stripe = "odd" if idx % 2 == 1 else "even"
            self.tree_report.insert(
                "",
                "end",
                values=(
                    r["grade_level"],
                    f"{r['eligible_count']:,}",
                    f"{r['paid_count']:,}",
                    f"{r['pending_count']:,}",
                    f"{r['eligible_satang'] / 100.0:,.2f}",
                    f"{r['paid_satang'] / 100.0:,.2f}",
                    f"{r['pending_satang'] / 100.0:,.2f}",
                ),
                tags=(stripe,),
            )

        t = rep["totals"]
        self.tree_report.insert(
            "",
            "end",
            values=(
                "รวมทั้งโรงเรียน",
                f"{t['eligible_count']:,}",
                f"{t['paid_count']:,}",
                f"{t['pending_count']:,}",
                f"{t['eligible_satang'] / 100.0:,.2f}",
                f"{t['paid_satang'] / 100.0:,.2f}",
                f"{t['pending_satang'] / 100.0:,.2f}",
            ),
            tags=("total",),
        )

    def _open_unpaid_drilldown(self) -> None:
        sel = self.tree_report.selection()
        selected_grade = None
        if sel:
            g_val = self.tree_report.item(sel[0], "values")[0]
            if g_val in GRADE_LEVELS:
                selected_grade = g_val

        rows = get_unpaid_students_for_report(
            self.db_path,
            semester=self.combo_rep_sem.get(),
            expense_type=self.combo_rep_exp.get(),
            grade_level=selected_grade,
        )
        if not rows:
            messagebox.showinfo("ไม่มีรายการค้างรับ", "ไม่พบรายชื่อนักเรียนค้างรับตามเงื่อนไขที่เลือก")
            return

        dlg = ctk.CTkToplevel(self)
        title_scope = f"ชั้น {selected_grade}" if selected_grade else "รวมทั้งโรงเรียน"
        dlg.title(f"รายชื่อนักเรียนค้างรับ — {title_scope}")
        dlg.geometry("760x460")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(dlg, corner_radius=16, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        card.pack(fill="both", expand=True, padx=14, pady=14)

        total_b = sum(r["amount"] for r in rows) / 100.0
        ctk.CTkLabel(
            card,
            text=f"รายชื่อนักเรียนค้างรับ ({title_scope}) — {len(rows)} รายการ  |  รวม {total_b:,.2f} บาท",
            font=font(15, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=16, pady=(12, 6))

        t_frame = ctk.CTkFrame(card, fg_color="transparent")
        t_frame.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        tv = ttk.Treeview(t_frame, columns=("grade", "exp", "name", "amt", "status"), show="headings", style="Glass.Treeview")
        for cid, (h, w, a) in {
            "grade": ("ชั้น", 78, "center"),
            "exp": ("ประเภทเงิน", 190, "w"),
            "name": ("ชื่อ - สกุล นักเรียน", 200, "w"),
            "amt": ("จำนวนเงิน", 95, "e"),
            "status": ("สถานะ", 105, "center"),
        }.items():
            tv.heading(cid, text=h)
            tv.column(cid, width=w, anchor=a)
        for r in rows:
            tv.insert(
                "",
                "end",
                values=(
                    r["grade_level"],
                    r["expense_type"],
                    r["full_name"],
                    f"{r['amount'] / 100.0:,.2f}",
                    STATUS_LABELS.get(r["status"], r["status"]),
                ),
            )
        tv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(t_frame, orient="vertical", command=tv.yview, style="Glass.Vertical.TScrollbar")
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

        ctk.CTkButton(card, text="ปิด", width=95, height=34, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(12), command=dlg.destroy).pack(anchor="e", padx=14, pady=(0, 12))

    def _export_school_report_excel(self) -> None:
        if not self._last_report_data:
            self.refresh_school_report_tab()
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel Workbook", "*.xlsx")],
            initialfile=f"รายงานสรุปทั้งโรงเรียน_{self.default_year}.xlsx",
        )
        if not path:
            return
        try:
            export_school_summary_excel(path, self.school_info, self._last_report_data)
            messagebox.showinfo("ส่งออกสำเร็จ", f"บันทึกรายงานสรุปทั้งโรงเรียนเรียบร้อยแล้ว:\n{path}")
        except Exception as exc:
            messagebox.showerror("ส่งออกไม่สำเร็จ", str(exc))

    # ==========================================================
    # แท็บ 4: ชุดเอกสาร ออกเลขที่ ล็อกฉบับสมบูรณ์ ส่งออกทุกชั้นในครั้งเดียว (Task 19)
    # ==========================================================
    def _build_batches_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_batch, corner_radius=12, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        top.pack(fill="x", padx=6, pady=(4, 8))

        r1 = ctk.CTkFrame(top, fg_color="transparent")
        r1.pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(r1, text="เลขที่เอกสาร *:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.ent_doc_no = ctk.CTkEntry(r1, width=140, height=32, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(12, "bold"))
        self.ent_doc_no.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r1, text="ภาคเรียน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_batch_sem = ctk.CTkComboBox(r1, values=self.sem_options, width=100, height=32, corner_radius=8, font=font(12))
        self.combo_batch_sem.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r1, text="ประเภทเงิน:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_batch_exp = ctk.CTkComboBox(r1, values=PAYMENT_TYPES, width=290, height=32, corner_radius=8, font=font(12))
        self.combo_batch_exp.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(top, fg_color="transparent")
        r2.pack(fill="x", padx=12, pady=(4, 10))
        ctk.CTkLabel(r2, text="รูปแบบส่งออกทุกชั้น:", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        self.combo_batch_mode = ctk.CTkComboBox(
            r2,
            values=[
                "PDF รวมเล่มเดียว (แยกหน้าตามชั้น)",
                "PDF แยกไฟล์รายชั้น (ลงโฟลเดอร์)",
                "Word แยกไฟล์รายชั้น (ลงโฟลเดอร์)",
                "Excel แยกไฟล์รายชั้น (ลงโฟลเดอร์)",
            ],
            width=265,
            height=32,
            corner_radius=8,
            font=font(12),
        )
        self.combo_batch_mode.pack(side="left", padx=(0, 12))

        self.var_lock_now = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(r2, text="ล็อกฉบับสมบูรณ์ทันที", variable=self.var_lock_now, font=font(12, "bold"), fg_color=COLORS["primary"]).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            r2,
            text="ออกเลขที่ & ส่งออกทุกชั้นในครั้งเดียว",
            width=235,
            height=34,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self._run_batch_export,
        ).pack(side="right")

        # ตารางชุดเอกสารที่ออกแล้ว
        tbl_wrap = ctk.CTkFrame(self.tab_batch, corner_radius=12, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        tbl_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.tree_batches = ttk.Treeview(
            tbl_wrap,
            columns=("doc", "sem", "exp", "cnt", "amt", "status", "time"),
            show="headings",
            style="Glass.Treeview",
        )
        for cid, (h, w, a) in {
            "doc": ("เลขที่เอกสาร", 110, "center"),
            "sem": ("ภาคเรียน", 76, "center"),
            "exp": ("ประเภทเงิน", 220, "w"),
            "cnt": ("จำนวน (คน)", 78, "e"),
            "amt": ("ยอดรวม (บาท)", 110, "e"),
            "status": ("สถานะชุดเอกสาร", 110, "center"),
            "time": ("วันที่ออก", 125, "center"),
        }.items():
            self.tree_batches.heading(cid, text=h)
            self.tree_batches.column(cid, width=w, anchor=a, stretch=(cid == "exp"))
        self.tree_batches.pack(fill="both", expand=True, padx=8, pady=8)

        bot = ctk.CTkFrame(self.tab_batch, fg_color="transparent")
        bot.pack(fill="x", padx=6, pady=(0, 4))
        ctk.CTkButton(
            bot,
            text="ล็อกชุดเอกสารที่เลือกเป็นฉบับสมบูรณ์",
            width=235,
            height=34,
            corner_radius=9,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self._lock_selected_batch,
        ).pack(side="left")

    def refresh_batches_tab(self) -> None:
        self.ent_doc_no.delete(0, "end")
        self.ent_doc_no.insert(0, generate_next_doc_number(self.db_path, self.default_year))

        for i in self.tree_batches.get_children():
            self.tree_batches.delete(i)

        for b in get_document_batches(self.db_path):
            st_lbl = "● ล็อกสมบูรณ์" if b["status"] == "locked" else "○ ฉบับร่าง"
            self.tree_batches.insert(
                "",
                "end",
                values=(
                    b["doc_number"],
                    b["semester"],
                    b["expense_type"],
                    f"{b['record_count']:,}",
                    f"{b['total_satang'] / 100.0:,.2f}",
                    st_lbl,
                    b["created_at"],
                ),
                tags=(b["batch_id"],),
            )

    def _run_batch_export(self) -> None:
        doc_no = self.ent_doc_no.get().strip()
        mode_label = self.combo_batch_mode.get()
        mode_map = {
            "PDF รวมเล่มเดียว (แยกหน้าตามชั้น)": "pdf_combined",
            "PDF แยกไฟล์รายชั้น (ลงโฟลเดอร์)": "pdf_per_grade",
            "Word แยกไฟล์รายชั้น (ลงโฟลเดอร์)": "word_per_grade",
            "Excel แยกไฟล์รายชั้น (ลงโฟลเดอร์)": "excel_per_grade",
        }
        mode = mode_map.get(mode_label, "pdf_combined")

        if mode == "pdf_combined":
            target = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF File", "*.pdf")],
                initialfile=f"{doc_no.replace('/', '-')}_ทุกชั้น.pdf",
                title="เลือกตำแหน่งบันทึกไฟล์ PDF รวมเล่มทุกชั้น",
            )
        else:
            target = filedialog.askdirectory(title="เลือกโฟลเดอร์สำหรับบันทึกเอกสารแยกไฟล์ทุกชั้น")

        if not target:
            return

        try:
            res = export_all_grades_batch(
                self.db_path,
                expense_type=self.combo_batch_exp.get(),
                semester=self.combo_batch_sem.get(),
                output_target=target,
                export_mode=mode,
                doc_number=doc_no,
                lock_immediately=bool(self.var_lock_now.get()),
                operator=self._operator(),
            )
        except Exception as exc:
            messagebox.showerror("ส่งออกชุดเอกสารไม่สำเร็จ", str(exc))
            return

        self.refresh_batches_tab()
        messagebox.showinfo(
            "ส่งออกชุดเอกสารสำเร็จ",
            f"ออกเลขที่เอกสาร '{res['doc_number']}' และส่งออกครบทุกชั้นแล้ว\n"
            f"• ระดับชั้น: {', '.join(res['grades'])}\n"
            f"• จำนวนนักเรียน: {res['record_count']} คน ({res['total_satang'] / 100.0:,.2f} บาท)\n"
            f"• จำนวนไฟล์ที่สร้าง: {len(res['files'])} ไฟล์\n"
            f"• สถานะ: {'ล็อกฉบับสมบูรณ์แล้ว' if res['locked'] else 'ฉบับร่าง'}",
        )

    def _lock_selected_batch(self) -> None:
        sel = self.tree_batches.selection()
        if not sel:
            messagebox.showinfo("ยังไม่ได้เลือกชุดเอกสาร", "กรุณาคลิกเลือกชุดเอกสารที่ต้องการล็อก")
            return
        bid = int(self.tree_batches.item(sel[0])["tags"][0])
        if not messagebox.askyesno(
            "ยืนยันการล็อกฉบับสมบูรณ์",
            "เมื่อล็อกชุดเอกสารแล้ว จะไม่สามารถแก้ไขหรือลบรายการจ่ายเงินในภาคเรียน/ประเภทเงินนั้นได้\nต้องการยืนยันใช่หรือไม่?",
        ):
            return
        try:
            lock_document_batch(self.db_path, bid, operator=self._operator())
        except Exception as exc:
            messagebox.showerror("ล็อกไม่สำเร็จ", str(exc))
            return
        self.refresh_batches_tab()
        messagebox.showinfo("ล็อกสำเร็จ", "ล็อกชุดเอกสารเป็นฉบับสมบูรณ์เรียบร้อยแล้ว")
