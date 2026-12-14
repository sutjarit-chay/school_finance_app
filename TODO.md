
---

### 2. เนื้อหาสำหรับไฟล์ `TODO.md` (รายการงานให้ AI Agent ลงมือทำทีละขั้น)

```markdown
# TODO: แผนการดำเนินงานสำหรับ AI Agent ใน VS Code

กรุณาดำเนินการตามลำดับทีละข้อ สร้างไฟล์และเขียนโค้ดให้สมบูรณ์ พร้อมตรวจสอบ Error:

- [x] **Task 1: เตรียมสภาพแวดล้อมและโครงสร้างโฟลเดอร์**
  - ตรวจสอบ/สร้างโฟลเดอร์ `database/`, `utils/`, `exporters/`, `pages/`, `assets/fonts/`
  - ตรวจสอบว่าติดตั้งแพ็กเกจ `customtkinter`, `openpyxl`, `python-docx`, `reportlab` เรียบร้อยแล้ว

- [x] **Task 2: สร้างระบบฐานข้อมูล (`database/db_manager.py`)**
  - สร้างฟังก์ชัน `create_new_database`, `get_school_info`, `update_school_info` สำหรับตาราง `school_info`
  - สร้างตาราง `student_payments` (เก็บ `amount` เป็นหน่วยสตางค์ `INTEGER`) และฟังก์ชัน `add_student_payment`, `bulk_add_student_payments`, `get_filtered_payments`, `delete_student_payment`

- [x] **Task 3: สร้างตัวช่วยจัดรูปแบบภาษาไทย (`utils/thai_format.py`)**
  - สร้างฟังก์ชัน `to_thai_num` แปลงเลขอารบิกเป็นเลขไทย
  - สร้างฟังก์ชัน `format_citizen_id_thai` จัดรูปแบบเลขบัตรประชาชน 13 หลักให้เว้นวรรค `X XXXX XXXXX XX X` และแสดงเป็นเลขไทย

- [x] **Task 4: สร้างโมดูลนำเข้า Excel / DMC (`exporters/import_excel.py`)**
  - เขียนฟังก์ชัน `inspect_and_read_excel` รองรับทั้งไฟล์ DMC (หัวตารางแถว 2 แยกชั้น `อ.1`–`ป.6` และเช็กคอลัมน์ `ความด้อยโอกาส`) และไฟล์ Excel ทั่วไป

- [x] **Task 5: สร้างโมดูลส่งออกเอกสาร 3 รูปแบบ (`exporters/`)**
  - สร้าง `exporters/export_pdf.py` วาดแบบฟอร์ม `เอกสารหมายเลข ๑` ขนาด A4 แนวตั้ง ฝังฟอนต์ `THSarabunNew.ttf` ครบทุกองค์ประกอบตาม `HANDOFF.md`
  - สร้าง `exporters/export_word.py` สร้างไฟล์ `.docx` ตามแบบฟอร์มเดียวกัน
  - สร้าง `exporters/export_excel.py` สร้างตาราง `.xlsx` พร้อมสูตร `=SUM(...)`

- [x] **Task 6: สร้างหน้าจอ UI ย่อย (`pages/`)**
  - สร้าง `pages/basic_info_page.py` สำหรับแก้ไขข้อมูลพื้นฐานโรงเรียน (ชื่อโรงเรียน, สังกัด, ที่อยู่, ปีการศึกษา, ผู้อำนวยการ, เจ้าหน้าที่การเงิน, บัญชีธนาคาร)
  - สร้าง `pages/poor_student_page.py` แสดงหัวข้อประเภทเงินที่เลือก ตัวกรองชั้น/ภาคเรียน ช่องกรอกครูประจำชั้น ฟอร์มเพิ่มรายบุคคล ตาราง `Treeview` ปุ่ม `นำเข้าจากไฟล์ Excel / DMC (.xlsx)` (พร้อม Dialog ตั้งค่า) และปุ่มส่งออก `Excel`, `Word`, `PDF`

- [x] **Task 7: เชื่อมต่อระบบทั้งหมดใน `main.py` และทดสอบรัน**
  - สร้าง `main.py` ที่มีหน้าต้อนรับสร้าง/เปิดไฟล์ `.db` และหน้าหลักแบ่งพื้นที่ซ้าย-ขวา พร้อมเมนูประเภทเงิน 4 รายการแบบ Checkbox (`☐` / `☑`)
  - รันตรวจสอบ Syntax และทดสอบเปิดโปรแกรม `python main.py` เพื่อยืนยันว่าไม่มี Error
