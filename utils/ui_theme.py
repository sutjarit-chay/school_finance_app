from __future__ import annotations

import platform
from tkinter import ttk

# ==========================================================
# Modern Glass Design System — Clean, Trustworthy, Friendly
# ==========================================================

UI_FONT = "Leelawadee UI" if platform.system() == "Windows" else "Tahoma"

# พาเลตต์สีสไตล์ Modern Glass (Light / Dark tuples)
COLORS = {
    # พื้นหลังหลัก (Glacial Ice / Deep Midnight Navy)
    "bg_canvas": ("#ECF2F8", "#0B1220"),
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
    "border_glass": ("#D4E2F1", "#243752"),
    "border_subtle": ("#E2ECF6", "#1E2F47"),
    "border_accent": ("#BFDBFE", "#2B4F82"),
    "border_input": ("#CBD8E8", "#2B3E59"),
    # สีหลักแสดงความมั่นคง น่าเชื่อถือ (Institutional Royal Blue)
    "primary": ("#1D4ED8", "#2563EB"),
    "primary_hover": ("#1E40AF", "#1D4ED8"),
    # สีรองแสดงความอบอุ่น เป็นมิตร ปลอดภัยทางการเงิน (Emerald Teal)
    "emerald": ("#0F766E", "#0D9488"),
    "emerald_hover": ("#115E59", "#0F766E"),
    # สีปุ่มเฉพาะกิจ
    "import_teal": ("#0D9488", "#0D9488"),
    "import_teal_hover": ("#0F766E", "#115E59"),
    "excel_green": ("#15803D", "#16A34A"),
    "excel_green_hover": ("#166534", "#15803D"),
    "word_blue": ("#1D4ED8", "#2563EB"),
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
        rowheight=32,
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
