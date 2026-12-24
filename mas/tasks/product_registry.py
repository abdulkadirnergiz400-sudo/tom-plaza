"""Pinned definitions. Only trusted source code can extend the catalogue."""
from dataclasses import dataclass
from types import MappingProxyType
from .review_source import pack, sha

THEMES = MappingProxyType({
    "Minimal": ("24343C", "445962", "EDF3F4", "F7F9FA", "Arial", 46, 20),
    "Modern": ("142749", "00695E", "D7F6ED", "EDF6FA", "Calibri", 38, 24),
    "Profesyonel": ("242844", "774423", "FFF0D9", "F4F1ED", "Cambria", 43, 22),
})


@dataclass(frozen=True)
class Product:
    key: str
    schema: str
    family: str
    title: str
    category: str
    audience: str
    features: tuple
    sheet: str
    fields: tuple
    instructions: tuple
    calculation: str
    control: str
    formats: tuple = ("xlsx", "pdf")
    themes: tuple = tuple(THEMES)


BUDGET = Product("butce", "budget-v2", "Finans", "Aylık bütçe planlayıcısı", "Bütçe yönetimi",
                 "Üniversite öğrencileri", ("Gelirler", "Giderler", "Kategori toplamları", "Açık uyarısı"),
                 "Aylık Özet", ("Gün", "Kategori", "Açıklama", "Tutar (TL)"),
                 ("Gelir ve giderleri ayrı kaydet.", "Her ay yeni bir kopya kullan."),
                 "Kalan = gelir − gider", "Toplamlar ve bütçe açığı")
SAVINGS = Product("tasarruf", "savings-v1", "Finans", "Tasarruf hedefi takipçisi", "Tasarruf",
                  "Birikim yapanlar", ("Hedef", "Birikim", "Aylık katkı", "Kalan süre", "İlerleme"),
                  "Hedefler", ("Hedef", "Hedef TL", "Birikim TL", "Katkı TL", "Kalan TL", "Ay", "İlerleme"),
                  ("Her hedef için bir satır kullan. Katkı tutarını aylık olarak yaz.",
                   "Ay sayısı sabit katkı varsayar. Faiz ve fiyat değişimleri hesaba katılmaz.",
                   "Katkı sıfırsa süre belirsizdir. Hedefe ulaştığında kalan tutar sıfırdır."),
                  "Kalan tutarı aylık katkıya böl ve tam aya yukarı yuvarla.", "Kalan tutar, ay ve yüzde")
EXAM = Product("sinav", "exam-v1", "Eğitim", "Sınav hazırlık planlayıcısı", "Sınav hazırlığı",
               "Öğrenciler", ("Ders", "Konu", "Çalışma tarihi", "Durum", "Tekrar tarihi", "İlerleme"),
               "Çalışma planı", ("Ders", "Konu", "Tarih", "Durum", "Tekrar günü", "Tekrar tarihi"),
               ("Her konu için ders ve tarih gir. Durumu listeden seç.",
                "Tekrar günü sütununa kaç gün sonra çalışacağını yaz. Boş bırakırsan 7 gün eklenir.",
                "İlerleme oranına yalnızca konusu yazılmış satırlar katılır."),
               "Tamamlanan konular / kayıtlı konular", "Tekrar tarihi ve konu yüzdesi")
HABIT = Product("aliskanlik", "habit-v1", "Verimlilik", "Alışkanlık takipçisi", "Alışkanlık",
                "Günlük takip yapanlar", ("Alışkanlık", "Günlük kayıt", "Haftalık oran", "Aylık oran", "Değerlendirme"),
                "Günlük", ("Gün", "Tarih", "Durum", "Not"),
                ("Ayın ilk gününü ve alışkanlığını gir. Her gün için Evet veya Hayır seç.",
                 "Boş günler tamamlanmamış sayılır. Ay dışındaki işaretler hesaba katılmaz.",
                 "Haftalar ayın ilk gününden başlayan yedi günlük dönemlerdir."),
                "Tamamlanan günler / dönemdeki geçerli günler", "Ay uzunluğu ve dönem yüzdeleri")

REGISTRY = MappingProxyType({p.schema: p for p in (BUDGET, SAVINGS, EXAM, HABIT)})
FAMILIES = tuple(dict.fromkeys(p.family for p in REGISTRY.values()))


def select(choice, theme, version=None):
    matches = [p for p in REGISTRY.values() if p.title == choice and (not version or p.schema == version)]
    if len(matches) != 1 or theme not in matches[0].themes:
        raise ValueError("Ürün veya tema desteklenmiyor")
    return matches[0]


def preview(product, theme, audience):
    return "\n".join((f"{product.family}   /   {product.title}   /   {theme}", f"Hedef kitle · {audience}",
                      "Özellikler · " + " • ".join(product.features), *product.instructions,
                      "Hesaplama · " + product.calculation, "Yerel Excel ve A4 PDF · Yayın yok"))


def definition(params, source):
    from . import product_spec as base
    product = select(params["choice"], params["theme"], params["version"])
    if params["category"] != product.category or params["audience"] != product.audience:
        raise ValueError
    ink, accent, entry, paper, font, margin, heading = THEMES[params["theme"]]
    values = dict(schema=product.schema, type=product.title, source=source, category=product.category,
                  audience=product.audience, family=product.family, key=product.key, formats=list(product.formats),
                  features=list(product.features), fields=list(product.fields), guide=list(product.instructions),
                  rules=product.calculation, quality=product.control, sheets=["Kullanım Rehberi", product.sheet],
                  pages=[product.title, product.sheet, "Değerlendirme"],
                  design=dict(theme=params["theme"], ink=ink, accent=accent, input=entry, paper=paper,
                              excel_font=font, margin=margin, heading=heading, page="A4"))
    if product == BUDGET:
        values.update(sheets=list(base.SHEETS), pages=list(base.PAGES),
                      expenses=list(base.EXPENSES), income=list(base.INCOME))
    return dict(values, id=sha(pack(values)))


def check(data):
    product = REGISTRY[data["schema"]]
    expected = definition(dict(choice=product.title, category=product.category, audience=product.audience,
                               theme=data["design"]["theme"], version=product.schema), data["source"])
    if data != expected:
        raise ValueError("Ürün tanımı değişmiş")
    return product
