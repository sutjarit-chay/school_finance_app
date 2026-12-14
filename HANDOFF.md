# HANDOFF: ระบบบริหารจัดการการเงินโรงเรียน (Offline Desktop App)

## 1. ภาพรวมโปรเจกต์ (Project Overview)
- **เป้าหมาย:** พัฒนาโปรแกรมบริหารจัดการการเงินโรงเรียนแบบออฟไลน์ 100% รันได้ทั้ง Windows และ macOS สามารถสร้างและสลับไฟล์ฐานข้อมูล SQLite (`.db`) แยกตามโรงเรียน/ปีการศึกษาได้เอง แจกจ่ายง่าย (Zero-Setup)
- **Tech Stack:**
  - Language: Python 3.10+
  - GUI Framework: `customtkinter` + `tkinter.ttk`
  - Database: `sqlite3` (เก็บจำนวนเงินเป็น `INTEGER` หน่วยสตางค์ เพื่อป้องกันเศษทศนิยมคลาดเคลื่อน)
  - Export / Import: `openpyxl` (`.xlsx`), `python-docx` (`.docx`), `reportlab` (`.pdf` ฝังฟอนต์ `assets/fonts/THSarabunNew.ttf` และ `THSarabunNew Bold.ttf`)

## 2. โครงสร้างโฟลเดอร์มาตรฐาน (Directory Structure)
```text
school_finance_app/
├── HANDOFF.md
├── TODO.md
├── main.py                     # หน้าต่างหลัก (หน้าแรก + แถบเมนูด้านขวา)
├── assets/
│   └── fonts/
│       ├── THSarabunNew.ttf
│       └── THSarabunNew Bold.ttf
├── database/
│   └── db_manager.py           # จัดการ SQLite (school_info, student_payments, bulk insert)
├── utils/
│   └── thai_format.py          # แปลงเลขอารบิกเป็นเลขไทย และจัดรูปแบบเลขบัตร 13 หลัก
├── exporters/
│   ├── import_excel.py         # อ่านไฟล์ Excel ทั้งรูปแบบ DMC (หัวตารางแถว 2) และรูปแบบทั่วไป
│   ├── export_pdf.py           # สร้าง PDF เอกสารหมายเลข ๑ (A4 แนวตั้ง)
│   ├── export_word.py          # สร้างไฟล์ Word (.docx) เอกสารหมายเลข ๑
│   └── export_excel.py         # สร้างไฟล์ Excel (.xlsx) พร้อมสูตร =SUM()
└── pages/
    ├── basic_info_page.py      # หน้าจอจัดการข้อมูลพื้นฐานโรงเรียน
    └── poor_student_page.py    # หน้าจอจัดการหลักฐานการจ่ายเงินนักเรียน + ปุ่ม Import/Export
