from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Callable

import customtkinter as ctk

from exporters.export_pdf import DEFAULT_PDF_OPTIONS
from utils.thai_format import (
    build_cert_tokens,
    format_affiliation_formal,
    format_citizen_id,
    format_citizen_id_thai,
    split_thai_clusters,
    to_arabic_num,
    to_thai_num,
    wrap_tokens_to_lines,
)
from utils.ui_theme import COLORS, UI_FONT, font
from utils.validators import baht_text_thai

DOC_FONT = "TH Sarabun New"

EXPENSE_OPTIONS = [
    "ค่าอุปกรณ์การเรียน",
    "ค่าเครื่องแบบนักเรียน",
    "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)",
    "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)",
]

FORMAT_META = {
    "pdf": {
        "title": "ตัวอย่างก่อนส่งออกเอกสาร PDF (แบบหลักฐานการจ่ายเงิน)",
        "btn_text": "ยืนยันและบันทึกเป็น PDF (.pdf)",
        "btn_color": COLORS["pdf_rose"],
        "btn_hover": COLORS["pdf_rose_hover"],
        "badge_text": "PDF • A4 แนวตั้ง",
    },
    "word": {
        "title": "ตัวอย่างก่อนส่งออกเอกสาร Word (แบบหลักฐานการจ่ายเงิน)",
        "btn_text": "ยืนยันและบันทึกเป็น Word (.docx)",
        "btn_color": COLORS["word_blue"],
        "btn_hover": COLORS["word_blue_hover"],
        "badge_text": "Word (.docx) • A4 แนวตั้ง (เลขไทย)",
    },
    "excel": {
        "title": "ตัวอย่างก่อนส่งออกไฟล์ Excel (.xlsx)",
        "btn_text": "ยืนยันและบันทึกเป็น Excel (.xlsx)",
        "btn_color": COLORS["excel_green"],
        "btn_hover": COLORS["excel_green_hover"],
        "badge_text": "Excel (.xlsx) • พร้อมสูตร =SUM()",
    },
}


