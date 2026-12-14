# HANDOFF: ระบบบริหารจัดการการเงินโรงเรียน (Offline Desktop App)

## 1. ภาพรวมโปรเจกต์ (Project Overview)
- **เป้าหมาย:** พัฒนาโปรแกรมบริหารจัดการการเงินโรงเรียนแบบออฟไลน์ 100% รันได้ทั้ง Windows และ macOS สามารถสร้างและสลับไฟล์ฐานข้อมูล SQLite (`.db`) แยกตามโรงเรียน/ปีการศึกษาได้เอง แจกจ่ายง่าย (Zero-Setup)
- **สถานะปัจจุบัน:** พัฒนาและทดสอบครบทุกโมดูลหลักตาม `TODO.md` แล้ว (พร้อมใช้งานจริงและ Push ขึ้น GitHub แล้ว)
- **Repository:** https://github.com/sutjarit-chay/school_finance_app (Branch: `main`, Public)
- **Tech Stack:**
  - Language: Python 3.10+ (ทดสอบจริงบน Python 3.15.3)
  - GUI Framework: `customtkinter` + `tkinter.ttk`
  - Database: `sqlite3` (เก็บจำนวนเงินเป็น `INTEGER` หน่วยสตางค์ เพื่อป้องกันเศษทศนิยมคลาดเคลื่อน)
  - Export / Import: `openpyxl` (`.xlsx`), `python-docx` (`.docx`), `reportlab` (`.pdf` ฝังฟอนต์ `assets/fonts/THSarabunNew.ttf` และ `THSarabunNew Bold.ttf`)

## 2. โครงสร้างโฟลเดอร์มาตรฐาน (Directory Structure)
```text
school_finance_app/
├── .gitignore                  # ซ่อน *.db, __pycache__/, ไฟล์ส่งออกชั่วคราว
├── HANDOFF.md                  # เอกสารส่งมอบงานและสเปกของระบบ
├── TODO.md                     # แผนงานพัฒนา (ดำเนินการครบทั้ง 7 Task แล้ว)
├── requirements.txt            # รายการแพ็กเกจ Python ที่ต้องติดตั้ง
├── main.py                     # หน้าต่างหลัก (Welcome Screen + พื้นที่ซ้าย/แถบเมนูขวา)
├── assets/
│   └── fonts/
│       ├── THSarabunNew.ttf
│       └── THSarabunNew Bold.ttf
├── database/
│   ├── __init__.py
│   └── db_manager.py           # จัดการ SQLite (school_info, student_payments, auto-upgrade)
├── utils/
│   ├── __init__.py
│   ├── thai_format.py          # แปลงเลขไทย จัดรูปแบบเลขบัตร 13 หลัก/รหัส G และระดับชั้น
│   └── ui_theme.py             # ระบบธีมกลาง Modern Glass (สี, ฟอนต์ Leelawadee UI, Glass Treeview)
├── exporters/
│   ├── __init__.py
│   ├── import_excel.py         # อ่านไฟล์ Excel ทั้งรูปแบบ DMC (หัวตารางแถว 2) และรูปแบบทั่วไป
│   ├── export_pdf.py           # สร้าง PDF เอกสารหมายเลข ๑ (A4 แนวตั้ง, ReportLab Canvas)
│   ├── export_word.py          # สร้างไฟล์ Word (.docx) เอกสารหมายเลข ๑
│   └── export_excel.py         # สร้างไฟล์ Excel (.xlsx) พร้อมสูตร =SUM()
└── pages/
    ├── __init__.py
    ├── basic_info_page.py      # หน้าจอจัดการข้อมูลพื้นฐานโรงเรียน
    └── poor_student_page.py    # หน้าจอจัดการหลักฐานการจ่ายเงิน + นำเข้า DMC/Excel + ส่งออก
```

