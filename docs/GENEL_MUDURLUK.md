# Genel Müdürlük 3.0 — Sprint 15

## Windows kullanıcı testi

Görevin çalışacağı TOM PLAZA klasöründe PowerShell açın. Yerel değişiklikleriniz varsa önce koruyun. İnceleme dalını güncellemek için aşağıdaki komutları sırayla çalıştırın. Hata olursa durun.

```powershell
git status --short
git fetch origin
git switch sprint-15-cross-department-workflows
git pull --ff-only
.\tom-control.cmd
```

Git güncellemesi bağlantı gerektirir. Uygulamayı daha sonra doğrudan `tom-control.cmd` ile açabilirsiniz.

### Scout → Forge → Academy kabul testi

1. **Genel Müdürlük → Yeni plan** ekranında ad olarak **Public belge kontrolü 15**, şablon olarak **Scout → Forge → Academy**, kaynak olarak `https://github.com/octocat/Hello-World`, amaç olarak **Sprint 15 belge beyanlarını ve kaynak izlerini incele** girin. Yalnız herkese açık ve küçük bir depo kullanın.
2. **Planı önizle**, ardından **Planı kaydet** seçin. Bu iki adım ağ erişimi başlatmaz. **Kayıtlı planlar → Çoklu** filtresi altında görev beklemeli. **Academy** ve **Scout** filtreleri de bu planı içerir. **Forge** filtresinde yalnız kaydedilmiş taramalar görünür.
3. Seçili satırda **Çalıştır** ile ayrı terminal açın. URL ve ilk isteği kontrol edin. Uygun bulduğunuz her izin için sadece o anda gösterilen kodla `APPROVE <kod>` girin. İlk izin public depo bilgisi, ikincisi sabit commit dosyaları içindir. Ret için `REJECT <kod>` kullanılır. İzin gelmeden ağ isteği yapılmaz.
4. **Yenile** ile gerçek aşamaları ve henüz başlamayan adımları izleyin. Forge riskli kalıp bulursa **Engelli** görünmeli. Academy ve teslim çalışmamalı. Kaynak kodu çalıştırılmaz. Statik tarama güvenlik garantisi vermez.
5. Tarama engeli yoksa Academy public belge dizini, rapor taslağı ve doğrulama adımlarını kontrol edin. Yerel teslim için üçüncü terminal kararını verin. Pano yenilendiğinde **Tamamlandı**, **Doğrulandı**, commit, rapor ve manifest özetlerini karşılaştırın. Yerel `rapor.md` dosyasındaki Academy bölümünü kontrol edin. Örnek depoda eşleşen beyan bulunmaması geçerli bir sonuçtur.
6. Ayrı bir deneme planında farklı ad ve amaç kullanın. Son teslim sorusunda terminal kapanırsa **Gerçek Görevler → Scout → Teslim onayına dön** yolunu kullanın. Uygunluk doğrulanırsa yalnız yerel teslim için yeni karar istenir. Ağ adımlarını yinelemeyin.

### Bilgi aktarım sınırı

Yeni şablonun proje ve sürüm kapsamı ayrı tutulur. Aynı adres ve amaçla oluşturulmuş standart Scout isteği bu plana bağlanmaz. Zincir yalnız ilgili kullanıcının aynı planındaki doğrulanmış çıktıları kabul eder. Forge taramasının dosya özetleri Scout anlık görüntüsüyle eşleşmelidir. Eksik kanıt, yanlış bağlantı ve tutarsız karar ilerlemeyi engeller. Taslak yalnız doğrulama girdisidir.

Academy kişisel inbox klasörüne erişmez. Belge beyanları yalnız kökteki README.md, README.txt, README ve docs/hardware.md dosyalarından sabit ifadelerle çıkarılır. LICENSE ve LICENSE.md mevcut lisans denetimine girer. Serbest metin talimatları yürütülmez. Örnek tanınan satırlar `Yetenek: PDF okuma`, `Risk: Veri kaybı` ve `Lisans: MIT` biçimindedir. Kaynak satırı ve belge özetleri kanıt sağlar. Eşleşme işlev testi veya dağıtım izni değildir. Yerel Academy ve standart Scout kurtarmaları aşağıdaki gibi kullanılmaya devam eder.

## Tek akışlı planlar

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

