# TOM PLAZA • Windows Kontrol Merkezi

Açılış ekranı [Gerçek Görevler](GERCEK_GOREVLER.md) panosudur. Gerçek proje kayıtları ve terminalde devam işlemi bu panodadır.

Sprint 10 ile eklenen [Yeni Görev ekranı](ACADEMY_GOREV.md) ayrı yerel Academy projelerini destekler. Aşağıdaki altı ekran ve sınırlar Sprint 08 demosuna aittir.

Sprint 08 örneğini çalıştırdığınız proje klasöründe PowerShell açın. Bu klasörde güncel kaynaklar ve hazır bir `.venv` bulunmalı. İlk kurulum için [Windows rehberine](WINDOWS_TR.md) bakın. Python kurulumu Tkinter içermelidir.

```powershell
.\tom-control.cmd
```

Sol menüden ekranı seçin. **Yenile** düğmesi kayıtları yeniden okur. Pencereyi kapatmak görevleri durdurmaz. Kontrol merkezi kurulum yapmaz, bağlantı noktası açmaz ve servis başlatmaz.

| Ekran | Gösterilen kayıt |
| --- | --- |
| Genel Durum | Demo kapsamı, görünen görev ve teslim kararı sayısı, bütünlük sonucu |
| Görevler | Son 100 görev içinde tanınan aşamalar, son durum, UTC zamanı ve kısa kimlik |
| Academy | Son belge kaydı ve dizinleme durumu |
| Scout/Forge | Kayıtlı Scout adımı ve Forge taraması. Yerel örnek Scout araştırması başlatmaz. |
| Raporlar | Doğrulanan son demo tesliminin göreli dizini, iki SHA-256 değeri ve düz metin raporu |
| Onaylar ve Denetim | Son 100 terminal teslim kararı, UTC zamanı ve kısa görev kimliği |

**İlk örnek** — Kayıt yoksa aynı kökte ayrı bir PowerShell açın ve `.\\tom-review.cmd` çalıştırın. Teslimi kabul etmek için terminalde APPROVE ve gösterilen tek kullanımlık kodu girin. Ardından pencerede **Yenile** seçin. Standart örnekte 6 görev, 1 teslim kararı ve “Metin içinde arama” bulgusu görünür. Önceki teslimi tekrar açmak için aynı çalışma klasörünü kullanın.

**Sınırlar** — Yalnız `.tom-review/first-use` içindeki demo projesi ve `academy-v1` sürümü desteklenir. Rapor önizlemesi Sprint 08’in sabit sentetik örneğiyle sınırlıdır. Özel belgeler, diğer projeler ve eski bölüm ekranları açılmaz. Arayüzden görev oluşturma, onay, ret, ağ araştırması ve model çalıştırma yoktur.

**Kayıt okunamıyorsa** — Terminal işleminin bitmesini bekleyip yenileyin. SQLite günlüğü henüz ana dosyaya aktarılmadıysa, dizin bağlantılıysa veya teslim tutarsızsa önizleme açılmaz. Veritabanını veya günlük dosyalarını silmeyin. Kurulumu denetlemek için ayrı terminalde `.\\tom-doctor.cmd` kullanın.
