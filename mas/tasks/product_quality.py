"""Inspect bounded internal outputs, never arbitrary files from the export directory."""
from io import BytesIO
from zipfile import ZipFile

from .product_spec import SHEETS, PAGES, EXPENSES, content
from .review_source import sha


def _read_text_workbook(data, sheet_count):
    """Only the image-free package layout emitted by our two workbook builders."""
    from openpyxl import load_workbook
    from openpyxl.packaging.relationship import get_dependents
    allowed = {"[Content_Types].xml", "_rels/.rels", "docProps/app.xml", "docProps/core.xml",
               "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml", "xl/theme/theme1.xml"}
    allowed.update(f"xl/worksheets/sheet{i}.xml" for i in range(1, sheet_count + 1))
    with ZipFile(BytesIO(data)) as files:
        if (len(files.infolist()) != len(allowed) or set(files.namelist()) != allowed
                or sum(f.file_size for f in files.infolist()) > 2_000_000 or files.testzip()):
            raise ValueError("Unexpected workbook parts")
        for path in ("_rels/.rels", "xl/_rels/workbook.xml.rels"):
            for rel in get_dependents(files, path):
                if (rel.TargetMode == "External" or rel.target not in allowed
                        or rel.Type.rsplit("/", 1)[-1] not in {
                            "officeDocument", "core-properties", "extended-properties",
                            "worksheet", "styles", "theme"}):
                    raise ValueError("Unexpected workbook relationship")
    return load_workbook(BytesIO(data))


def excel(data, spec):
    book = _read_text_workbook(data, len(SHEETS))
    if tuple(book.sheetnames) != SHEETS or book.calculation.calcMode != "auto":
        raise ValueError
    expected = {("Gelirler", "D37"): "=SUM(D6:D35)", ("Giderler", "D37"): "=SUM(D6:D35)",
                ("Aylık Özet", "D5"): "=Gelirler!D37", ("Aylık Özet", "D6"): "=Giderler!D37",
                ("Aylık Özet", "D7"): "=D5-D6", ("Aylık Özet", "D8"): '=IF(D7<0,"BÜTÇE AÇIĞI","DENGEDE")',
                ("Aylık Özet", "D20"): "=D6-SUM(D11:D19)"}
    for i, category in enumerate(EXPENSES, 11):
        if book[SHEETS[3]][f"A{i}"].value != category:
            raise ValueError
        expected[SHEETS[3], f"D{i}"] = f"=SUMIF(Giderler!$B$6:$B$35,A{i},Giderler!$D$6:$D$35)"
    actual = {}
    info = content(spec)
    for i, sheet in enumerate(book):
        if (sheet["A2"].value != f'{info["category"]}    •    {info["audience"]}    /    {info["code"]}'
                or not sheet.print_area or not sheet.protection.sheet):
            raise ValueError
        if i in (1, 2):
            rules = {str(d.sqref): (d.type, d.formula1, d.formula2)
                     for d in sheet.data_validations.dataValidation}
            options = spec["income" if i == 1 else "expenses"]
            if rules != {"A6:A35": ("whole", "1", "31"), "D6:D35": ("decimal", "0", "99999999"),
                         "B6:B35": ("list", '"' + ",".join(options) + '"', None)}:
                raise ValueError
        for row in sheet:
            for cell in row:
                if cell.data_type == "f":
                    actual[sheet.title, cell.coordinate] = cell.value
                if i in (1, 2) and 6 <= cell.row <= 35 and (cell.protection.locked or cell.value is not None):
                    raise ValueError
    if expected != actual:
        raise ValueError


def pdf(data, spec):
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(data), strict=True)
    if len(reader.pages) != 5 or reader.is_encrypted:
        raise ValueError
    info = content(spec)
    required = [
        ("planlayıcısı", info["audience"], info["category"], "Bu ayki hedefim"),
        tuple(note for _, note in info["guide"]),
        (*EXPENSES, "Gerçek (TL)", "Toplam", "Birikim hedefim"),
        ("Gün", "Kategori / açıklama", "Gelir (TL)", "Gider (TL)", "Top."),
        (*info["prompts"], "Kalan bütçe")]
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if (abs(float(page.mediabox.width)-595) > 1 or abs(float(page.mediabox.height)-842) > 1
                or any(token not in text for token in (PAGES[i], info["code"], *required[i]))):
            raise ValueError


def planner_excel(data, spec):
    from openpyxl import load_workbook
    from .product_tables import workbook
    book = _read_text_workbook(data, len(spec["sheets"]))
    expected = load_workbook(BytesIO(workbook(spec)))
    if book.sheetnames != spec["sheets"] or book.calculation.calcMode != "auto":
        raise ValueError
    for sheet, reference in zip(book, expected):
        if (sheet.dimensions != reference.dimensions or not sheet.print_area or not sheet.protection.sheet
                or sheet.data_validations != reference.data_validations):
            raise ValueError
        for line in reference:
            for cell in line:
                actual = sheet[cell.coordinate]
                if (cell.value != actual.value or cell.number_format != actual.number_format
                        or cell.protection.locked != actual.protection.locked):
                    raise ValueError


def planner_pdf(data, spec):
    from pypdf import PdfReader
    from .product_pdf import generate
    doc = PdfReader(BytesIO(data), strict=True)
    reference = PdfReader(BytesIO(generate(spec)))
    if doc.is_encrypted or len(doc.pages) != len(spec["pages"]):
        raise ValueError
    for page, original, label in zip(doc.pages, reference.pages, spec["pages"]):
        text = page.extract_text()
        if (text != original.extract_text() or label not in text or spec["id"][:12] not in text
                or abs(float(page.mediabox.width)-595) > 1 or abs(float(page.mediabox.height)-842) > 1
                or "/AA" in page or "/Annots" in page):
            raise ValueError


def inspect(fmt, data, spec):
    if not 0 < len(data) <= 512_000:
        raise ValueError
    if spec["schema"] != "student-budget-v1":
        from .product_registry import check, BUDGET
        product = check(spec)
        if product != BUDGET:
            {"xlsx": planner_excel, "pdf": planner_pdf}[fmt](data, spec)
            return sha(data)
    {"xlsx": excel, "pdf": pdf}[fmt](data, spec)
    return sha(data)
