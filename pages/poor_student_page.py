import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
from database.db_manager import (
    add_student_payment,
    bulk_add_student_payments,
    get_filtered_payments,
    delete_student_payment,
    get_school_info,
)
from exporters.export_pdf import export_payment_pdf
from exporters.export_word import export_payment_word
from exporters.export_excel import export_payment_excel
from exporters.import_excel import inspect_and_read_excel
from utils.ui_theme import COLORS, configure_glass_treeview_style, font

# ระดับชั้นที่รองรับ (เฉพาะอนุบาล 1-3 และ ป.1-ป.6 ตามข้อมูลจริงในระบบ DMC)
GRADE_LEVELS = ["อนุบาล 1", "อนุบาล 2", "อนุบาล 3", "ป.1", "ป.2", "ป.3", "ป.4", "ป.5", "ป.6"]


class PoorStudentPage(ctk.CTkFrame):
    def __init__(self, master, db_path, selected_expense_type: str):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.selected_expense_type = selected_expense_type
        self.school_info = get_school_info(db_path) or {}
        self.default_year = self.school_info.get("academic_year", "2569")

        self.build_ui()
        self.refresh_table()

    def build_ui(self):
        # --- ส่วนที่ 1: การ์ดหัวข้อประเภทเงิน + ตัวกรอง + ปุ่มนำเข้า DMC ---
        filter_card = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        filter_card.pack(fill="x", padx=12, pady=(8, 8))

        top_header = ctk.CTkFrame(filter_card, fg_color="transparent")
        top_header.pack(fill="x", padx=16, pady=(12, 8))

        # ป้ายชื่อประเภทเงินแบบ Glass Pill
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
            text=f"☑  {self.selected_expense_type}",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(padx=14, pady=6)

        ctk.CTkButton(
            top_header,
            text="นำเข้าจากไฟล์ Excel / DMC (.xlsx)",
            width=225,
            height=36,
            corner_radius=10,
            fg_color=COLORS["import_teal"],
            hover_color=COLORS["import_teal_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_import_excel,
        ).pack(side="right")

        # ตัวกรองระดับชั้น / ภาคเรียน / ครูประจำชั้น
        f_row = ctk.CTkFrame(filter_card, fg_color="transparent")
        f_row.pack(fill="x", padx=16, pady=(2, 12))

        ctk.CTkLabel(f_row, text="ระดับชั้น", font=font(13, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 6))
        self.combo_grade = ctk.CTkComboBox(
            f_row,
            values=GRADE_LEVELS,
            width=118,
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(13),
            dropdown_font=font(13),
            command=lambda _: self.refresh_table(),
        )
        self.combo_grade.set("ป.2")
        self.combo_grade.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(f_row, text="ภาคเรียน", font=font(13, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 6))
        self.combo_semester = ctk.CTkComboBox(
            f_row,
            values=[f"1/{self.default_year}", f"2/{self.default_year}"],
            width=108,
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(13),
            dropdown_font=font(13),
            command=lambda _: self.refresh_table(),
        )
        self.combo_semester.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(f_row, text="ครูประจำชั้น", font=font(13, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 6))
        self.entry_teacher = ctk.CTkEntry(
            f_row,
            placeholder_text="ชื่อ-สกุล ครูประจำชั้น (ลงนามท้ายเอกสาร)",
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )
        self.entry_teacher.pack(side="left", fill="x", expand=True)

        # --- ส่วนที่ 2: การ์ดเพิ่มรายชื่อนักเรียนรายบุคคล ---
        add_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        add_card.pack(fill="x", padx=12, pady=(0, 8))

        ctk.CTkLabel(
            add_card,
            text="เพิ่มรายชื่อนักเรียนรายบุคคล",
            font=font(12, "bold"),
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", padx=16, pady=(8, 2))

        row_add = ctk.CTkFrame(add_card, fg_color="transparent")
        row_add.pack(fill="x", padx=16, pady=(2, 12))

        input_kwargs = dict(
            height=36,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )

        self.entry_name = ctk.CTkEntry(row_add, placeholder_text="ชื่อ-สกุล นักเรียน *", width=215, **input_kwargs)
        self.entry_name.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.entry_cid = ctk.CTkEntry(row_add, placeholder_text="เลขบัตรประชาชน 13 หลัก *", width=165, **input_kwargs)
        self.entry_cid.pack(side="left", padx=(0, 6))

        self.entry_amount = ctk.CTkEntry(row_add, placeholder_text="จำนวนเงิน *", width=95, **input_kwargs)
        self.entry_amount.pack(side="left", padx=(0, 6))

        self.entry_date = ctk.CTkEntry(row_add, placeholder_text="วันที่รับ (เช่น ๑๔ พ.ค. ๖๙)", width=140, **input_kwargs)
        self.entry_date.pack(side="left", padx=(0, 6))

        self.entry_note = ctk.CTkEntry(row_add, placeholder_text="หมายเหตุ", width=95, **input_kwargs)
        self.entry_note.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            row_add,
            text="+ เพิ่ม",
            width=82,
            height=36,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_add,
        ).pack(side="left")

        # --- ส่วนที่ 3: ตารางแสดงข้อมูลแบบ Glass Treeview ---
        table_frame = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        table_frame.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        configure_glass_treeview_style()

        cols = ("no", "name", "cid", "amount", "date", "note")
        self.tree = ttk.Treeview(
            table_frame,
            columns=cols,
            show="headings",
            selectmode="browse",
            style="Glass.Treeview",
        )
        self.tree.tag_configure("odd", background="#FFFFFF")
        self.tree.tag_configure("even", background="#F8FBFF")

        col_cfg = {
            "no": ("ที่", 50, "center"),
            "name": ("ชื่อ - สกุล นักเรียน", 225, "w"),
            "cid": ("เลขบัตรประจำตัวประชาชน 13 หลัก", 185, "center"),
            "amount": ("จำนวนเงิน (บาท)", 115, "e"),
            "date": ("วันที่รับเงิน", 115, "center"),
            "note": ("หมายเหตุ", 105, "w"),
        }
        for c_id, (txt, w, anc) in col_cfg.items():
            self.tree.heading(c_id, text=txt)
            self.tree.column(c_id, width=w, anchor=anc)

        self.tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        sb = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.tree.yview,
            style="Glass.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(4, 10), pady=10)

        # --- ส่วนที่ 4: แถบสรุปยอด + ปุ่มส่งออก 3 รูปแบบ ---
        bottom_bar = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        bottom_bar.pack(fill="x", padx=12, pady=(0, 8))

        inner_bottom = ctk.CTkFrame(bottom_bar, fg_color="transparent")
        inner_bottom.pack(fill="x", padx=14, pady=10)

        ctk.CTkButton(
            inner_bottom,
            text="ลบรายการที่เลือก",
            width=128,
            height=36,
            corner_radius=10,
            fg_color=COLORS["danger_soft_bg"],
            hover_color=COLORS["danger_soft_hover"],
            text_color=COLORS["danger_text"],
            border_width=1,
            border_color=COLORS["danger_soft_border"],
            font=font(13, "bold"),
            command=self.handle_delete,
        ).pack(side="left")

        summary_pill = ctk.CTkFrame(
            inner_bottom,
            corner_radius=10,
            fg_color=COLORS["glass_emerald"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        summary_pill.pack(side="left", padx=14)
        self.lbl_summary = ctk.CTkLabel(
            summary_pill,
            text="รวม 0 คน  |  0.00 บาท",
            font=font(13, "bold"),
            text_color=COLORS["text_emerald"],
        )
        self.lbl_summary.pack(padx=14, pady=6)

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก PDF",
            width=105,
            height=36,
            corner_radius=10,
            fg_color=COLORS["pdf_rose"],
            hover_color=COLORS["pdf_rose_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.export_pdf,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก Word",
            width=110,
            height=36,
            corner_radius=10,
            fg_color=COLORS["word_blue"],
            hover_color=COLORS["word_blue_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.export_word,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            inner_bottom,
            text="ส่งออก Excel",
            width=110,
            height=36,
            corner_radius=10,
            fg_color=COLORS["excel_green"],
            hover_color=COLORS["excel_green_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.export_excel,
        ).pack(side="right")

    # ==========================================
    # หน้าต่างตั้งค่าการนำเข้า Excel / DMC (Modern Glass Dialog)
    # ==========================================
    def handle_import_excel(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("Excel Files", "*.xlsx")],
            title="เลือกไฟล์รายชื่อนักเรียนจาก DMC หรือ Excel (.xlsx)",
        )
        if not file_path:
            return

        try:
            result = inspect_and_read_excel(file_path)
        except Exception as e:
            messagebox.showerror("อ่านไฟล์ไม่สำเร็จ", f"ไม่สามารถเปิดไฟล์ Excel ได้:\n{e}")
            return

        records = result["records"]
        if not records:
            messagebox.showwarning("ไม่พบข้อมูล", "ไม่พบรายชื่อนักเรียนในไฟล์ที่เลือก")
            return

        self.open_import_options_dialog(records, result["is_dmc"])

    def open_import_options_dialog(self, records: list, is_dmc: bool):
        """ป๊อปอัปให้กำหนดจำนวนเงิน วันที่รับเงิน และเงื่อนไขการนำเข้า"""
        dialog = ctk.CTkToplevel(self)
        dialog.title("ตั้งค่าการนำเข้าข้อมูลนักเรียน")
        dialog.geometry("490x430")
        dialog.configure(fg_color=COLORS["bg_canvas"])
        dialog.resizable(False, False)
        dialog.grab_set()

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
            text="ตั้งค่าการนำเข้าข้อมูลจาก Excel",
            font=font(18, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(pady=(18, 4))

        mode_txt = "ตรวจพบรูปแบบไฟล์ระบบ DMC อัตโนมัติ" if is_dmc else "รูปแบบตาราง Excel ทั่วไป"
        ctk.CTkLabel(
            outer,
            text=f"{mode_txt}  •  พบรายชื่อทั้งหมด {len(records)} คน",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(pady=(0, 14))

        form = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        form.pack(fill="x", padx=18, pady=4)

        # 1. ตัวเลือกชั้นเรียน (กรณีไฟล์ DMC มีหลายชั้น)
        scope_var = ctk.StringVar(value="all_grades" if is_dmc else "current_grade")
        if is_dmc:
            ctk.CTkRadioButton(
                form,
                text="นำเข้าทุกชั้นเรียนในไฟล์ (แยกตามชั้น อ.1 - ป.6 อัตโนมัติ)",
                variable=scope_var,
                value="all_grades",
                font=font(13),
                fg_color=COLORS["primary"],
            ).pack(anchor="w", padx=16, pady=(12, 4))
            ctk.CTkRadioButton(
                form,
                text=f"นำเข้าเฉพาะชั้นที่กำลังเลือก ({current_grade})",
                variable=scope_var,
                value="current_grade",
                font=font(13),
                fg_color=COLORS["primary"],
            ).pack(anchor="w", padx=16, pady=4)

        # 2. ตัวเลือกกรองเฉพาะเด็กยากจน
        only_poor_var = ctk.BooleanVar(value=is_poor_menu)
        if is_dmc:
            ctk.CTkCheckBox(
                form,
                text="กรองเฉพาะนักเรียนที่ระบุว่า 'เด็กยากจน'",
                variable=only_poor_var,
                font=font(13, "bold"),
                fg_color=COLORS["emerald"],
                hover_color=COLORS["emerald_hover"],
            ).pack(anchor="w", padx=16, pady=(8, 10))

        # 3. จำนวนเงินต่อคน
        r_amt = ctk.CTkFrame(form, fg_color="transparent")
        r_amt.pack(fill="x", padx=16, pady=(6, 6))
        ctk.CTkLabel(
            r_amt,
            text="จำนวนเงินต่อคน (บาท) *:",
            width=165,
            anchor="w",
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")
        ent_amt = ctk.CTkEntry(
            r_amt,
            placeholder_text="เช่น 400 หรือ 500",
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )
        ent_amt.insert(0, "500" if is_poor_menu else "400")
        ent_amt.pack(side="left", fill="x", expand=True)

        # 4. วันที่รับเงิน
        r_date = ctk.CTkFrame(form, fg_color="transparent")
        r_date.pack(fill="x", padx=16, pady=(4, 14))
        ctk.CTkLabel(
            r_date,
            text="วันที่รับเงิน (เลขไทย):",
            width=165,
            anchor="w",
            font=font(13),
            text_color=COLORS["text_secondary"],
        ).pack(side="left")
        ent_date = ctk.CTkEntry(
            r_date,
            placeholder_text="เช่น ๑๔ พ.ค. ๖๙",
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )
        ent_date.pack(side="left", fill="x", expand=True)

        def confirm_import():
            try:
                amt = float(ent_amt.get().strip())
                if amt <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("ตัวเลขไม่ถูกต้อง", "กรุณากรอกจำนวนเงินเป็นตัวเลขที่มากกว่า 0", parent=dialog)
                return

            paid_date = ent_date.get().strip()
            teacher = self.entry_teacher.get().strip()
            filtered = []

            for rec in records:
                if is_dmc and only_poor_var.get() and not rec.get("is_poor"):
                    continue
                target_grade = rec["grade_level"] if (is_dmc and rec["grade_level"]) else current_grade
                if scope_var.get() == "current_grade" and target_grade != current_grade:
                    continue

                filtered.append({
                    "expense_type": self.selected_expense_type,
                    "citizen_id": rec["citizen_id"],
                    "full_name": rec["full_name"],
                    "grade_level": target_grade,
                    "semester": current_sem,
                    "amount": rec["amount"] if rec["amount"] > 0 else amt,
                    "paid_date": rec["paid_date"] or paid_date,
                    "teacher_name": teacher,
                    "note": rec["note"],
                })

            if not filtered:
                messagebox.showwarning("ไม่พบข้อมูลตามเงื่อนไข", "ไม่มีรายชื่อนักเรียนที่ตรงกับเงื่อนไขที่เลือก", parent=dialog)
                return

            count = bulk_add_student_payments(self.db_path, filtered)
            dialog.destroy()
            self.refresh_table()
            messagebox.showinfo("นำเข้าสำเร็จ", f"นำเข้าข้อมูลนักเรียนเรียบร้อยแล้วจำนวน {count} คน")

        btn_wrap = ctk.CTkFrame(outer, fg_color="transparent")
        btn_wrap.pack(fill="x", padx=18, pady=(16, 14))

        ctk.CTkButton(
            btn_wrap,
            text="ยกเลิก",
            width=105,
            height=40,
            corner_radius=10,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(13),
            command=dialog.destroy,
        ).pack(side="left")

        ctk.CTkButton(
            btn_wrap,
            text="ยืนยันการนำเข้าข้อมูล",
            height=40,
            corner_radius=10,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(14, "bold"),
            command=confirm_import,
        ).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================
    # ฟังก์ชันเพิ่มทีละคน / ลบ / แสดงผล / ส่งออก
    # ==========================================
    def handle_add(self):
        name = self.entry_name.get().strip()
        cid = self.entry_cid.get().strip()
        amt_str = self.entry_amount.get().strip()

        if not name or not amt_str:
            messagebox.showwarning("ข้อมูลไม่ครบ", "กรุณากรอกชื่อ-สกุลนักเรียน และจำนวนเงิน")
            return
        try:
            amt = float(amt_str)
        except ValueError:
            messagebox.showerror("ผิดพลาด", "จำนวนเงินต้องเป็นตัวเลข")
            return

        add_student_payment(self.db_path, {
            "expense_type": self.selected_expense_type,
            "citizen_id": cid,
            "full_name": name,
            "grade_level": self.combo_grade.get(),
            "semester": self.combo_semester.get(),
            "amount": amt,
            "paid_date": self.entry_date.get().strip(),
            "teacher_name": self.entry_teacher.get().strip(),
            "note": self.entry_note.get().strip(),
        })

        self.entry_name.delete(0, "end")
        self.entry_cid.delete(0, "end")
        self.entry_amount.delete(0, "end")
        self.entry_note.delete(0, "end")
        self.refresh_table()

    def handle_delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        payment_id = self.tree.item(sel[0])["tags"][0]
        if messagebox.askyesno("ยืนยัน", "ต้องการลบรายการนี้ใช่หรือไม่?"):
            delete_student_payment(self.db_path, payment_id)
            self.refresh_table()

    def get_current_context(self):
        self.school_info = get_school_info(self.db_path) or {}
        sem_full = self.combo_semester.get()
        sem_only = sem_full.split("/")[0] if "/" in sem_full else sem_full
        records = get_filtered_payments(
            self.db_path,
            expense_type=self.selected_expense_type,
            grade_level=self.combo_grade.get(),
            semester=sem_full,
        )
        teacher = self.entry_teacher.get().strip()
        if not teacher and records:
            teacher = records[-1].get("teacher_name", "")

        filter_meta = {
            "expense_type": self.selected_expense_type,
            "grade_level": self.combo_grade.get(),
            "semester": sem_only,
            "teacher_name": teacher,
        }
        return self.school_info, filter_meta, records

    def refresh_table(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        _, _, records = self.get_current_context()
        total_satang = 0
        for idx, rec in enumerate(records, start=1):
            total_satang += rec["amount"]
            stripe = "odd" if idx % 2 == 1 else "even"
            self.tree.insert(
                "",
                "end",
                values=(
                    idx,
                    rec["full_name"],
                    rec["citizen_id"],
                    f"{rec['amount'] / 100.0:,.2f}",
                    rec["paid_date"],
                    rec["note"],
                ),
                tags=(rec["payment_id"], stripe),
            )

        self.entry_teacher.delete(0, "end")
        if records and records[-1].get("teacher_name"):
            self.entry_teacher.insert(0, records[-1]["teacher_name"])

        self.lbl_summary.configure(text=f"รวม {len(records)} คน  |  {total_satang / 100.0:,.2f} บาท")

    def export_pdf(self):
        school_info, filter_meta, records = self.get_current_context()
        if not records:
            messagebox.showwarning("ไม่มีข้อมูล", "ไม่มีรายการนักเรียนในระดับชั้นที่เลือก")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF File", "*.pdf")],
            initialfile=f"หลักฐานการจ่ายเงิน_{filter_meta['grade_level']}.pdf",
        )
        if path:
            try:
                export_payment_pdf(path, school_info, filter_meta, records)
                messagebox.showinfo("สำเร็จ", f"ส่งออกไฟล์ PDF เรียบร้อยแล้ว\n{path}")
            except Exception as e:
                messagebox.showerror("ข้อผิดพลาด", str(e))

    def export_word(self):
        school_info, filter_meta, records = self.get_current_context()
        if not records:
            messagebox.showwarning("ไม่มีข้อมูล", "ไม่มีรายการนักเรียนในระดับชั้นที่เลือก")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".docx",
            filetypes=[("Word Document", "*.docx")],
            initialfile=f"หลักฐานการจ่ายเงิน_{filter_meta['grade_level']}.docx",
        )
        if path:
            export_payment_word(path, school_info, filter_meta, records)
            messagebox.showinfo("สำเร็จ", f"ส่งออกไฟล์ Word เรียบร้อยแล้ว\n{path}")

    def export_excel(self):
        school_info, filter_meta, records = self.get_current_context()
        if not records:
            messagebox.showwarning("ไม่มีข้อมูล", "ไม่มีรายการนักเรียนในระดับชั้นที่เลือก")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel Workbook", "*.xlsx")],
            initialfile=f"หลักฐานการจ่ายเงิน_{filter_meta['grade_level']}.xlsx",
        )
        if path:
            export_payment_excel(path, school_info, filter_meta, records)
            messagebox.showinfo("สำเร็จ", f"ส่งออกไฟล์ Excel เรียบร้อยแล้ว\n{path}")
