"""Versioned architect, content builder and shared design tokens. Data only."""
from . import products
from .review_source import pack, sha

SHEETS = ("Kullanım Rehberi", "Gelirler", "Giderler", "Aylık Özet")
PAGES = ("Aylık bütçe", "Kullanım rehberi", "Ayın planı", "Gelir ve gider günlüğü", "Ay sonu değerlendirmesi")
EXPENSES = ("Barınma", "Market", "Yemek", "Ulaşım", "Eğitim", "İletişim", "Sağlık", "Sosyal", "Diğer")
INCOME = ("Burs", "Aile desteği", "Ücret", "Diğer")
FIRST, LAST = 6, 35
INK, SEA, PALE, PAPER, ALERT = "16344B", "006E68", "DDF4EC", "F1F5F7", "A23829"
DESIGN = dict(theme="Kıyı 1", ink=INK, accent=SEA, input=PALE, paper=PAPER, alert=ALERT,
              page="A4", margin=42, heading=24, body=10, excel_font="Calibri", pdf_font="Vera")
UNSUPPORTED = ("Desteklenmiyor. Aylık bütçe planlayıcısı, Bütçe yönetimi ve "
               "Üniversite öğrencileri seçimiyle yeni taslak oluşturun.")


def eligible(params):
    if "version" in params:
        from .product_registry import select
        item = select(params["choice"], params["theme"], params["version"])
        return params["category"] == item.category and params["audience"] == item.audience
    return (params["choice"] == products.MONTH
            and params["category"].casefold() in ("bütçe yönetimi", "bütçe", "aylık bütçe", "öğrenci bütçesi")
            and params["audience"].casefold() in ("üniversite öğrencileri", "öğrenciler", "üniversite öğrencisi"))


def architect(params, child, record, digest):
    if (not eligible(params) or not products.sub.HEX.fullmatch(child) or not products.sub.HEX.fullmatch(digest)
            or len(record) != 32 or any(c not in "0123456789abcdef" for c in record)):
        raise ValueError(UNSUPPORTED)
    if "version" in params:
        from .product_registry import definition
        return definition(params, dict(task=child, artifact=record, sha256=digest))
    spec = dict(schema="student-budget-v1", source=dict(task=child, artifact=record, sha256=digest),
                category=params["category"], audience=params["audience"], type=products.MONTH,
                features=["Gelir takibi", "Kategori toplamları", "Kalan bütçe", "Açık uyarısı"],
                sheets=list(SHEETS), pages=list(PAGES), fields=["Gün", "Kategori", "Açıklama", "Tutar (TL)"],
                income=list(INCOME), expenses=list(EXPENSES), design=DESIGN.copy(),
                rules=dict(first=FIRST, last=LAST, amount="D", group="B", balance="income-expenses",
                           alert="balance<0"))
    return dict(spec, id=sha(pack(spec)))


def content(spec):
    return dict(title="Aylık bütçe planlayıcısı", audience=spec["audience"], category=spec["category"],
                code=spec["id"][:12], guide=[
                    ("Ayı belirle", "Her ay için yeni bir kopya kullan. Başlangıçta beklediğin gelirleri yaz."),
                    ("Sınır koy", "Önce kira ve ulaşım gibi zorunlu giderleri ayır. Birikim hedefini seç."),
                    ("Kayıt tut", "Her tutarı TL olarak pozitif gir. Gelir ve giderleri ayrı takip et."),
                    ("Ayı kapat", "Toplam gideri gelirden çıkar. Açık varsa azaltabileceğin bir gider bul.")],
                prompts=["En çok hangi kategoriye harcadım?", "Planımdan hangi noktada ayrıldım?",
                         "Gelecek ay neyi değiştireceğim?"])
