"""Print-first A4 workbook. Coordinates below are measured from the top edge."""
from io import BytesIO
from pathlib import Path
from threading import Lock

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .product_spec import INK, SEA, PALE, PAPER, content

LOCK = Lock()
W, H = A4


def generate(spec):
    with LOCK:
        return _render(spec)


def _render(spec):
    fonts = Path(reportlab.__file__).parent / "fonts"
    for name, filename in (("Budget", "Vera.ttf"), ("BudgetBold", "VeraBd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / filename)))
    stream = BytesIO()
    page = Canvas(stream, pagesize=A4, invariant=1, pageCompression=1)
    design = spec["design"]
    INK, SEA, PALE, PAPER = (design[k] for k in ("ink", "accent", "input", "paper"))
    info = content(spec)
    page.setTitle(info["title"])
    page.setAuthor("TOM PLAZA")
    left = spec["design"]["margin"]
    width = W - 2*left

    def box(x, y, w, h, color):
        page.setFillColor(HexColor("#"+color))
        page.rect(x, H-y-h, w, h, stroke=0, fill=1)

    def text(x, y, value, size=10, color=INK, bold=False, limit=None):
        font = "BudgetBold" if bold else "Budget"
        length = pdfmetrics.stringWidth(value, font, size)
        if (length > (limit or W-left-x) or x < left or y-size < 25 or y+size*.3 > H-25
                or any(ord(c) not in pdfmetrics.getFont(font).face.charToGlyph for c in value)):
            raise ValueError("PDF layout or glyph")
        page.setFillColor(HexColor("#"+color))
        page.setFont(font, size)
        page.drawString(x, H-y, value)

    def table(top, headings, widths, values, step):
        if top + (len(values)+1)*step > 755:
            raise ValueError("PDF table overflow")
        for i, label in enumerate([None, *values]):
            y = top + step*i
            box(left, y, width, step, SEA if not i else PAPER if i % 2 else "FFFFFF")
            x = left
            for j, (title, fraction) in enumerate(zip(headings, widths)):
                w = fraction*width
                if not i or (label and not j):
                    text(x+8, y+step*.60, title if not i else label, 10,
                         "FFFFFF" if not i else INK, not i, w-14)
                if j:
                    box(x, y, .6, step, "C2D1D3")
                x += w
            box(left, y+step-.6, width, .6, "C2D1D3")

    if spec.get("key", "butce") != "butce":
        from .product_print import pages
        page.setTitle(spec["type"])
        pages(spec, page, text, box, table, left, width)
        page.save()
        return stream.getvalue()

    for number, title in enumerate(spec["pages"], 1):
        text(left, 48, "TOM PLAZA    /    ÖĞRENCİ SERİSİ", 10, SEA, True)
        text(W-left-50, 48, f"0{number} / 05", 10, SEA, True)
        box(left, 62, width, 1, SEA)
        text(left, 107 if number > 1 else 233, title, design["heading"] if number > 1 else 42, INK, True)
        if number == 1:
            for i, height in enumerate((24, 49, 36, 70, 94)):
                box(left+i*26, 180-height, 18, height, SEA if i != 3 else INK)
            text(left, 281, "planlayıcısı", 42, SEA, True)
            text(left, 332, info["audience"], 17, INK)
            text(left, 360, info["category"] + "   /   TL", 12, SEA)
            box(left, 445, width, 166, PALE)
            for i, label in enumerate(("Adım", "Ay / yıl", "Bu ayki hedefim")):
                text(left+16, 479+52*i, label, 11, INK, True)
                box(left+155, 482+52*i, width-175, .8, SEA)
            text(left, 694, "Planla    /    Kaydet    /    Değerlendir", 15, SEA, True)
        elif number == 2:
            for i, (label, note) in enumerate(info["guide"]):
                y = 150+i*124
                box(left, y, width, 99, PAPER)
                text(left+14, y+32, f"0{i+1}   {label}", 14, SEA, True)
                text(left+14, y+64, note, 10, limit=width-28)
            text(left, 705, "A4 boyutunda yazdır. Günlük dolduğunda 4. sayfayı tekrar kullan.", 11)
        elif number == 3:
            text(left, 143, "Ay / yıl   __________________       Beklenen gelir (TL)   __________________")
            table(174, ("Kategori", "Plan (TL)", "Gerçek (TL)", "Fark (TL)"), (.34,.22,.22,.22),
                  [*spec["expenses"], "Toplam"], 40)
            text(left, 656, "Birikim hedefim (TL)   __________________     Kalan (TL)   __________________")
            text(left, 706, "Fark = planlanan gider - gerçek gider. Kalan = toplam gelir - toplam gider.")
        elif number == 4:
            text(left, 143, "Her satıra bir hareket yaz. Yalnızca gelir veya gider sütununu doldur.")
            table(168, ("Gün", "Kategori / açıklama", "Gelir (TL)", "Gider (TL)"),
                  (.12,.44,.22,.22), [""]*15+["Top."], 33)
        else:
            table(145, ("Ay sonu", "Tutar (TL)"), (.6,.4), ["Toplam gelir", "Toplam gider", "Kalan bütçe"], 38)
            for i, prompt in enumerate(info["prompts"]):
                y = 355+i*140
                text(left, y, prompt, 12, SEA, True)
                for j in range(3):
                    box(left, y+30+j*29, width, .65, "A5BBC1")
        box(left, 772, width, 1, SEA)
        text(left, 795, f'Aylık bütçe planlayıcısı    /    {info["code"]}', 9, SEA)
        page.showPage()
    page.save()
    return stream.getvalue()
