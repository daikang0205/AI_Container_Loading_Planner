"""Generate demo packing list files (xlsx / csv / native PDF) for quick testing."""
import csv
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(ROOT, "sample_data")

SAMPLE_HEADERS = [
    "Package No.", "PO / Group", "Description", "Qty (Packages)", "Length (mm)", "Width (mm)",
    "Height (mm)", "Gross Weight (kg/pc)", "Net Weight (kg/pc)", "CBM (total)", "Remarks",
]
SAMPLE_ROWS = [
    ["REA", "PO 24402", "REACTOR", 12, 1000, 800, 1100, 350, 320, 10.56, "Industrial equipment"],
    ["TRF", "PO 24402", "TRANSFORMER", 4, 1500, 900, 1200, 520, 480, 6.48, "Heavy unit"],
    ["ACC", "PO 24478", "ACCESSORIES", 6, 1100, 900, 900, 180, 150, 5.346, "Fragile accessories"],
    ["SP", "PO 24478", "SMALL PARTS", 8, 400, 300, 300, 25, 20, 0.288, "Spare parts"],
]

SAMPLE_XLSX = os.path.join(SAMPLE_DIR, "sample_packing_list.xlsx")
SAMPLE_CSV = os.path.join(SAMPLE_DIR, "sample_packing_list.csv")
SAMPLE_PDF = os.path.join(SAMPLE_DIR, "sample_packing_list.pdf")


def ensure_sample_files():
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    if not os.path.exists(SAMPLE_XLSX):
        _write_xlsx(SAMPLE_XLSX)
    if not os.path.exists(SAMPLE_CSV):
        _write_csv(SAMPLE_CSV)
    if not os.path.exists(SAMPLE_PDF):
        try:
            _write_pdf(SAMPLE_PDF)
        except Exception:
            pass


def _write_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Packing List"
    thin = Side(style="thin", color="C9D3E0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="16324F")
    ws.merge_cells("A1:K1")
    ws["A1"] = "PACKING LIST  /  装箱单  —  PO 24402 + PO 24478"
    ws["A1"].font = Font(bold=True, size=15, color="16324F")
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 26
    ws.merge_cells("A2:K2")
    ws["A2"] = "Shipper: Demo Export Co., Ltd.    |    Consignee: Global Machinery Imports    |    Port of Loading: Shanghai"
    ws["A2"].font = Font(size=9, color="66758C")
    ws.row_dimensions[2].height = 18
    ws["A3"] = "Packing list for sea freight — dimensions in mm, weights in kg, volume in m3."
    ws["A3"].font = Font(size=9, italic=True, color="66758C")
    hrow = 5
    for ci, h in enumerate(SAMPLE_HEADERS, start=1):
        cell = ws.cell(row=hrow, column=ci, value=h)
        cell.fill = hdr_fill
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[hrow].height = 30
    for ri, row in enumerate(SAMPLE_ROWS, start=hrow + 1):
        for ci, v in enumerate(row, start=1):
            cell = ws.cell(row=ri, column=ci, value=v)
            cell.border = border
            cell.alignment = Alignment(horizontal=("left" if ci in (1, 2, 3, 11) else "center"), vertical="center")
        ws.row_dimensions[ri].height = 19
    trow = hrow + 1 + len(SAMPLE_ROWS)
    ws.cell(row=trow, column=1, value="TOTAL").font = Font(bold=True)
    ws.cell(row=trow, column=4, value=sum(r[3] for r in SAMPLE_ROWS)).font = Font(bold=True)
    ws.cell(row=trow, column=8, value=sum(r[3] * r[7] for r in SAMPLE_ROWS)).font = Font(bold=True)
    ws.cell(row=trow, column=9, value=sum(r[3] * r[8] for r in SAMPLE_ROWS)).font = Font(bold=True)
    ws.cell(row=trow, column=10, value=round(sum(r[9] for r in SAMPLE_ROWS), 3)).font = Font(bold=True)
    for ci in range(1, 12):
        ws.cell(row=trow, column=ci).border = border
        ws.cell(row=trow, column=ci).fill = PatternFill("solid", fgColor="EBF0F6")
    widths = [13, 13, 20, 14, 12, 12, 12, 18, 18, 12, 22]
    for ci, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = w
    # second sheet: notes (no table) to test multi-sheet files
    ws2 = wb.create_sheet("Notes")
    ws2["A1"] = "Notes:"
    ws2["A2"] = "1. All packages are export-wrapped. 2. Gross weight includes packaging."
    ws2["A3"] = "3. The total CBM is calculated from dimensions."
    wb.save(path)


def _write_csv(path):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(SAMPLE_HEADERS)
        for r in SAMPLE_ROWS:
            w.writerow(r)
        w.writerow(["TOTAL", "", "", sum(r[3] for r in SAMPLE_ROWS), "", "", "", "", "", "", ""])


def _write_pdf(path):
    from .pdfwriter import A4_W, A4_H, PDFDoc
    doc = PDFDoc(width=A4_W, height=A4_H, title="Sample Packing List PO 24402 + PO 24478")
    doc.rect(0, 0, A4_W, 54, fill="#16324F")
    doc.text(32, 30, "PACKING LIST  -  PO 24402 + PO 24478", size=14, style="bold", color="#FFFFFF")
    doc.text(32, 44, "Shipper: Demo Export Co., Ltd.   Port of Loading: Shanghai", size=7.5, color="#CFE0F5")
    # Table with layout spacing that survives text extraction
    cols = [("Package No.", 32, 60), ("PO", 92, 105), ("Description", 140, 195), ("Qty", 225, 250),
            ("Length", 265, 305), ("Width", 320, 360), ("Height", 375, 415),
            ("Gross Weight", 430, 490), ("Net Weight", 500, 555), ("CBM", 560, 590)]
    hy = 78
    doc.rect(32, hy - 12, 531, 18, fill="#EBF0F6")
    for name, x0, x1 in cols:
        # header cells joined by 2+ spaces when extracted: draw each header at x0
        doc.text(x0, hy, name, size=7.2, style="bold", color="#16324F")
    y = hy + 22
    cum_cbm = 0.0
    for r in SAMPLE_ROWS:
        vals = [r[0], r[1], r[2], str(r[3]), str(r[4]), str(r[5]), str(r[6]),
                f"{r[7]:.1f}", f"{r[8]:.1f}", f"{r[9]:.3f}"]
        for (name, x0, x1), v in zip(cols, vals):
            doc.text(x0, y, v, size=7.6, style="regular", color="#1B2430")
        y += 18
    doc.text(32, y + 8, "TOTAL   Qty 30   Gross Weight 7560.0   CBM 22.674", size=7.6, style="bold", color="#16324F")
    doc.text(32, y + 26, "Notes: All packages export-wrapped; gross weight includes packaging.", size=7.0, color="#66758C")
    doc.save(path)


if __name__ == "__main__":
    ensure_sample_files()
    print("samples ready:", SAMPLE_XLSX, SAMPLE_CSV, SAMPLE_PDF)
