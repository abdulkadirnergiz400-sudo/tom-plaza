"""Fixed spreadsheet builders. Product inputs never become formula text."""
from copy import copy
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter as column
from openpyxl.worksheet.datavalidation import DataValidation

from . import product_excel as x

DATE = "dd.mm.yyyy"


def rule(sheet, area, kind, low, high=None):
    dv = DataValidation(type=kind, formula1=low, formula2=high, allow_blank=True,
                        operator="between" if high else None, showErrorMessage=True)
    dv.error = "Geçerli bir değer girin veya listedeki seçeneklerden birini seçin."
    sheet.add_data_validation(dv)
    dv.add(area)


def savings(s):
    for r in range(6, 26):
        for k in "ABCD":
            x.cell(s, k+str(r), None, edit=True, money=k != "A")
        x.cell(s, f"E{r}", f'=IF(B{r}>0,MAX(0,B{r}-C{r}),"")', money=True)
        x.cell(s, f"F{r}", f'=IF(B{r}>0,IF(E{r}=0,0,IF(D{r}>0,ROUNDUP(E{r}/D{r},0),"—")),"")')
        x.cell(s, f"G{r}", f'=IF(B{r}>0,MIN(1,MAX(0,C{r}/B{r})),"")')
        s[f"G{r}"].number_format = "0.0%"
    rule(s, "B6:B25", "decimal", "0.01", "99999999")
    rule(s, "C6:D25", "decimal", "0", "99999999")
    x.line(s, 28, "TOPLAM KALAN", x.INK, end="D")
    x.cell(s, "E28", "=SUM(E6:E25)", x.SEA, money=True)


def exam(s):
    for r in range(6, 30):
        for k in "ABCDE":
            x.cell(s, k+str(r), None, edit=True)
        x.cell(s, f"F{r}", f'=IF(ISNUMBER(C{r}),C{r}+IF(E{r}="",7,E{r}),"")')
        s[f"C{r}"].number_format = s[f"F{r}"].number_format = DATE
    rule(s, "C6:C29", "date", "DATE(2000,1,1)", "DATE(2099,12,31)")
    rule(s, "D6:D29", "list", '"Bekliyor,Çalışılıyor,Tamamlandı"')
    rule(s, "E6:E29", "whole", "1", "365")
    x.line(s, 31, "KONU TAMAMLAMA ORANI", x.INK)
    x.cell(s, "E31", '=IFERROR(COUNTIFS(B6:B29,"<>",D6:D29,"Tamamlandı")/COUNTA(B6:B29),0)', x.SEA)
    s["E31"].number_format = "0.0%"


def habit(s):
    x.cell(s, "A3", "Adı", x.SEA)
    s.merge_cells("B3:D3")
    x.cell(s, "B3", None, edit=True)
    x.cell(s, "A4", "Ay", x.SEA)
    x.cell(s, "B4", None, edit=True)
    s["B4"].number_format = DATE
    x.cell(s, "C4", "İlk günü girin")
    rule(s, "B4", "custom", "AND(ISNUMBER(B4),DAY(B4)=1,YEAR(B4)>=2000,YEAR(B4)<=2099)")
    rule(s, "C6:C36", "list", '"Evet,Hayır"')
    for r in range(6, 37):
        x.cell(s, f"A{r}", r-5)
        x.cell(s, f"B{r}", f'=IF(AND(ISNUMBER($B$4),DAY($B$4)=1,A{r}<=DAY(DATE(YEAR($B$4),MONTH($B$4)+1,0))),$B$4+A{r}-1,"")')
        s[f"B{r}"].number_format = DATE
        for k in "CD":
            x.cell(s, f"{k}{r}", None, edit=True)
    for i, start in enumerate((6, 13, 20, 27, 34, 6)):
        end = 36 if i == 5 else min(start+6, 36)
        row = 38+i
        x.line(s, row, "Aylık oran" if i == 5 else f"{i+1}. hafta", x.INK, end="B")
        x.cell(s, f"C{row}", f'=IFERROR(COUNTIFS(B{start}:B{end},">0",C{start}:C{end},"Evet")/COUNT(B{start}:B{end}),"")', x.SEA)
        s[f"C{row}"].number_format = "0.0%"
    x.line(s, 45, "Bu ay ne işe yaradı? Gelecek ay neyi değiştireceğim?", x.INK)
    s.merge_cells("A46:D46")
    x.cell(s, "A46", None, edit=True)
    s.row_dimensions[46].height = 48


BUILDERS = {"tasarruf": (savings, [18, 17, 17, 17, 17, 10, 14], 28),
            "sinav": (exam, [16, 24, 17, 20, 16, 17], 31),
            "aliskanlik": (habit, [10, 19, 21, 43], 46)}


def apply_theme(book, design):
    palette = {x.INK: design["ink"], x.SEA: design["accent"], x.PALE: design["input"], x.PAPER: design["paper"]}
    for s in book:
        s.sheet_properties.tabColor = design["accent"]
        s.page_margins.left = s.page_margins.right = design["margin"]/72
        for row in s:
            for cell in row:
                if cell.fill.patternType != "solid":
                    continue
                color = cell.fill.fgColor.rgb[-6:]
                if color in palette:
                    cell.fill = x.fill(palette[color])
                font = copy(cell.font)
                font.name = design["excel_font"]
                if cell.row == 1:
                    font.size = design["heading"]-5
                cell.font = font


def workbook(spec):
    if spec["key"] == "butce":
        book = load_workbook(BytesIO(x.generate(spec)))
    else:
        builder, widths, last = BUILDERS[spec["key"]]
        book = Workbook()
        book.remove(book.active)
        book.calculation.calcMode = "auto"
        for i, name in enumerate(spec["sheets"]):
            s = book.create_sheet(name)
            s.sheet_view.showGridLines = False
            s.protection.sheet = True
            s.sheet_properties.pageSetUpPr.fitToPage = True
            s.page_setup.paperSize = s.PAPERSIZE_A4
            s.page_setup.orientation = "landscape" if i and len(widths)>4 else "portrait"
            s.page_setup.fitToWidth = s.page_setup.fitToHeight = 1
            s.print_options.horizontalCentered = True
            end = column(len(widths)) if i else "D"
            s.print_area = f"A1:{end}{last if i else 20}"
            for j, size in enumerate(widths if i else [23]*4, 1):
                s.column_dimensions[column(j)].width = size
            for r in range(1, last+1):
                s.row_dimensions[r].height = 19 if i else 30
            s.row_dimensions[1].height = 40
            x.line(s, 1, spec["type"], x.INK, 16, end)
            x.line(s, 2, f'{spec["audience"]}    /    {spec["design"]["theme"]}    /    {spec["id"][:12]}', end=end)
            if not i:
                x.line(s, 4, "NASIL KULLANILIR", x.SEA)
                for k, instruction in enumerate(spec["guide"], 1):
                    x.line(s, 4+k*2, f"0{k}    {instruction}")
                    s.row_dimensions[4+k*2].height = 48
                x.line(s, 13, "HESAPLAMA", x.SEA)
                x.line(s, 14, spec["rules"])
                x.line(s, 17, "Açık renkli giriş alanlarına yazın. Hesaplanan hücreler kilitlidir.")
                x.line(s, 19, "Çalışmaya başlamak için ikinci sekmeyi açın.")
            else:
                s.freeze_panes = "A6"
                s.row_dimensions[5].height = 34
                for j, title in enumerate(spec["fields"], 1):
                    x.cell(s, column(j)+"5", title, x.SEA)
                builder(s)
    apply_theme(book, spec["design"])
    out = BytesIO()
    book.save(out)
    return out.getvalue()