**Kayıtlı planlar** üst görevleri öncelik ve sonra kayıt sırasına göre onarlı sayfalarda gösterir. Academy veya Scout akışını seçebilirsiniz. Forge filtresi gerçekten tarama aşaması kaydedilmiş planları gösterir. Forge ve durum filtreleri geçerli sayfadaki doğrulanmış satırlara uygulanır. Sayfada eşleşme yoksa **›** ile sonraki sayfaya bakın.

Satıra tıklayıp alttaki aşamaları ve kanıtları okuyun. **Yenile** ile tekrar kontrol edin. Son aşama kaydedilmiş en son düğümdür. Onay bekleyen bir adım açık bir terminal olduğunu garanti etmez. Gösterilen durumlar tahmin içermez. Kanıt doğrulanamıyorsa hata veya gizlenen kayıt sayısı gösterilir. Aktif yazma sırasında liste okunamazsa işlem sonrasında yenileyin.

 **Gerçek Görevler** panelinde aynı alt isteğin kimliğini ve aşama filtrelerini kullanabilirsiniz. Demo ayrı kalır. Son Scout teslim sorusunda terminal kapanırsa yalnızca uygun kayıtta [Teslim onayına dön](TESLIM_KURTARMA.md) yolunu izleyin. Önceki ağ işlemlerini tekrar başlatmayın. Belirsiz işlemlerde otomatik devam yoktur.

## Yetki ve veri sınırları

Üst plan ve ilk TaskGraph düğümü aynı ArtifactStore yazma işleminde kaydedilir. Mevcut SQLite dosyasındaki department_plans tablosu kullanıcıya, şablona, proje ve sürüme, alt görev kimliğine bağlıdır. Önceki görevler otomatik olarak sahiplenilmez. Durum alt görevlerden ve teslim kanıtlarından yeniden hesaplanır. Bozuk kayıt, eksik dosya veya etkin yazma işlemi varsa güvenli şekilde durup yenileyin. Veritabanını elle değiştirmeyin.

Yalnız mevcut terminal ve ApprovalGate karar verebilir. Forge bağımsız çalışmaz, depo kodu yürütmez. E-ticaret ve içerik planlama aşamasındadır. Model, medya veya yayın işlemi yoktur.

## Çoklu görev kabul testi

1. Önce mevcut Sprint 13 kayıtlarını kontrol edin. Öncelik varsayılan olarak **Normal** görünür. İlk öncelik değişikliği aynı veritabanına bir sütun ekler.
2. Yukarıdaki örneklerle iki ayrı plan kaydedin. Eski testlerle çakışmaması için ad ve amaca **Sprint 14** ekleyin. **Çalıştır** seçmeden iki plan da beklemelidir.
3. Bir satırı seçip **Yüksek** ve **Önceliği kaydet** seçin. Diğerini **Düşük** yapın. Yeniden açıp sıralamayı kontrol edin. Öncelik otomatik başlatma veya yürütme sırası emri vermez.
4. Academy planını başlatın. Teslim sorusunu açık tutarak **Yenile** ve **Onay bekliyor** filtresini deneyin. Terminalde karar verin. Kabul ettiyseniz **Tamamlandı** filtresinde rapor ve manifest özetlerini kontrol edin. Scout hâlâ beklemelidir.
5. Scout planını seçip çalıştırın. İki ağ izni ve teslim kararını ayrı ayrı kontrol edin. Forge filtresini ve terminal sonrası iki planın ayrı sonuçlarını doğrulayın.
6. Üçüncü bir deneme planını **Çalıştır** öncesi seçip **İptal et** onayını verin. Durum **İptal edildi** olmalı. Terminalde reddedilen istek ise **Reddedildi** olarak görünür. İkisi de yeniden başlatılamaz.

**Tekrar hazırla** yalnızca ilk Academy belge kaydında çıktı üretmeden gerçekleşen, işlem geçmişi doğrulanmış yerel depolama veya işleyici hatalarında açılır. Belgeler değişmemiş olmalıdır. TaskGraph sınırı iki yeniden denemedir. Düğme görevi beklemeye alır. Başlatmak için ayrı **Çalıştır** gerekir. İzin bekleyen, yürütülen, kesilen veya dış etkisi belirsiz adımlarda genel yeniden deneme yapılmaz.

