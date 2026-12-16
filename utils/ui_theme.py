from __future__ import annotations

import ctypes
import os
import platform
import sys
import tkinter as tk
from tkinter import ttk

try:
    import customtkinter as ctk
except Exception:  # pragma: no cover
    ctk = None  # type: ignore[assignment]

# ==========================================================
# Modern Glass Design System — Clean, Trustworthy, Friendly
# ==========================================================

UI_FONT = "Noto Sans Thai"
_FONTS_REGISTERED = False


def _project_root() -> str:
    if hasattr(sys, "_MEIPASS"):
        return str(sys._MEIPASS)  # type: ignore[attr-defined]
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install_app_icon(root: tk.Tk) -> tk.PhotoImage | None:
    base = os.path.join(_project_root(), "assets", "icons", "school_finance")
    try:
        logo = tk.PhotoImage(master=root, file=base + ".png")
        if sys.platform == "win32":
            icon = base + ".ico"
            root.iconbitmap(default=icon)

            # CustomTkinter schedules its own icon on each new dialog.
            def set_dialog_icon(event):
                if isinstance(event.widget, ctk.CTkToplevel):
                    event.widget.iconbitmap(icon)

            root.bind_class("Toplevel", "<Map>", set_dialog_icon, add="+")
        else:
            root.iconphoto(True, logo)
        return logo.subsample(4)
    except tk.TclError:
        # Older distributions may not yet include the icon assets.
        return None


def register_bundled_ui_fonts() -> bool:
    """ลงทะเบียนฟอนต์ Noto Sans Thai (UI) และ TH Sarabun New (ตัวอย่างเอกสาร) จาก assets/fonts"""
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return True

    font_dir = os.path.join(_project_root(), "assets", "fonts")
    font_files = [
        "NotoSansThai-Regular.ttf",
        "NotoSansThai-Bold.ttf",
        "THSarabunNew.ttf",
        "THSarabunNew Bold.ttf",
    ]
    loaded_any = False
    for fname in font_files:
        fpath = os.path.join(font_dir, fname)
        if not os.path.exists(fpath):
            continue
        if ctk is not None and hasattr(ctk, "FontManager"):
            try:
                if ctk.FontManager.load_font(fpath):
                    loaded_any = True
                    continue
            except Exception:
                pass
        if platform.system() == "Windows":
            try:
                fr_private = 0x10
                if ctypes.windll.gdi32.AddFontResourceExW(os.path.abspath(fpath), fr_private, 0) > 0:
                    loaded_any = True
            except Exception:
                pass

    _FONTS_REGISTERED = True
    return loaded_any


register_bundled_ui_fonts()

