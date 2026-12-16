import os
import platform
import subprocess
from datetime import date
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from database.db_manager import (
    DuplicatePaymentError,
    STATUS_CANCELLED,
    STATUS_DRAFT,
    STATUS_LABELS,
    STATUS_PAID,
    STATUS_PENDING,
    add_student_payment,
    bulk_add_student_payments,
    bulk_update_payments,
    cancel_student_payment,
    confirm_payments_paid,
    delete_student_payment,
    get_all_homeroom_teachers,
    get_filtered_payments,
    get_homeroom_teacher,
    get_master_students,
    get_payment_by_id,
    get_payment_rates,
    get_rate_for_grade,
    get_school_info,
    log_export_event,
    preview_pull_impact,
    replace_payments_transactional,
    restore_draft_snapshots,
    save_homeroom_teacher,
    set_payments_pending,
    update_student_payment,
)
from exporters.export_excel import export_payment_excel
from exporters.export_pdf import export_payment_pdf
from exporters.export_word import export_payment_word
from pages.export_preview_dialog import ExportPreviewDialog
from utils.app_prefs import get_mask_id_pref, set_mask_id_pref
from utils.thai_calendar import bind_thai_calendar, format_thai_short_date
from utils.thai_format import format_citizen_id, mask_citizen_id
from utils.ui_theme import COLORS, configure_glass_treeview_style, font

# ระดับชั้นที่รองรับ (เฉพาะอนุบาล 1-3 และ ป.1-ป.6 ตามข้อมูลจริงในระบบ DMC)
GRADE_LEVELS = ["อนุบาล 1", "อนุบาล 2", "อนุบาล 3", "ป.1", "ป.2", "ป.3", "ป.4", "ป.5", "ป.6"]

STATUS_DISPLAY_BADGES = {
    STATUS_DRAFT: "○ เตรียมเอกสาร",
    STATUS_PENDING: "◐ รอรับเงิน",
    STATUS_PAID: "● รับเงินแล้ว",
    STATUS_CANCELLED: "✕ ยกเลิก",
}


def _open_path_in_os(target_path: str) -> None:
    if platform.system() == "Windows":
        os.startfile(target_path)  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", target_path])
    else:
        subprocess.Popen(["xdg-open", target_path])


def _print_file_in_os(file_path: str) -> None:
    if platform.system() == "Windows":
        os.startfile(file_path, "print")  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["lp", file_path])


