# TOM PLAZA • Public GitHub araştırması

## Windows'ta başlatma

[Windows kurulumunu](WINDOWS_TR.md) tamamladığınız proje kökünde, kendi hesabınızla PowerShell açın.

```powershell
.\tom-control.cmd
```

1. **Yeni Görev** ekranında **Scout · Herkese açık GitHub** seçin. Tür değiştirirseniz önceki alanlar temizlenir.
2. Yalnız inceleme yetkiniz olan herkese açık bir depo adresi girin. Küçük bir örnek olarak `https://github.com/octocat/Hello-World` kullanılabilir. Adresin sonuna eğik çizgi, .git, dal adı, sorgu, erişim anahtarı veya dosya yolu eklemeyin.
3. İsterseniz “Lisans ve kullanım kanıtlarını kontrol et” gibi bir amaç yazın. Bu alan isteği ayırt eder. Standart inceleme kapsamını değiştirmez. Amaç metninin SHA-256 özeti yerelde tutulur. Gizli bilgi girmeyin.
4. **Görev Oluştur** yalnız yerel kayıt açar. Depo görünürlüğü henüz bilinmez. Kısa istek kimliğini kontrol edin. **İncelemeyi başlat** ayrı Windows terminali açar. İlk bekleyen kayıt için **Gerçek Görevler → Terminalde devam et** de kullanılabilir.
5. Terminalde her karardan önce hedefi ve izin kapsamını okuyun. Kabul için `APPROVE`, ret için `REJECT` yazıp bir boşluk bırakın ve o ekrandaki tek kullanımlık kodu ekleyin. Kodlar her adımda değişir. Bir adımı kabul etmek sonrakini onaylamaz.

| Karar | Verilen izin |
| --- | --- |
| Scout · Meta bilgileri izni | GitHub API üzerinden depo görünürlüğü ve varsayılan dalın commit kimliği sorgulanır. |
| Scout · Commit içeriği izni | Terminalde gösterilen sabit commit için görünürlük tekrar kontrol edilir. Sınırlar içindeki ağaç ve dosyalar anonim GET ile alınır. |
| Teslim izni | Doğrulanmış rapor ve manifest yerel teslim dizinine yazılır. GitHub'a yayın yapılmaz. |

## Sonucu kontrol etme

**Gerçek Görevler** ekranında **Bölüm → Scout**, **Durum → Tümü** seçip **Yenile** düğmesine basın. Kayıtlar, URL yerine kısa Scout proje kimliğiyle gösterilir. Seçili satırda aşamalar ve varsa Forge taraması görünür. Görev sürerken gösterilen durum son veritabanı kaydıdır. Terminalin kapanması başarı kanıtı değildir.

**Doğrulandı** durumunda commit, ilk metadata zamanı (UTC), rapor SHA-256 değeri ve göreli klasör görünür. `.tom-review/deliveries/<özet>/` altındaki `rapor.md` ve `manifest.json` dosyalarını metin olarak inceleyin. Uygulama özel içerik önizlemesi açmaz. Depodan kod çalıştırmaz. Desteklenen belge kanıtı bulunamaması işlevlerin veya risklerin yokluğunu kanıtlamaz.

## Tekrar ve kesinti

Aynı Windows hesabı, birebir aynı URL ve aynı amaç aynı görevi bulur. Tamamlanan kaydı tekrar kaydetmek yeni ağ çağrısı başlatmaz. Depo sonradan değişmiş olsa bile eski teslim ilk commit'e bağlı kalır. Yeni bir araştırma için amacı açıkça değiştirip yeni istek açın. Aynı commit için önceki izinler devralınmaz. Aynı sabit girdiler ve aynı metadata zamanı için rapor deterministiktir. Yeni sorgunun UTC bilgisi ve görev kimlikleri farklı olabilir.

Ret, yarım kalan onay, ağ hatası veya kesinti sonrasında otomatik tekrar yapılmaz. Belirsiz sonuçları önce kontrol edin. Özel depo, 404, hız sınırı, DNS/TLS sorunu, yönlendirme, büyük ağaç, ikili dosya veya uygunsuz bağlantı incelemeyi durdurabilir. SQLite günlüklerini silmeyin. Okuma hatasında terminal işleminin bitmesini bekleyip yenileyin.

## Veri paylaşımı ve güven sınırı

GitHub, onaylanan GET isteklerinden IP adresinizi, depo adını ve sorgulanan Git nesnelerini görebilir. DNS sağlayıcısı API alan adını görebilir. GitHub hesabı, token, ortam proxy'si, yerel amaç metni veya Academy belgeleri kullanılmaz. İlk iki izinde ağ hedefi terminalde açıkça gösterilir. Yerel görev parametreleri, kaynak bilgileri, rapor ve manifest URL içerebilir. Veritabanı ve depolanan içerik şifreli değildir. Paylaşılan klasör kullanmayın.

İlk kayıt doğrudan TaskGraph'ın `scout.resolve` görevidir. Kimlik yerel kullanıcı, URL, amaç özeti, sürüm ve izinli API işlemlerine bağlıdır. Aşamalar aynı kapsamda yürütülür. Pano kararları, görev ve artifact bağlarını, commit bilgisini ve içerik özetlerini doğrular. Güven sınırı yerel hesap ve güvenilir uygulama kopyasıdır. Aynı hesapla programı veya tüm yerel kayıtları değiştirebilen kişiye karşı bağımsız imza güvencesi sunmaz.
