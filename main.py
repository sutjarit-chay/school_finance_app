import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from database.db_manager import create_new_database, get_school_info
from pages.basic_info_page import BasicInfoPage
from pages.poor_student_page import PoorStudentPage
from utils.ui_theme import COLORS, font

ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")

# รายการประเภทเงินทั้ง 4 รายการสำหรับแถบเมนูด้านขวา (Strict Labels)
EXPENSE_MENU_ITEMS = [
    ("exp_equip", "ค่าอุปกรณ์การเรียน"),
    ("exp_uniform", "ค่าเครื่องแบบนักเรียน"),
    ("exp_poor", "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)"),
    ("exp_uniform_add", "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)"),
]


class SchoolFinanceApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ระบบบริหารจัดการการเงินโรงเรียน")
        self.geometry("1220x720")
        self.minsize(1060, 640)
        self.configure(fg_color=COLORS["bg_canvas"])

        self.current_db_path = None
        self.school_info = {}
        self.menu_buttons = {}
        self.menu_labels = {}  # เก็บข้อความต้นฉบับของแต่ละเมนู

        self.show_welcome_screen()

    def clear_screen(self):
        for widget in self.winfo_children():
            widget.destroy()

    # ==========================================
    # 1. หน้าจอเริ่มต้น (Modern Glass Welcome Card)
    # ==========================================
    def show_welcome_screen(self):
        self.clear_screen()

        # กรอบกระจกฝ้าหลักกลางหน้าจอ
        card = ctk.CTkFrame(
            self,
            corner_radius=24,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
            width=560,
            height=460,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")
        card.pack_propagate(False)

        # แถบป้ายสถานะด้านบน
        badge = ctk.CTkFrame(
            card,
            corner_radius=20,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        badge.pack(pady=(38, 16))
        ctk.CTkLabel(
            badge,
            text="ระบบงานการเงินสถานศึกษา  •  ออฟไลน์ 100%",
            font=font(12, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(padx=16, pady=5)

        ctk.CTkLabel(
            card,
            text="ยินดีต้อนรับ",
            font=font(30, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(pady=(0, 4))

        ctk.CTkLabel(
            card,
            text="ระบบบริหารจัดการการเงินโรงเรียน",
            font=font(20, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(pady=(0, 8))

        ctk.CTkLabel(
            card,
            text="จัดเก็บฐานข้อมูลแยกตามโรงเรียน/ปีการศึกษา และออกเอกสารหมายเลข ๑ ได้ครบในที่เดียว",
            font=font(13),
            text_color=COLORS["text_secondary"],
            wraplength=460,
            justify="center",
        ).pack(pady=(0, 24))

        # เส้นคั่นบางๆ
        ctk.CTkFrame(card, height=1, fg_color=COLORS["border_subtle"]).pack(fill="x", padx=55, pady=(0, 26))

        ctk.CTkButton(
            card,
            text="+ สร้างฐานข้อมูลโรงเรียนใหม่",
            width=320,
            height=48,
            corner_radius=12,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(15, "bold"),
            command=self.show_create_db_form,
        ).pack(pady=(0, 12))

        ctk.CTkButton(
            card,
            text="เปิดไฟล์ฐานข้อมูลที่มีอยู่ (.db)",
            width=320,
            height=48,
            corner_radius=12,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(15, "bold"),
            command=self.open_existing_db,
        ).pack(pady=(0, 14))

        ctk.CTkLabel(
            card,
            text="รองรับระดับชั้นอนุบาล 1 – ประถมศึกษาปีที่ 6  •  นำเข้าไฟล์ DMC และส่งออก PDF / Word / Excel",
            font=font(11),
            text_color=COLORS["text_muted"],
        ).pack(side="bottom", pady=(0, 22))

    def show_create_db_form(self):
        self.clear_screen()

        card = ctk.CTkFrame(
            self,
            corner_radius=24,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
            width=540,
            height=500,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")
        card.pack_propagate(False)

        ctk.CTkLabel(
            card,
            text="ตั้งค่าฐานข้อมูลโรงเรียนใหม่",
            font=font(22, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(pady=(32, 4))

        ctk.CTkLabel(
            card,
            text="กรอกข้อมูลเบื้องต้นเพื่อสร้างไฟล์ฐานข้อมูล .db สำหรับโรงเรียนของคุณ",
            font=font(13),
            text_color=COLORS["text_secondary"],
        ).pack(pady=(0, 20))

        form_wrap = ctk.CTkFrame(card, fg_color="transparent")
        form_wrap.pack(fill="x", padx=48)

        ctk.CTkLabel(form_wrap, text="ชื่อโรงเรียน *", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(4, 4))
        self.entry_school = ctk.CTkEntry(
            form_wrap,
            placeholder_text="เช่น โรงเรียนบ้านไร่ลำปาง",
            height=40,
            corner_radius=10,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(14),
        )
        self.entry_school.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(form_wrap, text="ปีการศึกษา / ปีงบประมาณ *", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(2, 4))
        self.entry_year = ctk.CTkEntry(
            form_wrap,
            placeholder_text="เช่น 2569",
            height=40,
            corner_radius=10,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(14),
        )
        self.entry_year.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(form_wrap, text="ชื่อผู้อำนวยการโรงเรียน", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(2, 4))
        self.entry_director = ctk.CTkEntry(
            form_wrap,
            placeholder_text="เช่น นางสาวอุทุมพร หงษ์ศรี",
            height=40,
            corner_radius=10,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(14),
        )
        self.entry_director.pack(fill="x", pady=(0, 22))

        btn_row = ctk.CTkFrame(form_wrap, fg_color="transparent")
        btn_row.pack(fill="x", pady=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="ย้อนกลับ",
            width=120,
            height=42,
            corner_radius=10,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(14),
            command=self.show_welcome_screen,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="บันทึกและเข้าสู่ระบบ",
            height=42,
            corner_radius=10,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(14, "bold"),
            command=self.save_new_db,
        ).pack(side="right", fill="x", expand=True, padx=(12, 0))

    def save_new_db(self):
        school = self.entry_school.get().strip()
        year = self.entry_year.get().strip()
        director = self.entry_director.get().strip()

        if not school or not year:
            messagebox.showwarning("ข้อมูลไม่ครบ", "กรุณากรอกชื่อโรงเรียนและปีการศึกษา")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
            initialfile=f"finance_{year}.db",
            title="บันทึกไฟล์ฐานข้อมูลโรงเรียน",
        )

        if file_path:
            create_new_database(file_path, school, year, director)
            self.current_db_path = file_path
            self.setup_main_workspace()

    def open_existing_db(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("SQLite Database", "*.db")],
            title="เลือกไฟล์ฐานข้อมูลโรงเรียน",
        )
        if file_path:
            info = get_school_info(file_path)
            if info:
                self.current_db_path = file_path
                self.setup_main_workspace()
            else:
                messagebox.showerror("ไฟล์ไม่ถูกต้อง", "ไฟล์ที่เลือกไม่ใช่ฐานข้อมูลของโปรแกรมนี้")

    # ==========================================
    # 2. โครงสร้างหน้าหลัก (เนื้อหาซ้าย + แถบเมนูกระจกด้านขวา)
    # ==========================================
    def reload_school_info(self):
        self.school_info = get_school_info(self.current_db_path) or {}
        if hasattr(self, "sidebar_school_lbl") and self.sidebar_school_lbl.winfo_exists():
            self.sidebar_school_lbl.configure(text=self.school_info.get("school_name") or "โรงเรียน")
        if hasattr(self, "sidebar_year_lbl") and self.sidebar_year_lbl.winfo_exists():
            self.sidebar_year_lbl.configure(text=f"ปีการศึกษา {self.school_info.get('academic_year') or '-'}")

    def setup_main_workspace(self):
        self.clear_screen()
        self.school_info = get_school_info(self.current_db_path) or {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(0, weight=1)

        # พื้นที่เนื้อหาหลัก (ด้านซ้าย - Frosted Glass Container)
        self.content_area = ctk.CTkFrame(
            self,
            corner_radius=20,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        self.content_area.grid(row=0, column=0, sticky="nsew", padx=(16, 10), pady=16)

        # แถบเมนูหลัก (ด้านขวา - Frosted Glass Navigation Sidebar)
        self.right_sidebar = ctk.CTkFrame(
            self,
            width=320,
            corner_radius=20,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        self.right_sidebar.grid(row=0, column=1, sticky="nsew", padx=(6, 16), pady=16)
        self.right_sidebar.grid_propagate(False)

        # การ์ดแสดงชื่อโรงเรียนด้านบนแถบเมนู
        brand_box = ctk.CTkFrame(
            self.right_sidebar,
            corner_radius=14,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        brand_box.pack(fill="x", padx=14, pady=(16, 14))

        ctk.CTkLabel(
            brand_box,
            text="ระบบบริหารจัดการการเงิน",
            font=font(11, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=14, pady=(10, 2))

        self.sidebar_school_lbl = ctk.CTkLabel(
            brand_box,
            text=self.school_info.get("school_name") or "โรงเรียน",
            font=font(15, "bold"),
            text_color=COLORS["text_primary"],
            wraplength=260,
            justify="left",
        )
        self.sidebar_school_lbl.pack(anchor="w", padx=14, pady=(0, 2))

        self.sidebar_year_lbl = ctk.CTkLabel(
            brand_box,
            text=f"ปีการศึกษา {self.school_info.get('academic_year') or '-'}",
            font=font(12),
            text_color=COLORS["text_secondary"],
        )
        self.sidebar_year_lbl.pack(anchor="w", padx=14, pady=(0, 10))

        self.menu_buttons.clear()
        self.menu_labels.clear()

        # หัวข้อกลุ่มเมนูทั่วไป
        ctk.CTkLabel(
            self.right_sidebar,
            text="เมนูหลัก",
            font=font(12, "bold"),
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", padx=18, pady=(2, 6))

        general_menus = [
            ("home", "หน้าแรก", self.show_home_page),
            ("basic_info", "ข้อมูลพื้นฐาน", self.show_basic_info_page),
        ]
        for key, label, command_func in general_menus:
            self.menu_labels[key] = ("general", label)
            btn = ctk.CTkButton(
                self.right_sidebar,
                text=label,
                height=40,
                corner_radius=11,
                anchor="w",
                font=font(14),
                command=lambda k=key, fn=command_func: self.switch_menu(k, fn),
            )
            btn.pack(fill="x", padx=14, pady=3)
            self.menu_buttons[key] = btn

        # เส้นคั่นบางๆ
        ctk.CTkFrame(self.right_sidebar, height=1, fg_color=COLORS["border_subtle"]).pack(fill="x", padx=18, pady=(12, 10))

        # หัวข้อประเภทเงิน 4 รายการ
        ctk.CTkLabel(
            self.right_sidebar,
            text="แบบหลักฐานการจ่ายเงิน (เลือกประเภท)",
            font=font(12, "bold"),
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", padx=18, pady=(0, 6))

        # เมนูประเภทเงิน 4 รายการ (มีกล่องติ๊ก ☐ / ☑)
        for key, expense_name in EXPENSE_MENU_ITEMS:
            self.menu_labels[key] = ("checkbox", expense_name)
            btn_height = 54 if len(expense_name) > 30 else 44
            btn = ctk.CTkButton(
                self.right_sidebar,
                text=f"☐  {expense_name}",
                height=btn_height,
                corner_radius=11,
                anchor="w",
                font=font(13),
                command=lambda k=key, exp=expense_name: self.switch_menu(k, lambda: self.show_payment_page(exp)),
            )
            try:
                btn._text_label.configure(wraplength=260, justify="left")
            except Exception:
                pass
            btn.pack(fill="x", padx=14, pady=4)
            self.menu_buttons[key] = btn

        # ส่วนท้าย Sidebar: ชื่อไฟล์ .db + ปุ่มสลับฐานข้อมูล
        footer = ctk.CTkFrame(self.right_sidebar, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=14, pady=(8, 16))

        db_name = os.path.basename(self.current_db_path) if self.current_db_path else "-"
        db_pill = ctk.CTkFrame(
            footer,
            corner_radius=10,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        db_pill.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            db_pill,
            text=f"ไฟล์ฐานข้อมูล: {db_name}",
            font=font(11),
            text_color=COLORS["text_muted"],
            wraplength=265,
            justify="left",
        ).pack(anchor="w", padx=10, pady=6)

        ctk.CTkButton(
            footer,
            text="สลับ / ปิดฐานข้อมูล",
            height=38,
            corner_radius=10,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(13, "bold"),
            command=self.show_welcome_screen,
        ).pack(fill="x")

        self.switch_menu("home", self.show_home_page)

    def switch_menu(self, active_key, page_function):
        """เปลี่ยนสีปุ่มแบบ Glass Pill และสลับเครื่องหมาย ☐ เป็น ☑ เฉพาะเมนูที่ถูกเลือก"""
        for key, btn in self.menu_buttons.items():
            menu_type, raw_label = self.menu_labels[key]
            is_active = (key == active_key)

            if menu_type == "checkbox":
                prefix = "☑" if is_active else "☐"
                display_text = f"{prefix}  {raw_label}"
            else:
                display_text = raw_label

            if is_active:
                btn.configure(
                    text=display_text,
                    fg_color=COLORS["primary"],
                    hover_color=COLORS["primary_hover"],
                    text_color=COLORS["text_on_accent"],
                    border_width=0,
                    font=font(13 if menu_type == "checkbox" else 14, "bold"),
                )
            else:
                btn.configure(
                    text=display_text,
                    fg_color=COLORS["glass_subtle"],
                    hover_color=COLORS["menu_hover"],
                    text_color=COLORS["text_primary"],
                    border_width=1,
                    border_color=COLORS["border_subtle"],
                    font=font(13 if menu_type == "checkbox" else 14),
                )

        page_function()

    def clear_content_area(self):
        for widget in self.content_area.winfo_children():
            widget.destroy()

    # ==========================================
    # 3. หน้าย่อยต่างๆ
    # ==========================================
    def show_home_page(self):
        self.clear_content_area()
        self.reload_school_info()

        wrapper = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        wrapper.pack(fill="both", expand=True, padx=22, pady=18)

        # การ์ด Hero ต้อนรับด้านบน
        hero = ctk.CTkFrame(
            wrapper,
            corner_radius=18,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        hero.pack(fill="x", pady=(4, 16))

        ctk.CTkLabel(
            hero,
            text="ยินดีต้อนรับสู่ระบบบริหารจัดการการเงินโรงเรียน",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=24, pady=(20, 4))

        ctk.CTkLabel(
            hero,
            text=self.school_info.get("school_name") or "ยังไม่ได้ระบุชื่อโรงเรียน",
            font=font(26, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=24, pady=(0, 4))

        affiliation = (self.school_info.get("affiliation") or "").strip()
        sub_parts = [f"ปีการศึกษา {self.school_info.get('academic_year') or '-'}"]
        if affiliation:
            sub_parts.append(f"สังกัด {affiliation}")
        ctk.CTkLabel(
            hero,
            text="   •   ".join(sub_parts),
            font=font(14),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=24, pady=(0, 20))

        # การ์ดข้อมูลสรุปผู้รับผิดชอบ 3 ช่อง
        info_grid = ctk.CTkFrame(wrapper, fg_color="transparent")
        info_grid.pack(fill="x", pady=(0, 18))
        info_grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="stat")

        stat_cards = [
            ("ผู้อำนวยการโรงเรียน", self.school_info.get("director_name") or "ยังไม่ระบุ", COLORS["text_primary"]),
            ("เจ้าหน้าที่การเงิน", self.school_info.get("finance_officer") or "ยังไม่ระบุ", COLORS["text_primary"]),
            ("ระดับชั้นที่รองรับ", "อนุบาล 1 – ป.6 (9 ระดับชั้น)", COLORS["text_emerald"]),
        ]
        for col_i, (title, value, val_color) in enumerate(stat_cards):
            sc = ctk.CTkFrame(
                info_grid,
                corner_radius=14,
                fg_color=COLORS["glass_subtle"],
                border_width=1,
                border_color=COLORS["border_subtle"],
            )
            pad_x = (0, 8) if col_i == 0 else ((8, 0) if col_i == 2 else (4, 4))
            sc.grid(row=0, column=col_i, sticky="nsew", padx=pad_x)

            ctk.CTkLabel(sc, text=title, font=font(12, "bold"), text_color=COLORS["text_muted"]).pack(anchor="w", padx=16, pady=(14, 4))
            ctk.CTkLabel(
                sc,
                text=value,
                font=font(15, "bold"),
                text_color=val_color,
                wraplength=220,
                justify="left",
            ).pack(anchor="w", padx=16, pady=(0, 14))

        # ส่วนทางลัดเลือกประเภทเงิน 4 รายการ
        ctk.CTkLabel(
            wrapper,
            text="เริ่มจัดทำแบบหลักฐานการจ่ายเงิน (เอกสารหมายเลข ๑)",
            font=font(15, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w", pady=(4, 10))

        quick_grid = ctk.CTkFrame(wrapper, fg_color="transparent")
        quick_grid.pack(fill="x")
        quick_grid.grid_columnconfigure((0, 1), weight=1, uniform="quick")

        for idx, (key, expense_name) in enumerate(EXPENSE_MENU_ITEMS):
            r_i, c_i = divmod(idx, 2)
            q_card = ctk.CTkFrame(
                quick_grid,
                corner_radius=14,
                fg_color=COLORS["glass_card"],
                border_width=1,
                border_color=COLORS["border_glass"],
            )
            q_card.grid(
                row=r_i,
                column=c_i,
                sticky="nsew",
                padx=(0, 8) if c_i == 0 else (8, 0),
                pady=(0, 12),
            )

            ctk.CTkLabel(
                q_card,
                text=expense_name,
                font=font(14, "bold"),
                text_color=COLORS["text_primary"],
                wraplength=310,
                justify="left",
            ).pack(anchor="w", padx=16, pady=(14, 10))

            ctk.CTkButton(
                q_card,
                text="เปิดจัดการรายการ  →",
                width=155,
                height=34,
                corner_radius=9,
                fg_color=COLORS["glass_accent"],
                hover_color=COLORS["border_accent"],
                text_color=COLORS["text_accent"],
                border_width=1,
                border_color=COLORS["border_accent"],
                font=font(12, "bold"),
                command=lambda k=key, exp=expense_name: self.switch_menu(k, lambda: self.show_payment_page(exp)),
            ).pack(anchor="w", padx=16, pady=(0, 14))

    def show_basic_info_page(self):
        self.clear_content_area()
        page = BasicInfoPage(self.content_area, self.current_db_path, self.reload_school_info)
        page.pack(fill="both", expand=True, padx=12, pady=12)

    def show_payment_page(self, selected_expense_type: str):
        self.clear_content_area()
        page = PoorStudentPage(self.content_area, self.current_db_path, selected_expense_type=selected_expense_type)
        page.pack(fill="both", expand=True, padx=8, pady=8)


if __name__ == "__main__":
    app = SchoolFinanceApp()
    app.mainloop()