class PoorStudentPage(ctk.CTkFrame):
    def __init__(self, master, db_path, selected_expense_type: str):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.selected_expense_type = selected_expense_type
        self.school_info = get_school_info(db_path) or {}
        self.default_year = self.school_info.get("academic_year", "2569")

        self.checked_payment_ids: set[int] = set()
        self._known_payment_ids: set[int] = set()
        self._current_records: list[dict] = []
        self._displayed_records: list[dict] = []
        self.undo_stack: list[list[dict]] = []

        self._sort_col: str = ""
        self._sort_desc: bool = False
        self._last_auto_rate_scope: tuple[str, str] = ("", "")
        self.var_mask_id = ctk.BooleanVar(value=get_mask_id_pref())

        self.build_ui()
        self.refresh_table(reset_checks=True)

    def _get_operator_name(self) -> str:
        info = get_school_info(self.db_path) or {}
        return (info.get("finance_officer") or info.get("director_name") or "ผู้ใช้งานระบบ").strip()

    # เมธอดสำหรับคีย์ลัดระดับหน้าต่าง (Task 15)
    def focus_search(self):
        if hasattr(self, "entry_search"):
            self.entry_search.focus_set()

    def focus_add_new(self):
        if hasattr(self, "entry_name"):
            self.entry_name.focus_set()

    def build_ui(self):
        # --- ส่วนที่ 1: การ์ดหัวข้อประเภทเงิน + ตัวกรอง + ปุ่มดึงรายชื่อ/วางจาก Excel ---
        filter_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        filter_card.pack(fill="x", padx=10, pady=(6, 6))

        top_header = ctk.CTkFrame(filter_card, fg_color="transparent")
        top_header.pack(fill="x", padx=14, pady=(10, 6))

        title_pill = ctk.CTkFrame(
            top_header,
            corner_radius=10,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        title_pill.pack(side="left")
        ctk.CTkLabel(
            title_pill,
            text=self.selected_expense_type,
            font=font(13, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(padx=12, pady=5)

        ctk.CTkButton(
            top_header,
            text="ดึงจากข้อมูลพื้นฐาน",
            width=155,
            height=34,
            corner_radius=9,
            fg_color=COLORS["import_teal"],
            hover_color=COLORS["import_teal_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self.handle_pull_from_master,
        ).pack(side="right")

        ctk.CTkButton(
            top_header,
            text="วางจาก Excel",
            width=112,
            height=34,
            corner_radius=9,
            fg_color=COLORS["glass_card"],
            hover_color=COLORS["menu_hover"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(12, "bold"),
            command=self.handle_paste_from_excel,
        ).pack(side="right", padx=(0, 6))

        # แถวตัวกรอง: ชั้น / ภาคเรียน / ครูประจำชั้น / ซ่อนเลขบัตร
        f_row = ctk.CTkFrame(filter_card, fg_color="transparent")
        f_row.pack(fill="x", padx=14, pady=(0, 10))

        ctk.CTkLabel(f_row, text="ชั้น", font=font(12, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 5))
        self.combo_grade = ctk.CTkComboBox(
            f_row,
            values=GRADE_LEVELS,
            width=105,
            height=32,
            corner_radius=8,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(12),
            dropdown_font=font(12),
            command=lambda _: self.refresh_table(reset_checks=True),
        )
        self.combo_grade.set("ป.2")
        self.combo_grade.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(f_row, text="ภาคเรียน", font=font(12, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 5))
        self.combo_semester = ctk.CTkComboBox(
            f_row,
            values=[f"1/{self.default_year}", f"2/{self.default_year}"],
            width=96,
            height=32,
            corner_radius=8,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(12),
            dropdown_font=font(12),
            command=lambda _: self.refresh_table(reset_checks=True),
        )
        self.combo_semester.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(f_row, text="ครูประจำชั้น", font=font(12, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 5))
        self.entry_teacher = ctk.CTkEntry(
            f_row,
            placeholder_text="ดึงอัตโนมัติจากข้อมูลพื้นฐาน",
            height=32,
            corner_radius=8,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(12),
        )
        self.entry_teacher.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.entry_teacher.bind("<FocusOut>", lambda _e: self._sync_teacher_if_edited())

        ctk.CTkCheckBox(
            f_row,
            text="ซ่อนเลขบัตร",
            variable=self.var_mask_id,
            width=96,
            font=font(12),
            fg_color=COLORS["primary"],
            command=self._toggle_mask_id,
        ).pack(side="right")

        # --- ส่วนที่ 2: ฟอร์มเพิ่มรายชื่อรายบุคคล ---
        add_card = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        add_card.pack(fill="x", padx=10, pady=(0, 6))

        row_add = ctk.CTkFrame(add_card, fg_color="transparent")
        row_add.pack(fill="x", padx=12, pady=8)

        input_kwargs = dict(
            height=34,
            corner_radius=8,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(12),
        )

        self.entry_name = ctk.CTkEntry(row_add, placeholder_text="ชื่อ-สกุล นักเรียน * (Ctrl+N)", width=185, **input_kwargs)
        self.entry_name.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.entry_cid = ctk.CTkEntry(row_add, placeholder_text="เลขบัตร 13 หลัก / G", width=148, **input_kwargs)
        self.entry_cid.pack(side="left", padx=(0, 5))

        self.entry_amount = ctk.CTkEntry(row_add, placeholder_text="จำนวนเงิน *", width=86, **input_kwargs)
        self.entry_amount.pack(side="left", padx=(0, 5))

        self.entry_date = ctk.CTkEntry(row_add, placeholder_text="วันที่รับ (ดับเบิลคลิก)", width=136, **input_kwargs)
        self.entry_date.pack(side="left", padx=(0, 5))
        bind_thai_calendar(self.entry_date, self)

        self.entry_note = ctk.CTkEntry(row_add, placeholder_text="หมายเหตุ", width=85, **input_kwargs)
        self.entry_note.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            row_add,
            text="+ เพิ่ม",
            width=72,
            height=34,
            corner_radius=8,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self.handle_add,
        ).pack(side="left")

        # แถบแจ้งเตือนข้อมูลเก่าที่ต้องตรวจสอบสถานะ (Task 11)
        self.review_banner = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color=("#FFFBEB", "#3B2D14"),
            border_width=1,
            border_color=("#FDE68A", "#785B1E"),
        )
        self.lbl_review_banner = ctk.CTkLabel(
            self.review_banner,
            text="",
            font=font(12, "bold"),
            text_color=("#92400E", "#FDE68A"),
        )
        self.lbl_review_banner.pack(anchor="w", padx=12, pady=5)

        # --- ส่วนที่ 3: ตาราง Glass Treeview + ค้นหา + เรียงคอลัมน์ + จัดการหลายแถว/Undo ---
        table_frame = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        table_frame.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        sel_bar = ctk.CTkFrame(table_frame, fg_color="transparent")
        sel_bar.pack(fill="x", padx=10, pady=(8, 2))

        ctk.CTkButton(
            sel_bar,
            text="☑ ทั้งหมด",
            width=78,
            height=28,
            corner_radius=7,
            fg_color=COLORS["glass_accent"],
            hover_color=COLORS["border_accent"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(11, "bold"),
            command=self.select_all_for_export,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            sel_bar,
            text="☐ ล้างติ๊ก",
            width=74,
            height=28,
            corner_radius=7,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_secondary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(11),
            command=self.deselect_all_for_export,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            sel_bar,
            text="✓ รับเงินแล้ว",
            width=96,
            height=28,
            corner_radius=7,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(11, "bold"),
            command=self.handle_confirm_paid,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            sel_bar,
            text="รอรับเงิน",
            width=72,
            height=28,
            corner_radius=7,
            fg_color=COLORS["glass_subtle"],
            hover_color=COLORS["menu_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(11),
            command=self.handle_set_pending,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            sel_bar,
            text="แก้ไข",
            width=58,
            height=28,
            corner_radius=7,
            fg_color=COLORS["glass_accent"],
            hover_color=COLORS["border_accent"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(11, "bold"),
            command=self.handle_edit_selected,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            sel_bar,
            text="แก้หลายแถว",
            width=82,
            height=28,
            corner_radius=7,
            fg_color=COLORS["glass_subtle"],
            hover_color=COLORS["menu_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(11),
            command=self.handle_bulk_edit,
        ).pack(side="left", padx=(0, 4))

        self.btn_undo = ctk.CTkButton(
            sel_bar,
            text="↶ ย้อนกลับ",
            width=76,
            height=28,
            corner_radius=7,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_secondary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(11),
            state="disabled",
            command=self.handle_undo_draft,
        )
        self.btn_undo.pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            sel_bar,
            text="ยกเลิก",
            width=58,
            height=28,
            corner_radius=7,
            fg_color=COLORS["danger_soft_bg"],
            hover_color=COLORS["danger_soft_hover"],
            text_color=COLORS["danger_text"],
            border_width=1,
            border_color=COLORS["danger_soft_border"],
            font=font(11, "bold"),
            command=self.handle_cancel_payment,
        ).pack(side="left", padx=(0, 6))

        # ช่องค้นหาในตาราง (Ctrl+F)
        self.entry_search = ctk.CTkEntry(
            sel_bar,
            placeholder_text="ค้นหาชื่อ/เลขบัตร (Ctrl+F)",
            width=170,
            height=28,
            corner_radius=7,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(11),
        )
        self.entry_search.pack(side="right")
        self.entry_search.bind("<KeyRelease>", lambda _e: self._redraw_tree_rows())

        tree_inner = ctk.CTkFrame(table_frame, fg_color="transparent")
        tree_inner.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        configure_glass_treeview_style()

        cols = ("select", "no", "name", "cid", "amount", "date", "status", "note")
        self.tree = ttk.Treeview(
            tree_inner,
            columns=cols,
            show="headings",
            selectmode="browse",
            style="Glass.Treeview",
        )
        self.tree.tag_configure("odd", background="#FFFFFF")
        self.tree.tag_configure("even", background="#F8FBFF")
        self.tree.tag_configure("status_paid", foreground="#0F766E")
        self.tree.tag_configure("status_pending", foreground="#B45309")
        self.tree.tag_configure("status_cancelled", foreground="#94A3B8")
        self.tree.tag_configure("unchecked", foreground="#94A3B8")

        self._col_headers = {
            "select": "เลือก",
            "no": "ที่",
            "name": "ชื่อ - สกุล นักเรียน",
            "cid": "เลขบัตร 13 หลัก / รหัส G",
            "amount": "จำนวนเงิน (บาท)",
            "date": "วันที่รับเงิน",
            "status": "สถานะรับเงิน",
            "note": "หมายเหตุ",
        }
        col_cfg = {
            "select": (44, "center"),
            "no": (38, "center"),
            "name": (185, "w"),
            "cid": (152, "center"),
            "amount": (98, "e"),
            "date": (92, "center"),
            "status": (118, "center"),
            "note": (95, "w"),
        }
        for c_id, (w, anc) in col_cfg.items():
            if c_id == "select":
                self.tree.heading(c_id, text=self._col_headers[c_id], command=self.toggle_all_for_export)
            else:
                self.tree.heading(c_id, text=self._col_headers[c_id], command=lambda col=c_id: self._sort_by_column(col))
            self.tree.column(c_id, width=w, anchor=anc, stretch=(c_id not in ("select", "no", "status")))

        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<space>", self._on_tree_space)

        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(
            tree_inner,
            orient="vertical",
            command=self.tree.yview,
            style="Glass.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(4, 0))

        # --- ส่วนที่ 4: แถบสรุปยอด + ปุ่มส่งออก 3 รูปแบบ ---
        bottom_bar = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        bottom_bar.pack(fill="x", padx=10, pady=(0, 6))

        inner_bottom = ctk.CTkFrame(bottom_bar, fg_color="transparent")
        inner_bottom.pack(fill="x", padx=12, pady=8)

        ctk.CTkButton(
            inner_bottom,
            text="ลบฉบับร่าง",
            width=92,
            height=34,
            corner_radius=9,
            fg_color=COLORS["danger_soft_bg"],
            hover_color=COLORS["danger_soft_hover"],
            text_color=COLORS["danger_text"],
            border_width=1,
            border_color=COLORS["danger_soft_border"],
            font=font(12, "bold"),
            command=self.handle_delete,
        ).pack(side="left")

        summary_pill = ctk.CTkFrame(
            inner_bottom,
            corner_radius=9,
            fg_color=COLORS["glass_emerald"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        summary_pill.pack(side="left", padx=8)
        self.lbl_summary = ctk.CTkLabel(
            summary_pill,
            text="ส่งออก 0/0 คน (0.00 บ.) • จ่ายจริง 0 คน",
            font=font(11, "bold"),
            text_color=COLORS["text_emerald"],
        )
        self.lbl_summary.pack(padx=10, pady=5)

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก PDF",
            width=96,
            height=34,
            corner_radius=9,
            fg_color=COLORS["pdf_rose"],
            hover_color=COLORS["pdf_rose_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self.export_pdf,
        ).pack(side="right", padx=(5, 0))

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก Word",
            width=100,
            height=34,
            corner_radius=9,
            fg_color=COLORS["word_blue"],
            hover_color=COLORS["word_blue_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self.export_word,
        ).pack(side="right", padx=(5, 0))

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก Excel",
            width=100,
            height=34,
            corner_radius=9,
            fg_color=COLORS["excel_green"],
            hover_color=COLORS["excel_green_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=self.export_excel,
        ).pack(side="right")

    # ==========================================
    # ซ่อนเลขบัตร / เรียงตาราง / ย้อนกลับร่าง (Undo)
    # ==========================================
    def _toggle_mask_id(self):
        set_mask_id_pref(bool(self.var_mask_id.get()))
        self._redraw_tree_rows()

    def _sort_by_column(self, col: str):
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = False

        for c_id, base_txt in self._col_headers.items():
            if c_id == "select":
                continue
            arrow = (" ▼" if self._sort_desc else " ▲") if c_id == self._sort_col else ""
            self.tree.heading(c_id, text=base_txt + arrow)
        self._redraw_tree_rows()

    def _push_undo(self, snapshots: list[dict]):
        if snapshots:
            self.undo_stack.append(snapshots)
            self.btn_undo.configure(state="normal")

    def handle_undo_draft(self):
        if not self.undo_stack:
            return
        snapshots = self.undo_stack.pop()
        try:
            restored = restore_draft_snapshots(self.db_path, snapshots, operator=self._get_operator_name())
        except Exception as exc:
            messagebox.showerror("ย้อนกลับไม่สำเร็จ", str(exc))
            return
        if not self.undo_stack:
            self.btn_undo.configure(state="disabled")
        self.refresh_table()
        messagebox.showinfo("ย้อนกลับสำเร็จ", f"กู้คืนค่าเดิมของรายการร่างเรียบร้อยจำนวน {restored} รายการ")

    # ==========================================
    # วางข้อมูลจาก Excel (TSV Clipboard — Task 15)
    # ==========================================
    def handle_paste_from_excel(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("วางข้อมูลนักเรียนจาก Excel (Ctrl+V)")
        dlg.geometry("580x440")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        outer = ctk.CTkFrame(
            dlg,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            outer,
            text="วางข้อมูลจาก Excel (คัดลอกจาก Excel แล้ววางลงช่องด้านล่าง)",
            font=font(15, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=16, pady=(14, 2))

        ctk.CTkLabel(
            outer,
            text="รูปแบบคอลัมน์คั่นด้วย Tab: ชื่อ-สกุล  [Tab]  เลขบัตร 13 หลัก  [Tab]  จำนวนเงิน  [Tab]  วันที่รับ  [Tab]  หมายเหตุ",
            font=font(11),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=16, pady=(0, 8))

        def_row = ctk.CTkFrame(outer, fg_color="transparent")
        def_row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(def_row, text="จำนวนเงินเริ่มต้น (กรณีไม่ได้วางคอลัมน์เงิน):", font=font(12, "bold")).pack(side="left", padx=(0, 6))
        ent_def_amt = ctk.CTkEntry(def_row, width=100, height=30, corner_radius=8, font=font(12))
        cfg_rate = get_rate_for_grade(
            self.db_path,
            self.default_year,
            self.combo_semester.get(),
            self.selected_expense_type,
            self.combo_grade.get(),
        )
        default_paste_amt = (
            f"{cfg_rate / 100.0:.2f}" if cfg_rate is not None else ("500" if "ยากจน" in self.selected_expense_type else "400")
        )
        ent_def_amt.insert(0, default_paste_amt)
        ent_def_amt.pack(side="left")

        txt_box = ctk.CTkTextbox(
            outer,
            corner_radius=10,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(12),
        )
        txt_box.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        # อ่านข้อมูลจาก Clipboard อัตโนมัติหากมีรูปแบบตาราง Tab
        try:
            clip = self.clipboard_get()
            if clip and ("\t" in clip or "\n" in clip):
                txt_box.insert("1.0", clip.strip())
        except Exception:
            pass

        def do_paste_import():
            raw = txt_box.get("1.0", "end").strip()
            if not raw:
                messagebox.showwarning("ไม่มีข้อมูล", "กรุณาวางข้อมูลจาก Excel ก่อน", parent=dlg)
                return

            default_amt = ent_def_amt.get().strip()
            grade = self.combo_grade.get()
            sem = self.combo_semester.get()
            teacher = self.entry_teacher.get().strip()
            batch = []

            for line_no, line in enumerate(raw.splitlines(), start=1):
                if not line.strip():
                    continue
                parts = [p.strip() for p in line.split("\t")]
                name = parts[0] if len(parts) > 0 else ""
                if not name or name in ("ชื่อ-สกุล", "ชื่อ - สกุล นักเรียน", "ชื่อ"):
                    continue
                cid = parts[1] if len(parts) > 1 else ""
                amt = parts[2] if len(parts) > 2 and parts[2] else default_amt
                p_date = parts[3] if len(parts) > 3 else ""
                note = parts[4] if len(parts) > 4 else ""
                batch.append({
                    "expense_type": self.selected_expense_type,
                    "grade_level": grade,
                    "semester": sem,
                    "full_name": name,
                    "citizen_id": cid,
                    "amount": amt,
                    "paid_date": p_date,
                    "teacher_name": teacher,
                    "note": note,
                })

            if not batch:
                messagebox.showwarning("ไม่พบรายชื่อ", "ไม่พบแถวรายชื่อที่นำเข้าได้", parent=dlg)
                return

            try:
                cnt = bulk_add_student_payments(
                    self.db_path,
                    batch,
                    skip_duplicates=True,
                    operator=self._get_operator_name(),
                )
            except ValueError as exc:
                messagebox.showerror("พบข้อมูลไม่ถูกต้อง", str(exc), parent=dlg)
                return

            dlg.destroy()
            self.refresh_table()
            messagebox.showinfo("วางข้อมูลสำเร็จ", f"เพิ่มรายชื่อจาก Excel เรียบร้อยแล้ว {cnt} รายการ")

        btns = ctk.CTkFrame(outer, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(btns, text="ยกเลิก", width=95, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(12), command=dlg.destroy).pack(side="left")
        ctk.CTkButton(btns, text="ตรวจสอบและเพิ่มรายชื่อ", height=36, corner_radius=9, fg_color=COLORS["emerald"], hover_color=COLORS["emerald_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=do_paste_import).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================
    # แก้ไขรายแถว (ดับเบิลคลิก / F2) และแก้หลายแถว (Task 15)
    # ==========================================
    def handle_edit_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("ยังไม่ได้เลือกรายการ", "กรุณาคลิกเลือกแถวที่ต้องการแก้ไข (หรือดับเบิลคลิกที่ชื่อ)")
            return
        pid = int(self.tree.item(sel[0])["tags"][0])
        rec = get_payment_by_id(self.db_path, pid)
        if not rec:
            return
        if rec["status"] == STATUS_PAID:
            messagebox.showwarning("รายการถูกล็อก", "รายการที่ 'รับเงินแล้ว' ถูกล็อกไม่ให้แก้ไข (หากผิดพลาดให้ใช้ 'ยกเลิก' พร้อมเหตุผล)")
            return
        if rec["status"] == STATUS_CANCELLED:
            messagebox.showwarning("รายการถูกยกเลิกแล้ว", "ไม่สามารถแก้ไขรายการที่ยกเลิกแล้วได้")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("แก้ไขรายการจ่ายเงินนักเรียน")
        dlg.geometry("460x370")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(
            dlg,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(card, text="แก้ไขรายการนักเรียน", font=font(16, "bold"), text_color=COLORS["text_accent"]).pack(pady=(14, 8))

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=20)
        ikw = dict(height=34, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))

        def add_row(label: str, val: str, is_date: bool = False):
            r = ctk.CTkFrame(form, fg_color="transparent")
            r.pack(fill="x", pady=4)
            ctk.CTkLabel(r, text=label, width=125, anchor="w", font=font(12, "bold")).pack(side="left")
            e = ctk.CTkEntry(r, **ikw)
            e.insert(0, val)
            e.pack(side="left", fill="x", expand=True)
            if is_date:
                bind_thai_calendar(e, dlg)
            return e

        e_name = add_row("ชื่อ-สกุล *:", rec["full_name"])
        e_cid = add_row("เลขบัตร 13 หลัก:", rec["citizen_id"])
        e_amt = add_row("จำนวนเงิน (บาท) *:", f"{rec['amount'] / 100.0:.2f}")
        e_date = add_row("วันที่รับเงิน:", rec["paid_date"], is_date=True)
        e_note = add_row("หมายเหตุ:", rec["note"])

        def do_save():
            try:
                before = update_student_payment(
                    self.db_path,
                    pid,
                    {
                        "full_name": e_name.get().strip(),
                        "citizen_id": e_cid.get().strip(),
                        "amount": e_amt.get().strip(),
                        "paid_date": e_date.get().strip(),
                        "note": e_note.get().strip(),
                    },
                    operator=self._get_operator_name(),
                )
            except DuplicatePaymentError as dup_err:
                dlg.destroy()
                self._show_duplicate_record_dialog(str(dup_err), dup_err.existing_record)
                return
            except ValueError as exc:
                messagebox.showerror("ข้อมูลไม่ถูกต้อง", str(exc), parent=dlg)
                return

            if before["status"] == STATUS_DRAFT:
                self._push_undo([before])
            dlg.destroy()
            self.refresh_table()

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(16, 12))
        ctk.CTkButton(btns, text="ยกเลิก", width=90, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(12), command=dlg.destroy).pack(side="left")
        ctk.CTkButton(btns, text="บันทึกการแก้ไข", height=36, corner_radius=9, fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=do_save).pack(side="right", fill="x", expand=True, padx=(10, 0))

    def handle_bulk_edit(self):
        """แก้หลายแถวพร้อมกัน (เฉพาะรายการที่ติ๊กเลือกและยังไม่รับเงิน/ไม่ยกเลิก)"""
        target_ids = [
            int(r["payment_id"])
            for r in self._current_records
            if int(r["payment_id"]) in self.checked_payment_ids
            and r.get("status") not in (STATUS_PAID, STATUS_CANCELLED)
        ]
        if not target_ids:
            messagebox.showinfo("ไม่มีรายการที่แก้ไขได้", "กรุณาติ๊กเลือก (☑) รายการที่ยังไม่รับเงินอย่างน้อย 1 แถว")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("แก้ไขหลายแถวพร้อมกัน")
        dlg.geometry("450x310")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(
            dlg,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text=f"แก้ไขพร้อมกัน {len(target_ids)} แถว (เว้นว่างช่องที่ไม่ต้องการเปลี่ยน)",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(pady=(14, 10))

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=20)
        ikw = dict(height=34, corner_radius=8, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))

        r1 = ctk.CTkFrame(form, fg_color="transparent")
        r1.pack(fill="x", pady=4)
        ctk.CTkLabel(r1, text="จำนวนเงินใหม่ (บาท):", width=140, anchor="w", font=font(12, "bold")).pack(side="left")
        e_amt = ctk.CTkEntry(r1, placeholder_text="เว้นว่างหากไม่เปลี่ยน", **ikw)
        e_amt.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(form, fg_color="transparent")
        r2.pack(fill="x", pady=4)
        ctk.CTkLabel(r2, text="วันที่รับเงินใหม่:", width=140, anchor="w", font=font(12, "bold")).pack(side="left")
        e_date = ctk.CTkEntry(r2, placeholder_text="ดับเบิลคลิกเลือกปฏิทิน", **ikw)
        e_date.pack(side="left", fill="x", expand=True)
        bind_thai_calendar(e_date, dlg)

        r3 = ctk.CTkFrame(form, fg_color="transparent")
        r3.pack(fill="x", pady=4)
        ctk.CTkLabel(r3, text="หมายเหตุใหม่:", width=140, anchor="w", font=font(12, "bold")).pack(side="left")
        e_note = ctk.CTkEntry(r3, placeholder_text="เว้นว่างหากไม่เปลี่ยน", **ikw)
        e_note.pack(side="left", fill="x", expand=True)

        def do_apply():
            amt_v = e_amt.get().strip() or None
            date_v = e_date.get().strip() or None
            note_v = e_note.get().strip() or None
            if amt_v is None and date_v is None and note_v is None:
                messagebox.showwarning("ยังไม่ได้กรอกค่าใหม่", "กรุณากรอกอย่างน้อย 1 ช่องที่ต้องการแก้ไข", parent=dlg)
                return
            try:
                snaps = bulk_update_payments(
                    self.db_path,
                    target_ids,
                    amount=amt_v,
                    paid_date=date_v,
                    note=note_v,
                    operator=self._get_operator_name(),
                )
            except ValueError as exc:
                messagebox.showerror("ข้อมูลไม่ถูกต้อง", str(exc), parent=dlg)
                return

            draft_snaps = [s for s in snaps if s.get("status") == STATUS_DRAFT]
            if draft_snaps:
                self._push_undo(draft_snaps)
            dlg.destroy()
            self.refresh_table()
            messagebox.showinfo("แก้ไขสำเร็จ", f"อัปเดตข้อมูลเรียบร้อยจำนวน {len(snaps)} แถว")

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(16, 12))
        ctk.CTkButton(btns, text="ยกเลิก", width=90, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(12), command=dlg.destroy).pack(side="left")
        ctk.CTkButton(btns, text="บันทึกการแก้หลายแถว", height=36, corner_radius=9, fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=do_apply).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================
    # ดึงรายชื่อนักเรียนจากข้อมูลพื้นฐาน (Task 9)
    # ==========================================
    def handle_pull_from_master(self):
        master_students = get_master_students(self.db_path)
        if not master_students:
            messagebox.showinfo(
                "ยังไม่มีข้อมูลนักเรียน",
                "ยังไม่ได้นำเข้ารายชื่อนักเรียนเข้าสู่ระบบ\n\n"
                "กรุณาไปที่เมนู 'ข้อมูลพื้นฐาน' → แท็บ 'นำเข้าและจัดการทะเบียนนักเรียน (Excel / DMC)'\n"
                "เพื่อนำเข้าไฟล์นักเรียนก่อน แล้วจึงกลับมากดดึงรายชื่อที่นี่ครับ",
            )
            return

        self.open_pull_students_dialog(master_students)

    def open_pull_students_dialog(self, master_students: list):
        dialog = ctk.CTkToplevel(self)
        dialog.title("ดึงรายชื่อนักเรียนจากข้อมูลพื้นฐาน")
        dialog.geometry("540x560")
        dialog.configure(fg_color=COLORS["bg_canvas"])
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

        current_grade = self.combo_grade.get()
        current_sem = self.combo_semester.get()
        is_poor_menu = "ยากจน" in self.selected_expense_type

        outer = ctk.CTkFrame(
            dialog,
            corner_radius=18,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            outer,
            text="ดึงรายชื่อนักเรียนจากข้อมูลพื้นฐาน",
            font=font(18, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(pady=(16, 4))

        ctk.CTkLabel(
            outer,
            text=f"{self.selected_expense_type}  •  ภาคเรียน {current_sem}",
            font=font(12, "bold"),
            text_color=COLORS["text_secondary"],
        ).pack(pady=(0, 10))

        form = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        form.pack(fill="x", padx=18, pady=4)

        scope_var = ctk.StringVar(value="current_grade")
        only_poor_var = ctk.BooleanVar(value=is_poor_menu)
        replace_old_var = ctk.BooleanVar(value=True)
        rates_map = get_payment_rates(self.db_path, self.default_year, current_sem, self.selected_expense_type)
        use_grade_rates_var = ctk.BooleanVar(value=bool(rates_map))

        impact_box = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=("#FFFBEB", "#3B2D14"),
            border_width=1,
            border_color=("#FDE68A", "#785B1E"),
        )
        lbl_impact = ctk.CTkLabel(
            impact_box,
            text="",
            font=font(12),
            text_color=("#92400E", "#FDE68A"),
            justify="left",
            anchor="w",
        )
        lbl_impact.pack(fill="x", padx=14, pady=10)

        def _build_filtered_candidates(amt_val: float = 1.0, paid_date: str = "") -> list[dict]:
            teachers_map = get_all_homeroom_teachers(self.db_path)
            fallback_teacher = self.entry_teacher.get().strip()
            out = []
            for st in master_students:
                if only_poor_var.get() and not st.get("is_poor"):
                    continue
                target_grade = st["grade_level"]
                if scope_var.get() == "current_grade" and target_grade != current_grade:
                    continue
                teacher_for_grade = teachers_map.get(target_grade, "") or (
                    fallback_teacher if target_grade == current_grade else ""
                )
                grade_amt = amt_val
                if use_grade_rates_var.get() and target_grade in rates_map:
                    grade_amt = rates_map[target_grade]["rate_satang"] / 100.0
                out.append({
                    "expense_type": self.selected_expense_type,
                    "citizen_id": st["citizen_id"],
                    "student_id": st["student_id"],
                    "student_key": st.get("student_key", ""),
                    "full_name": st["full_name"],
                    "grade_level": target_grade,
                    "semester": current_sem,
                    "amount": grade_amt,
                    "paid_date": paid_date,
                    "teacher_name": teacher_for_grade,
                    "note": st.get("note", ""),
                })
            return out

        def _update_impact_preview():
            cands = _build_filtered_candidates()
            scope_grade = current_grade if scope_var.get() == "current_grade" else None
            imp = preview_pull_impact(
                self.db_path,
                expense_type=self.selected_expense_type,
                semester=current_sem,
                grade_level=scope_grade,
                new_records=cands,
                replace_existing=replace_old_var.get(),
            )
            filter_desc = "เฉพาะเด็กยากจน" if only_poor_var.get() else "นักเรียนทุกคน"
            lines = [
                f"สรุปก่อนยืนยัน: ระดับชั้น {imp['grade_level']} | ตัวกรอง: {filter_desc}",
                f"• จะลบรายการที่ยังไม่จ่ายในขอบเขตนี้: {imp['will_delete_count']} รายการ",
                f"• ปกป้องรายการที่ 'รับเงินแล้ว' (จะไม่ถูกลบ): {imp['protected_paid_count']} รายการ",
                f"• จะเพิ่มใหม่: {imp['will_add_count']} รายการ  (ข้ามรายการซ้ำ/จ่ายแล้ว: {imp['will_skip_duplicate_count']} รายการ)",
                f"• รายการนอกขอบเขตที่ปลอดภัยไม่ถูกแตะต้อง: {imp['outside_scope_count']} รายการ",
            ]
            lbl_impact.configure(text="\n".join(lines))

        ctk.CTkRadioButton(
            form,
            text=f"ดึงเฉพาะชั้นที่กำลังเลือก ({current_grade})",
            variable=scope_var,
            value="current_grade",
            font=font(13),
            fg_color=COLORS["primary"],
            command=_update_impact_preview,
        ).pack(anchor="w", padx=16, pady=(10, 4))
        ctk.CTkRadioButton(
            form,
            text="ดึงทุกชั้นเรียนในทะเบียนกลาง (แยกตามชั้น อนุบาล 1 – ป.6 อัตโนมัติ)",
            variable=scope_var,
            value="all_grades",
            font=font(13),
            fg_color=COLORS["primary"],
            command=_update_impact_preview,
        ).pack(anchor="w", padx=16, pady=4)

        ctk.CTkCheckBox(
            form,
            text="กรองเฉพาะนักเรียนที่ระบุว่า 'เด็กยากจน'",
            variable=only_poor_var,
            font=font(13, "bold"),
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            command=_update_impact_preview,
        ).pack(anchor="w", padx=16, pady=(6, 4))

        ctk.CTkCheckBox(
            form,
            text="ล้างรายการที่ยังไม่จ่ายในขอบเขตนี้ก่อนดึงใหม่ (ปกป้องรายการจ่ายแล้วไว้เสมอ)",
            variable=replace_old_var,
            font=font(12),
            fg_color=COLORS["primary"],
            command=_update_impact_preview,
        ).pack(anchor="w", padx=16, pady=(2, 4))

        if rates_map:
            ctk.CTkCheckBox(
                form,
                text=f"ใช้อัตราเงินที่ตั้งไว้ตามแต่ละชั้นอัตโนมัติ (ตั้งไว้แล้ว {len(rates_map)} ชั้น)",
                variable=use_grade_rates_var,
                font=font(12, "bold"),
                fg_color=COLORS["emerald"],
                hover_color=COLORS["emerald_hover"],
            ).pack(anchor="w", padx=16, pady=(2, 8))

        r_amt = ctk.CTkFrame(form, fg_color="transparent")
        r_amt.pack(fill="x", padx=16, pady=(4, 6))
        ctk.CTkLabel(r_amt, text="จำนวนเงินต่อคน (บาท) *:", width=165, anchor="w", font=font(13, "bold")).pack(side="left")
        ent_amt = ctk.CTkEntry(r_amt, placeholder_text="เช่น 400 หรือ 500", height=34, corner_radius=9, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))
        default_pull_amt = (
            f"{rates_map[current_grade]['rate_satang'] / 100.0:.2f}"
            if current_grade in rates_map
            else ("500" if is_poor_menu else "400")
        )
        ent_amt.insert(0, default_pull_amt)
        ent_amt.pack(side="left", fill="x", expand=True)

        r_date = ctk.CTkFrame(form, fg_color="transparent")
        r_date.pack(fill="x", padx=16, pady=(4, 12))
        ctk.CTkLabel(r_date, text="วันที่รับเงิน (เลขไทย):", width=165, anchor="w", font=font(13), text_color=COLORS["text_secondary"]).pack(side="left")
        ent_date = ctk.CTkEntry(r_date, placeholder_text="ดับเบิลคลิกเพื่อเลือกจากปฏิทิน", height=34, corner_radius=9, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))
        ent_date.pack(side="left", fill="x", expand=True)
        bind_thai_calendar(ent_date, dialog)

        impact_box.pack(fill="x", padx=18, pady=(8, 4))
        _update_impact_preview()

        def confirm_pull():
            filtered = _build_filtered_candidates(amt_val=ent_amt.get().strip(), paid_date=ent_date.get().strip())
            if not filtered:
                messagebox.showwarning("ไม่พบข้อมูลตามเงื่อนไข", "ไม่มีรายชื่อนักเรียนที่ตรงกับเงื่อนไขที่เลือก", parent=dialog)
                return

            scope_grade = current_grade if scope_var.get() == "current_grade" else None
            try:
                res = replace_payments_transactional(
                    self.db_path,
                    expense_type=self.selected_expense_type,
                    semester=current_sem,
                    grade_level=scope_grade,
                    new_records=filtered,
                    replace_existing=replace_old_var.get(),
                    operator=self._get_operator_name(),
                    run_auto_backup=True,
                )
            except Exception as exc:
                messagebox.showerror("ดึงรายชื่อไม่สำเร็จ (ย้อนกลับข้อมูลเดิมแล้ว)", str(exc), parent=dialog)
                return

            dialog.destroy()
            self.refresh_table(reset_checks=True)
            messagebox.showinfo(
                "ดึงรายชื่อสำเร็จ",
                f"สำรองฐานข้อมูลเดิมอัตโนมัติ และอัปเดตข้อมูลในธุรกรรมเดียวเรียบร้อยแล้ว:\n"
                f"• ลบรายการยังไม่จ่ายเดิม: {res['deleted']} รายการ\n"
                f"• เพิ่มรายชื่อใหม่: {res['inserted']} รายการ\n"
                f"• ข้ามรายการซ้ำ/รับเงินแล้ว: {res['skipped']} รายการ",
            )

        btn_wrap = ctk.CTkFrame(outer, fg_color="transparent")
        btn_wrap.pack(fill="x", padx=18, pady=(12, 12))
        ctk.CTkButton(btn_wrap, text="ยกเลิก", width=105, height=40, corner_radius=10, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], border_width=1, border_color=COLORS["border_glass"], font=font(13), command=dialog.destroy).pack(side="left")
        ctk.CTkButton(btn_wrap, text="ยืนยันดึงรายชื่อนักเรียน", height=40, corner_radius=10, fg_color=COLORS["emerald"], hover_color=COLORS["emerald_hover"], text_color=COLORS["text_on_accent"], font=font(14, "bold"), command=confirm_pull).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================
    # ซิงก์ครู / เพิ่ม / ลบ / สถานะรับเงินจริง
    # ==========================================
    def _sync_teacher_if_edited(self):
        teacher = self.entry_teacher.get().strip()
        if teacher:
            save_homeroom_teacher(self.db_path, self.combo_grade.get(), teacher)

    def _show_duplicate_record_dialog(self, message: str, existing: dict):
        dlg = ctk.CTkToplevel(self)
        dlg.title("พบรายการนักเรียนซ้ำในระบบ")
        dlg.geometry("480x320")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(dlg, corner_radius=16, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(card, text="ไม่สามารถเพิ่มได้ — พบรายการซ้ำในระบบ", font=font(16, "bold"), text_color=COLORS["danger_text"]).pack(pady=(16, 4))
        ctk.CTkLabel(card, text=message, font=font(12), text_color=COLORS["text_secondary"], wraplength=410, justify="center").pack(pady=(0, 10))

        detail_box = ctk.CTkFrame(card, corner_radius=10, fg_color=COLORS["glass_subtle"], border_width=1, border_color=COLORS["border_subtle"])
        detail_box.pack(fill="x", padx=18, pady=4)

        status_th = STATUS_LABELS.get(existing.get("status", "draft"), existing.get("status", ""))
        baht_val = (existing.get("amount", 0) or 0) / 100.0
        detail_txt = (
            f"ข้อมูลรายการเดิมที่มีอยู่แล้ว:\n"
            f"• ชื่อ-สกุล: {existing.get('full_name', '')}\n"
            f"• เลขประจำตัว: {existing.get('citizen_id', '') or '-'}\n"
            f"• ชั้น: {existing.get('grade_level', '')}  |  ภาคเรียน: {existing.get('semester', '')} (งวด {existing.get('installment', '1')})\n"
            f"• จำนวนเงิน: {baht_val:,.2f} บาท  |  สถานะ: {status_th}  |  วันที่รับ: {existing.get('paid_date') or '-'}"
        )
        ctk.CTkLabel(detail_box, text=detail_txt, font=font(12), text_color=COLORS["text_primary"], justify="left", anchor="w").pack(fill="x", padx=14, pady=10)

        def jump_to_existing():
            if existing.get("grade_level") in GRADE_LEVELS:
                self.combo_grade.set(existing["grade_level"])
            if existing.get("semester"):
                self.combo_semester.set(existing["semester"])
            dlg.destroy()
            self.refresh_table(reset_checks=True)
            target_pid = int(existing["payment_id"])
            for iid in self.tree.get_children():
                if int(self.tree.item(iid, "tags")[0]) == target_pid:
                    self.tree.selection_set(iid)
                    self.tree.see(iid)
                    break

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(14, 12))
        ctk.CTkButton(btn_row, text="เปิดดูรายการเดิมในตาราง", height=36, corner_radius=9, fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=jump_to_existing).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(btn_row, text="ปิด", width=85, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(13), command=dlg.destroy).pack(side="right")

    def handle_add(self):
        name = self.entry_name.get().strip()
        cid = self.entry_cid.get().strip()
        amt_str = self.entry_amount.get().strip()

        teacher = self.entry_teacher.get().strip()
        if teacher:
            save_homeroom_teacher(self.db_path, self.combo_grade.get(), teacher)

        try:
            add_student_payment(
                self.db_path,
                {
                    "expense_type": self.selected_expense_type,
                    "citizen_id": cid,
                    "full_name": name,
                    "grade_level": self.combo_grade.get(),
                    "semester": self.combo_semester.get(),
                    "amount": amt_str,
                    "paid_date": self.entry_date.get().strip(),
                    "teacher_name": teacher,
                    "note": self.entry_note.get().strip(),
                },
                operator=self._get_operator_name(),
            )
        except DuplicatePaymentError as dup_err:
            self._show_duplicate_record_dialog(str(dup_err), dup_err.existing_record)
            return
        except ValueError as val_err:
            messagebox.showerror("ข้อมูลไม่ถูกต้อง", str(val_err))
            return

        self.entry_name.delete(0, "end")
        self.entry_cid.delete(0, "end")
        self.entry_amount.delete(0, "end")
        self.entry_note.delete(0, "end")
        self.refresh_table()

    def handle_delete(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("ยังไม่ได้เลือกรายการ", "กรุณาคลิกเลือกแถวฉบับร่างที่ต้องการลบ")
            return
        payment_id = int(self.tree.item(sel[0])["tags"][0])
        snap = get_payment_by_id(self.db_path, payment_id)
        if not messagebox.askyesno("ยืนยันการลบฉบับร่าง", "ต้องการลบรายการฉบับร่างนี้ใช่หรือไม่?"):
            return
        try:
            delete_student_payment(self.db_path, payment_id, operator=self._get_operator_name())
        except ValueError as exc:
            messagebox.showwarning("ไม่สามารถลบรายการนี้ได้", str(exc))
            return
        if snap and snap.get("status") == STATUS_DRAFT:
            self._push_undo([snap])
        self.checked_payment_ids.discard(payment_id)
        self._known_payment_ids.discard(payment_id)
        self.refresh_table()

    def handle_confirm_paid(self):
        target_ids = [
            int(r["payment_id"])
            for r in self._current_records
            if int(r["payment_id"]) in self.checked_payment_ids and r.get("status") != STATUS_CANCELLED
        ]
        if not target_ids:
            messagebox.showwarning("ยังไม่ได้เลือกรายการ", "กรุณาติ๊กเลือก (☑) นักเรียนที่รับเงินแล้วอย่างน้อย 1 คน")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("ยืนยันรับเงินจริง")
        dlg.geometry("420x230")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(dlg, corner_radius=16, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(card, text=f"ยืนยันรับเงินแล้วจำนวน {len(target_ids)} คน", font=font(16, "bold"), text_color=COLORS["text_emerald"]).pack(pady=(16, 4))
        ctk.CTkLabel(card, text="รายการที่ยืนยันรับเงินแล้วจะถูกล็อกไม่ให้ลบ (หากผิดพลาดให้ใช้ยกเลิกพร้อมเหตุผล)", font=font(11), text_color=COLORS["text_secondary"], wraplength=360).pack(pady=(0, 12))

        row_d = ctk.CTkFrame(card, fg_color="transparent")
        row_d.pack(fill="x", padx=20, pady=4)
        ctk.CTkLabel(row_d, text="วันที่รับเงิน *:", font=font(13, "bold")).pack(side="left", padx=(0, 8))
        ent_paid = ctk.CTkEntry(row_d, height=36, corner_radius=9, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))
        ent_paid.insert(0, format_thai_short_date(date.today()))
        ent_paid.pack(side="left", fill="x", expand=True)
        bind_thai_calendar(ent_paid, dlg)

        def do_confirm():
            try:
                cnt = confirm_payments_paid(self.db_path, target_ids, paid_date=ent_paid.get().strip(), operator=self._get_operator_name())
            except ValueError as exc:
                messagebox.showerror("วันที่ไม่ถูกต้อง", str(exc), parent=dlg)
                return
            dlg.destroy()
            self.refresh_table()
            messagebox.showinfo("บันทึกสำเร็จ", f"ยืนยันสถานะ 'รับเงินแล้ว' เรียบร้อยจำนวน {cnt} รายการ")

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(16, 12))
        ctk.CTkButton(btns, text="ยกเลิก", width=90, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(13), command=dlg.destroy).pack(side="left")
        ctk.CTkButton(btns, text="ยืนยันรับเงินแล้ว", height=36, corner_radius=9, fg_color=COLORS["emerald"], hover_color=COLORS["emerald_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=do_confirm).pack(side="right", fill="x", expand=True, padx=(10, 0))

    def handle_set_pending(self):
        target_ids = [
            int(r["payment_id"])
            for r in self._current_records
            if int(r["payment_id"]) in self.checked_payment_ids
            and r.get("status") not in (STATUS_PAID, STATUS_CANCELLED)
        ]
        if not target_ids:
            messagebox.showinfo("ไม่มีรายการที่เปลี่ยนได้", "กรุณาติ๊กเลือกรายการสถานะเตรียมเอกสารหรือรอตรวจสอบก่อน")
            return
        cnt = set_payments_pending(self.db_path, target_ids, operator=self._get_operator_name())
        self.refresh_table()
        messagebox.showinfo("อัปเดตสถานะสำเร็จ", f"ตั้งเป็นสถานะ 'รอรับเงิน' (ตรวจสอบแล้ว) จำนวน {cnt} รายการ")

    def handle_cancel_payment(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("ยังไม่ได้เลือกรายการ", "กรุณาคลิกเลือกแถวที่ต้องการยกเลิก")
            return
        payment_id = int(self.tree.item(sel[0])["tags"][0])
        rec = next((r for r in self._current_records if int(r["payment_id"]) == payment_id), None)
        if not rec:
            return
        if rec.get("status") == STATUS_CANCELLED:
            messagebox.showinfo("ยกเลิกแล้ว", "รายการนี้ถูกยกเลิกไปแล้ว")
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title("ยกเลิกรายการจ่ายเงิน")
        dlg.geometry("450x250")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(dlg, corner_radius=16, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(card, text=f"ยกเลิกรายการ: {rec['full_name']}", font=font(15, "bold"), text_color=COLORS["danger_text"]).pack(pady=(16, 4))
        ctk.CTkLabel(card, text="ระบบจะเก็บประวัติเดิมไว้ตรวจสอบย้อนหลัง และไม่นำรายการนี้ไปนับยอดจ่ายจริง", font=font(11), text_color=COLORS["text_secondary"], wraplength=390).pack(pady=(0, 12))

        ent_reason = ctk.CTkEntry(card, placeholder_text="ระบุเหตุผลการยกเลิก * (เช่น นักเรียนย้ายออก / กรอกยอดผิด)", height=38, corner_radius=9, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(13))
        ent_reason.pack(fill="x", padx=20, pady=4)

        def do_cancel():
            try:
                cancel_student_payment(self.db_path, payment_id, reason=ent_reason.get().strip(), operator=self._get_operator_name())
            except ValueError as exc:
                messagebox.showwarning("กรุณาระบุเหตุผล", str(exc), parent=dlg)
                return
            self.checked_payment_ids.discard(payment_id)
            dlg.destroy()
            self.refresh_table()

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(16, 12))
        ctk.CTkButton(btns, text="ปิด", width=90, height=36, corner_radius=9, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], font=font(13), command=dlg.destroy).pack(side="left")
        ctk.CTkButton(btns, text="ยืนยันยกเลิกรายการ", height=36, corner_radius=9, fg_color=COLORS["pdf_rose"], hover_color=COLORS["pdf_rose_hover"], text_color=COLORS["text_on_accent"], font=font(13, "bold"), command=do_cancel).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================
    # การติ๊กเลือกส่งออก + ดับเบิลคลิกแก้ไข + วาดตาราง
    # ==========================================
    def _toggle_item_check(self, item_iid: str):
        if not item_iid:
            return
        tags = self.tree.item(item_iid, "tags")
        if not tags:
            return
        pid = int(tags[0])
        rec = next((r for r in self._current_records if int(r["payment_id"]) == pid), None)
        if rec and rec.get("status") == STATUS_CANCELLED:
            return
        if pid in self.checked_payment_ids:
            self.checked_payment_ids.remove(pid)
        else:
            self.checked_payment_ids.add(pid)
        self._redraw_tree_rows()

    def _on_tree_click(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.tree.identify_column(event.x)
        if col == "#1":
            item_iid = self.tree.identify_row(event.y)
            if item_iid:
                self._toggle_item_check(item_iid)

    def _on_tree_double_click(self, event):
        col = self.tree.identify_column(event.x)
        item_iid = self.tree.identify_row(event.y)
        if not item_iid:
            return
        if col == "#1":
            self._toggle_item_check(item_iid)
        else:
            self.tree.selection_set(item_iid)
            self.handle_edit_selected()

    def _on_tree_space(self, _event):
        sel = self.tree.selection()
        if sel:
            self._toggle_item_check(sel[0])

    def select_all_for_export(self):
        self.checked_payment_ids = {
            int(r["payment_id"]) for r in self._current_records if r.get("status") != STATUS_CANCELLED
        }
        self._redraw_tree_rows()

    def deselect_all_for_export(self):
        self.checked_payment_ids.clear()
        self._redraw_tree_rows()

    def toggle_all_for_export(self):
        active_ids = {
            int(r["payment_id"]) for r in self._current_records if r.get("status") != STATUS_CANCELLED
        }
        if active_ids and active_ids.issubset(self.checked_payment_ids):
            self.deselect_all_for_export()
        else:
            self.select_all_for_export()

    def _redraw_tree_rows(self):
        selected_iid = self.tree.selection()
        selected_pid = int(self.tree.item(selected_iid[0])["tags"][0]) if selected_iid else None

        for r in self.tree.get_children():
            self.tree.delete(r)

        keyword = self.entry_search.get().strip().lower() if hasattr(self, "entry_search") else ""
        mask_on = bool(self.var_mask_id.get())

        filtered = list(self._current_records)
        if keyword:
            filtered = [
                r
                for r in filtered
                if keyword in (r.get("full_name") or "").lower()
                or keyword in (r.get("citizen_id") or "").lower()
                or keyword in (r.get("note") or "").lower()
                or keyword in STATUS_LABELS.get(r.get("status", ""), "").lower()
            ]

        # เรียงลำดับตามคอลัมน์ที่เลือก
        if self._sort_col:
            key_funcs = {
                "no": lambda r: int(r["payment_id"]),
                "name": lambda r: (r.get("full_name") or "").lower(),
                "cid": lambda r: (r.get("citizen_id") or "").lower(),
                "amount": lambda r: int(r.get("amount") or 0),
                "date": lambda r: (r.get("paid_date") or ""),
                "status": lambda r: (r.get("status") or ""),
                "note": lambda r: (r.get("note") or "").lower(),
            }
            kf = key_funcs.get(self._sort_col)
            if kf:
                filtered.sort(key=kf, reverse=self._sort_desc)

        self._displayed_records = filtered

        selected_count = 0
        selected_satang = 0
        paid_count = 0
        paid_satang = 0
        review_count = 0
        restore_iid = None

        for rec in self._current_records:
            pid = int(rec["payment_id"])
            status = rec.get("status", STATUS_DRAFT)
            if rec.get("needs_review"):
                review_count += 1
            if status == STATUS_PAID:
                paid_count += 1
                paid_satang += rec["amount"]
            if pid in self.checked_payment_ids and status != STATUS_CANCELLED:
                selected_count += 1
                selected_satang += rec["amount"]

        for idx, rec in enumerate(filtered, start=1):
            pid = int(rec["payment_id"])
            status = rec.get("status", STATUS_DRAFT)
            is_cancelled = status == STATUS_CANCELLED
            is_checked = (pid in self.checked_payment_ids) and not is_cancelled

            status_disp = STATUS_DISPLAY_BADGES.get(status, status)
            if rec.get("needs_review") and status == STATUS_PENDING:
                status_disp = "◐ รอรับเงิน (ตรวจ)"

            note_disp = rec.get("note", "")
            if is_cancelled and rec.get("cancel_reason"):
                note_disp = f"[ยกเลิก: {rec['cancel_reason']}]"

            raw_cid = rec.get("citizen_id", "")
            cid_disp = mask_citizen_id(raw_cid) if mask_on else format_citizen_id(raw_cid)

            stripe = "odd" if idx % 2 == 1 else "even"
            row_tags = [pid, stripe]
            if is_cancelled:
                row_tags.append("status_cancelled")
            elif not is_checked:
                row_tags.append("unchecked")
            elif status == STATUS_PAID:
                row_tags.append("status_paid")
            elif status == STATUS_PENDING:
                row_tags.append("status_pending")

            iid = self.tree.insert(
                "",
                "end",
                values=(
                    "—" if is_cancelled else ("☑" if is_checked else "☐"),
                    idx,
                    rec["full_name"],
                    cid_disp,
                    f"{rec['amount'] / 100.0:,.2f}",
                    rec["paid_date"],
                    status_disp,
                    note_disp,
                ),
                tags=tuple(row_tags),
            )
            if pid == selected_pid:
                restore_iid = iid

        if restore_iid:
            self.tree.selection_set(restore_iid)

        if review_count > 0:
            self.lbl_review_banner.configure(
                text=f"พบข้อมูลเก่าจำนวน {review_count} รายการที่รอตรวจสอบสถานะ — กรุณาตรวจสอบและกด '✓ รับเงินแล้ว' หรือ 'รอรับเงิน' ก่อนนับเป็นยอดจ่ายจริง"
            )
            if not self.review_banner.winfo_ismapped():
                self.review_banner.pack(fill="x", padx=10, pady=(0, 6))
        else:
            if self.review_banner.winfo_ismapped():
                self.review_banner.pack_forget()

        active_total = sum(1 for r in self._current_records if r.get("status") != STATUS_CANCELLED)
        self.lbl_summary.configure(
            text=(
                f"ส่งออก {selected_count}/{active_total} คน ({selected_satang / 100.0:,.2f} บ.)  •  "
                f"รับเงินจริง {paid_count} คน ({paid_satang / 100.0:,.2f} บ.)"
            )
        )

    def get_current_context(self, only_checked: bool = False):
        self.school_info = get_school_info(self.db_path) or {}
        grade = self.combo_grade.get()
        sem_full = self.combo_semester.get()
        sem_only = sem_full.split("/")[0] if "/" in sem_full else sem_full
        records = get_filtered_payments(
            self.db_path,
            expense_type=self.selected_expense_type,
            grade_level=grade,
            semester=sem_full,
        )

        if only_checked:
            records = [
                r
                for r in records
                if int(r["payment_id"]) in self.checked_payment_ids and r.get("status") != STATUS_CANCELLED
            ]

        master_teacher = get_homeroom_teacher(self.db_path, grade)
        typed_teacher = self.entry_teacher.get().strip()
        teacher = typed_teacher or master_teacher
        if not teacher and records:
            teacher = records[-1].get("teacher_name", "")

        filter_meta = {
            "expense_type": self.selected_expense_type,
            "grade_level": grade,
            "semester": sem_only,
            "teacher_name": teacher,
            "teachers_map": get_all_homeroom_teachers(self.db_path),
        }
        return self.school_info, filter_meta, records

    def refresh_table(self, reset_checks: bool = False):
        grade = self.combo_grade.get()
        sem_full = self.combo_semester.get()
        records = get_filtered_payments(
            self.db_path,
            expense_type=self.selected_expense_type,
            grade_level=grade,
            semester=sem_full,
        )
        self._current_records = records
        active_ids = {int(r["payment_id"]) for r in records if r.get("status") != STATUS_CANCELLED}

        if reset_checks:
            self.checked_payment_ids = set(active_ids)
        else:
            new_ids = active_ids - self._known_payment_ids
            self.checked_payment_ids = (self.checked_payment_ids & active_ids) | new_ids

        self._known_payment_ids = {int(r["payment_id"]) for r in records}
        self._redraw_tree_rows()

        master_teacher = get_homeroom_teacher(self.db_path, grade)
        fallback_teacher = records[-1].get("teacher_name", "") if records else ""
        resolved_teacher = master_teacher or fallback_teacher
        self.entry_teacher.delete(0, "end")
        if resolved_teacher:
            self.entry_teacher.insert(0, resolved_teacher)

        # เติมจำนวนเงินอัตโนมัติตามอัตราเงินที่ตั้งไว้ในหน้าตั้งอัตรา (Task 16)
        current_scope = (grade, sem_full)
        rate_satang = get_rate_for_grade(
            self.db_path,
            self.default_year,
            sem_full,
            self.selected_expense_type,
            grade,
        )
        if rate_satang is not None and (
            current_scope != self._last_auto_rate_scope or not self.entry_amount.get().strip()
        ):
            self.entry_amount.delete(0, "end")
            self.entry_amount.insert(0, f"{rate_satang / 100.0:.2f}")
        self._last_auto_rate_scope = current_scope

    # ==========================================
    # ส่งออกเอกสาร + เปิดโฟลเดอร์ / พิมพ์โดยตรงหลังส่งออก (Task 15)
    # ==========================================
    def _show_export_success_dialog(self, label: str, output_path: str):
        dlg = ctk.CTkToplevel(self)
        dlg.title(f"ส่งออกไฟล์ {label} สำเร็จ")
        dlg.geometry("480x230")
        dlg.configure(fg_color=COLORS["bg_canvas"])
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        card = ctk.CTkFrame(dlg, corner_radius=16, fg_color=COLORS["glass_card"], border_width=1, border_color=COLORS["border_glass"])
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(card, text=f"✓ ส่งออกไฟล์ {label} เรียบร้อยแล้ว", font=font(16, "bold"), text_color=COLORS["text_emerald"]).pack(pady=(16, 6))
        ctk.CTkLabel(card, text=output_path, font=font(11), text_color=COLORS["text_secondary"], wraplength=420).pack(pady=(0, 14))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(4, 12))

        ctk.CTkButton(
            btn_row,
            text="เปิดโฟลเดอร์",
            width=110,
            height=36,
            corner_radius=9,
            fg_color=COLORS["glass_accent"],
            hover_color=COLORS["border_accent"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(12, "bold"),
            command=lambda: _open_path_in_os(os.path.dirname(os.path.abspath(output_path))),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btn_row,
            text="เปิดไฟล์",
            width=90,
            height=36,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=lambda: _open_path_in_os(output_path),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btn_row,
            text="พิมพ์โดยตรง",
            width=105,
            height=36,
            corner_radius=9,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(12, "bold"),
            command=lambda: self._try_direct_print(output_path, dlg),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btn_row,
            text="ปิด",
            width=70,
            height=36,
            corner_radius=9,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            font=font(12),
            command=dlg.destroy,
        ).pack(side="right")

    def _try_direct_print(self, file_path: str, parent_dlg):
        try:
            _print_file_in_os(file_path)
            messagebox.showinfo("ส่งพิมพ์แล้ว", "ส่งไฟล์ไปยังเครื่องพิมพ์เริ่มต้นเรียบร้อยแล้ว", parent=parent_dlg)
        except Exception as exc:
            messagebox.showwarning("ไม่สามารถพิมพ์โดยตรงได้", f"กรุณากด 'เปิดไฟล์' แล้วสั่งพิมพ์จากโปรแกรมอ่านไฟล์:\n{exc}", parent=parent_dlg)

    def _open_export_preview(self, export_format: str, ext: str, filetypes: list, exporter_func, label: str):
        school_info, filter_meta, all_records = self.get_current_context(only_checked=False)
        active_records = [r for r in all_records if r.get("status") != STATUS_CANCELLED]
        if not active_records:
            messagebox.showwarning("ไม่มีข้อมูล", "ไม่มีรายการนักเรียนที่ใช้งานอยู่ในระดับชั้นที่เลือก")
            return

        records = [r for r in active_records if int(r["payment_id"]) in self.checked_payment_ids]
        if not records:
            messagebox.showwarning("ยังไม่ได้เลือกนักเรียน", "กรุณาติ๊กเลือก (☑) นักเรียนอย่างน้อย 1 คนที่ต้องการส่งออกเอกสาร")
            return

        def confirm_save(preview_dialog, pdf_options=None):
            path = filedialog.asksaveasfilename(
                parent=preview_dialog,
                defaultextension=ext,
                filetypes=filetypes,
                initialfile=f"หลักฐานการจ่ายเงิน_{filter_meta['grade_level']}{ext}",
            )
            if not path:
                return
            try:
                if export_format == "pdf":
                    exporter_func(path, school_info, filter_meta, records, pdf_options=pdf_options)
                else:
                    exporter_func(path, school_info, filter_meta, records)

                total_satang = sum(int(r.get("amount", 0) or 0) for r in records)
                log_export_event(
                    self.db_path,
                    export_format=export_format,
                    expense_type=self.selected_expense_type,
                    grade_level=filter_meta["grade_level"],
                    semester=self.combo_semester.get(),
                    record_count=len(records),
                    total_satang=total_satang,
                    output_path=path,
                    options=pdf_options if export_format == "pdf" else None,
                    operator=self._get_operator_name(),
                )
                preview_dialog.destroy()
                self._show_export_success_dialog(label, path)
            except Exception as e:
                messagebox.showerror("ข้อผิดพลาด", f"ไม่สามารถส่งออกไฟล์ {label} ได้:\n{e}", parent=preview_dialog)

        ExportPreviewDialog(
            self,
            export_format=export_format,
            school_info=school_info,
            filter_meta=filter_meta,
            records=records,
            on_confirm=confirm_save,
        )

    def export_pdf(self):
        self._open_export_preview("pdf", ".pdf", [("PDF File", "*.pdf")], export_payment_pdf, "PDF")

    def export_word(self):
        self._open_export_preview("word", ".docx", [("Word Document", "*.docx")], export_payment_word, "Word")

    def export_excel(self):
        self._open_export_preview("excel", ".xlsx", [("Excel Workbook", "*.xlsx")], export_payment_excel, "Excel")