## 3. สเปกหลักของ UI และเอกสารราชการ (Strict Specifications)
- **หน้าจอหลัก (`main.py`):**
  - หน้า Welcome: แสดง `"ยินดีต้อนรับ ระบบบริหารจัดการการเงินโรงเรียน"` มีปุ่ม `+ สร้างฐานข้อมูลโรงเรียนใหม่` และ `เปิดไฟล์ฐานข้อมูลที่มีอยู่ (.db)`
  - พื้นที่ทำงานหลักแบ่ง 2 ฝั่ง: ฝั่งซ้ายเป็นพื้นที่เนื้อหาหลัก, ฝั่งขวาเป็นแถบเมนูกว้าง `310px` (`หน้าแรก`, `ข้อมูลพื้นฐาน`, และเมนูประเภทเงิน 4 รายการแบบ Checkbox `☐` / `☑` ที่เปลี่ยนสถานะตามรายการที่เลือก)
- **เมนูประเภทเงินทั้ง 4 รายการ (Strict Labels):**
  1. `ค่าอุปกรณ์การเรียน`
  2. `ค่าเครื่องแบบนักเรียน`
  3. `ค่าจัดการเรียนการสอน (ปัจจัยพื้นฐานสำหรับนักเรียนยากจน)`
  4. `ค่าเครื่องแบบนักเรียน (เพิ่มเติม)`
- **ระดับชั้นที่รองรับ (เฉพาะอนุบาลและประถมศึกษา — ตัดมัธยม และ ปวช./ปวส. ออกทั้งหมด):**
  - `อนุบาล 1`, `อนุบาล 2`, `อนุบาล 3`, `ป.1`, `ป.2`, `ป.3`, `ป.4`, `ป.5`, `ป.6`
- **แบบฟอร์มเอกสารหมายเลข ๑ (แบบหลักฐานการจ่ายเงิน):**
  - มุมขวาบน: `เอกสารหมายเลข ๑`
  - หัวเรื่อง: `แบบหลักฐานการจ่ายเงิน` ระบุ `ภาคเรียนที่ ... ปีการศึกษา ...`
  - กล่อง Checkbox ประเภทเงิน 4 ช่อง (ติ๊ก `☑` ตามเมนูที่เลือก) พร้อมเส้นประคั่นใน PDF
  - ระดับชั้นมีเฉพาะ `☐ อนุบาลปีที่...` และ `☐ ประถมศึกษาปีที่...` (ไม่มีมัธยม/ปวช.)
  - ข้อความรับรองตามระเบียบราชการ ระบุจำนวนนักเรียนทั้งสิ้น ชื่อโรงเรียน และสังกัดสำนักงานเขตพื้นที่การศึกษา (ดึงจาก `school_info`)
  - ตาราง 7 คอลัมน์: `ที่` | `ชื่อ - สกุล นักเรียน` | `เลขบัตรประจำตัวประชาชนของนักเรียน ๑๓ หลัก` | `จำนวนเงิน (บาท)` | `วันที่รับเงิน` | `ลายมือชื่อผู้ปกครอง/นักเรียน` | `หมายเหตุ`
  - ตัวเลขใน PDF และ Word แสดงเป็น **เลขไทย (`๐๑๒๓๔๕๖๗๘๙`)** และเลขบัตร 13 หลักจัดรูปแบบ `X XXXX XXXXX XX X` (คงเลข `0` นำหน้าและรหัสขึ้นต้นด้วย `G`)
  - แถวสรุป `รวมทั้งสิ้น` พร้อมกรอบสี่เหลี่ยมใต้คอลัมน์จำนวนเงิน (PDF ขึ้นหน้าใหม่อัตโนมัติพร้อมวาดหัวตารางซ้ำหากรายชื่อเกิน 1 หน้า)
  - ส่วนลงนามท้ายกระดาษ 3 ตำแหน่ง: ผู้จ่ายเงิน (ซ้าย), ครูประจำชั้น (ขวา), และ ตรวจสอบแล้วถูกต้อง / ผู้อำนวยการโรงเรียน (ล่างกลาง)