# พาเลตต์สีสไตล์ Modern Glass (Light / Dark tuples)
COLORS = {
    "nav": "#102544",
    "nav_panel": "#1B3659",
    "nav_hover": "#284970",
    "nav_text": "#F3F8FF",
    "nav_muted": "#B4C9E6",
    "nav_mint": "#80E8CF",
    # พื้นหลังหลัก (Glacial Ice / Deep Midnight Navy)
    "bg_canvas": ("#F0F4FA", "#0B1220"),
    # พื้นผิวกระจกฝ้าหลัก (Frosted White / Deep Slate Glass)
    "glass_card": ("#FFFFFF", "#131F33"),
    # พื้นผิวกระจกฝ้ารอง (Soft Ice Tint)
    "glass_subtle": ("#F5F9FE", "#17253C"),
    # พื้นผิวกระจกไฮไลต์สีฟ้าอ่อน (Active / Badge Tint)
    "glass_accent": ("#EBF3FE", "#1A3254"),
    # พื้นผิวกระจกสีเขียวมิ้นต์อ่อน (Summary / Success Tint)
    "glass_emerald": ("#ECFDF5", "#11322B"),
    # พื้นผิวช่องกรอกข้อมูล (Recessed Frosted Input)
    "input_bg": ("#F8FAFC", "#0F1A2C"),
    # เส้นขอบกระจกบางเฉียบ
    "border_glass": ("#DAE3EF", "#243752"),
    "border_subtle": ("#E2ECF6", "#1E2F47"),
    "border_accent": ("#BFDBFE", "#2B4F82"),
    "border_input": ("#CBD8E8", "#2B3E59"),
    # สีหลักแสดงความมั่นคง น่าเชื่อถือ (Institutional Royal Blue)
    "primary": ("#215CD5", "#2563EB"),
    "primary_hover": ("#1E40AF", "#1D4ED8"),
    # สีรองแสดงความอบอุ่น เป็นมิตร ปลอดภัยทางการเงิน (Emerald Teal)
    "emerald": ("#0F766E", "#0D9488"),
    "emerald_hover": ("#115E59", "#0F766E"),
    # สีปุ่มเฉพาะกิจ
    "import_teal": ("#0D9488", "#0D9488"),
    "import_teal_hover": ("#0F766E", "#115E59"),
    "excel_green": ("#15803D", "#16A34A"),
    "excel_green_hover": ("#166534", "#15803D"),
    "word_blue": ("#215CD5", "#2563EB"),
    "word_blue_hover": ("#1E40AF", "#1D4ED8"),
    "pdf_rose": ("#BE123C", "#E11D48"),
    "pdf_rose_hover": ("#9F1239", "#BE123C"),
    # ปุ่มลบแบบนุ่มนวล ไม่ฉูดฉาด
    "danger_soft_bg": ("#FEF2F2", "#3B1720"),
    "danger_soft_hover": ("#FEE2E2", "#521E2A"),
    "danger_soft_border": ("#FECACA", "#6E2636"),
    "danger_text": ("#B91C1C", "#FCA5A5"),
    # ปุ่มรองแบบกระจกใส
    "ghost_bg": ("#F1F5F9", "#1B2A42"),
    "ghost_hover": ("#E2E8F0", "#253856"),
    "menu_hover": ("#EEF5FE", "#1B2E4B"),
    # สีข้อความตามลำดับชั้น (Visual Hierarchy)
    "text_primary": ("#0F172A", "#F1F5F9"),
    "text_secondary": ("#475569", "#94A3B8"),
    "text_muted": ("#64748B", "#7C90AB"),
    "text_accent": ("#1D4ED8", "#60A5FA"),
    "text_emerald": ("#0F766E", "#34D399"),
    "text_on_accent": "#FFFFFF",
}


def expense_label(name: str) -> str:
    return {
        "ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)": "ปัจจัยพื้นฐานนักเรียนยากจน",
        "ค่าเครื่องแบบนักเรียน (เพิ่มเติม)": "เครื่องแบบ (เพิ่มเติม)",
    }.get(name, name)


def font(size: int, weight: str = "normal") -> tuple:
    """คืนค่า Tuple ฟอนต์มาตรฐานภาษาไทยที่อ่านง่ายและทันสมัย"""
    if weight == "bold":
        return (UI_FONT, size, "bold")
    return (UI_FONT, size)


def configure_glass_treeview_style() -> None:
    """ปรับแต่งสไตล์ตาราง ttk.Treeview ให้สะอาด เรียบหรู และเข้ากับธีม Modern Glass"""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "Glass.Treeview",
        background="#FFFFFF",
        foreground="#0F172A",
        fieldbackground="#FFFFFF",
        rowheight=34,
        borderwidth=0,
        relief="flat",
        font=(UI_FONT, 11),
    )
    style.map(
        "Glass.Treeview",
        background=[("selected", "#DBEAFE")],
        foreground=[("selected", "#0F172A")],
    )

    style.configure(
        "Glass.Treeview.Heading",
        background="#EFF5FC",
        foreground="#1E3A5F",
        relief="flat",
        borderwidth=0,
        padding=(8, 8),
        font=(UI_FONT, 11, "bold"),
    )
    style.map(
        "Glass.Treeview.Heading",
        background=[("active", "#E2EEFA")],
    )

    style.configure(
        "Glass.Vertical.TScrollbar",
        troughcolor="#F1F5F9",
        background="#CBD5E1",
        borderwidth=0,
        arrowsize=12,
        width=10,
    )
    style.map(
        "Glass.Vertical.TScrollbar",
        background=[("active", "#94A3B8")],
    )
