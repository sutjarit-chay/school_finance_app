import openpyxl

THAI_TO_ARABIC = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")

# แปลงชื่อชั้นให้เป็นมาตรฐานเดียวกันในฐานข้อมูล
GRADE_MAP = {
    "อ.1": "อนุบาล 1", "อนุบาล1": "อนุบาล 1", "อนุบาล 1": "อนุบาล 1",
    "อ.2": "อนุบาล 2", "อนุบาล2": "อนุบาล 2", "อนุบาล 2": "อนุบาล 2",
    "อ.3": "อนุบาล 3", "อนุบาล3": "อนุบาล 3", "อนุบาล 3": "อนุบาล 3",
    "ป.1": "ป.1", "ป.2": "ป.2", "ป.3": "ป.3",
    "ป.4": "ป.4", "ป.5": "ป.5", "ป.6": "ป.6",
}


def normalize_text(val) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def normalize_grade(raw_grade: str) -> str:
    g = normalize_text(raw_grade).translate(THAI_TO_ARABIC).split("/", 1)[0].replace(" ", "")
    for k, v in GRADE_MAP.items():
        if k.replace(" ", "") == g:
            return v
    return normalize_text(raw_grade)


def inspect_and_read_excel(file_path: str) -> dict:
    """
    ตรวจสอบโครงสร้างไฟล์ Excel อัตโนมัติ (รองรับทั้งไฟล์ DMC และไฟล์ทั่วไป)
    คืนค่า dict: {"is_dmc": bool, "records": list, "errors": list}
    """
    wb = openpyxl.load_workbook(file_path, data_only=True)
    try:
        ws = wb.active

        # ค้นหาแถวหัวตาราง (ตรวจสอบ 5 แถวแรก)
        header_row_idx = None
        col_map = {}
        is_dmc = False

        max_scan = min(5, ws.max_row or 0)
        for r_idx in range(1, max_scan + 1):
            row_vals = [normalize_text(ws.cell(row=r_idx, column=c).value) for c in range(1, ws.max_column + 1)]
            if "เลขประจำตัวนักเรียน" in row_vals and "คำนำหน้าชื่อ" in row_vals and "ชื่อ" in row_vals:
                header_row_idx = r_idx
                is_dmc = True
                for c_idx, name in enumerate(row_vals):
                    if name and name not in col_map:  # เก็บคอลัมน์แรกกรณีชื่อซ้ำ
                        col_map[name] = c_idx
                break

        records = []
        errors = []

        if is_dmc:
            # อ่านข้อมูลรูปแบบไฟล์ DMC (เช่น 2567-1-student.xlsx)
            for row_num, row in enumerate(
                ws.iter_rows(min_row=header_row_idx + 1, values_only=True),
                start=header_row_idx + 1,
            ):
                if not row or all(cell is None or str(cell).strip() == "" for cell in row):
                    continue

                cid = normalize_text(row[col_map["เลขประจำตัวนักเรียน"]])
                if not cid.upper().startswith("G") and cid.isdigit() and len(cid) == 12:
                    cid = "0" + cid

                raw_grade = normalize_text(row[col_map["ชั้น"]]) if "ชั้น" in col_map else ""
                prefix = normalize_text(row[col_map["คำนำหน้าชื่อ"]])
                first_name = normalize_text(row[col_map["ชื่อ"]])
                last_name = normalize_text(row[col_map["นามสกุล"]]) if "นามสกุล" in col_map else ""
                disadvantaged = normalize_text(row[col_map["ความด้อยโอกาส"]]) if "ความด้อยโอกาส" in col_map else "-"

                if not first_name:
                    continue

                # รวมคำนำหน้า + ชื่อ + นามสกุล (ตัด '-' ออกหากไม่มีนามสกุล)
                if last_name and last_name != "-":
                    full_name = f"{prefix}{first_name} {last_name}".strip()
                else:
                    full_name = f"{prefix}{first_name}".strip()

                records.append({
                    "full_name": full_name,
                    "citizen_id": cid,
                    "grade_level": normalize_grade(raw_grade),
                    "is_poor": ("ยากจน" in disadvantaged),
                    "amount": 0.0,
                    "paid_date": "",
                    "note": "",
                })
        else:
            # อ่านรูปแบบตารางทั่วไป (คอลัมน์: ชื่อ-สกุล | เลขบัตร | จำนวนเงิน | วันที่รับ | หมายเหตุ)
            for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if not row or all(cell is None or str(cell).strip() == "" for cell in row):
                    continue

                full_name = normalize_text(row[0]) if len(row) > 0 else ""
                raw_cid = normalize_text(row[1]).translate(THAI_TO_ARABIC) if len(row) > 1 else ""
                raw_amt = normalize_text(row[2]).translate(THAI_TO_ARABIC) if len(row) > 2 else ""
                paid_date = normalize_text(row[3]) if len(row) > 3 else ""
                note = normalize_text(row[4]) if len(row) > 4 else ""

                if not full_name or "รวมทั้งสิ้น" in full_name:
                    continue

                if raw_cid.upper().startswith("G"):
                    cid_clean = raw_cid.replace(" ", "").replace("-", "").upper()
                else:
                    digits_only = "".join(filter(str.isdigit, raw_cid))
                    if len(digits_only) == 12:
                        digits_only = "0" + digits_only
                    cid_clean = digits_only if digits_only else raw_cid

                try:
                    amt_val = float(raw_amt.replace(",", "")) if raw_amt else 0.0
                except ValueError:
                    errors.append(f"แถวที่ {row_num} ({full_name}): จำนวนเงินไม่ถูกต้อง")
                    continue

                records.append({
                    "full_name": full_name,
                    "citizen_id": cid_clean,
                    "grade_level": "",
                    "is_poor": True,
                    "amount": amt_val,
                    "paid_date": paid_date,
                    "note": note,
                })

        return {"is_dmc": is_dmc, "records": records, "errors": errors}
    finally:
        wb.close()