Akışlar birbirinden yalıtılmıştır. Academy → Forge → Academy ve Scout → Forge → Scout zincirleri doğrulanmış çıktılar kullanır. DRAFT raporu yalnız doğrulama düğümü okuyabilir. Bir Scout araştırması özel Academy belgelerine otomatik erişemez.

## Sprint 14.1 — Academy teslim onayına dön

Bu işlem yalnızca Genel Müdürlük üzerinden kaydedilmiş bir Academy planının son yerel teslimi içindir. Scout'un [ayrı kurtarma yolu](TESLIM_KURTARMA.md) değişmedi.

### Windows kabul testi

1. Kontrol merkezini kapatın. Görevin oluşturulduğu çalışma kopyasında yukarıdaki güncelleme komutlarını kullanın. Yeni bir kopyada eski görevler görünmez.
2. **Genel Müdürlük → Kayıtlı planlar** bölümünde **Academy** ve **Onay bekliyor** filtrelerini seçin. Doğru üst görev adını ve kimliğini kontrol edin.
3. İlk beş aşamanın tamamlandığını, son aşamanın **Teslim** olduğunu doğrulayın. Normal **Çalıştır** düğmesi kapalı kalmalıdır.
4. **Teslim onayına dön** seçin. Ayrı terminalde üst görev kimliğini, belge ve rapor SHA-256 özetlerini, teslim klasörünü kontrol edin. Ağ, tarama veya yeni belge incelemesi için izin istenmemelidir.
5. Yalnızca teslimi kabul ediyorsanız ekrandaki yeni kodla `APPROVE <kod>` girin. Açılı parantezleri yazmayın. Eski kodu kullanmayın. Bilinçli ret için `REJECT <kod>` girilir ve karar kesindir.
6. Sonuç mesajını bekleyin. Terminali kapatmak için Enter'a basın. **Yenile** seçin ve durum filtresini **Tümü** yapın. Kabulden sonra **Tamamlandı**, **Doğrulandı**, rapor ve manifest özetleri görünmelidir. Aynı görev tekrar teslim edilemez.

### Kurtarma sınırları

Mevcut belge kümesinin özeti, doğrulanmış beş çıktı, görev ilişkileri ve karar geçmişi kontrol edilir. Önceki aşamalar çalıştırılmaz. İlk aşamalarda yeniden deneme geçmişi, eksik veya değişmiş kaynak, önceki karar, etkin yürütücü, açık işlem kaydı, mevcut hedef veya yarım kalmış geçici teslim dizini varsa kurtarma engellenir. Başka bir oturum açıksa işlemin bitmesini bekleyip yenileyin.

Terminalin kapanması veya hatalı kod kabul anlamına gelmez. Karar kaydedildikten sonra kesinti yaşanırsa otomatik yeniden teslim yoktur. Belirsiz durumlarda görev kimliği ve hata mesajıyla inceleme isteyin. Dosyaları veya veritabanını elle değiştirmeyin. Onay kodunu paylaşmayın.

## Scout ve çoklu planlarda kesilen ağ onayı

Terminal bir karar kaydetmeden kapanırsa **Yenile** ile aynı planı seçin. **Ağ onayına dön** yalnızca bekleyen izin, kullanıcı, plan, görev zinciri ve önceki kanıtlar doğrulanırsa kullanılabilir. Açık yürütücü, işlem kaydı, bekleyen adımda karar veya çıktı varsa tekrar başlatmayın. Belirsiz işlemlerde kayıtları inceleyin.

1. **Ağ onayına dön** ile terminal açın. İlk izin depo bilgileri, ikinci izin sabit commit içeriği içindir. İkincide önceki depo sorgusu tekrarlanmaz.
2. Hedefi kontrol edin. Kabul için `APPROVE`, ret için `REJECT` yazın, tek boşluk bırakıp o an gösterilen sekiz karakteri girin. Enter'a basın. Kodu paylaşmayın. Hatalı girişlerde en fazla iki ek deneme yapılabilir. Her denemede kod değişir. Ret kesin karardır.
3. Sonraki izinler ayrı ayrı sorulur. Teslim için ayrıca karar verin. Sonuç mesajını bekleyin, Enter ile çıkın ve panoyu yenileyin. Yeni plan oluşturmayın.