class ExportPreviewDialog(ctk.CTkToplevel):
    """หน้าต่างแสดงตัวอย่างเอกสารก่อนยืนยันบันทึกเป็น PDF, Word หรือ Excel (รองรับตัวเลือก PDF ครบ Task 12)"""

    def __init__(
        self,
        master,
        export_format: str,
        school_info: dict,
        filter_meta: dict,
        records: list,
        on_confirm: Callable[..., None],
    ):
        super().__init__(master)
        self.export_format = export_format.lower()
        self.school_info = school_info or {}
        self.filter_meta = filter_meta or {}
        self.records = records or []
        self.on_confirm = on_confirm
        self.pdf_options: dict[str, Any] = dict(DEFAULT_PDF_OPTIONS)

        meta = FORMAT_META.get(self.export_format, FORMAT_META["pdf"])
        self.title(meta["title"])
        self.geometry("1020x790")
        self.minsize(880, 640)
        self.configure(fg_color=COLORS["bg_canvas"])

        self.transient(master.winfo_toplevel())
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui(meta)

    def _doc_font(self, size: int, bold: bool = False) -> tuple:
        return (DOC_FONT, size, "bold") if bold else (DOC_FONT, size)

    def _fmt_num(self, val: Any) -> str:
        use_thai = self.pdf_options.get("numeral_mode", "thai") == "thai"
        return to_thai_num(val) if use_thai else to_arabic_num(val)

    def get_pdf_options(self) -> dict[str, Any]:
        if self.export_format != "pdf":
            return dict(DEFAULT_PDF_OPTIONS)
        return {
            "numeral_mode": "thai" if self.var_numeral.get() == "เลขไทย" else "arabic",
            "show_page_numbers": bool(self.var_page_num.get()),
            "show_baht_text": bool(self.var_baht_text.get()),
            "show_teacher_name": bool(self.var_show_teacher.get()),
            "blank_date": bool(self.var_blank_date.get()),
            "draft_watermark": bool(self.var_watermark.get()),
            "split_by_grade": bool(self.var_split_grade.get()),
        }

    def _handle_confirm(self) -> None:
        self.pdf_options = self.get_pdf_options()
        try:
            self.on_confirm(self, self.pdf_options)
        except TypeError:
            self.on_confirm(self)

    def _build_ui(self, meta: dict) -> None:
        # 1. แถบหัวด้านบน (Glass Toolbar)
        top_bar = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=COLORS["glass_card"],
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        top_bar.pack(fill="x", padx=16, pady=(14, 8))

        header_inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        header_inner.pack(fill="x", padx=18, pady=12)

        left_info = ctk.CTkFrame(header_inner, fg_color="transparent")
        left_info.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            left_info,
            text=meta["title"],
            font=font(17, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w")

        total_baht = sum((r.get("amount", 0) or 0) for r in self.records) / 100.0
        sub_line = (
            f"{meta['badge_text']}   •   "
            f"ชั้น {self.filter_meta.get('grade_level', '-')}   •   "
            f"ภาคเรียนที่ {self.filter_meta.get('semester', '-')}   •   "
            f"จำนวน {len(self.records)} คน   •   "
            f"รวม {total_baht:,.2f} บาท"
        )
        ctk.CTkLabel(
            left_info,
            text=sub_line,
            font=font(12),
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", pady=(2, 0))

        btn_group = ctk.CTkFrame(header_inner, fg_color="transparent")
        btn_group.pack(side="right")

        ctk.CTkButton(
            btn_group,
            text="ยกเลิก / แก้ไขก่อน",
            width=130,
            height=38,
            corner_radius=10,
            fg_color=COLORS["ghost_bg"],
            hover_color=COLORS["ghost_hover"],
            text_color=COLORS["text_primary"],
            border_width=1,
            border_color=COLORS["border_glass"],
            font=font(13),
            command=self.destroy,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_group,
            text=meta["btn_text"],
            width=220,
            height=38,
            corner_radius=10,
            fg_color=meta["btn_color"],
            hover_color=meta["btn_hover"],
            text_color=COLORS["text_on_accent"],
            font=font(13, "bold"),
            command=self._handle_confirm,
        ).pack(side="left")

        # 1.5 แถบตัวเลือกเอกสาร PDF (Task 12)
        if self.export_format == "pdf":
            opt_bar = ctk.CTkFrame(
                self,
                corner_radius=12,
                fg_color=COLORS["glass_subtle"],
                border_width=1,
                border_color=COLORS["border_subtle"],
            )
            opt_bar.pack(fill="x", padx=16, pady=(0, 8))

            opt_inner = ctk.CTkFrame(opt_bar, fg_color="transparent")
            opt_inner.pack(fill="x", padx=14, pady=8)

            self.var_numeral = ctk.StringVar(value="เลขไทย")
            ctk.CTkSegmentedButton(
                opt_inner,
                values=["เลขไทย", "เลขอารบิก"],
                variable=self.var_numeral,
                font=font(12, "bold"),
                command=lambda _: self._rerender_preview(),
            ).pack(side="left", padx=(0, 12))

            self.var_page_num = ctk.BooleanVar(value=True)
            self.var_baht_text = ctk.BooleanVar(value=True)
            self.var_show_teacher = ctk.BooleanVar(value=True)
            self.var_blank_date = ctk.BooleanVar(value=False)
            self.var_watermark = ctk.BooleanVar(value=False)
            self.var_split_grade = ctk.BooleanVar(value=False)

            cb_items = [
                ("เลขหน้า", self.var_page_num),
                ("ยอดตัวอักษร", self.var_baht_text),
                ("ชื่อครูประจำชั้น", self.var_show_teacher),
                ("เว้นวันที่รับเงิน", self.var_blank_date),
                ("ลายน้ำฉบับร่าง", self.var_watermark),
                ("แยกหน้าตามชั้น", self.var_split_grade),
            ]
            for lbl, var in cb_items:
                ctk.CTkCheckBox(
                    opt_inner,
                    text=lbl,
                    variable=var,
                    font=font(12),
                    fg_color=COLORS["primary"],
                    command=self._rerender_preview,
                    width=20,
                ).pack(side="left", padx=(0, 12))

        # 2. แถบแจ้งเตือนหากชื่อผู้ลงนามยังไม่ครบ
        if self.export_format in ("pdf", "word"):
            missing = []
            if not (self.filter_meta.get("teacher_name") or "").strip():
                missing.append("ครูประจำชั้น")
            if not (self.school_info.get("finance_officer") or "").strip():
                missing.append("เจ้าหน้าที่การเงิน")
            if not (self.school_info.get("director_name") or "").strip():
                missing.append("ผู้อำนวยการโรงเรียน")

            if missing:
                warn_bar = ctk.CTkFrame(
                    self,
                    corner_radius=12,
                    fg_color=("#FFFBEB", "#3B2D14"),
                    border_width=1,
                    border_color=("#FDE68A", "#785B1E"),
                )
                warn_bar.pack(fill="x", padx=16, pady=(0, 8))
                ctk.CTkLabel(
                    warn_bar,
                    text=(
                        f"ข้อแนะนำ: ยังไม่ได้ระบุชื่อ {', '.join(missing)} "
                        f"(เอกสารจะเว้นเป็นเส้นประให้ลงชื่อ หรือกด 'ยกเลิก / แก้ไขก่อน' เพื่อเติมข้อมูล)"
                    ),
                    font=font(12),
                    text_color=("#92400E", "#FDE68A"),
                ).pack(anchor="w", padx=14, pady=7)

        # 3. พื้นที่แสดงตัวอย่างเอกสารแบบเลื่อนขึ้น-ลงได้
        self.preview_shell = ctk.CTkScrollableFrame(
            self,
            corner_radius=16,
            fg_color=("#DDE6F0", "#0E1726"),
            border_width=1,
            border_color=COLORS["border_glass"],
        )
        self.preview_shell.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        self._rerender_preview()

    def _rerender_preview(self) -> None:
        self.pdf_options = self.get_pdf_options()
        for w in self.preview_shell.winfo_children():
            w.destroy()

        if self.export_format == "excel":
            self._render_excel_preview(self.preview_shell)
        else:
            self._render_official_doc_preview(self.preview_shell)

    # ==========================================================
    # ตัวอย่างเอกสารราชการ (PDF / Word)
    # ==========================================================
    def _render_official_doc_preview(self, parent) -> None:
        opts = self.pdf_options
        use_thai = opts.get("numeral_mode", "thai") == "thai"

        paper = tk.Frame(
            parent,
            bg="#FFFFFF",
            highlightbackground="#94A3B8",
            highlightthickness=1,
            padx=38,
            pady=28,
        )
        paper.pack(pady=16, padx=24, fill="x")

        # ป้ายแสดงสถานะลายน้ำฉบับร่าง (หากเปิดใช้)
        if opts.get("draft_watermark"):
            tk.Label(
                paper,
                text="[ ลายน้ำ: ฉบับร่าง — จะแสดงเฉียงกลางหน้ากระดาษทุกหน้าใน PDF ]",
                font=(UI_FONT, 10, "bold"),
                bg="#FEF2F2",
                fg="#B91C1C",
                pady=4,
            ).pack(fill="x", pady=(0, 8))

        # 1. หัวเรื่องกลางหน้ากระดาษ
        tk.Label(
            paper,
            text="แบบหลักฐานการจ่ายเงิน",
            font=self._doc_font(20, bold=True),
            bg="#FFFFFF",
            fg="#000000",
        ).pack(pady=(2, 0))

        sem_txt = self._fmt_num(self.filter_meta.get("semester", "....."))
        yr_txt = self._fmt_num(self.school_info.get("academic_year", "........"))
        tk.Label(
            paper,
            text=f"ภาคเรียนที่   {sem_txt}      ปีการศึกษา   {yr_txt}",
            font=self._doc_font(15),
            bg="#FFFFFF",
            fg="#000000",
        ).pack(pady=(0, 10))

        # 2. กล่อง Checkbox ประเภทเงิน 4 ช่อง
        sel = self.filter_meta.get("expense_type", "")
        chk_grid = tk.Frame(paper, bg="#FFFFFF")
        chk_grid.pack(fill="x", pady=(0, 6))
        chk_grid.grid_columnconfigure(0, weight=3)
        chk_grid.grid_columnconfigure(1, weight=2)

        for idx, label in enumerate(EXPENSE_OPTIONS):
            r_i, c_i = divmod(idx, 2)
            box = "☑" if sel == label else "☐"
            tk.Label(
                chk_grid,
                text=f"{box}  {label}",
                font=self._doc_font(14, bold=(sel == label)),
                bg="#FFFFFF",
                fg="#000000",
                anchor="w",
            ).grid(row=r_i, column=c_i, sticky="w", padx=(6, 10), pady=2)

        dash_canvas = tk.Canvas(paper, height=8, bg="#FFFFFF", highlightthickness=0)
        dash_canvas.pack(fill="x", pady=(4, 6))
        dash_canvas.bind(
            "<Configure>",
            lambda e, cv=dash_canvas: (
                cv.delete("all"),
                cv.create_line(0, 4, e.width, 4, dash=(4, 4), width=1.5, fill="#334155"),
            ),
        )

        # 3. ระดับชั้น
        grade_raw = self.filter_meta.get("grade_level", "")
        is_anuban = "อนุบาล" in grade_raw
        is_prathom = "ป." in grade_raw or "ประถม" in grade_raw
        anuban_num = self._fmt_num(grade_raw.replace("อนุบาล", "").strip()) if is_anuban else "...................."
        prathom_num = (
            self._fmt_num(grade_raw.replace("ป.", "").replace("ประถมศึกษาปีที่", "").strip())
            if is_prathom
            else "...................."
        )

        grade_row = tk.Frame(paper, bg="#FFFFFF")
        grade_row.pack(fill="x", pady=(2, 6))
        tk.Label(grade_row, text="ระดับชั้น", font=self._doc_font(15, bold=True), bg="#FFFFFF", fg="#000000").pack(
            side="left", padx=(6, 16)
        )
        tk.Label(
            grade_row,
            text=f"{'☑' if is_anuban else '☐'}  อนุบาลปีที่  {anuban_num}",
            font=self._doc_font(14),
            bg="#FFFFFF",
            fg="#000000",
        ).pack(side="left", padx=(0, 26))
        tk.Label(
            grade_row,
            text=f"{'☑' if is_prathom else '☐'}  ประถมศึกษาปีที่  {prathom_num}",
            font=self._doc_font(14),
            bg="#FFFFFF",
            fg="#000000",
        ).pack(side="left")

        # 4. ข้อความรับรอง (ย่อหน้า 2.5 ซม. + กระจายแบบไทยเต็มบรรทัด)
        total_st = self._fmt_num(len(self.records))
        school_raw = (self.school_info.get("school_name") or "").strip()
        if school_raw.startswith("โรงเรียน"):
            school_raw = school_raw[len("โรงเรียน"):].strip()
        school_name = self._fmt_num(school_raw) if school_raw else "........................................"
        aff_formal = format_affiliation_formal(self.school_info.get("affiliation", ""), thai_digits=use_thai)
        cert_tokens = build_cert_tokens(total_st, school_name, aff_formal)

        cert_font = tkfont.Font(family=DOC_FONT, size=14)
        cert_canvas = tk.Canvas(paper, bg="#FFFFFF", highlightthickness=0, height=90)
        cert_canvas.pack(fill="x", padx=2, pady=(4, 10))

        def _redraw_cert_justified(event=None):
            avail_w = (event.width if event else cert_canvas.winfo_width()) - 4
            if avail_w < 200:
                return
            cert_canvas.delete("all")
            indent_px = 70
            lines = wrap_tokens_to_lines(cert_tokens, cert_font.measure, avail_w - indent_px, avail_w)
            line_h = cert_font.metrics("linespace") + 4
            total_h = max(line_h * len(lines) + 4, 40)
            if int(cert_canvas.cget("height")) != total_h:
                cert_canvas.configure(height=total_h)

            for idx_l, line_txt in enumerate(lines):
                x0 = indent_px if idx_l == 0 else 0
                y0 = idx_l * line_h + 2
                target_w = (avail_w - indent_px) if idx_l == 0 else avail_w
                is_last = idx_l == len(lines) - 1

                if is_last:
                    cert_canvas.create_text(x0, y0, text=line_txt, font=cert_font, fill="#000000", anchor="nw")
                else:
                    clusters = split_thai_clusters(line_txt)
                    cl_widths = [cert_font.measure(cl) for cl in clusters]
                    sum_w = sum(cl_widths)
                    extra = target_w - sum_w
                    if len(clusters) > 1 and extra > 0:
                        step_extra = extra / (len(clusters) - 1)
                        cur_x = float(x0)
                        for cl, cw in zip(clusters, cl_widths):
                            cert_canvas.create_text(cur_x, y0, text=cl, font=cert_font, fill="#000000", anchor="nw")
                            cur_x += cw + step_extra
                    else:
                        cert_canvas.create_text(x0, y0, text=line_txt, font=cert_font, fill="#000000", anchor="nw")

        cert_canvas.bind("<Configure>", _redraw_cert_justified)

        # 5. ตาราง 7 คอลัมน์ + แถวรวมทั้งสิ้นในกริดเดียวกัน
        tbl = tk.Frame(paper, bg="#FFFFFF")
        tbl.pack(fill="x", pady=(0, 8))

        col_weights = [1, 5, 4, 2, 2, 2, 2]
        for c_i, w in enumerate(col_weights):
            tbl.grid_columnconfigure(c_i, weight=w, uniform="doccol")

        headers = [
            "ที่",
            "ชื่อ - สกุล นักเรียน",
            f"เลขบัตรประจำตัวประชาชน\nของนักเรียน {self._fmt_num('13 หลัก')}",
            "จำนวนเงิน\n(บาท)",
            "วันที่รับเงิน",
            "ลายมือชื่อ\nผู้ปกครอง/นักเรียน",
            "หมายเหตุ",
        ]
        for c_i, h_text in enumerate(headers):
            cell_f = tk.Frame(tbl, bg="#F8FAFC", highlightbackground="#000000", highlightthickness=1)
            cell_f.grid(row=0, column=c_i, sticky="nsew")
            tk.Label(
                cell_f,
                text=h_text,
                font=self._doc_font(13, bold=True),
                bg="#F8FAFC",
                fg="#000000",
                justify="center",
                padx=5,
                pady=5,
            ).pack(fill="both", expand=True)

        total_satang = 0
        for idx, rec in enumerate(self.records, start=1):
            amt_satang = rec.get("amount", 0) or 0
            total_satang += amt_satang
            note_val = rec.get("note") if rec.get("note") is not None else rec.get("remark", "")
            cid_disp = (
                format_citizen_id_thai(rec.get("citizen_id", ""))
                if use_thai
                else format_citizen_id(rec.get("citizen_id", ""))
            )
            date_disp = "" if opts.get("blank_date") else self._fmt_num(rec.get("paid_date", ""))
            row_vals = [
                (self._fmt_num(idx), "center"),
                (self._fmt_num(rec.get("full_name", "")), "w"),
                (cid_disp, "center"),
                (self._fmt_num(f"{amt_satang / 100.0:,.2f}"), "e"),
                (date_disp, "center"),
                ("", "center"),
                (self._fmt_num(note_val or ""), "center"),
            ]
            for c_i, (txt, anc) in enumerate(row_vals):
                cell_f = tk.Frame(tbl, bg="#FFFFFF", highlightbackground="#000000", highlightthickness=1)
                cell_f.grid(row=idx, column=c_i, sticky="nsew")
                tk.Label(
                    cell_f,
                    text=txt,
                    font=self._doc_font(13),
                    bg="#FFFFFF",
                    fg="#000000",
                    anchor=anc,
                    wraplength=200 if c_i == 1 else (90 if c_i == 6 else 0),
                    justify="left" if anc == "w" else "center",
                    padx=6,
                    pady=3,
                ).pack(fill="both", expand=True)

        # 6. แถวสรุป รวมทั้งสิ้น ในกริดเดียวกับตาราง
        sum_r = len(self.records) + 1
        tk.Label(
            tbl,
            text="รวมทั้งสิ้น",
            font=self._doc_font(15, bold=True),
            bg="#FFFFFF",
            fg="#000000",
            anchor="e",
            padx=8,
            pady=4,
        ).grid(row=sum_r, column=0, columnspan=3, sticky="nsew")

        sum_box = tk.Frame(tbl, bg="#FFFFFF", highlightbackground="#000000", highlightthickness=1)
        sum_box.grid(row=sum_r, column=3, sticky="nsew")
        tk.Label(
            sum_box,
            text=self._fmt_num(f"{total_satang / 100.0:,.2f}"),
            font=self._doc_font(15, bold=True),
            bg="#FFFFFF",
            fg="#000000",
            anchor="e",
            padx=6,
            pady=3,
        ).pack(fill="both", expand=True)

        for c_i in (4, 5, 6):
            tk.Label(tbl, text="", bg="#FFFFFF").grid(row=sum_r, column=c_i, sticky="nsew")

        # 7. ยอดรวมเป็นตัวอักษรไทย (ถ้าเปิดใช้งาน)
        if opts.get("show_baht_text", True):
            tk.Label(
                paper,
                text=f"({baht_text_thai(total_satang)})",
                font=self._doc_font(15, bold=True),
                bg="#FFFFFF",
                fg="#000000",
            ).pack(pady=(4, 14))
        else:
            tk.Frame(paper, bg="#FFFFFF", height=16).pack()

        # 8. ส่วนลงนามท้ายกระดาษ 3 ตำแหน่ง
        payer = self._fmt_num((self.school_info.get("finance_officer") or "").strip() or "..........................................")
        raw_teacher = (self.filter_meta.get("teacher_name") or "").strip() if opts.get("show_teacher_name", True) else ""
        teacher = self._fmt_num(raw_teacher) if raw_teacher else ".........................................."
        director = self._fmt_num((self.school_info.get("director_name") or "").strip() or "..........................................")

        sig_top = tk.Frame(paper, bg="#FFFFFF")
        sig_top.pack(fill="x", pady=(6, 18))
        sig_top.grid_columnconfigure((0, 1), weight=1, uniform="sig")

        tk.Label(
            sig_top,
            text=f"ลงชื่อ.................................................ผู้จ่ายเงิน\n( {payer} )",
            font=self._doc_font(14),
            bg="#FFFFFF",
            fg="#000000",
            justify="center",
        ).grid(row=0, column=0, sticky="nsew", padx=10)

        tk.Label(
            sig_top,
            text=f"ลงชื่อ.................................................ครูประจำชั้น\n( {teacher} )",
            font=self._doc_font(14),
            bg="#FFFFFF",
            fg="#000000",
            justify="center",
        ).grid(row=0, column=1, sticky="nsew", padx=10)

        tk.Label(
            paper,
            text="ตรวจสอบแล้วถูกต้อง",
            font=self._doc_font(15, bold=True),
            bg="#FFFFFF",
            fg="#000000",
        ).pack(pady=(4, 14))

        tk.Label(
            paper,
            text=f"ลงชื่อ.................................................ผู้อำนวยการโรงเรียน\n( {director} )",
            font=self._doc_font(14),
            bg="#FFFFFF",
            fg="#000000",
            justify="center",
        ).pack(pady=(0, 12))

        # 9. ท้ายหน้าตัวอย่าง (ข้อมูลกำกับ + เลขหน้า)
        if opts.get("show_page_numbers", True):
            foot = tk.Frame(paper, bg="#FFFFFF")
            foot.pack(fill="x", pady=(6, 0))
            tk.Frame(foot, bg="#CBD5E1", height=1).pack(fill="x", pady=(0, 4))
            tk.Label(
                foot,
                text=self._fmt_num(f"โรงเรียน{school_name}  |  {sel}  |  ชั้น {grade_raw}"),
                font=self._doc_font(12),
                bg="#FFFFFF",
                fg="#475569",
            ).pack(side="left")
            tk.Label(
                foot,
                text=f"หน้า {self._fmt_num(1)} / {self._fmt_num(1)}",
                font=self._doc_font(12),
                bg="#FFFFFF",
                fg="#475569",
            ).pack(side="right")

    # ==========================================================
    # ตัวอย่างตาราง Excel (.xlsx) พร้อมสูตร =SUM(...)
    # ==========================================================
    def _render_excel_preview(self, parent) -> None:
        sheet = tk.Frame(
            parent,
            bg="#FFFFFF",
            highlightbackground="#94A3B8",
            highlightthickness=1,
            padx=26,
            pady=22,
        )
        sheet.pack(pady=16, padx=24, fill="x")

        tab_bar = tk.Frame(sheet, bg="#FFFFFF")
        tab_bar.pack(fill="x", pady=(0, 10))
        tk.Label(
            tab_bar,
            text="  ชีต: หลักฐานการจ่ายเงิน  ",
            font=(UI_FONT, 10, "bold"),
            bg="#DCFCE7",
            fg="#166534",
            padx=8,
            pady=3,
        ).pack(side="left")

        tk.Label(
            sheet,
            text=f"แบบหลักฐานการจ่ายเงิน - {self.filter_meta.get('expense_type', '')}",
            font=self._doc_font(18, bold=True),
            bg="#FFFFFF",
            fg="#0F172A",
        ).pack(pady=(2, 2))

        school_raw = (self.school_info.get("school_name") or "").strip()
        school_disp = school_raw if school_raw.startswith("โรงเรียน") else f"โรงเรียน {school_raw}"
        tk.Label(
            sheet,
            text=(
                f"{school_disp} | "
                f"ระดับชั้น {self.filter_meta.get('grade_level', '')} | "
                f"ภาคเรียนที่ {self.filter_meta.get('semester', '')}"
            ),
            font=self._doc_font(14, bold=True),
            bg="#FFFFFF",
            fg="#334155",
        ).pack(pady=(0, 12))

        tbl = tk.Frame(sheet, bg="#94A3B8", padx=1, pady=1)
        tbl.pack(fill="x")

        col_weights = [1, 5, 4, 2, 2, 3, 2]
        for c_i, w in enumerate(col_weights):
            tbl.grid_columnconfigure(c_i, weight=w)

        headers = [
            "ที่",
            "ชื่อ - สกุล นักเรียน",
            "เลขบัตรประจำตัวประชาชน 13 หลัก",
            "จำนวนเงิน (บาท)",
            "วันที่รับเงิน",
            "ลายมือชื่อผู้ปกครอง/นักเรียน",
            "หมายเหตุ",
        ]
        for c_i, h_text in enumerate(headers):
            tk.Label(
                tbl,
                text=h_text,
                font=self._doc_font(13, bold=True),
                bg="#ECFDF5",
                fg="#065F46",
                padx=6,
                pady=6,
            ).grid(row=0, column=c_i, sticky="nsew", padx=(0, 1) if c_i < 6 else 0, pady=(0, 1))

        total_satang = 0
        for idx, rec in enumerate(self.records, start=1):
            amt_satang = rec.get("amount", 0) or 0
            total_satang += amt_satang
            note_val = rec.get("note") if rec.get("note") is not None else rec.get("remark", "")
            bg_row = "#FFFFFF" if idx % 2 == 1 else "#F8FAFC"
            row_vals = [
                (str(idx), "center"),
                (rec.get("full_name", ""), "w"),
                (str(rec.get("citizen_id", "") or ""), "center"),
                (f"{amt_satang / 100.0:,.2f}", "e"),
                (rec.get("paid_date", ""), "center"),
                ("", "center"),
                (note_val or "", "w"),
            ]
            for c_i, (txt, anc) in enumerate(row_vals):
                tk.Label(
                    tbl,
                    text=txt,
                    font=self._doc_font(13),
                    bg=bg_row,
                    fg="#0F172A",
                    anchor=anc,
                    padx=6,
                    pady=4,
                ).grid(row=idx, column=c_i, sticky="nsew", padx=(0, 1) if c_i < 6 else 0, pady=(0, 1))

        sum_r = len(self.records) + 1
        end_excel_row = 5 + len(self.records) - 1
        formula_str = f"=SUM(D5:D{end_excel_row})" if self.records else "0"

        for c_i in range(7):
            if c_i == 2:
                txt, anc, bg_c = "รวมทั้งสิ้น", "e", "#F1F5F9"
            elif c_i == 3:
                txt, anc, bg_c = f"{total_satang / 100.0:,.2f}", "e", "#DCFCE7"
            elif c_i == 4:
                txt, anc, bg_c = f"สูตร: {formula_str}", "w", "#F8FAFC"
            else:
                txt, anc, bg_c = "", "w", "#F8FAFC"
            tk.Label(
                tbl,
                text=txt,
                font=self._doc_font(13, bold=(c_i in (2, 3))),
                bg=bg_c,
                fg="#0F172A" if c_i != 4 else "#15803D",
                anchor=anc,
                padx=6,
                pady=5,
            ).grid(row=sum_r, column=c_i, sticky="nsew", padx=(0, 1) if c_i < 6 else 0)
