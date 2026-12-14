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

# เพิ่ม อ.1 - อ.3 ตามข้อมูลจริงในไฟล์ DMC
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
        # --- ส่วนที่ 1: หัวข้อประเภทเงิน + ปุ่มนำเข้า Excel ---
        filter_card = ctk.CTkFrame(self, corner_radius=10)
        filter_card.pack(fill="x", padx=15, pady=(10, 6))

        top_header = ctk.CTkFrame(filter_card, fg_color="transparent")
        top_header.pack(fill="x", padx=15, pady=(10, 6))

        ctk.CTkLabel(
            top_header,
            text=f"☑ {self.selected_expense_type}",
            font=("Tahoma", 16, "bold"),
            text_color="#1f6aa5",
        ).pack(side="left")

        ctk.CTkButton(
            top_header,
            text="นำเข้าจากไฟล์ Excel / DMC (.xlsx)",
            width=210,
            height=34,
            fg_color="#0D9488",
            hover_color="#0F766E",
            font=("Tahoma", 13, "bold"),
            command=self.handle_import_excel,
        ).pack(side="right")

        # ตัวกรองระดับชั้น / ภาคเรียน / ครูประจำชั้น
        f_row = ctk.CTkFrame(filter_card, fg_color="transparent")
        f_row.pack(fill="x", padx=15, pady=(0, 10))

        ctk.CTkLabel(f_row, text="ระดับชั้น:", font=("Tahoma", 13, "bold")).pack(side="left", padx=(0, 6))
        self.combo_grade = ctk.CTkComboBox(
            f_row,
            values=GRADE_LEVELS,
            width=115,
            font=("Tahoma", 13),
            command=lambda _: self.refresh_table(),
        )
        self.combo_grade.set("ป.2")
        self.combo_grade.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(f_row, text="ภาคเรียน:", font=("Tahoma", 13, "bold")).pack(side="left", padx=(0, 6))
        self.combo_semester = ctk.CTkComboBox(
            f_row,
            values=[f"1/{self.default_year}", f"2/{self.default_year}"],
            width=105,
            font=("Tahoma", 13),
            command=lambda _: self.refresh_table(),
        )
        self.combo_semester.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(f_row, text="ครูประจำชั้น:", font=("Tahoma", 13, "bold")).pack(side="left", padx=(0, 6))
        self.entry_teacher = ctk.CTkEntry(
            f_row,
            placeholder_text="ชื่อ-สกุล ครูประจำชั้น (ลงนามท้ายเอกสาร)",
            width=230,
            font=("Tahoma", 13),
        )
        self.entry_teacher.pack(side="left", fill="x", expand=True)

        # --- ส่วนที่ 2: ฟอร์มเพิ่มรายชื่อนักเรียนทีละคน ---
        add_card = ctk.CTkFrame(self, corner_radius=10)
        add_card.pack(fill="x", padx=15, pady=6)

        row_add = ctk.CTkFrame(add_card, fg_color="transparent")
        row_add.pack(fill="x", padx=15, pady=10)

        self.entry_name = ctk.CTkEntry(row_add, placeholder_text="ชื่อ-สกุล นักเรียน *", width=215, font=("Tahoma", 13))
        self.entry_name.pack(side="left", padx=(0, 6))

        self.entry_cid = ctk.CTkEntry(row_add, placeholder_text="เลขบัตรประชาชน 13 หลัก *", width=160, font=("Tahoma", 13))
        self.entry_cid.pack(side="left", padx=(0, 6))

        self.entry_amount = ctk.CTkEntry(row_add, placeholder_text="จำนวนเงิน *", width=95, font=("Tahoma", 13))
        self.entry_amount.pack(side="left", padx=(0, 6))

        self.entry_date = ctk.CTkEntry(row_add, placeholder_text="วันที่รับ (เช่น ๑๔ พ.ค. ๖๙)", width=135, font=("Tahoma", 13))
        self.entry_date.pack(side="left", padx=(0, 6))

        self.entry_note = ctk.CTkEntry(row_add, placeholder_text="หมายเหตุ", width=95, font=("Tahoma", 13))
        self.entry_note.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            row_add,
            text="+ เพิ่ม",
            width=75,
            fg_color="#2E8B57",
            hover_color="#226B42",
            font=("Tahoma", 13, "bold"),
            command=self.handle_add,
        ).pack(side="left")

        # --- ส่วนที่ 3: ตารางแสดงข้อมูล ---
        table_frame = ctk.CTkFrame(self, corner_radius=10)
        table_frame.pack(fill="both", expand=True, padx=15, pady=6)

        style = ttk.Style()
        style.configure("Treeview", font=("Tahoma", 12), rowheight=26)
        style.configure("Treeview.Heading", font=("Tahoma", 12, "bold"))

        cols = ("no", "name", "cid", "amount", "date", "note")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", selectmode="browse")

        col_cfg = {
            "no": ("ที่", 45, "center"),
            "name": ("ชื่อ - สกุล นักเรียน", 215, "w"),
            "cid": ("เลขบัตรประจำตัวประชาชน 13 หลัก", 180, "center"),
            "amount": ("จำนวนเงิน (บาท)", 110, "e"),
            "date": ("วันที่รับเงิน", 110, "center"),
            "note": ("หมายเหตุ", 100, "w"),
        }
        for c_id, (txt, w, anc) in col_cfg.items():
            self.tree.heading(c_id, text=txt)
            self.tree.column(c_id, width=w, anchor=anc)

        self.tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        sb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(0, 10), pady=10)

        # --- ส่วนที่ 4: แถบสรุปยอด + ปุ่มส่งออก 3 รูปแบบ ---
        bottom_bar = ctk.CTkFrame(self, fg_color="transparent")
        bottom_bar.pack(fill="x", padx=15, pady=(6, 12))

        ctk.CTkButton(
            bottom_bar,
            text="ลบรายการที่เลือก",
            width=120,
            height=36,
            fg_color="#C0392B",
            hover_color="#922B21",
            font=("Tahoma", 13),
            command=self.handle_delete,
        ).pack(side="left")

        self.lbl_summary = ctk.CTkLabel(
            bottom_bar,
            text="รวม 0 คน | 0.00 บาท",
            font=("Tahoma", 14, "bold"),
            text_color="#2E8B57",
        )
        self.lbl_summary.pack(side="left", padx=20)

        ctk.CTkButton(
            bottom_bar,
            text="ส่งออก PDF",
            width=105,
            height=36,
            fg_color="#B91C1C",
            hover_color="#991B1B",
            font=("Tahoma", 13, "bold"),
            command=self.export_pdf,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bottom_bar,
            text="ส่งออก Word",
            width=110,
            height=36,
            fg_color="#1D4ED8",
            hover_color="#1E40AF",
            font=("Tahoma", 13, "bold"),
            command=self.export_word,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bottom_bar,
            text="ส่งออก Excel",
            width=110,
            height=36,
            fg_color="#15803D",
            hover_color="#166534",
            font=("Tahoma", 13, "bold"),
            command=self.export_excel,
        ).pack(side="right")

    # ==========================================
    # หน้าต่างตั้งค่าการนำเข้า Excel / DMC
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
        dialog.geometry("460x390")
        dialog.grab_set()

        current_grade = self.combo_grade.get()
        current_sem = self.combo_semester.get()
        is_poor_menu = "ยากจน" in self.selected_expense_type

        ctk.CTkLabel(
            dialog,
            text="ตั้งค่าการนำเข้าข้อมูลจาก Excel",
            font=("Tahoma", 18, "bold"),
            text_color="#1f6aa5",
        ).pack(pady=(18, 5))
        ctk.CTkLabel(
            dialog,
            text=f"พบรายชื่อในไฟล์ทั้งหมด {len(records)} คน",
            font=("Tahoma", 13),
            text_color="gray",
        ).pack(pady=(0, 12))

        form = ctk.CTkFrame(dialog, corner_radius=10)
        form.pack(fill="x", padx=20, pady=5)

        # 1. ตัวเลือกชั้นเรียน (กรณีไฟล์ DMC มีหลายชั้น)
        scope_var = ctk.StringVar(value="all_grades" if is_dmc else "current_grade")
        if is_dmc:
            ctk.CTkRadioButton(
                form,
                text="นำเข้าทุกชั้นเรียนในไฟล์ (แยกตามชั้น อ.1 - ป.6 อัตโนมัติ)",
                variable=scope_var,
                value="all_grades",
                font=("Tahoma", 13),
            ).pack(anchor="w", padx=15, pady=(10, 4))
            ctk.CTkRadioButton(
                form,
                text=f"นำเข้าเฉพาะชั้นที่กำลังเลือก ({current_grade})",
                variable=scope_var,
                value="current_grade",
                font=("Tahoma", 13),
            ).pack(anchor="w", padx=15, pady=4)

        # 2. ตัวเลือกกรองเฉพาะเด็กยากจน
        only_poor_var = ctk.BooleanVar(value=is_poor_menu)
        if is_dmc:
            ctk.CTkCheckBox(
                form,
                text="กรองเฉพาะนักเรียนที่ระบุว่า 'เด็กยากจน'",
                variable=only_poor_var,
                font=("Tahoma", 13, "bold"),
            ).pack(anchor="w", padx=15, pady=(8, 10))

        # 3. จำนวนเงินต่อคน
        r_amt = ctk.CTkFrame(form, fg_color="transparent")
        r_amt.pack(fill="x", padx=15, pady=6)
        ctk.CTkLabel(r_amt, text="จำนวนเงินต่อคน (บาท) *:", width=165, anchor="w", font=("Tahoma", 13, "bold")).pack(side="left")
        ent_amt = ctk.CTkEntry(r_amt, placeholder_text="เช่น 400 หรือ 500", font=("Tahoma", 13))
        ent_amt.insert(0, "500" if is_poor_menu else "400")
        ent_amt.pack(side="left", fill="x", expand=True)

        # 4. วันที่รับเงิน
        r_date = ctk.CTkFrame(form, fg_color="transparent")
        r_date.pack(fill="x", padx=15, pady=(6, 14))
        ctk.CTkLabel(r_date, text="วันที่รับเงิน (เลขไทย):", width=165, anchor="w", font=("Tahoma", 13)).pack(side="left")
        ent_date = ctk.CTkEntry(r_date, placeholder_text="เช่น ๑๔ พ.ค. ๖๙", font=("Tahoma", 13))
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

        ctk.CTkButton(
            dialog,
            text="ยืนยันการนำเข้าข้อมูล",
            width=220,
            height=40,
            fg_color="#2E8B57",
            hover_color="#226B42",
            font=("Tahoma", 14, "bold"),
            command=confirm_import,
        ).pack(pady=16)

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
                tags=(rec["payment_id"],),
            )

        self.entry_teacher.delete(0, "end")
        if records and records[-1].get("teacher_name"):
            self.entry_teacher.insert(0, records[-1]["teacher_name"])

        self.lbl_summary.configure(text=f"รวม {len(records)} คน | {total_satang / 100.0:,.2f} บาท")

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
