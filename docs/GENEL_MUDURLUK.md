# Genel Müdürlük — Sprint 13

## Windows kullanıcı testi

Görevin çalışacağı TOM PLAZA klasöründe PowerShell açın. Yerel değişiklikleriniz varsa önce koruyun. İnceleme dalını güncellemek için aşağıdaki komutları sırayla çalıştırın. Hata olursa durun.

```powershell
git status --short
git fetch origin
git switch sprint-13-department-orchestration
git pull --ff-only
.\tom-control.cmd
```

Git güncellemesi bağlantı gerektirir. Uygulamayı daha sonra doğrudan `tom-control.cmd` ile açabilirsiniz.

**Genel Müdürlük** menüsünde üst görev adı, şablon, kaynak ve amaç girin. Ad olarak hassas veri içermeyen, benzersiz, 1–48 karakterlik kısa bir başlık kullanın. Amaç serbest metin talimatlarını yürütmez. Aynı kaynak ve amaç kaydına ikinci üst görev eklenmez.

### Yerel belge inceleme

1. Proje kökünde `.tom-review\inbox\Deneme13` klasörü oluşturun. İçine küçük bir UTF-8 TXT veya MD belgesi yerleştirin. Bağlantı veya alt klasör kullanmayın.
2. Üst görev adına **Belge kontrolü 13**, şablona **Yerel belge inceleme**, kaynak alanına **Deneme13**, amaca **Belgelerde belirtilen özellikleri incele** yazın.
3. **Planı önizle** ile sırayı inceleyin. Academy yerel belgeleri okur, Forge statik tarama yapar, Academy dizin ve rapor oluşturur. Doğrulamayı terminal onaylı yerel teslim izler. Önizleme belge kümesinin özetini hesaplar, görev oluşturmaz.
4. **Planı kaydet** seçin. Belgeler veya form değiştiyse yeniden önizleyin. Uygulamayı kapatıp açarak **Kayıtlı planlar** listesinden kaydı seçin. Durum **Bekliyor** olmalıdır.
5. **Çalıştır** seçin. Terminalde isteği kontrol edin. Yalnızca teslimi istiyorsanız ekranda gösterilen yeni kodla `APPROVE <kod>` girin. Açılı parantezleri yazmayın. `REJECT <kod>` ret kararıdır.
6. **Yenile** ile aşamaları, doğrulanmış teslim dizinini, rapor ve manifest SHA-256 değerlerini inceleyin. Raporu yerel teslim dizininde `rapor.md` olarak açın. Özel rapor metni panoda gösterilmez.

### Public GitHub inceleme

**Yeni plan** ile **Depo kontrolü 13**, **Public GitHub inceleme**, `https://github.com/octocat/Hello-World` ve **Sprint 13 depo belgelerini incele** girin. Önizleme ve kayıt ağ isteği yapmaz. Çalıştırınca yalnızca terminalde her kararın kapsamını okuyup kendi kararınızı verin.

1. Scout için public depo bilgisi izni.
2. Sabit commit içeriği için ayrı okuma izni.
3. Forge statik taraması, dizin, rapor ve doğrulama sonrası ayrı yerel teslim izni.

İlk izni reddederek ağ isteği olmadan durmayı sınayabilirsiniz. Sonuç **Reddedildi** olur. Ret geri alınmaz. Olumlu senaryoyu farklı ad ve amaçla deneyin. Sonuçta commit, rapor ve manifest özetlerini kontrol edin. Eski onay kodunu kullanmayın.

## İzleme ve kurtarma

**Kayıtlı planlar** listesi Academy veya Scout filtresiyle 50 kayıtlık sayfalarda açılır. Plan seçip **Yenile** ile ilerlemeyi okuyun. **Gerçek Görevler** panelinde aynı alt isteğin kimliğini ve aşama filtrelerini kullanabilirsiniz. Demo ayrı kalır. Son Scout teslim sorusunda terminal kapanırsa yalnızca uygun kayıtta [Teslim onayına dön](TESLIM_KURTARMA.md) yolunu izleyin. Önceki ağ işlemlerini tekrar başlatmayın. Belirsiz işlemlerde otomatik devam yoktur.

## Yetki ve veri sınırları

Üst plan ve ilk TaskGraph düğümü aynı ArtifactStore yazma işleminde kaydedilir. Mevcut SQLite dosyasındaki department_plans tablosu kullanıcıya, şablona, proje ve sürüme, alt görev kimliğine bağlıdır. Önceki görevler otomatik olarak sahiplenilmez. Durum alt görevlerden ve teslim kanıtlarından yeniden hesaplanır. Bozuk kayıt, eksik dosya veya etkin yazma işlemi varsa güvenli şekilde durup yenileyin. Veritabanını elle değiştirmeyin.

Yalnız mevcut terminal ve ApprovalGate karar verebilir. Forge bağımsız çalışmaz, depo kodu yürütmez. E-ticaret ve içerik planlama aşamasındadır. Model, medya veya yayın işlemi yoktur.
