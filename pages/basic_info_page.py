import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk

from database.backup_manager import (
    backup_database,
    get_backup_dir,
    get_last_backup_info,
    restore_database_to_new_file,
    set_backup_dir,
)
from database.db_manager import (
    GRADE_LEVELS,
    add_master_student,
    bulk_save_students,
    clear_master_students,
    delete_master_student,
    get_all_homeroom_teachers,
    get_audit_logs,
    get_export_logs,
    get_master_students,
    get_school_info,
    save_all_homeroom_teachers,
    update_master_student,
    update_school_info,
)
from exporters.import_excel import inspect_and_read_excel
from utils.ui_theme import COLORS, configure_glass_treeview_style, font


class BasicInfoPage(ctk.CTkFrame):
    """ศูนย์กลางข้อมูลพื้นฐาน: ข้อมูลโรงเรียน, ผู้อำนวยการ, เจ้าหน้าที่การเงิน, ครูประจำชั้น และนำเข้าทะเบียนนักเรียน"""

    def __init__(self, master, db_path, on_data_updated_callback=None):
        super().__init__(master, fg_color="transparent")
        self.db_path = db_path
        self.on_data_updated = on_data_updated_callback
        self.entries = {}
        self.teacher_entries = {}
        self.editing_student_id = None
        self._students_by_id = {}

        self.build_ui()
        self.load_data()
        self.refresh_students_table()
        self.refresh_backup_and_logs()

    def build_ui(self):
        # ส่วนหัวแบบ Glass Banner
        header_card = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
        )
        header_card.pack(fill="x", padx=12, pady=(8, 10))

        ctk.CTkLabel(
            header_card,
            text="ข้อมูลพื้นฐานโรงเรียนและทะเบียนนักเรียน",
            font=font(20, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=20, pady=(12, 2))

        ctk.CTkLabel(
            header_card,
            text="ตั้งค่าข้อมูลโรงเรียน ผู้อำนวยการ เจ้าหน้าที่การเงิน ครูประจำชั้น และนำเข้าไฟล์นักเรียน DMC / Excel ครั้งเดียวเพื่อใช้ร่วมกันทุกเมนูจ่ายเงิน",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # แท็บสลับ 2 ส่วนหลัก: (1) ข้อมูลโรงเรียน & บุคลากร  (2) นำเข้าและจัดการทะเบียนนักเรียน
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
        self.tabview.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        try:
            self.tabview._segmented_button.configure(font=font(13, "bold"), height=36)
        except Exception:
            pass

        self.tab_school = self.tabview.add("ข้อมูลโรงเรียน / ผู้ลงนาม / ครูประจำชั้น")
        self.tab_students = self.tabview.add("นำเข้าและจัดการทะเบียนนักเรียน (Excel / DMC)")
        self.tab_backup = self.tabview.add("สำรอง / กู้คืน & ประวัติตรวจสอบ")

        self._build_school_and_teachers_tab()
        self._build_students_tab()
        self._build_backup_and_logs_tab()

    # ==========================================================
    # แท็บที่ 1: ข้อมูลโรงเรียน ผู้อำนวยการ เจ้าหน้าที่การเงิน และครูประจำชั้น
    # ==========================================================
    def _build_school_and_teachers_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_school, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=6, pady=4)

        input_kwargs = dict(
            height=36,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )

        # การ์ด 1: ข้อมูลโรงเรียน ผู้อำนวยการ และเจ้าหน้าที่การเงิน
        school_card = ctk.CTkFrame(
            scroll,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        school_card.pack(fill="x", padx=6, pady=(6, 12))

        ctk.CTkLabel(
            school_card,
            text="1. ข้อมูลโรงเรียน ผู้อำนวยการ และเจ้าหน้าที่การเงิน",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=18, pady=(12, 6))

        fields = [
            ("school_name", "ชื่อโรงเรียน *", "เช่น โรงเรียนบ้านไร่ลำปาง"),
            ("affiliation", "สังกัด / เขตพื้นที่การศึกษา", "เช่น สพป.กำแพงเพชร เขต 1"),
            ("address", "ที่ตั้งโรงเรียน", "เช่น 220 ม.24 ต.โกสัมพี อ.โกสัมพีนคร จ.กำแพงเพชร"),
            ("academic_year", "ปีงบประมาณ / ปีการศึกษา *", "เช่น 2569"),
            ("director_name", "ผู้อำนวยการโรงเรียน", "เช่น นางสาวอุทุมพร หงษ์ศรี"),
            ("finance_officer", "เจ้าหน้าที่การเงิน (ผู้จ่ายเงิน)", "เช่น นายสุจริต แจ่มจำรัส"),
            ("bank_account", "ชื่อบัญชีและเลขที่บัญชีธนาคาร", "เช่น ธ.กรุงไทย เลขที่ 123-4-56789-0"),
        ]

        for idx, (key, label_text, placeholder) in enumerate(fields):
            row = ctk.CTkFrame(school_card, fg_color="transparent")
            pad_bot = 14 if idx == len(fields) - 1 else 5
            row.pack(fill="x", padx=18, pady=(4, pad_bot))

            ctk.CTkLabel(
                row,
                text=label_text,
                width=225,
                anchor="w",
                font=font(13, "bold"),
                text_color=COLORS["text_primary"],
            ).pack(side="left", padx=(0, 8))

            entry = ctk.CTkEntry(row, placeholder_text=placeholder, **input_kwargs)
            entry.pack(side="left", fill="x", expand=True)
            self.entries[key] = entry

        # การ์ด 2: กำหนดครูประจำชั้นแต่ละระดับชั้น (อนุบาล 1 - ป.6)
        teacher_card = ctk.CTkFrame(
            scroll,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        teacher_card.pack(fill="x", padx=6, pady=(0, 12))

        ctk.CTkLabel(
            teacher_card,
            text="2. กำหนดชื่อครูประจำชั้นแต่ละระดับชั้น (อนุบาล 1 – ป.6)",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=18, pady=(12, 2))

        ctk.CTkLabel(
            teacher_card,
            text="ชื่อครูประจำชั้นที่ตั้งไว้จะถูกดึงไปใส่ให้อัตโนมัติในทุกเมนูจ่ายเงินและท้ายเอกสารหมายเลข ๑",
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=18, pady=(0, 10))

        t_grid = ctk.CTkFrame(teacher_card, fg_color="transparent")
        t_grid.pack(fill="x", padx=18, pady=(0, 14))
        t_grid.grid_columnconfigure((0, 1), weight=1, uniform="tcol")

        for idx, grade in enumerate(GRADE_LEVELS):
            r_i, c_i = divmod(idx, 2)
            cell = ctk.CTkFrame(t_grid, fg_color="transparent")
            cell.grid(
                row=r_i,
                column=c_i,
                sticky="ew",
                padx=(0, 10) if c_i == 0 else (10, 0),
                pady=4,
            )

            ctk.CTkLabel(
                cell,
                text=f"ชั้น {grade}",
                width=85,
                anchor="w",
                font=font(13, "bold"),
                text_color=COLORS["text_primary"],
            ).pack(side="left", padx=(0, 6))

            t_entry = ctk.CTkEntry(
                cell,
                placeholder_text=f"ชื่อ-สกุล ครูประจำชั้น {grade}",
                **input_kwargs,
            )
            t_entry.pack(side="left", fill="x", expand=True)
            self.teacher_entries[grade] = t_entry

        # แถบปุ่มบันทึกข้อมูลทั้งหมด
        action_bar = ctk.CTkFrame(scroll, fg_color="transparent")
        action_bar.pack(fill="x", padx=6, pady=(2, 10))

        ctk.CTkLabel(
            action_bar,
            text="* ช่องที่มีเครื่องหมายดอกจันจำเป็นต้องกรอก",
            font=font(12),
            text_color=COLORS["text_muted"],
        ).pack(side="left")

        ctk.CTkButton(
            action_bar,
            text="บันทึกข้อมูลพื้นฐานและครูประจำชั้น",
            width=250,
            height=42,
            corner_radius=11,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(14, "bold"),
            command=self.save_data,
        ).pack(side="right")

    # ==========================================================
    # แท็บที่ 2: นำเข้าและจัดการทะเบียนนักเรียนกลาง (Excel / DMC)
    # ==========================================================
    def _build_students_tab(self):
        # แถบนำเข้าและตัวกรอง
        top_card = ctk.CTkFrame(
            self.tab_students,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        top_card.pack(fill="x", padx=6, pady=(6, 8))

        row_top = ctk.CTkFrame(top_card, fg_color="transparent")
        row_top.pack(fill="x", padx=14, pady=10)

        self.lbl_student_stats = ctk.CTkLabel(
            row_top,
            text="ทะเบียนนักเรียนทั้งหมด: 0 คน  (เด็กยากจน: 0 คน)",
            font=font(14, "bold"),
            text_color=COLORS["text_primary"],
        )
        self.lbl_student_stats.pack(side="left")

        ctk.CTkButton(
            row_top,
            text="นำเข้าข้อมูลนักเรียนจาก Excel / DMC (.xlsx)",
            width=265,
            height=36,
            corner_radius=10,
            fg_color=COLORS["import_teal"],
            hover_color=COLORS["import_teal_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_import_students,
        ).pack(side="right")

        row_filter = ctk.CTkFrame(top_card, fg_color="transparent")
        row_filter.pack(fill="x", padx=14, pady=(0, 10))

        ctk.CTkLabel(row_filter, text="กรองระดับชั้น:", font=font(13, "bold"), text_color=COLORS["text_secondary"]).pack(side="left", padx=(0, 6))
        self.combo_student_grade = ctk.CTkComboBox(
            row_filter,
            values=["ทั้งหมด"] + GRADE_LEVELS,
            width=120,
            height=32,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(13),
            dropdown_font=font(13),
            command=lambda _: self.refresh_students_table(),
        )
        self.combo_student_grade.set("ทั้งหมด")
        self.combo_student_grade.pack(side="left", padx=(0, 14))

        self.var_filter_poor = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            row_filter,
            text="แสดงเฉพาะเด็กยากจน",
            variable=self.var_filter_poor,
            font=font(13),
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            command=self.refresh_students_table,
        ).pack(side="left", padx=(0, 14))

        self.ent_st_search = ctk.CTkEntry(
            row_filter,
            placeholder_text="ค้นหาชื่อ หรือ เลขบัตร 13 หลัก...",
            width=220,
            height=32,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(12),
        )
        self.ent_st_search.pack(side="right")
        self.ent_st_search.bind("<KeyRelease>", lambda _e: self.refresh_students_table())

        # ฟอร์มเพิ่ม / แก้ไขนักเรียนรายคนเข้าทะเบียนกลาง
        add_row_card = ctk.CTkFrame(
            self.tab_students,
            corner_radius=12,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        add_row_card.pack(fill="x", padx=6, pady=(0, 8))

        add_inner = ctk.CTkFrame(add_row_card, fg_color="transparent")
        add_inner.pack(fill="x", padx=12, pady=8)

        input_kw = dict(
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            border_width=1,
            font=font(13),
        )
        self.ent_st_name = ctk.CTkEntry(add_inner, placeholder_text="ชื่อ-สกุล นักเรียน *", **input_kw)
        self.ent_st_name.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.ent_st_cid = ctk.CTkEntry(add_inner, placeholder_text="เลขบัตร 13 หลัก / รหัส G", width=165, **input_kw)
        self.ent_st_cid.pack(side="left", padx=(0, 6))

        self.combo_st_add_grade = ctk.CTkComboBox(
            add_inner,
            values=GRADE_LEVELS,
            width=105,
            height=34,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border_input"],
            button_color=COLORS["primary"],
            button_hover_color=COLORS["primary_hover"],
            font=font(13),
            dropdown_font=font(13),
        )
        self.combo_st_add_grade.set("ป.1")
        self.combo_st_add_grade.pack(side="left", padx=(0, 8))

        self.var_st_add_poor = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            add_inner,
            text="ยากจน",
            variable=self.var_st_add_poor,
            width=75,
            font=font(13),
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
        ).pack(side="left", padx=(0, 6))

        self.btn_save_student = ctk.CTkButton(
            add_inner,
            text="+ เพิ่ม",
            width=90,
            height=34,
            corner_radius=9,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_add_master_student,
        )
        self.btn_save_student.pack(side="left")

        self.btn_cancel_st_edit = ctk.CTkButton(
            add_inner,
            text="ยกเลิก",
            width=72,
            height=34,
            corner_radius=9,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(12),
            command=self._reset_student_form,
        )

        # ตารางแสดงทะเบียนนักเรียนกลาง
        table_box = ctk.CTkFrame(
            self.tab_students,
            corner_radius=14,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        table_box.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        configure_glass_treeview_style()
        cols = ("no", "grade", "name", "cid", "poor")
        self.student_tree = ttk.Treeview(
            table_box,
            columns=cols,
            show="headings",
            selectmode="browse",
            style="Glass.Treeview",
        )
        self.student_tree.tag_configure("odd", background="#FFFFFF")
        self.student_tree.tag_configure("even", background="#F8FBFF")

        cfg = {
            "no": ("ที่", 50, "center"),
            "grade": ("ระดับชั้น", 95, "center"),
            "name": ("ชื่อ - สกุล นักเรียน", 250, "w"),
            "cid": ("เลขบัตรประจำตัวประชาชน 13 หลัก / รหัส G", 200, "center"),
            "poor": ("ความด้อยโอกาส", 110, "center"),
        }
        for c_id, (txt, w, anc) in cfg.items():
            self.student_tree.heading(c_id, text=txt)
            self.student_tree.column(c_id, width=w, anchor=anc)

        self.student_tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        self.student_tree.bind("<Double-1>", lambda _e: self.handle_start_edit_student())
        sb = ttk.Scrollbar(table_box, orient="vertical", command=self.student_tree.yview, style="Glass.Vertical.TScrollbar")
        self.student_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(4, 8), pady=8)

        # แถบจัดการ แก้ไข / ลบ ด้านล่าง
        bottom_st = ctk.CTkFrame(self.tab_students, fg_color="transparent")
        bottom_st.pack(fill="x", padx=6, pady=(0, 4))

        ctk.CTkButton(
            bottom_st,
            text="แก้ไขรายชื่อที่เลือก",
            width=135,
            height=34,
            corner_radius=9,
            fg_color=COLORS["glass_accent"],
            hover_color=COLORS["border_accent"],
            text_color=COLORS["text_accent"],
            border_width=1,
            border_color=COLORS["border_accent"],
            font=font(12, "bold"),
            command=self.handle_start_edit_student,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            bottom_st,
            text="ลบรายชื่อที่เลือก",
            width=125,
            height=34,
            corner_radius=9,
            fg_color=COLORS["danger_soft_bg"],
            hover_color=COLORS["danger_soft_hover"],
            text_color=COLORS["danger_text"],
            border_width=1,
            border_color=COLORS["danger_soft_border"],
            font=font(12, "bold"),
            command=self.handle_delete_master_student,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            bottom_st,
            text="ล้างทะเบียนนักเรียนทั้งหมด",
            width=165,
            height=34,
            corner_radius=9,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_secondary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(12),
            command=self.handle_clear_master_students,
        ).pack(side="left")

        ctk.CTkLabel(
            bottom_st,
            text="ดับเบิลคลิกแถวเพื่อแก้ไขได้ทันที",
            font=font(12),
            text_color=COLORS["text_muted"],
        ).pack(side="right")

    # ==========================================================
    # โหลด / บันทึก ข้อมูลพื้นฐานและครูประจำชั้น
    # ==========================================================
    def load_data(self):
        info = get_school_info(self.db_path)
        if info:
            for key, entry in self.entries.items():
                entry.delete(0, "end")
                entry.insert(0, info.get(key) or "")

        teachers = get_all_homeroom_teachers(self.db_path)
        for grade, t_entry in self.teacher_entries.items():
            t_entry.delete(0, "end")
            t_entry.insert(0, teachers.get(grade, ""))

    def save_data(self):
        data = {key: entry.get().strip() for key, entry in self.entries.items()}

        if not data["school_name"] or not data["academic_year"]:
            messagebox.showwarning(
                "ข้อมูลไม่ครบ",
                "กรุณากรอกชื่อโรงเรียนและปีการศึกษา",
            )
            return

        update_school_info(self.db_path, data)

        teachers_map = {grade: ent.get().strip() for grade, ent in self.teacher_entries.items()}
        save_all_homeroom_teachers(self.db_path, teachers_map)

        messagebox.showinfo(
            "บันทึกสำเร็จ",
            "บันทึกข้อมูลพื้นฐานโรงเรียน ผู้อำนวยการ เจ้าหน้าที่การเงิน และครูประจำชั้นเรียบร้อยแล้ว",
        )

        if self.on_data_updated:
            self.on_data_updated()

    # ==========================================================
    # จัดการและนำเข้าทะเบียนนักเรียนกลาง (Excel / DMC)
    # ==========================================================
    def refresh_students_table(self):
        for r in self.student_tree.get_children():
            self.student_tree.delete(r)

        all_students = get_master_students(self.db_path)
        total_all = len(all_students)
        total_poor = sum(1 for s in all_students if s["is_poor"])
        self.lbl_student_stats.configure(
            text=f"ทะเบียนนักเรียนทั้งหมด: {total_all} คน   (เด็กยากจน: {total_poor} คน)"
        )

        grade_filter = self.combo_student_grade.get()
        filtered = get_master_students(
            self.db_path,
            grade_level=grade_filter,
            only_poor=self.var_filter_poor.get(),
        )
        keyword = self.ent_st_search.get().strip().lower() if hasattr(self, "ent_st_search") else ""
        if keyword:
            filtered = [
                s for s in filtered
                if keyword in (s["full_name"] or "").lower() or keyword in (s["citizen_id"] or "").lower()
            ]

        self._students_by_id = {s["student_id"]: s for s in filtered}
        for idx, st in enumerate(filtered, start=1):
            stripe = "odd" if idx % 2 == 1 else "even"
            self.student_tree.insert(
                "",
                "end",
                values=(
                    idx,
                    st["grade_level"],
                    st["full_name"],
                    st["citizen_id"],
                    "เด็กยากจน" if st["is_poor"] else "ทั่วไป",
                ),
                tags=(st["student_id"], stripe),
            )

    def _reset_student_form(self):
        self.editing_student_id = None
        self.ent_st_name.delete(0, "end")
        self.ent_st_cid.delete(0, "end")
        self.var_st_add_poor.set(False)
        self.btn_save_student.configure(
            text="+ เพิ่ม",
            width=90,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
        )
        self.btn_cancel_st_edit.pack_forget()

    def handle_start_edit_student(self):
        sel = self.student_tree.selection()
        if not sel:
            messagebox.showinfo("ยังไม่ได้เลือกรายชื่อ", "กรุณาคลิกเลือกแถวนักเรียนที่ต้องการแก้ไข")
            return
        student_id = int(self.student_tree.item(sel[0])["tags"][0])
        st = self._students_by_id.get(student_id)
        if not st:
            return

        self.editing_student_id = student_id
        self.ent_st_name.delete(0, "end")
        self.ent_st_name.insert(0, st["full_name"])
        self.ent_st_cid.delete(0, "end")
        self.ent_st_cid.insert(0, st["citizen_id"])
        if st["grade_level"] in GRADE_LEVELS:
            self.combo_st_add_grade.set(st["grade_level"])
        self.var_st_add_poor.set(bool(st["is_poor"]))

        self.btn_save_student.configure(
            text="บันทึกแก้ไข",
            width=105,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
        )
        self.btn_cancel_st_edit.pack(side="left", padx=(6, 0))

    def handle_add_master_student(self):
        name = self.ent_st_name.get().strip()
        if not name:
            messagebox.showwarning("ข้อมูลไม่ครบ", "กรุณากรอกชื่อ-สกุลนักเรียน")
            return

        try:
            if self.editing_student_id is not None:
                update_master_student(
                    self.db_path,
                    student_id=self.editing_student_id,
                    full_name=name,
                    grade_level=self.combo_st_add_grade.get(),
                    citizen_id=self.ent_st_cid.get().strip(),
                    is_poor=self.var_st_add_poor.get(),
                )
            else:
                add_master_student(
                    self.db_path,
                    full_name=name,
                    grade_level=self.combo_st_add_grade.get(),
                    citizen_id=self.ent_st_cid.get().strip(),
                    is_poor=self.var_st_add_poor.get(),
                )
        except ValueError as exc:
            messagebox.showerror("ข้อมูลไม่ถูกต้อง", str(exc))
            return

        self._reset_student_form()
        self.refresh_students_table()
        if self.on_data_updated:
            self.on_data_updated()

    def handle_delete_master_student(self):
        sel = self.student_tree.selection()
        if not sel:
            return
        student_id = int(self.student_tree.item(sel[0])["tags"][0])
        if messagebox.askyesno("ยืนยันการลบ", "ต้องการลบนักเรียนคนนี้ออกจากทะเบียนกลางใช่หรือไม่?"):
            delete_master_student(self.db_path, student_id)
            if self.editing_student_id == student_id:
                self._reset_student_form()
            self.refresh_students_table()
            if self.on_data_updated:
                self.on_data_updated()

    def handle_clear_master_students(self):
        all_st = get_master_students(self.db_path)
        if not all_st:
            return
        if messagebox.askyesno(
            "ยืนยันการล้างข้อมูล",
            f"ต้องการล้างทะเบียนนักเรียนกลางทั้งหมด ({len(all_st)} คน) ใช่หรือไม่?\n(ไม่มีผลกับหลักฐานการจ่ายเงินที่บันทึกไปแล้ว)",
        ):
            clear_master_students(self.db_path)
            self._reset_student_form()
            self.refresh_students_table()
            if self.on_data_updated:
                self.on_data_updated()

    def handle_import_students(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("Excel Files", "*.xlsx")],
            title="เลือกไฟล์รายชื่อนักเรียนจากระบบ DMC หรือ Excel (.xlsx)",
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

        self._open_master_import_dialog(records, result["is_dmc"])

    def _open_master_import_dialog(self, records: list, is_dmc: bool):
        """ป๊อปอัปยืนยันการนำเข้าข้อมูลนักเรียนเข้าสู่ทะเบียนกลางในเมนูข้อมูลพื้นฐาน"""
        valid_grades = set(GRADE_LEVELS)
        if is_dmc:
            valid_recs = [r for r in records if r.get("grade_level") in valid_grades]
            skipped_count = len(records) - len(valid_recs)
        else:
            valid_recs = records
            skipped_count = 0

        poor_count = sum(1 for r in valid_recs if r.get("is_poor"))

        dialog = ctk.CTkToplevel(self)
        dialog.title("นำเข้าทะเบียนนักเรียน (ข้อมูลพื้นฐาน)")
        dialog.geometry("500x390")
        dialog.configure(fg_color=COLORS["bg_canvas"])
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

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
            text="นำเข้าข้อมูลนักเรียนเข้าสู่ระบบ",
            font=font(18, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(pady=(18, 4))

        mode_txt = "ตรวจพบไฟล์ระบบ DMC อัตโนมัติ" if is_dmc else "รูปแบบไฟล์ Excel ทั่วไป"
        info_txt = f"{mode_txt}  •  ระดับอนุบาล 1 – ป.6 จำนวน {len(valid_recs)} คน"
        if is_dmc:
            info_txt += f"\n(ระบุว่าเด็กยากจน {poor_count} คน" + (f", ข้ามระดับชั้นอื่น {skipped_count} คน)" if skipped_count else ")")
        ctk.CTkLabel(
            outer,
            text=info_txt,
            font=font(12),
            text_color=COLORS["text_secondary"],
            justify="center",
        ).pack(pady=(0, 12))

        existing_count = len(get_master_students(self.db_path))

        form = ctk.CTkFrame(
            outer,
            corner_radius=12,
            fg_color=("#FFFBEB", "#3B2D14") if existing_count > 0 else COLORS["glass_subtle"],
            border_width=1,
            border_color=("#FDE68A", "#785B1E") if existing_count > 0 else COLORS["border_subtle"],
        )
        form.pack(fill="x", padx=18, pady=4)

        notice_text = (
            f"ระบบจะล้างข้อมูลนักเรียนเดิมทั้งหมด ({existing_count} คน) ออกโดยอัตโนมัติ\n"
            f"แล้วแทนที่ด้วยรายชื่อที่นำเข้าใหม่จำนวน {len(valid_recs)} คน"
            if existing_count > 0
            else f"ระบบจะบันทึกข้อมูลนักเรียนชุดใหม่จำนวน {len(valid_recs)} คน เข้าสู่ทะเบียนกลาง"
        )
        ctk.CTkLabel(
            form,
            text=notice_text,
            font=font(13, "bold"),
            text_color=("#92400E", "#FDE68A") if existing_count > 0 else COLORS["text_primary"],
            justify="left",
        ).pack(anchor="w", padx=16, pady=12)

        grade_combo = None
        if not is_dmc:
            g_row = ctk.CTkFrame(form, fg_color="transparent")
            g_row.pack(fill="x", padx=16, pady=(0, 12))
            ctk.CTkLabel(
                g_row,
                text="กำหนดระดับชั้นให้รายชื่อนี้:",
                font=font(13, "bold"),
                text_color=COLORS["text_primary"],
            ).pack(side="left", padx=(0, 8))
            grade_combo = ctk.CTkComboBox(
                g_row,
                values=GRADE_LEVELS,
                width=120,
                height=32,
                corner_radius=9,
                fg_color=COLORS["input_bg"],
                border_color=COLORS["border_input"],
                button_color=COLORS["primary"],
                font=font(13),
                dropdown_font=font(13),
            )
            grade_combo.set("ป.1")
            grade_combo.pack(side="left")

        def confirm_master_import():
            to_save = []
            for r in valid_recs:
                target_g = r.get("grade_level") if is_dmc else (grade_combo.get() if grade_combo else "ป.1")
                to_save.append({
                    "citizen_id": r.get("citizen_id", ""),
                    "full_name": r.get("full_name", ""),
                    "grade_level": target_g,
                    "is_poor": bool(r.get("is_poor")),
                    "note": r.get("note", ""),
                })
            # ล้างข้อมูลนักเรียนเดิมทั้งหมดอัตโนมัติเมื่อนำเข้าข้อมูลใหม่ (พร้อมสำรองอัตโนมัติก่อนแทนที่)
            try:
                count = bulk_save_students(self.db_path, to_save, replace_existing=True, run_auto_backup=True)
            except Exception as exc:
                messagebox.showerror("นำเข้าไม่สำเร็จ", f"พบข้อมูลไม่ถูกต้อง:\n{exc}", parent=dialog)
                return
            dialog.destroy()
            self._reset_student_form()
            self.refresh_students_table()
            self.refresh_backup_and_logs()
            if self.on_data_updated:
                self.on_data_updated()
            messagebox.showinfo(
                "นำเข้าสำเร็จ",
                f"สำรองฐานข้อมูลเดิมอัตโนมัติ ล้างข้อมูลเดิม และนำเข้าข้อมูลใหม่เรียบร้อยแล้วจำนวน {count} คน",
            )

        btn_wrap = ctk.CTkFrame(outer, fg_color="transparent")
        btn_wrap.pack(fill="x", padx=18, pady=(16, 12))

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
            text="ยืนยันนำเข้าทะเบียนนักเรียน",
            height=40,
            corner_radius=10,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(14, "bold"),
            command=confirm_master_import,
        ).pack(side="right", fill="x", expand=True, padx=(10, 0))

    # ==========================================================
    # แท็บที่ 3: สำรอง/กู้คืนฐานข้อมูล (Task 8) และประวัติตรวจสอบ (Task 11)
    # ==========================================================
    def _build_backup_and_logs_tab(self):
        backup_card = ctk.CTkFrame(
            self.tab_backup,
            corner_radius=14,
            fg_color=COLORS["glass_subtle"],
            border_width=1,
            border_color=COLORS["border_subtle"],
        )
        backup_card.pack(fill="x", padx=6, pady=(6, 10))

        ctk.CTkLabel(
            backup_card,
            text="สำรองและกู้คืนฐานข้อมูล (SQLite Backup API)",
            font=font(14, "bold"),
            text_color=COLORS["text_accent"],
        ).pack(anchor="w", padx=16, pady=(12, 4))

        dir_row = ctk.CTkFrame(backup_card, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 6))

        self.lbl_backup_dir = ctk.CTkLabel(
            dir_row,
            text="โฟลเดอร์ปลายทางสำรอง: -",
            font=font(12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.lbl_backup_dir.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            dir_row,
            text="เลือกโฟลเดอร์สำรอง",
            width=155,
            height=30,
            corner_radius=8,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(12),
            command=self.handle_choose_backup_dir,
        ).pack(side="right")

        self.lbl_last_backup = ctk.CTkLabel(
            backup_card,
            text="สำรองสำเร็จล่าสุด: ยังไม่มีประวัติการสำรอง",
            font=font(12, "bold"),
            text_color=COLORS["text_emerald"],
            anchor="w",
        )
        self.lbl_last_backup.pack(fill="x", padx=16, pady=(0, 10))

        btn_row = ctk.CTkFrame(backup_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkButton(
            btn_row,
            text="สำรองฐานข้อมูลทันที",
            width=175,
            height=36,
            corner_radius=10,
            fg_color=COLORS["emerald"],
            hover_color=COLORS["emerald_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_manual_backup,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="กู้คืนไฟล์สำรองลงไฟล์ใหม่ (.db)",
            width=220,
            height=36,
            corner_radius=10,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self.handle_restore_backup,
        ).pack(side="left")

        ctk.CTkLabel(
            btn_row,
            text="ระบบสำรองอัตโนมัติก่อนนำเข้า / แทนที่ข้อมูล / ปิดโปรแกรม",
            font=font(11),
            text_color=COLORS["text_muted"],
        ).pack(side="right")

        # ส่วนประวัติตรวจสอบย้อนหลัง (Audit Logs & Export Logs)
        logs_card = ctk.CTkFrame(
            self.tab_backup,
            corner_radius=14,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        logs_card.pack(fill="both", expand=True, padx=6, pady=(0, 4))

        log_top = ctk.CTkFrame(logs_card, fg_color="transparent")
        log_top.pack(fill="x", padx=14, pady=(10, 4))

        ctk.CTkLabel(
            log_top,
            text="ประวัติการดำเนินการและการส่งออกเอกสาร",
            font=font(13, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        self.log_mode_var = ctk.StringVar(value="audit")
        ctk.CTkSegmentedButton(
            log_top,
            values=["audit", "export"],
            variable=self.log_mode_var,
            command=lambda _: self.refresh_backup_and_logs(),
            font=font(12, "bold"),
        ).pack(side="right")

        tree_wrap = ctk.CTkFrame(logs_card, fg_color="transparent")
        tree_wrap.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        configure_glass_treeview_style()
        self.log_tree = ttk.Treeview(
            tree_wrap,
            columns=("time", "operator", "action", "detail"),
            show="headings",
            style="Glass.Treeview",
        )
        self.log_tree.heading("time", text="วัน-เวลา")
        self.log_tree.heading("operator", text="ผู้ดำเนินการ")
        self.log_tree.heading("action", text="รายการ / รูปแบบ")
        self.log_tree.heading("detail", text="รายละเอียด / เหตุผล")
        self.log_tree.column("time", width=135, anchor="center", stretch=False)
        self.log_tree.column("operator", width=130, anchor="w", stretch=False)
        self.log_tree.column("action", width=155, anchor="center", stretch=False)
        self.log_tree.column("detail", width=340, anchor="w")

        self.log_tree.pack(side="left", fill="both", expand=True)
        sb_log = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.log_tree.yview, style="Glass.Vertical.TScrollbar")
        self.log_tree.configure(yscrollcommand=sb_log.set)
        sb_log.pack(side="right", fill="y", padx=(4, 0))

    def refresh_backup_and_logs(self):
        if not hasattr(self, "lbl_backup_dir"):
            return
        info = get_last_backup_info(self.db_path)
        self.lbl_backup_dir.configure(text=f"โฟลเดอร์ปลายทางสำรอง: {info.get('backup_dir') or '-'}")
        if info.get("last_backup_at"):
            self.lbl_last_backup.configure(
                text=f"สำรองสำเร็จล่าสุด: {info['last_backup_at']}  ({info.get('last_backup_reason') or 'manual'})"
            )
        else:
            self.lbl_last_backup.configure(text="สำรองสำเร็จล่าสุด: ยังไม่มีประวัติการสำรอง")

        for item in self.log_tree.get_children():
            self.log_tree.delete(item)

        if self.log_mode_var.get() == "audit":
            for r in get_audit_logs(self.db_path, limit=80):
                detail = r.get("reason") or r.get("after_json") or r.get("before_json") or ""
                if len(detail) > 120:
                    detail = detail[:117] + "..."
                self.log_tree.insert(
                    "",
                    "end",
                    values=(r.get("created_at", ""), r.get("operator", ""), r.get("action", ""), detail),
                )
        else:
            for r in get_export_logs(self.db_path, limit=80):
                baht = (r.get("total_satang", 0) or 0) / 100.0
                detail = f"{r.get('expense_type', '')} | ชั้น {r.get('grade_level', '')} | {r.get('record_count', 0)} คน | {baht:,.2f} บาท"
                self.log_tree.insert(
                    "",
                    "end",
                    values=(r.get("created_at", ""), r.get("operator", ""), f"ส่งออก {r.get('export_format', '')}", detail),
                )

    def handle_choose_backup_dir(self):
        folder = filedialog.askdirectory(
            title="เลือกโฟลเดอร์สำหรับเก็บไฟล์สำรองฐานข้อมูล",
            initialdir=get_backup_dir(self.db_path),
        )
        if folder:
            set_backup_dir(self.db_path, folder)
            self.refresh_backup_and_logs()
            if self.on_data_updated:
                self.on_data_updated()

    def handle_manual_backup(self):
        try:
            res = backup_database(self.db_path, reason="manual")
        except Exception as exc:
            messagebox.showerror("สำรองข้อมูลไม่สำเร็จ", str(exc))
            return
        self.refresh_backup_and_logs()
        if self.on_data_updated:
            self.on_data_updated()
        m = res["metrics"]
        messagebox.showinfo(
            "สำรองข้อมูลสำเร็จ",
            f"บันทึกไฟล์สำรองเรียบร้อยแล้ว:\n{res['backup_path']}\n\n"
            f"เวลา: {res['timestamp']}\n"
            f"ทะเบียนนักเรียน: {m['students_count']} คน\n"
            f"รายการจ่ายเงิน: {m['payments_count']} รายการ ({m['total_amount_satang'] / 100.0:,.2f} บาท)",
        )

    def handle_restore_backup(self):
        backup_file = filedialog.askopenfilename(
            title="เลือกไฟล์สำรองฐานข้อมูล (.db) ที่ต้องการกู้คืน",
            initialdir=get_backup_dir(self.db_path),
            filetypes=[("SQLite Backup", "*.db")],
        )
        if not backup_file:
            return
        target_new = filedialog.asksaveasfilename(
            title="เลือกตำแหน่งบันทึกไฟล์ฐานข้อมูลใหม่หลังกู้คืน (.db)",
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
            initialfile="restored_school_finance.db",
        )
        if not target_new:
            return
        try:
            res = restore_database_to_new_file(backup_file, target_new)
        except Exception as exc:
            messagebox.showerror("กู้คืนไม่สำเร็จ", str(exc))
            return

        src_m = res["source_metrics"]
        dst_m = res["restored_metrics"]
        messagebox.showinfo(
            "กู้คืนและตรวจสอบยอดสำเร็จ",
            f"กู้คืนลงไฟล์ใหม่เรียบร้อยแล้ว (ข้อมูลตรงกัน 100%):\n{res['restored_path']}\n\n"
            f"• โรงเรียน: {dst_m['school_name']}\n"
            f"• ทะเบียนนักเรียน: {dst_m['students_count']} / {src_m['students_count']} คน\n"
            f"• รายการจ่ายเงิน: {dst_m['payments_count']} / {src_m['payments_count']} รายการ\n"
            f"• ยอดเงินรวม: {dst_m['total_amount_satang'] / 100.0:,.2f} บาท\n\n"
            f"คุณสามารถกด 'สลับ / ปิดฐานข้อมูล' เพื่อเปิดใช้งานไฟล์ที่กู้คืนได้ทันที",
        )
