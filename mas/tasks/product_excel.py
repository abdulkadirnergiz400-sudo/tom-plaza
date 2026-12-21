"""Macro-free, single-month workbook. Only fixed formulas are executable."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.page import PageMargins

from .product_spec import INK, SEA, PALE, PAPER, ALERT, FIRST, LAST, content

MONEY = '#,##0.00 "TL";[Red]-#,##0.00 "TL";0.00 "TL"'


def fill(color):
    return PatternFill("solid", fgColor=color)


def cell(sheet, pos, value, bg=PAPER, *, edit=False, money=False, size=11):
    target = sheet[pos]
    target.value = value
    dark = bg in (INK, SEA)
    target.fill = fill(PALE if edit else bg)
    target.font = Font(name="Calibri", size=size, bold=dark or size > 11, color="FFFFFF" if dark else INK)
    target.alignment = Alignment(vertical="center", horizontal="right" if money else "left",
                                 indent=1, wrap_text=not money)
    target.protection = Protection(locked=not edit)
    if money:
        target.number_format = MONEY


def line(sheet, row, value, bg=PAPER, size=11, end="D"):
    sheet.merge_cells(f"A{row}:{end}{row}")
    cell(sheet, f"A{row}", value, bg, size=size)


def validation(sheet, region, kind, low, high=None):
    rule = DataValidation(type=kind, formula1=low, formula2=high, allow_blank=True,
                          operator="between" if high else None, showErrorMessage=True)
    rule.errorTitle = "Geçersiz kayıt"
    rule.error = "Günü, kategori seçimini veya pozitif TL tutarını kontrol edin."
    sheet.add_data_validation(rule)
    rule.add(region)


def generate(spec):
    book = Workbook()
    book.remove(book.active)
    book.calculation.fullCalcOnLoad = True
    book.calculation.calcMode = "auto"
    info = content(spec)
    for i, title in enumerate(spec["sheets"]):
        sheet = book.create_sheet(title)
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.sheet_properties.tabColor = (INK, SEA, ALERT, INK)[i]
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.orientation = "portrait"
        sheet.page_setup.fitToWidth = sheet.page_setup.fitToHeight = 1
        sheet.page_margins = PageMargins(left=.35, right=.35, top=.5, bottom=.5, header=.2, footer=.2)
        sheet.print_area = f"A1:D{(22, 37, 37, 25)[i]}"
        sheet.print_options.horizontalCentered = True
        sheet.oddFooter.center.text = "TOM PLAZA   /   " + info["code"] + "     •     &P"
        sheet.protection.sheet = True
        for key, width in zip("ABCD", (11, 22, 35, 24)):
            sheet.column_dimensions[key].width = width
        for n in range(1, 38):
            sheet.row_dimensions[n].height = 20 if i in (1, 2) else 26
        sheet.row_dimensions[1].height = 38
        line(sheet, 1, f"0{i+1}   /   {title}", INK, 18)
        line(sheet, 2, f'{info["category"]}    •    {info["audience"]}    /    {info["code"]}')
    guide, income, expense, summary = book.worksheets
    line(guide, 4, info["title"], SEA, 15)
    for i, (title, note) in enumerate(info["guide"]):
        line(guide, 6+i*3, f"{i+1}    {title}", INK)
        line(guide, 7+i*3, note)
        guide.row_dimensions[7+i*3].height = 38
    line(guide, 18, "Yeşil alanlar düzenlenebilir. Koyu renkli toplamlar otomatik hesaplanır.", PALE)
    line(guide, 19, "Her hareket için bir satır kullan. Kategoriyi listeden seç. Her tabloda 30 kayıt alanı var.")
    guide.row_dimensions[19].height = 38
    line(guide, 21, "Ay ve yıl", SEA, end="C")
    cell(guide, "D21", None, edit=True)
    for sheet, categories in ((income, spec["income"]), (expense, spec["expenses"])):
        line(sheet, 4, "Gün 1–31    /    Kategoriyi listeden seç    /    Tutarı TL olarak gir")
        for key, label in zip("ABCD", spec["fields"]):
            cell(sheet, key+"5", label, SEA)
            for row in range(FIRST, LAST+1):
                cell(sheet, key+str(row), None, edit=True, money=key=="D")
        validation(sheet, f"A{FIRST}:A{LAST}", "whole", "1", "31")
        validation(sheet, f"B{FIRST}:B{LAST}", "list", '"' + ",".join(categories) + '"')
        validation(sheet, f"D{FIRST}:D{LAST}", "decimal", "0", "99999999")
        sheet.freeze_panes = "A6"
        line(sheet, 37, "TOPLAM", INK, end="C")
        cell(sheet, "D37", f"=SUM(D{FIRST}:D{LAST})", INK, money=True)
    for row, (label, formula) in enumerate((
            ("Toplam gelir", "=Gelirler!D37"), ("Toplam gider", "=Giderler!D37"),
            ("Kalan bütçe", "=D5-D6"), ("Durum", '=IF(D7<0,"BÜTÇE AÇIĞI","DENGEDE")')), 5):
        line(summary, row, label, end="C")
        cell(summary, f"D{row}", formula, INK if row != 7 else SEA, money=row != 8)
    summary.conditional_formatting.add("D7:D8", FormulaRule(formula=["$D$7<0"], fill=fill(ALERT)))
    line(summary, 10, "HARCAMA DAĞILIMI", SEA)
    for row, name in enumerate(spec["expenses"], 11):
        line(summary, row, name, end="C")
        cell(summary, f"D{row}", f"=SUMIF(Giderler!$B$6:$B$35,A{row},Giderler!$D$6:$D$35)", money=True)
    line(summary, 20, "Kategori seçilmemiş / liste dışı", end="C")
    cell(summary, "D20", "=D6-SUM(D11:D19)", money=True)
    line(summary, 22, "Açık varsa zorunlu giderleri ayır ve değişken harcamaları yeniden planla.")
    out = BytesIO()
    book.save(out)
    return out.getvalue()
