import customtkinter as ctk
from tkinter import filedialog, messagebox
from database.db_manager import create_new_database, get_school_info
from pages.basic_info_page import BasicInfoPage
from pages.poor_student_page import PoorStudentPage

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

# รายการประเภทเงินทั้ง 4 รายการสำหรับแถบเมนูด้านขวา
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
        self.geometry("1120x680")
        self.minsize(1000, 620)
        self.current_db_path = None
        self.school_info = {}
        self.menu_buttons = {}
        self.menu_labels = {}  # เก็บข้อความต้นฉบับของแต่ละเมนู

        self.show_welcome_screen()

    def clear_screen(self):
        for widget in self.winfo_children():
            widget.destroy()

    # ==========================================
    # 1. หน้าจอเริ่มต้น (เลือกสร้างใหม่ หรือ เปิดไฟล์ .db)
    # ==========================================
    def show_welcome_screen(self):
        self.clear_screen()

        card = ctk.CTkFrame(self, corner_radius=15)
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.60, relheight=0.60)

        ctk.CTkLabel(card, text="ยินดีต้อนรับ", font=("Tahoma", 28, "bold"), text_color="#1f6aa5").pack(pady=(45, 5))
        ctk.CTkLabel(card, text="ระบบบริหารจัดการการเงินโรงเรียน", font=("Tahoma", 20, "bold")).pack(pady=(0, 35))

        ctk.CTkButton(
            card,
            text="+ สร้างฐานข้อมูลโรงเรียนใหม่",
            width=280,
            height=45,
            font=("Tahoma", 15, "bold"),
            command=self.show_create_db_form
        ).pack(pady=10)

        ctk.CTkButton(
            card,
            text="เปิดไฟล์ฐานข้อมูลที่มีอยู่ (.db)",
            width=280,
            height=45,
            fg_color="#2E8B57",
            hover_color="#226B42",
            font=("Tahoma", 15),
            command=self.open_existing_db
        ).pack(pady=10)

    def show_create_db_form(self):
        self.clear_screen()

        card = ctk.CTkFrame(self, corner_radius=15)
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.60, relheight=0.68)

        ctk.CTkLabel(card, text="ตั้งค่าฐานข้อมูลโรงเรียนใหม่", font=("Tahoma", 20, "bold")).pack(pady=(30, 20))

        self.entry_school = ctk.CTkEntry(card, placeholder_text="ชื่อโรงเรียน (เช่น โรงเรียนบ้านไร่ลำปาง)", width=380, height=38, font=("Tahoma", 14))
        self.entry_school.pack(pady=10)

        self.entry_year = ctk.CTkEntry(card, placeholder_text="ปีการศึกษา / ปีงบประมาณ (เช่น 2569)", width=380, height=38, font=("Tahoma", 14))
        self.entry_year.pack(pady=10)

        self.entry_director = ctk.CTkEntry(card, placeholder_text="ชื่อผู้อำนวยการโรงเรียน", width=380, height=38, font=("Tahoma", 14))
        self.entry_director.pack(pady=10)

        ctk.CTkButton(
            card,
            text="บันทึกและเข้าสู่ระบบ",
            width=260,
            height=42,
            font=("Tahoma", 14, "bold"),
            command=self.save_new_db
        ).pack(pady=(25, 10))

        ctk.CTkButton(
            card,
            text="ย้อนกลับ",
            width=120,
            fg_color="gray",
            font=("Tahoma", 13),
            command=self.show_welcome_screen
        ).pack(pady=5)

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
            title="บันทึกไฟล์ฐานข้อมูลโรงเรียน"
        )

        if file_path:
            create_new_database(file_path, school, year, director)
            self.current_db_path = file_path
            self.setup_main_workspace()

    def open_existing_db(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("SQLite Database", "*.db")],
            title="เลือกไฟล์ฐานข้อมูลโรงเรียน"
        )
        if file_path:
            info = get_school_info(file_path)
            if info:
                self.current_db_path = file_path
                self.setup_main_workspace()
            else:
                messagebox.showerror("ไฟล์ไม่ถูกต้อง", "ไฟล์ที่เลือกไม่ใช่ฐานข้อมูลของโปรแกรมนี้")

    # ==========================================
    # 2. โครงสร้างหน้าหลัก (เนื้อหาซ้าย + เมนูขวา)
    # ==========================================
    def reload_school_info(self):
        self.school_info = get_school_info(self.current_db_path) or {}

    def setup_main_workspace(self):
        self.clear_screen()
        self.reload_school_info()

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(0, weight=1)

        # พื้นที่เนื้อหาหลัก (ด้านซ้าย)
        self.content_area = ctk.CTkFrame(self, corner_radius=12)
        self.content_area.grid(row=0, column=0, sticky="nsew", padx=(15, 8), pady=15)

        # แถบเมนูหลัก (ด้านขวา - ขยายความกว้างเป็น 310px เพื่อรองรับชื่อประเภทเงินยาวๆ)
        self.right_sidebar = ctk.CTkFrame(self, width=310, corner_radius=12)
        self.right_sidebar.grid(row=0, column=1, sticky="nsew", padx=(8, 15), pady=15)
        self.right_sidebar.grid_propagate(False)

        ctk.CTkLabel(self.right_sidebar, text="เมนูระบบงาน", font=("Tahoma", 16, "bold")).pack(pady=(18, 10), padx=15)

        self.menu_buttons.clear()
        self.menu_labels.clear()

        # เมนูทั่วไป (หน้าแรก, ข้อมูลพื้นฐาน)
        general_menus = [
            ("home", "หน้าแรก", self.show_home_page),
            ("basic_info", "ข้อมูลพื้นฐาน", self.show_basic_info_page),
        ]
        for key, label, command_func in general_menus:
            self.menu_labels[key] = ("general", label)
            btn = ctk.CTkButton(
                self.right_sidebar,
                text=label,
                height=38,
                anchor="w",
                font=("Tahoma", 14),
                command=lambda k=key, fn=command_func: self.switch_menu(k, fn)
            )
            btn.pack(fill="x", padx=15, pady=4)
            self.menu_buttons[key] = btn

        # เส้นคั่นหัวข้อประเภทเงิน
        ctk.CTkLabel(
            self.right_sidebar,
            text="แบบหลักฐานการจ่ายเงิน (เลือกประเภท)",
            font=("Tahoma", 13, "bold"),
            text_color="gray"
        ).pack(anchor="w", padx=18, pady=(16, 6))

        # เมนูประเภทเงิน 4 รายการ (มีกล่องติ๊ก ☐ / ☑)
        for key, expense_name in EXPENSE_MENU_ITEMS:
            self.menu_labels[key] = ("checkbox", expense_name)
            btn_height = 52 if len(expense_name) > 30 else 42
            btn = ctk.CTkButton(
                self.right_sidebar,
                text=f"☐  {expense_name}",
                height=btn_height,
                anchor="w",
                font=("Tahoma", 13),
                command=lambda k=key, exp=expense_name: self.switch_menu(k, lambda: self.show_payment_page(exp))
            )
            try:
                btn._text_label.configure(wraplength=255, justify="left")
            except Exception:
                pass
            btn.pack(fill="x", padx=15, pady=4)
            self.menu_buttons[key] = btn

        # ปุ่มสลับฐานข้อมูลด้านล่างสุด
        ctk.CTkButton(
            self.right_sidebar,
            text="สลับ / ปิดฐานข้อมูล",
            height=38,
            fg_color="gray",
            hover_color="#555555",
            font=("Tahoma", 13),
            command=self.show_welcome_screen
        ).pack(side="bottom", fill="x", padx=15, pady=18)

        self.switch_menu("home", self.show_home_page)

    def switch_menu(self, active_key, page_function):
        """เปลี่ยนสีปุ่ม และสลับเครื่องหมาย ☐ เป็น ☑ เฉพาะเมนูที่ถูกเลือก"""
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
                    fg_color="#1f6aa5",
                    text_color="white",
                    border_width=0,
                    font=("Tahoma", 13 if menu_type == "checkbox" else 14, "bold")
                )
            else:
                btn.configure(
                    text=display_text,
                    fg_color="transparent",
                    text_color=("black", "white"),
                    border_width=1,
                    font=("Tahoma", 13 if menu_type == "checkbox" else 14)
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

        center_box = ctk.CTkFrame(self.content_area, fg_color="transparent")
        center_box.place(relx=0.5, rely=0.45, anchor="center")

        ctk.CTkLabel(center_box, text="ยินดีต้อนรับ", font=("Tahoma", 32, "bold"), text_color="#1f6aa5").pack(pady=(0, 10))
        ctk.CTkLabel(center_box, text="ระบบบริหารจัดการการเงินโรงเรียน", font=("Tahoma", 22, "bold")).pack(pady=(0, 15))
        ctk.CTkLabel(center_box, text=f"{self.school_info.get('school_name', '')}", font=("Tahoma", 24, "bold"), text_color="#2E8B57").pack(pady=(0, 10))
        ctk.CTkLabel(center_box, text=f"ปีงบประมาณ / ปีการศึกษา {self.school_info.get('academic_year', '')}", font=("Tahoma", 15), text_color="gray").pack(pady=5)

    def show_basic_info_page(self):
        self.clear_content_area()
        page = BasicInfoPage(self.content_area, self.current_db_path, self.reload_school_info)
        page.pack(fill="both", expand=True, padx=10, pady=10)

    def show_payment_page(self, selected_expense_type: str):
        self.clear_content_area()
        page = PoorStudentPage(self.content_area, self.current_db_path, selected_expense_type=selected_expense_type)
        page.pack(fill="both", expand=True, padx=10, pady=10)


if __name__ == "__main__":
    app = SchoolFinanceApp()
    app.mainloop()
