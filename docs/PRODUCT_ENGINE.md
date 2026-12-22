# Product Engine 1.0

## Windows kabul testi

1. Proje kökünde sanal ortama bağımlılıkları kurun. Paket kurulumu için paket kaynağına erişim gerekebilir. Üretim ve dışa aktarım çevrimdışıdır.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\tom-control.cmd
```

2. Genel Müdürlük → Yeni plan → Dijital Ürünler. Örnek ad **Öğrenci bütçesi 17**, kategori **Bütçe yönetimi**, hedef kitle **Üniversite öğrencileri**, seçilen fikir **Aylık bütçe planlayıcısı**. Fikirleri göster → Planı kaydet → Çalıştır. Aynı türde doğrulanmış taslağınız varsa doğrudan Kayıtlı planlar üzerinden seçin. Önceki karar tablosu ve haftalık planlayıcı kayıtları değişmez.
3. Taslak doğrulanınca **Ürün oluştur** seçin. Üretim geçmişinde iki satır grubu, sayfa adları, kalite sonuçları, bayt sayıları ve SHA-256 değerleri görünür. Üretim klasör dışına dosya yazmaz. Henüz dışa aktarım olmamalıdır.
4. **Excel dışa aktar** seçin. Terminalde hedefi ve özeti kontrol edin. İzin veriyorsanız büyük harfle APPROVE, tek boşluk ve ekrandaki yeni kodu girin. Sonuç mesajını bekleyin, Enter ile kapatın ve Yenile seçin. PDF için ayrıca **PDF dışa aktar** ile aynı kontrolleri uygulayın. Onay kodunu paylaşmayın.
5. Hedefler proje altında `.tom-review\exports\<ürün kimliği>\butce.xlsx` ve `butce.pdf` dosyalarıdır. Her dosya bir kez oluşturulur. Orijinalleri koruyun. Excel'de düzenlemeye başlamadan **Farklı Kaydet** ile çalışma kopyası alın. Hedefi değiştirmek veya silmek otomatik yeniden aktarım sağlamaz.
6. Excel'de dört sayfayı ve her sayfanın baskı önizlemesini kontrol edin. Kullanım Rehberi D21'e ayı, Gelirler D6'ya 5000 girin. Giderler B6'da Barınma seçip D6'ya 3200, B35'te Market seçip D35'e 900 yazın. Aylık Özet D5–D7 sırasıyla 5000, 4100, 900 göstermeli. D35'i 2000 yapın. Kalan -200 TL ve BÜTÇE AÇIĞI uyarısı beklenir. Gün alanına 32, tutara negatif değer girmeyi deneyin. Giriş reddedilmelidir.
7. PDF'yi açın. Kapak, rehber, plan, günlük ve değerlendirme sayfalarını A4 baskı önizlemesinde inceleyin. Özellikle Türkçe harfleri, tablo kenarlarını, not alanlarını ve başlıkları kontrol edin.
8. TOM PLAZA'yı kapatıp açın. Genel Müdürlük → Kayıtlı planlar üzerinden aynı satırı seçin. Ürün kimliği, özetler, dışa aktarım durumu ve hedefler korunmuş olmalı. Önceki dijital taslaklar ve çoklu görevler de görünmelidir.

## İş akışı ve sınırlar

- Üretim için yalnızca aylık şablon desteklenir. Kategori seçenekleri Bütçe yönetimi, Bütçe, Aylık bütçe veya Öğrenci bütçesi. Kitle seçenekleri Üniversite öğrencileri, Üniversite öğrencisi veya Öğrenciler. Serbest metin formül, dosya adı veya komuta dönüşmez.
- Ürün tanımı kaynak görev ve artifact kimliğini, özeti, türü, hesaplama kurallarını ve tasarımı içerir. İçerik kuralları ile Kıyı teması iki üreticide paylaşılır. Biçim ve şema değişikliklerinde sürüm artırılmalıdır.
- Excel ve PDF ayrı TaskGraph görevleridir. Kaynak taslak ve doğrulama kanıtı aynı projeden okunur. Üretim kesilirse Yenile ve Ürün oluştur ile tamamlanmamış yerel aşamaya dönülebilir. Başarılı çıktı tekrar üretilmez. Bağımlılıkları üretimden önce kurun.
- Her dışa aktarım ayrı bir ApprovalGate kararı gerektirir. Terminal karar alınmadan kapanırsa Yenile ile aynı biçim için yeni kod istenebilir. Ret kesindir. Kaydedilmiş karar, belirsiz kesinti, bağlantılı yol veya mevcut hedef varsa dışa aktarım tekrarlanmaz. Kayıtlara elle müdahale etmeyin.
- Kalite denetimi Excel'in hesaplama motorunu çalıştırmaz. Formül ve hücre bağları denetlenir. Ayrı testler gerçek hücre formüllerini sınırlı bir hesaplayıcıyla değerlendirir. PDF yapı ve metin denetimi görsel kabulün yerini tutmaz. Bu sürüm dosya yayını, satış, hesap, ağ ve model çağrısı içermez.
