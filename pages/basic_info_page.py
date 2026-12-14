import customtkinter as ctk
from tkinter import messagebox

from database.db_manager import get_school_info, update_school_info


class BasicInfoPage(ctk.CTkScrollableFrame):
    def __init__(self, master, db_path, on_data_updated_callback=None):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.on_data_updated = on_data_updated_callback
        self.entries = {}

        self.build_ui()
        self.load_data()

    def build_ui(self):
        ctk.CTkLabel(
            self,
            text="ข้อมูลพื้นฐานโรงเรียน",
            font=("Tahoma", 22, "bold"),
            text_color="#1f6aa5",
        ).pack(anchor="w", padx=20, pady=(15, 5))

        ctk.CTkLabel(
            self,
            text="ข้อมูลนี้จะถูกนำไปแสดงในเอกสารและรายงานของระบบ",
            font=("Tahoma", 13),
            text_color="gray",
        ).pack(anchor="w", padx=20, pady=(0, 20))

        fields = [
            ("school_name", "ชื่อโรงเรียน *", "เช่น โรงเรียนบ้านคลองพิไกร"),
            ("affiliation", "สังกัด / เขตพื้นที่การศึกษา", "เช่น สพป.กำแพงเพชร เขต 1"),
            ("address", "ที่ตั้งโรงเรียน", "เช่น ต.คลองพิไกร อ.พรานกระต่าย จ.กำแพงเพชร"),
            ("academic_year", "ปีงบประมาณ / ปีการศึกษา *", "เช่น 2569"),
            ("director_name", "ชื่อ-สกุล ผู้อำนวยการโรงเรียน", "เช่น นายสมชาย ใจดี"),
            ("finance_officer", "ชื่อ-สกุล เจ้าหน้าที่การเงิน", "เช่น นางสาวสมหญิง รักงาน"),
            ("bank_account", "ชื่อบัญชีและเลขที่บัญชีธนาคาร", "เช่น ธ.กรุงไทย เลขที่ 123-4-56789-0"),
        ]

        form_frame = ctk.CTkFrame(self, corner_radius=10)
        form_frame.pack(fill="x", padx=20, pady=5)

        for key, label_text, placeholder in fields:
            row = ctk.CTkFrame(form_frame, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=8)

            ctk.CTkLabel(
                row,
                text=label_text,
                width=240,
                anchor="w",
                font=("Tahoma", 14, "bold"),
            ).pack(side="left")

            entry = ctk.CTkEntry(
                row,
                placeholder_text=placeholder,
                height=36,
                font=("Tahoma", 14),
            )
            entry.pack(side="left", fill="x", expand=True)
            self.entries[key] = entry

        ctk.CTkButton(
            self,
            text="บันทึกข้อมูลพื้นฐาน",
            width=220,
            height=42,
            fg_color="#2E8B57",
            hover_color="#226B42",
            font=("Tahoma", 15, "bold"),
            command=self.save_data,
        ).pack(anchor="e", padx=20, pady=25)

    def load_data(self):
        info = get_school_info(self.db_path)
        if not info:
            return

        for key, entry in self.entries.items():
            entry.delete(0, "end")
            entry.insert(0, info.get(key) or "")

    def save_data(self):
        data = {key: entry.get().strip() for key, entry in self.entries.items()}

        if not data["school_name"] or not data["academic_year"]:
            messagebox.showwarning(
                "ข้อมูลไม่ครบ",
                "กรุณากรอกชื่อโรงเรียนและปีการศึกษา",
            )
            return

        update_school_info(self.db_path, data)
        messagebox.showinfo(
            "บันทึกสำเร็จ",
            "อัปเดตข้อมูลพื้นฐานโรงเรียนเรียบร้อยแล้ว",
        )

        if self.on_data_updated:
            self.on_data_updated()
