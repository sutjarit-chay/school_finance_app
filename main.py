import os
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from database.backup_manager import auto_backup, get_last_backup_info
from database.db_manager import create_new_database, get_school_info
from pages.basic_info_page import BasicInfoPage
from pages.dashboard_page import DashboardPage
from pages.poor_student_page import PoorStudentPage
from pages.reports_budget_page import ReportsBudgetPage
from utils.app_prefs import add_recent_database, get_last_database
from utils.ui_theme import COLORS, expense_label, font, install_app_icon

ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")

# รายการประเภทเงินทั้ง 4 รายการ (Strict Labels)
EXPENSE_MENU_ITEMS = [
    ("exp_equip", "ค่าอุปกรณ์การเรียน", "อุป"),
    ("exp_uniform", "ค่าเครื่องแบบนักเรียน", "ชด"),
    ("exp_poor", "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)", "ยจ"),
    ("exp_uniform_add", "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)", "พต"),
]


class SchoolFinanceApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.app_logo = install_app_icon(self)
        self.title("ระบบบริหารจัดการการเงินโรงเรียน")
        # ออกแบบให้พอดีจอ 1366x768 และรองรับการปรับขนาดข้อความ Windows (Task 14)
        self.geometry("1260x700")
        self.minsize(1024, 620)
        self.configure(fg_color=COLORS["bg_canvas"])

        self.current_db_path = None
        self.school_info = {}
        self.current_page = None
        self.sidebar_collapsed = False
        self.menu_buttons = {}
        self.menu_meta = {}
        self.section_labels = []

        # สำรองฐานข้อมูลอัตโนมัติเมื่อปิดโปรแกรม (Task 8)
        self.protocol("WM_DELETE_WINDOW", self.on_app_close)

        # คีย์ลัดมาตรฐานระดับหน้าต่าง (Task 15)
        self._bind_global_shortcuts()

        self.show_welcome_screen()

    def on_app_close(self):
        if self.current_db_path and os.path.exists(self.current_db_path):
            try:
                auto_backup(self.current_db_path, reason="on_app_close")
            except Exception:
                pass
        self.destroy()

    def _is_typing_widget(self) -> bool:
        w = self.focus_get()
        return isinstance(w, (tk.Entry, tk.Text))

    def _bind_global_shortcuts(self):
        self.bind_all("<Control-s>", self._shortcut_save)
        self.bind_all("<Control-S>", self._shortcut_save)
        self.bind_all("<Control-f>", self._shortcut_find)
        self.bind_all("<Control-F>", self._shortcut_find)
        self.bind_all("<Control-p>", self._shortcut_print_pdf)
        self.bind_all("<Control-P>", self._shortcut_print_pdf)
        self.bind_all("<Control-n>", self._shortcut_add_new)
        self.bind_all("<Control-N>", self._shortcut_add_new)
        self.bind_all("<Control-a>", self._shortcut_select_all)
        self.bind_all("<Control-A>", self._shortcut_select_all)
        self.bind_all("<Control-e>", self._shortcut_edit)
        self.bind_all("<Control-E>", self._shortcut_edit)
        self.bind_all("<F2>", self._shortcut_edit)
        self.bind_all("<Control-z>", self._shortcut_undo)
        self.bind_all("<Control-Z>", self._shortcut_undo)

    def _shortcut_save(self, _event=None):
        if isinstance(self.current_page, BasicInfoPage):
            self.current_page.save_data()
            return "break"

    def _shortcut_find(self, _event=None):
        if isinstance(self.current_page, PoorStudentPage):
            self.current_page.focus_search()
            return "break"
        if isinstance(self.current_page, BasicInfoPage) and hasattr(self.current_page, "ent_st_search"):
            self.current_page.ent_st_search.focus_set()
            return "break"

    def _shortcut_print_pdf(self, _event=None):
        if isinstance(self.current_page, PoorStudentPage):
            self.current_page.export_pdf()
            return "break"

    def _shortcut_add_new(self, _event=None):
        if isinstance(self.current_page, PoorStudentPage):
            self.current_page.focus_add_new()
            return "break"

    def _shortcut_select_all(self, _event=None):
        if not self._is_typing_widget() and isinstance(self.current_page, PoorStudentPage):
            self.current_page.select_all_for_export()
            return "break"

    def _shortcut_edit(self, _event=None):
        if isinstance(self.current_page, PoorStudentPage):
            self.current_page.handle_edit_selected()
            return "break"
        if isinstance(self.current_page, BasicInfoPage):
            self.current_page.handle_start_edit_student()
            return "break"

    def _shortcut_undo(self, _event=None):
        if not self._is_typing_widget() and isinstance(self.current_page, PoorStudentPage):
            self.current_page.handle_undo_draft()
            return "break"

    def clear_screen(self):
        self.current_page = None
        for widget in self.winfo_children():
            widget.destroy()

    # ==========================================
    # 1. หน้าจอเริ่มต้น (Modern Glass Welcome + เปิดฐานข้อมูลล่าสุด)
    # ==========================================
    def show_welcome_screen(self):
        self.clear_screen()
        last_db = get_last_database()

        card = ctk.CTkFrame(self, width=868, height=440, corner_radius=22,
                            fg_color=COLORS["glass_card"])
        card.place(relx=0.5, rely=0.5, anchor="center")
        card.pack_propagate(False)
        brand = ctk.CTkFrame(card, width=354, corner_radius=18, fg_color=COLORS["nav"])
        brand.pack(side="left", fill="y", padx=10, pady=10)
        brand.pack_propagate(False)
        if self.app_logo:
            tk.Label(brand, image=self.app_logo, bg=COLORS["nav"], bd=0).pack(
                anchor="w", padx=26, pady=(26, 8))
        ctk.CTkLabel(brand, text="●   ทำงานแบบออฟไลน์", text_color=COLORS["nav_mint"],
                     font=font(13, "bold")).pack(anchor="w", padx=30, pady=(0, 16))
        ctk.CTkLabel(brand, text="ระบบการเงิน\nโรงเรียน", justify="left",
                     font=font(34, "bold"), text_color="white").pack(anchor="w", padx=30)
        ctk.CTkLabel(brand, text="ทะเบียนนักเรียน   /   หลักฐานการจ่ายเงิน\nติดตามยอดจ่ายและสรุปรายงาน",
                     justify="left", font=font(14), text_color="#CEDCF1").pack(anchor="w", padx=30, pady=14)
        ctk.CTkLabel(brand, text="DMC     /     Excel     /     Word     /     PDF",
                     font=font(13), text_color="#AFC6E6").pack(side="bottom", anchor="w", padx=30, pady=28)

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(side="left", fill="x", expand=True, padx=(34, 44))
        ctk.CTkLabel(actions, text="เลือกฐานข้อมูล", font=font(26, "bold"),
                     text_color=COLORS["text_primary"]).pack(anchor="w")
        ctk.CTkLabel(actions, text="ใช้ไฟล์แยกตามโรงเรียนและปีการศึกษา", font=font(14),
                     text_color=COLORS["text_secondary"]).pack(anchor="w", pady=(0, 18))

        def action(label, callback, primary=False):
            ctk.CTkButton(
                actions, text=label, command=callback, font=font(15, "bold"),
                height=48, corner_radius=10, border_width=0 if primary else 1,
                border_color=COLORS["border_glass"],
                fg_color=COLORS["primary" if primary else "glass_subtle"],
                hover_color=COLORS["primary_hover" if primary else "glass_accent"],
                text_color=COLORS["text_on_accent" if primary else "text_primary"],
            ).pack(fill="x", pady=5)

        if last_db:
            ctk.CTkLabel(actions, text=os.path.basename(last_db), wraplength=380,
                         font=font(13), text_color=COLORS["text_accent"]).pack(anchor="w")
            action("เปิดฐานข้อมูลล่าสุด", lambda: self._open_db_path(last_db), True)
        action("เลือกไฟล์ฐานข้อมูล (.db)", self.open_existing_db, not last_db)
        action("+   สร้างฐานข้อมูลโรงเรียนใหม่", self.show_create_db_form)

    def show_create_db_form(self):
        self.clear_screen()

        card = ctk.CTkFrame(
            self,
            corner_radius=24,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
            width=540,
            height=490,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")
        card.pack_propagate(False)

        ctk.CTkLabel(card, text="ตั้งค่าฐานข้อมูลโรงเรียนใหม่", font=font(22, "bold"), text_color=COLORS["text_primary"]).pack(pady=(30, 4))
        ctk.CTkLabel(card, text="กรอกข้อมูลเบื้องต้นเพื่อสร้างไฟล์ฐานข้อมูล .db สำหรับโรงเรียนของคุณ", font=font(13), text_color=COLORS["text_secondary"]).pack(pady=(0, 18))

        form_wrap = ctk.CTkFrame(card, fg_color="transparent")
        form_wrap.pack(fill="x", padx=48)

        ikw = dict(height=40, corner_radius=10, fg_color=COLORS["input_bg"], border_color=COLORS["border_input"], border_width=1, font=font(14))

        ctk.CTkLabel(form_wrap, text="ชื่อโรงเรียน *", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(4, 4))
        self.entry_school = ctk.CTkEntry(form_wrap, placeholder_text="เช่น โรงเรียนบ้านไร่ลำปาง", **ikw)
        self.entry_school.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(form_wrap, text="ปีการศึกษา / ปีงบประมาณ *", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(2, 4))
        self.entry_year = ctk.CTkEntry(form_wrap, placeholder_text="เช่น 2569", **ikw)
        self.entry_year.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(form_wrap, text="ชื่อผู้อำนวยการโรงเรียน", font=font(13, "bold"), text_color=COLORS["text_primary"]).pack(anchor="w", pady=(2, 4))
        self.entry_director = ctk.CTkEntry(form_wrap, placeholder_text="เช่น นางสาวอุทุมพร หงษ์ศรี", **ikw)
        self.entry_director.pack(fill="x", pady=(0, 20))

        btn_row = ctk.CTkFrame(form_wrap, fg_color="transparent")
        btn_row.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(btn_row, text="ย้อนกลับ", width=120, height=42, corner_radius=10, fg_color=COLORS["ghost_bg"], hover_color=COLORS["ghost_hover"], text_color=COLORS["text_primary"], border_width=1, border_color=COLORS["border_glass"], font=font(14), command=self.show_welcome_screen).pack(side="left")
        ctk.CTkButton(btn_row, text="บันทึกและเข้าสู่ระบบ", height=42, corner_radius=10, fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"], text_color=COLORS["text_on_accent"], font=font(14, "bold"), command=self.save_new_db).pack(side="right", fill="x", expand=True, padx=(12, 0))

    def _open_db_path(self, file_path: str):
        info = get_school_info(file_path)
        if info:
            self.current_db_path = file_path
            add_recent_database(file_path)
            self.setup_main_workspace()
        else:
            messagebox.showerror("ไฟล์ไม่ถูกต้อง", "ไฟล์ที่เลือกไม่ใช่ฐานข้อมูลของโปรแกรมนี้")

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
            add_recent_database(file_path)
            self.setup_main_workspace()

    def open_existing_db(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("SQLite Database", "*.db")],
            title="เลือกไฟล์ฐานข้อมูลโรงเรียน",
        )
        if file_path:
            self._open_db_path(file_path)

    # ==========================================
    # 2. โครงสร้างหน้าหลัก (เมนูซ้ายย่อ/ขยายได้ + พื้นที่เนื้อหาหลัก — Task 14)
    # ==========================================
    def reload_school_info(self):
        self.school_info = get_school_info(self.current_db_path) or {}
        if hasattr(self, "sidebar_school_lbl") and self.sidebar_school_lbl.winfo_exists():
            self.sidebar_school_lbl.configure(text=self.school_info.get("school_name") or "โรงเรียน")
        if hasattr(self, "sidebar_year_lbl") and self.sidebar_year_lbl.winfo_exists():
            self.sidebar_year_lbl.configure(text=f"ปีการศึกษา {self.school_info.get('academic_year') or '-'}")
        if hasattr(self, "sidebar_backup_lbl") and self.sidebar_backup_lbl.winfo_exists():
            b_info = get_last_backup_info(self.current_db_path)
            b_txt = b_info.get("last_backup_at") or "ยังไม่เคยสำรอง"
            self.sidebar_backup_lbl.configure(text=f"สำรองล่าสุด: {b_txt}")

    def setup_main_workspace(self):
        self.clear_screen()
        self.school_info = get_school_info(self.current_db_path) or {}
        self.sidebar_collapsed = False

        # เมนูซ้ายย่อได้ (column=0) + พื้นที่เนื้อหาหลัก (column=1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.left_sidebar = ctk.CTkFrame(self, width=254, corner_radius=0, fg_color=COLORS["nav"])
        self.left_sidebar.grid(row=0, column=0, sticky="nsew")
        self.left_sidebar.pack_propagate(False)

        self.content_area = ctk.CTkFrame(
            self,
            corner_radius=18,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        self.content_area.grid(row=0, column=1, sticky="nsew", padx=12, pady=12)

        # หัว Sidebar + ปุ่มย่อ/ขยายเมนู (☰)
        top_bar = ctk.CTkFrame(self.left_sidebar, fg_color="transparent")
        top_bar.pack(fill="x", padx=12, pady=(12, 6))

        self.btn_toggle_nav = ctk.CTkButton(
            top_bar,
            text="☰  ย่อเมนู",
            height=32,
            corner_radius=9,
            fg_color=COLORS["nav_panel"],
            hover_color=COLORS["nav_hover"],
            text_color=COLORS["nav_text"],
            border_width=0,
            border_color=COLORS["border_subtle"],
            font=font(12, "bold"),
            command=self.toggle_sidebar,
        )
        self.btn_toggle_nav.pack(fill="x")

        # การ์ดแสดงชื่อโรงเรียน
        self.brand_box = ctk.CTkFrame(
            self.left_sidebar,
            corner_radius=12,
            fg_color=COLORS["nav_panel"],
            border_width=0,
            border_color=COLORS["border_accent"],
        )
        self.brand_box.pack(fill="x", padx=12, pady=(4, 10))

        self.sidebar_school_lbl = ctk.CTkLabel(
            self.brand_box,
            text=self.school_info.get("school_name") or "โรงเรียน",
            font=font(14, "bold"),
            text_color=COLORS["nav_text"],
            wraplength=202,
            justify="left",
        )
        self.sidebar_school_lbl.pack(anchor="w", padx=12, pady=(8, 1))

        self.sidebar_year_lbl = ctk.CTkLabel(
            self.brand_box,
            text=f"ปีการศึกษา {self.school_info.get('academic_year') or '-'}",
            font=font(12), height=20,
            text_color=COLORS["nav_muted"],
        )
        self.sidebar_year_lbl.pack(anchor="w", padx=12, pady=(0, 8))

        self.menu_buttons.clear()
        self.menu_meta.clear()
        self.section_labels.clear()

        menu = ctk.CTkScrollableFrame(self.left_sidebar, fg_color=COLORS["nav"],
                                      scrollbar_button_color=COLORS["nav_panel"],
                                      scrollbar_button_hover_color=COLORS["nav_hover"])

        def add_section(title: str):
            lbl = ctk.CTkLabel(menu, height=20, text=title, font=font(11, "bold"), text_color=COLORS["nav_muted"])
            lbl.pack(anchor="w", padx=16, pady=(8, 3))
            self.section_labels.append((lbl, len(self.menu_buttons)))

        def add_menu_btn(key: str, full_label: str, short_label: str, cmd_fn, is_expense: bool = False):
            self.menu_meta[key] = (full_label, short_label, is_expense)
            btn_h = 36
            btn = ctk.CTkButton(
                menu, width=40,
                text=full_label,
                height=btn_h,
                corner_radius=10,
                anchor="w",
                font=font(14),
                command=lambda k=key, fn=cmd_fn: self.switch_menu(k, fn),
            )
            try:
                btn._text_label.configure(wraplength=200, justify="left")
            except Exception:
                pass
            btn.pack(fill="x", padx=6, pady=2)
            self.menu_buttons[key] = btn

        # จัดหมวดหมู่ชัดเจนตาม Task 14: ภาพรวม / ข้อมูลพื้นฐาน / งานการเงิน / ตั้งค่า
        add_section("โรงเรียน")
        add_menu_btn("home", "ภาพรวมการเงิน", "หลัก", self.show_home_page)

        add_menu_btn("basic_info", "ข้อมูลโรงเรียนและทะเบียน", "ข้อมูล", lambda: self.show_basic_info_page(0))

        add_section("หลักฐานการจ่ายเงิน")
        for key, expense_name, short_code in EXPENSE_MENU_ITEMS:
            add_menu_btn(
                key,
                expense_label(expense_name),
                short_code,
                lambda exp=expense_name: self.show_payment_page(exp),
                is_expense=True,
            )

        add_section("จัดการระบบ")
        add_menu_btn("reports_budget", "อัตราเงิน วงเงิน และรายงาน", "รายงาน", self.show_reports_budget_page)

        add_menu_btn("settings_backup", "สำรอง กู้คืน และประวัติ", "สำรอง", lambda: self.show_basic_info_page(2))

        # ส่วนท้าย Sidebar
        self.footer_box = ctk.CTkFrame(self.left_sidebar, fg_color="transparent")
        self.footer_box.pack(side="bottom", fill="x", padx=12, pady=(6, 12))

        db_name = os.path.basename(self.current_db_path) if self.current_db_path else "-"
        self.db_pill = ctk.CTkFrame(
            self.footer_box,
            corner_radius=10,
            fg_color=COLORS["nav_panel"],
            border_width=0,
            border_color=COLORS["border_subtle"],
        )
        self.db_pill.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(
            self.db_pill,
            text=f"ไฟล์: {db_name}",
            font=font(12), height=20,
            text_color=COLORS["nav_muted"],
            wraplength=202,
            justify="left",
        ).pack(anchor="w", padx=10, pady=(5, 1))

        b_info = get_last_backup_info(self.current_db_path)
        self.sidebar_backup_lbl = ctk.CTkLabel(
            self.db_pill,
            text=f"สำรองล่าสุด: {b_info.get('last_backup_at') or 'ยังไม่เคยสำรอง'}",
            font=font(12), height=20,
            text_color=COLORS["nav_mint"],
            wraplength=202,
            justify="left",
        )
        self.sidebar_backup_lbl.pack(anchor="w", padx=10, pady=(0, 5))

        self.btn_switch_db = ctk.CTkButton(
            self.footer_box,
            text="สลับ / ปิดฐานข้อมูล",
            height=34,
            corner_radius=9,
            fg_color=COLORS["nav_panel"],
            hover_color=COLORS["nav_hover"],
            text_color=COLORS["nav_text"],
            border_width=0,
            border_color=COLORS["border_glass"],
            font=font(12, "bold"),
            command=self.show_welcome_screen,
        )
        self.btn_switch_db.pack(fill="x")
        menu.pack(fill="both", expand=True)

        self.switch_menu("home", self.show_home_page)

    def toggle_sidebar(self):
        """ย่อหรือขยายแถบเมนูด้านซ้ายเพื่อเพิ่มพื้นที่ตาราง (Task 14)"""
        self.sidebar_collapsed = not self.sidebar_collapsed
        if self.sidebar_collapsed:
            self.left_sidebar.configure(width=108)
            self.btn_toggle_nav.configure(text="☰")
            self.brand_box.pack_forget()
            self.db_pill.pack_forget()
            for lbl, _ in self.section_labels:
                lbl.pack_forget()
            for key, btn in self.menu_buttons.items():
                _, short_lbl, _ = self.menu_meta[key]
                btn.configure(text=short_lbl, anchor="center", height=38)
            self.btn_switch_db.configure(text="สลับ")
        else:
            self.left_sidebar.configure(width=254)
            self.btn_toggle_nav.configure(text="☰  ย่อเมนู")
            # แสดงทุกส่วนกลับมาตามลำดับเดิม
            self.brand_box.pack(fill="x", padx=12, pady=(4, 10), after=self.btn_toggle_nav.master)
            for key, btn in self.menu_buttons.items():
                full_lbl, _, is_exp = self.menu_meta[key]
                btn_h = 36
                btn.configure(text=full_lbl, anchor="w", height=btn_h)
            buttons = list(self.menu_buttons.values())
            for lbl, index in self.section_labels:
                lbl.pack(anchor="w", padx=16, pady=(8, 3), before=buttons[index])
            self.db_pill.pack(fill="x", pady=(0, 6), before=self.btn_switch_db)
            self.btn_switch_db.configure(text="สลับ / ปิดฐานข้อมูล")

    def switch_menu(self, active_key, page_function):
        for key, btn in self.menu_buttons.items():
            full_lbl, short_lbl, is_exp = self.menu_meta[key]
            display_txt = short_lbl if self.sidebar_collapsed else full_lbl
            is_active = (key == active_key)

            if is_active:
                btn.configure(
                    text=display_txt,
                    fg_color=COLORS["primary"],
                    hover_color=COLORS["primary_hover"],
                    text_color=COLORS["text_on_accent"],
                    border_width=0,
                    font=font(14, "bold"),
                )
            else:
                btn.configure(
                    text=display_txt,
                    fg_color=COLORS["nav"],
                    hover_color=COLORS["nav_hover"],
                    text_color=COLORS["nav_text"],
                    border_width=0,
                    border_color=COLORS["border_subtle"],
                    font=font(14),
                )

        page_function()

    def clear_content_area(self):
        self.current_page = None
        for widget in self.content_area.winfo_children():
            widget.destroy()

    # ==========================================
    # 3. หน้าย่อยต่างๆ
    # ==========================================
    def _open_expense_by_name(self, expense_name: str):
        for key, exp_lbl, _ in EXPENSE_MENU_ITEMS:
            if exp_lbl == expense_name:
                self.switch_menu(key, lambda e=exp_lbl: self.show_payment_page(e))
                return

    def show_home_page(self):
        self.clear_content_area()
        self.reload_school_info()
        page = DashboardPage(
            self.content_area,
            self.current_db_path,
            on_open_expense=self._open_expense_by_name,
            on_open_basic_info=lambda: self.switch_menu("basic_info", lambda: self.show_basic_info_page(0)),
            on_backup_updated=self.reload_school_info,
        )
        page.pack(fill="both", expand=True, padx=6, pady=6)
        self.current_page = page

    def show_basic_info_page(self, tab_index: int = 0):
        self.clear_content_area()
        page = BasicInfoPage(self.content_area, self.current_db_path, self.reload_school_info)
        page.pack(fill="both", expand=True, padx=6, pady=6)
        if tab_index == 2:
            page.tabview.set("สำรอง / กู้คืน & ประวัติตรวจสอบ")
        elif tab_index == 1:
            page.tabview.set("นำเข้าและจัดการทะเบียนนักเรียน (Excel / DMC)")
        self.current_page = page

    def show_payment_page(self, selected_expense_type: str):
        self.clear_content_area()
        page = PoorStudentPage(self.content_area, self.current_db_path, selected_expense_type=selected_expense_type)
        page.pack(fill="both", expand=True, padx=4, pady=4)
        self.current_page = page

    def show_reports_budget_page(self):
        self.clear_content_area()
        page = ReportsBudgetPage(self.content_area, self.current_db_path)
        page.pack(fill="both", expand=True, padx=6, pady=6)
        self.current_page = page


if __name__ == "__main__":
    app = SchoolFinanceApp()
    app.mainloop()
