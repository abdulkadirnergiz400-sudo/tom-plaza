# TOM PLAZA • Gerçek görevleri izleme ve sürdürme

Sprint 12 ile aynı panoda [Scout araştırmaları](SCOUT_GOREV.md) da görünür. Scout satırlarında adres yerine kısa proje kimliği kullanılır. Scout için yedi aşama ve üç ayrı terminal kararı vardır.

## Açılış

Sprint 10 görevlerinizi oluşturduğunuz **aynı proje kopyasında ve aynı Windows hesabıyla** çalışın. Mevcut belgeler ve teslimler yerel çalışma alanına aittir. Yeni kurulum için [Windows kılavuzunu](WINDOWS_TR.md) izleyin. PowerShell'de proje kökünden çalıştırın.

```powershell
.\tom-control.cmd
```

Açılışta **Gerçek Görevler** seçilir. Genel Durum özetinde o sayfadaki istek sayısı, doğrulanmış teslim sayısı ve en son güncellenen proje görünür. Proje adını tekrar yazmanız gerekmez. Örneğin `Tom Test` bu çalışma alanındaki hesabınıza ait geçerli bir kayıtsa tabloda görünür. Uygulama başka klasörlerdeki veritabanlarını aramaz. Örnek proje adı veya önceden tanımlı başarı sonucu eklemez.

**Yeni Görev** ekranı [Sprint 10 kayıt akışını](ACADEMY_GOREV.md) korur. **Demo / Salt okunur** bölümündeki altı ekran yalnız `.tom-review/first-use` örneğini gösterir. Demo raporunun doğrulanmış olması kendi projenizin tamamlandığı anlamına gelmez.

## Liste ve filtreler

- Her satır bir Academy isteğidir. Proje, kısa istek kimliği, son durum ve UTC güncelleme zamanı görünür. Aynı adlı kayıtları kimlikleriyle ayırın. Ayrıntı için satıra tıklayın.
- Sıralama son aşama güncellemesine göre yeniden eskiye yapılır. Her sayfada en fazla 100 aday kayıt incelenir. **Önceki** ve **Sonraki** ile sayfa değiştirin. Kapsam doğrulaması ve filtreler sayfa içinde uygulanır. Boş bir sayfa sonraki sayfaların boş olduğunu göstermez.
- **Bölüm → Tümü** ile seçilen durum isteğin genel durumudur. **Academy** veya **Forge** seçildiğinde durum, ilgili bölümün aşamalarından en az birine uygulanır. Örneğin taraması bitmiş bir istek hâlâ teslim onayı bekleyebilir. Satır son durumu, ayrıntı paneli aşamaları gösterir.
- Yerel Academy akışında Scout aşaması yoktur. Scout filtresi yalnız kayıtlı GitHub araştırmalarını gösterir. Filtreleme ve yenileme ağ çağrısı yapmaz.
- **Yenile** aktif ekranın kayıtlarını tekrar okur. Aynı sayfada kalıyorsa seçilen kimlik korunur. Yeni oluşturduğunuz isteği görmek için Gerçek Görevler'e dönün, ilk sayfaya geçin ve yenileyin.

## Bekleyen isteği sürdürme

1. **Durum → Bekliyor** ile henüz yürütülmemiş kaydı bulun. Proje ve kısa kimliği kontrol edin. Satırı seçin.
2. **Terminalde devam et** yalnız başlangıçtaki bekleyen istek için etkindir. Aynı kayıt ve girişler yeniden doğrulanır. Görev oluşturma formuna dönmeniz gerekmez.
3. Açılan ayrı Windows terminalinde proje ve kimliği kontrol edin. Terminalin gösterdiği tek kullanımlık kod ile `APPROVE` veya `REJECT` girin. Pano bir onay vermez. Terminalin açılması teslimi kanıtlamaz.
4. İşlem bitince **Durum → Tümü** seçin ve **Yenile** düğmesine basın. Bekliyor filtresi açık kalırsa biten görev listeden çıkar.
5. **Doğrulandı** görüldüğünde ayrıntıda gösterilen göreli klasörü proje kökündeki `.tom-review` altında bulun. `rapor.md` ve `manifest.json` otomatik açılmaz. Özel rapor içeriği panoda gösterilmez.

## Güvenlik ve sorun giderme

- Panonun kaynağı mevcut `.tom-review/data/tom_core.db` dosyasıdır. Listeleme salt okunurdur. OS kullanıcı kimliği, proje ve sürüm, parametre ve görev kimlikleri, bağımlılıklar ve teslim kararı denetlenir. Özel amaç ile ham belge yolları arayüze aktarılmaz. Proje adları kişisel veri içerebilir. Ekran görüntüsü paylaşırken bunları kapatın.
- Başarılı teslim için manifest, kaynak özeti, katalog, Forge taraması, Academy dizini, görev üretim zinciri, doğrulama kaydı ve rapor özeti uyuşmalıdır. Bağlantılı, eksik veya değiştirilmiş dosyalarda teslim yolu gösterilmez. Bu denetimler yerel uygulama ve işletim sistemi hesabının güvenilir olduğunu varsayar.
- Amaç veya belgeler değiştiyse eski talep devam ettirilmez. Güncel belgeler için Yeni Görev kullanın. Tamamlanmış, reddedilmiş, kesilmiş ve çalışan kayıtlar otomatik tekrarlanmaz.
- Okuma sorunu varsa terminal işleminin tamamlanmasını bekleyin, sonra yenileyin. SQLite günlüklerini silmeyin. Veritabanı, bağlantı veya izin sorunu varsa dosyaları değiştirmeden kurulum klasörünü ve hesabı kontrol edin.
