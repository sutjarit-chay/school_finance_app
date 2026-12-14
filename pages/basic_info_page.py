import customtkinter as ctk
from tkinter import messagebox

from database.db_manager import get_school_info, update_school_info
from utils.ui_theme import COLORS, font


class BasicInfoPage(ctk.CTkScrollableFrame):
    def __init__(self, master, db_path, on_data_updated_callback=None):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.on_data_updated = on_data_updated_callback
        self.entries = {}

        self.build_ui()
        self.load_data()

    def build_ui(self):
        # ส่วนหัวแบบ Glass Banner
        header_card = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        header_card.pack(fill="x", padx=16, pady=(10, 14))

        ctk.CTkLabel(
            header_card,
            text="ข้อมูลพื้นฐานโรงเรียน",
            font=font(21, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=20, pady=(14, 2))

        ctk.CTkLabel(
            header_card,
            text="ข้อมูลนี้จะถูกนำไปแสดงโดยอัตโนมัติในแบบหลักฐานการจ่ายเงิน (เอกสารหมายเลข ๑) ทั้ง PDF, Word และ Excel",
            font=font(13),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=20, pady=(0, 14))

        fields = [
            ("school_name", "ชื่อโรงเรียน *", "เช่น โรงเรียนบ้านไร่ลำปาง"),
            ("affiliation", "สังกัด / เขตพื้นที่การศึกษา", "เช่น สพป.กำแพงเพชร เขต 1"),
            ("address", "ที่ตั้งโรงเรียน", "เช่น 220 ม.24 ต.โกสัมพี อ.โกสัมพีนคร จ.กำแพงเพชร"),
            ("academic_year", "ปีงบประมาณ / ปีการศึกษา *", "เช่น 2569"),
            ("director_name", "ชื่อ-สกุล ผู้อำนวยการโรงเรียน", "เช่น นางสาวอุทุมพร หงษ์ศรี"),
            ("finance_officer", "ชื่อ-สกุล เจ้าหน้าที่การเงิน", "เช่น นายสุจริต แจ่มจำรัส"),
            ("bank_account", "ชื่อบัญชีและเลขที่บัญชีธนาคาร", "เช่น ธ.กรุงไทย เลขที่ 123-4-56789-0"),
        ]

        form_frame = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        form_frame.pack(fill="x", padx=16, pady=4)

        for idx, (key, label_text, placeholder) in enumerate(fields):
            row = ctk.CTkFrame(form_frame, fg_color="transparent")
            pad_top = 16 if idx == 0 else 6
            pad_bot = 16 if idx == len(fields) - 1 else 6
            row.pack(fill="x", padx=22, pady=(pad_top, pad_bot))

            ctk.CTkLabel(
                row,
                text=label_text,
                width=235,
                anchor="w",
                font=font(13, "bold"),
                text_color=COLORS["text_primary"],
            ).pack(side="left", padx=(0, 10))

            entry = ctk.CTkEntry(
                row,
                placeholder_text=placeholder,
                height=38,
                corner_radius=10,
                fg_color=COLORS["input_bg"],
                border_color=COLORS["border_input"],
                border_width=1,
                font=font(14),
            )
            entry.pack(side="left", fill="x", expand=True)
            self.entries[key] = entry

        # ปุ่มบันทึกด้านล่างขวา
        action_bar = ctk.CTkFrame(self, fg_color="transparent")
        action_bar.pack(fill="x", padx=16, pady=(16, 12))

        ctk.CTkLabel(
            action_bar,
            text="* ช่องที่มีเครื่องหมายดอกจันจำเป็นต้องกรอก",
            font=font(12),
            text_color=COLORS["text_muted"],
        ).pack(side="left")

        ctk.CTkButton(
            action_bar,
            text="บันทึกข้อมูลพื้นฐาน",
            width=210,
            height=42,
            corner_radius=11,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(14, "bold"),
            command=self.save_data,
        ).pack(side="right")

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