## 4. โครงสร้างฐานข้อมูลและสัญญาระหว่างโมดูล (Contracts)
### ฐานข้อมูล SQLite (`database/db_manager.py`)
- ตาราง `school_info`: `id (=1)`, `school_name`, `affiliation`, `address`, `academic_year`, `director_name`, `finance_officer`, `bank_account`
- ตาราง `student_payments`:
  - `payment_id INTEGER PRIMARY KEY AUTOINCREMENT`
  - `expense_type TEXT NOT NULL`
  - `citizen_id TEXT DEFAULT ''`
  - `full_name TEXT NOT NULL`
  - `grade_level TEXT NOT NULL`
  - `semester TEXT NOT NULL` (รูปแบบ `1/2569`, `2/2569`)
  - `amount INTEGER NOT NULL DEFAULT 0` (**เก็บเป็นหน่วยสตางค์** — ฟังก์ชัน `add_student_payment` / `bulk_add_student_payments` รับค่าเป็นบาทแล้วแปลงผ่าน `baht_to_satang` อัตโนมัติ)
  - `paid_date TEXT DEFAULT ''`
  - `teacher_name TEXT DEFAULT ''`
  - `note TEXT DEFAULT ''`
- รองรับการเปิดไฟล์ `.db` รุ่นเก่า (อัปเกรดตารางอัตโนมัติใน `_ensure_tables`)

### สัญญาฟังก์ชันหลัก (Module Interfaces)
- **`PoorStudentPage(master, db_path, selected_expense_type: str)`**
- **`inspect_and_read_excel(file_path: str) -> dict`**
  - คืนค่า `{"is_dmc": bool, "records": list, "errors": list}`
  - ตรวจจับไฟล์ DMC อัตโนมัติ (หัวตารางแถว 1–5 ที่มี `เลขประจำตัวนักเรียน`, `คำนำหน้าชื่อ`, `ชื่อ`), แปลง `อ.1–อ.3` → `อนุบาล 1–อนุบาล 3`, ตัดเลขห้อง (`/1`), ตัด `-` กรณีไม่มีนามสกุล, คงเลข `0` นำหน้าและรหัส `G`, เช็ก `is_poor` จากคอลัมน์ `ความด้อยโอกาส`
  - คืนค่า `amount` เป็นหน่วยบาท (`float`) และ `note` เป็นข้อความ
- **Exporters ทั้ง 3 ไฟล์ใช้ Signature เดียวกันทั้งหมด:**
  - `export_payment_pdf(output_path, school_info, filter_meta, records)`
  - `export_payment_word(output_path, school_info, filter_meta, records)`
  - `export_payment_excel(output_path, school_info, filter_meta, records)`
  - โดย `filter_meta = {"expense_type", "grade_level", "semester", "teacher_name"}` และ `records` มี `amount` เป็นหน่วยสตางค์ (`INTEGER`)

## 5. วิธีติดตั้งและรันโปรแกรม (Setup & Run)
```powershell
# 1. ติดตั้งแพ็กเกจที่จำเป็น
pip install -r requirements.txt

# 2. รันโปรแกรม
python main.py
# หรือกรณีเครื่องใช้ Python ของ uv:
& "C:\Users\CHAYPRO\.local\bin\python3.15.exe" main.py
```
> **หมายเหตุเรื่องความเป็นส่วนตัว:** ไฟล์ฐานข้อมูล `*.db` (เช่น `finance_ปีการศึกษา 2569.db`) และไฟล์เอกสารที่ส่งออกถูกระบุไว้ใน `.gitignore` เพื่อไม่ให้ข้อมูลส่วนบุคคลของนักเรียนและโรงเรียนถูกอัปโหลดขึ้น GitHub

## 6. แนวทางต่อยอดในอนาคต (Next Steps / Backlog)
- เพิ่มฟีเจอร์แก้ไขรายการนักเรียนที่มีอยู่แล้วในตาราง (Double-click / ปุ่มแก้ไขรายบุคคล) และปุ่มปรับจำนวนเงิน/วันที่รับเงินพร้อมกันทั้งห้อง
- เพิ่มหน้าสรุปยอดรวมงบประมาณทุกประเภทเงินและทุกระดับชั้น (Dashboard / รายงานสรุปประจำภาคเรียน)
- แพ็กเกจเป็นไฟล์ `.exe` แบบ Portable ด้วย `PyInstaller` (พร้อมฝังโฟลเดอร์ `assets/fonts/` และ `customtkinter`) เพื่อแจกจ่ายให้โรงเรียนอื่นใช้งานแบบ Zero-Setup
