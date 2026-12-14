# Sprint 07 — Academy belgeleriyle proje değerlendirmesi

## Yerel demo

Depo kökünde PowerShell ile yalnız örnek belgeleri hazırlayın. Kendi
dosyalarınız için ayrı bir proje adı kullanın.

```powershell
New-Item -ItemType Directory -Force .tom-review/inbox/demo
Copy-Item tests/fixtures/academy/* .tom-review/inbox/demo/
python -B -m mas.tasks.academy_review .tom-review demo
```

Linux'ta hazırlık için `mkdir -p .tom-review/inbox/demo` ve
`cp tests/fixtures/academy/* .tom-review/inbox/demo/` yeterlidir.
Terminalde deliver için gösterilen kodu APPROVE ile birlikte yazın.
REJECT görevi iptal eder. Onay yoksa teslimat oluşmaz. Başarılı işlem
çalışma alanına göre rapor.md ve manifest.json yollarını gösterir.
Onaydan önce özel görev kayıtları ve ara çıktılar oluşturulur.

## İsteğe bağlı kaynaklar

```console
python -B -m mas.tasks.academy_review .tom-review demo --github https://github.com/octocat/Hello-World
python -B -m mas.tasks.academy_review .tom-review demo --ollama qwen2.5:0.5b
```

İki seçenek birlikte kullanılabilir. GitHub yolu Scout kaynak adını denetler
ve Sprint 05'in ayrı metadata ve sabit commit onaylarını kullanır. Özel
belgeler GitHub sorgusu olmaz. Kaynak depo kodu çalıştırılmaz. Ollama için
yalnız aşağıdaki Sprint 06 adımlarında belirtilen kurulu model ve ayrı onay
kullanılır. Ağa veya modele belge metni, dosya adı, içerik özeti ya da alıntı
gönderilmez. Yerel model seçeneğinde bulgulardan türetilen sabit inceleme
seçenekleri modele görünür. Bu seçenek bile istenmiyorsa --ollama kullanmayın.

## Belge sözleşmesi

Yalnız seçtiğiniz özel çalışma alanının inbox/PROJE altına inceleme izni
verdiğiniz UTF-8 TXT ve MD dosyalarını koyun. Proje anahtarı küçük ASCII
harf veya rakamla başlar. Devamında tire ve alt çizgi de kabul edilir.
Her beyan ayrı satırda olmalıdır. Desteklenen başlıklar aşağıdadır.

| Başlık | İki noktadan sonra kullanılabilecek değerler |
|---|---|
| Yetenek | Sözcük sayımı, Metin arama, CSV içe aktarma, PDF okuma, Çevrimdışı çalışma |
| Risk | Kişisel veri, Ağ erişimi, Veri kaybı |
| Lisans | MIT, Apache-2.0, BSD-3-Clause, GPL-3.0-only, MPL-2.0 |

Örnek satır `Yetenek: Metin arama`. Desteklenmeyen özel metin alıntılanmaz.
Satırlar 1'den başlar. Belge beyanları işlev testi veya lisans onayı değildir.
Forge kalıp eşleşmelerine önem puanı eklenmez. İşaretli dosyalar manuel
incelemeye ayrılır. Raporun doğrulayıcısı kanıtları yakalanmış kaynaktan
yeniden hesaplar. Veri yoksa bilinmiyor veya kanıt yok ifadesi kullanılır.

manifest.json içinde sources alanındaki doc- referansını file_sha256 ile
eşleştirin. PowerShell'de `Get-FileHash .tom-review/inbox/demo/* -Algorithm SHA256`
ile karşılaştırabilirsiniz. text_sha256 değeri UTF-8 BOM kaldırıldıktan,
satır sonları LF ve metin NFC yapıldıktan sonra hesaplanır. Belge kimliği
proje, göreli yol ve dosya hash'ini bağlar. Aynı adlı farklı belgeler ayrı
kalır. Eşdeğer Unicode yolları ve harf boyutu çakışmaları reddedilir.
Ham özel belgeler mevcut inbox'ta kalır. Görev grafına yalnız sınırlı
kanıtlar ve özetler yazılır. Hash'ler hassas veri sayılabilir. Anonimlik
garantisi yoktur. Özel çalışma alanının tamamını paylaşmayın.

## Sınırlar

32 dosya, dosya başına 64 KiB, toplam 256 KiB, dosya dahil dört seviye,
96 dizin girdisi ve 96 kanıt satırı üst sınırdır. Dosya ve klasör
bağlantıları, ağ yolları, ev dizininin kendisi ve bilinen harici medya
yolları reddedilir. Windows'ta yerel sabit sürücü gerekir. İşletim
sistemi bir USB diski sabit sürücü gibi tanıtabilir. Tüm fiziksel aygıt
türlerini ayırt etme garantisi yoktur. Güvenilir yerel disk kullanın ve
okuma sırasında kaynakları değiştirmeyin. Bu bir işletim sistemi sandbox'ı
değildir. Proje kapsamı ve tekrar kontrolü merkezi TaskGraph üzerinden
yürütülür. Aynı girdiler mevcut teslimatı doğrular. Kesilmiş teslimat
operatör incelemesi gerektirir.

# Sprint 06 — isteğe bağlı yerel Ollama önerisi

Varsayılan komutlarda Ollama bağlantısı kurulmaz. İsteğe bağlı yol için
operatörün güvendiği yerel Ollama servisi zaten çalışıyor olmalıdır. TOM
servis başlatmaz, model indirmez veya silmez. Uygulamanın /api/chat isteği
kurulu modeli çıkarım için belleğe alabilir. keep_alive=0 istenir.

## Operatörün elle yapacağı kontrol

1. Yerel Ollama uygulamasında yüklü model etiketini kontrol edin. Bu belge
   hiçbir modeli kurulu varsaymaz. İzin listesi mas/tasks/ollama_models.json
   içindedir. RTX 3050 4 GB VRAM ve 16 GB RAM için başlangıç adayı olarak
   yalnız küçük bir yerel etiket deneyin. Örneğin qwen2.5:0.5b kuruluysa
   aşağıdaki komutu kullanın. Bellek uyumluluğu ölçülmedi.
2. TOM PLAZA kökünde etkileşimli terminal açın. Daha önceki sonuçların
   kullanılmaması için yeni, özel bir çalışma alanı seçin.

```console
python -B -m mas.tasks.pipeline tests/fixtures/word-count .tom-review --ollama qwen2.5:0.5b
```

3. ollama.suggest isteminde model ve hedefi inceleyin. Model erişimine izin
   vermek için APPROVE ve gösterilen kodu yazın. REJECT görevi iptal eder.
   Öneriyi okuyun. İçeriği kabul ediyorsanız ayrı deliver istemini onaylayın.
   GitHub kaynağında iki ağ onayı ayrıca geçerlidir. Terminal olmadan izin
   verilmez. Model herhangi bir kararı onaylayamaz.
4. Teslim edilen manifest.json içindeki inference.mode alanını denetleyin.
   local_suggestion kabul edilmiş bir yerel seçim, fallback yalnız şablon
   demektir. succeeded tek başına modelin çalıştığını göstermez. Model etiketi,
   tags tarafından bildirilen digest, şablon sürümü, istek gövdesi SHA-256,
   geçerli seçimin kanonik JSON özeti ve kaynaklı raporun özeti kaydedilir.
   Kullanılabilir çıktı yoksa çıktı özeti null olur. Aynı çalışma alanında
   aynı kaynak, sürüm ve model etiketi için ilk sonuç, fallback dahil, korunur.
   Model değişiminden sonra yeniden ölçmek için yeni çalışma alanı kullanın.

## Güven sınırı

Sabit 127.0.0.1:11434 adresinde bir GET /api/tags ve eşleşme varsa en fazla
bir POST /api/chat yapılır. Proxy, yönlendirme, özel URL ve bulut etiketleri
kullanılmaz. Yerel servis ve izin listesini yalnız yetkili kullanıcı yönetmelidir.
TOM sunucu sürecinin davranışını veya bildirilen ağırlık özetini kanıtlamaz.
Süre bütçesi 30 saniye, yanıt sınırı 16 KiB, bağlam 1024 ve üretim sınırı
64 token'dır. Süreç içinde aynı anda bir çağrıya izin verilir.

Modele README, kod, URL, dosya adı, kullanıcı bilgisi, SHA veya serbest metin
gönderilmez. Forge ve belge bulgularından seçilen sabit öncelik ve kaynak
etiketleri gönderilir. Yalnız izinli çiftler kabul edilir. Geçerli seçim
uygulamanın sabit Türkçe metnine dönüştürülür. Ham model yanıtı saklanmaz.
Doğrulama, kaynaklı çekirdeğin ve ekin kurala uygunluğunu denetler. Modelin
görüşünü doğrulanmış bir olguya dönüştürmez. Temperature sıfır olsa da
çıkarımın birebir tekrarlanması garanti edilmez. Model yoksa, zaman aşılırsa
veya yanıt geçersizse özgün rapor değişmeden kalır.

Çevrimdışı testler sahte taşıma katmanıyla çalışır.
`python -B -m unittest discover -s tests -p test_ollama.py -v`

# Sprint 05 — herkese açık GitHub deposu

Elle çalıştırılan, isteğe bağlı gerçek bağlantı testi için TOM PLAZA kökünde
özel bir operatör terminali açın. Aşağıdaki örnek küçük bir public depo kullanır.

```console
python -B -m mas.tasks.pipeline https://github.com/octocat/Hello-World .tom-review
```

1. `scout.resolve` için URL ve metadata isteğini denetleyin. Terminalde
   APPROVE ile gösterilen kodu yazarsanız varsayılan dalın referansı okunur.
   Henüz commit bilinmediği için bu izin kaynak dosyalarını kapsamaz.
2. `scout.fetch` için tam URL, 40 basamaklı commit ve ağ niyeti özetini
   denetleyin. İkinci APPROVE yalnız bu commit'in ağacını ve dosyalarını kapsar.
   Her karar tasks tablosundaki değişmez parametrelere görev kimliği üzerinden
   ve operator_decisions tablosunda operatör, kapsam ve denemeye bağlanır.
3. `deliver` için rapor özetini ve hedefi kontrol edin. Yerel dosya yazımı
   ayrı onay ister. REJECT ile gösterilen kodu yazmak ilgili görevi iptal eder.
   Terminal yoksa işlem bekler. Sohbet veya model yanıtı onay kabul edilmez.
4. Başarıda yazılan rapor ve manifest yollarını kaydedin. manifest.json
   içindeki source.commit, source.fetched_utc, source.intent ve report_sha256
   alanlarını denetleyin. Aynı komut her defasında yeni bir metadata onayı ister.
   Commit aynıysa ilk başarılı alımın zamanını ve kanıtlarını korur. Değişmişse
   yeni indirme ve teslim onayı gerekir. Belirsiz indirme INTERRUPTED durumunda
   kalır. Otomatik tekrar yoktur.

Yalnız anonim HTTPS GET yapılır. Proxy, yönlendirme, kullanıcı kimlik bilgileri,
özel port, harici bağlantılar, Git klonlama ve depo kodunun çalıştırılması yoktur.
İstemci api.github.com için yalnız genel IPv4 adresi kullanır. TLS ana bilgisayar
kontrolü açıktır. Soket başına 10 saniye, her ağ aşamasında 120 saniyelik
işlem bütçesi ve 6 MB yanıt gövdesi sınırı vardır. DNS çözümleme süresini
işletim sistemi belirler. Her yanıt en fazla 800.000 bayttır. Kota hatalarında
otomatik bekleme ve tekrar yapılmaz. Büyük veya desteklenmeyen bir ağaçta
kısmi başarı raporu üretilmez. Dosya adları sabit belge adları dışında
özetlenir. Belgelerdeki donanım iddiaları ölçüm değildir. P0 bulgusu
inceleme raporuna girer ve yayın izni verilmez.

Sınırları doğrulanmış test verisiyle ağsız test komutu
`python -B -m unittest discover -s tests -p test_github_review.py -v`.
Bu komut gerçek GitHub onayının veya canlı bağlantı kanıtının yerine geçmez.

# Sprint 04 — yerel proje incelemesi

TOM PLAZA depo kökünde, güvenilir bir operatör terminalinde çalıştırın.

```console
python -B -m mas.tasks.pipeline tests/fixtures/word-count .tom-review
```

İlk yol izinli kaynak dışa aktarımı, ikinci yol özel çalışma alanıdır.
Örnekteki küçük MIT lisanslı sözcük sayacı yalnız test verisidir. İncelenen
klasörde Python başlatmayın ve onu PYTHONPATH'e eklemeyin. Ağ erişimi yoktur.
Hedefi kontrol edin. Terminalde APPROVE veya REJECT ile birlikte gösterilen
kodu girin. Yalnız o oturumun işletim sistemi hesabı yetkilidir. Bu yetki
uzak kullanıcı veya Telegram kimliğini doğrulamaz.

Onaydan önce çalışma alanında dahili SQLite kayıtları ve özel artifact'lar
oluşur. Kaynak dosyaların tamamı şifrelenmeden tutulur. Gizli dosya içermeyen,
değişmeyen bir kaynak dizini seçin. Çalışma alanını paylaşmayın. Onaydan sonra
deliveries/&lt;sha256&gt;/rapor.md ve manifest.json birlikte görünür.
Onay yalnızca yerel rapor teslimi içindir. Dış yayın izni verilmez.
Tekrar çalıştırmada aynı iş alanındaki kayıtlar ve dosyalar doğrulanır.
Reddedilen teslimat iptal durumunda kalır. Kesinti veya dosya uyuşmazlığında
hedefi ve execution_events kayıtlarını elle karşılaştırın. Otomatik yeniden
teslim yoktur. Kapanma sırasında kalan .pending- dizinleri teslim sayılmaz.

## Sınırlar ve kanıtlar

- Kaynak ve çalışma alanı birbirinin altında olamaz. Yerel disk ve güvenilir,
  tek kullanıcıya ait dizinler gerekir. Dizin değişimi yarışlarına karşı
  işletim sistemi izinleri gereklidir. Her snapshot için 128 dosya, 256 dizin
  girdisi, 12 seviye, dosya başına 512.000 ve toplam 2.000.000 bayt sınırı
  uygulanır. Biriken farklı snapshot'lar için disk kotasını operatör yönetir.
- UTF-8 metin kabul edilir. .git, bağlantılar, özel dosyalar ve bilinen arşiv
  biçimleri reddedilir. Hiçbir arşiv açılmaz. Academy'nin PDF/EPUB ve ayrı
  indeks kayıtlarına gerek yoktur. Markdown ve TXT satırları doğrudan okunur.
- Snapshot SHA-256, sıralanmış göreli POSIX yol → Base64 bayt eşlemesinin
  boşluksuz UTF-8 JSON özetidir. Git commit kimliği değildir. Rapor dışarıya
  mutlak yol veya ham metin taşımaz. Kaynak takma adı, belge satırları ve
  dosya hash'leri verilir. Yeni çalışma alanlarında üretim kimlikleri farklıdır.
- README.md ve README.txt için sınırlı amaç kalıpları vardır. Donanım kanıtı
  için bu belgelerde veya docs/hardware.md içinde tam satır olarak
  `Tested on: 4 GB VRAM, 16 GB RAM.` ifadesi aranır. Bu, ölçüm iddiasıdır.
  Yalnız örnek MIT metni kesin eşleşme olarak etiketlenir. Diğer lisanslar
  manuel inceleme gerektirir. Forge.inspect_files mevcut Forge.review ile
  aynı kuralları kullanır. Hat her işareti P0 incelemesi olarak ele alır.
- Yedi artifact türü aynı Task Graph'ta tutulur. Ara adımların içerik özetleri
  karşılaştırılır. validate taslağı kaynaklardan tekrar oluşturarak denetler.
  VERIFIED burada raporun kaynaklarla uyumunu belirtir. Yazılım güvenliği veya
  yayın izni anlamına gelmez. Manifest altı üst kaydın kimliklerini, özetlerini,
  durumlarını ve soy ağacını taşır. Manifestin kendi özeti Artifact Store'dadır.

# Sprint 03 — görev grafı, yürütme ve kesinti kurtarma

Çevrimdışı örnek için depo kökünde `python -m mas.tasks.demo` çalıştırın.
Örnek her çağrıda yeni bir geçici dizin oluşturur. Sabit kaynağı doğrular,
büyük harfe dönüştürür ve taslağı beklenen içerikle karşılaştırır. Terminalde
gösterilen hedefi kontrol edin. APPROVE veya REJECT ile birlikte ekrandaki
kodu yazın. Onaylanan teslimat yalnız yeni bir delivery.txt dosyası oluşturur.
Örnek dizinini inceleme için saklar. Canlı ağ veya model çağrısı yoktur.

## Güven sınırı

TaskExecutor yalnız uygulamanın verdiği Handler eşlemesini kullanır. Python
işlevleri güvenilir kod olmalıdır. Bu bir işletim sistemi sandbox'ı değildir.
İşlevlerin ağ, süre ve bellek sınırlarını kayıt sırasında denetleyin. Varsayılan
olarak işlevler onay gerektirir. Yalnız yan etkisiz ve tekrar güvenli işlevleri
pure=True olarak kaydedin. Parametre ve baytlar veridir. Bunları komut,
dosya hedefi veya dinamik import olarak kullanmayın. Toplam girdi max_read_bytes,
yayın max_artifact_bytes ile sınırlıdır. run varsayılan olarak en çok 100 adım atar.

ApprovalGate politikası (proje, sürüm, tür) anahtarından izinli işletim sistemi
kimlikleri kümesine gider. Güvenilir operatör ve özel terminal gerekir.
Örnekte yalnız o oturumu açan kullanıcı kendi yerel test çıktısına yetkilidir.
Gerçek kurulumda yetkilileri güvenilir yapılandırmadan alın. Karar, operatör
kimliğinin özeti, görev ve deneme numarasıyla operator_decisions tablosuna
kaydedilir. Eski izinler tekrar okunarak çalıştırma başlatılmaz. Handler veya
hedef değiştiğinde uygulama sürümünü artırın. execution_events yalnız sabit olay
adları, görev özeti, zaman ve deneme numarası içerir.

## Kurtarma

Yerel disk üzerindeki executor.lock.db dosyasında BEGIN IMMEDIATE kilidi tüm
çalışma boyunca tutulur. Canlı çalışanın kilidini silmeyin. Süreç kapanınca
kilit serbest kalır. Sonraki run aynı proje ve sürümdeki sahipsiz execution_claims
kayıtlarını uzlaştırır. Sprint 02'nin sahipsiz, elle başlatılmış RUNNING görevleri
otomatik değiştirilmez. Yeni tablolar eklenir ve eski görev kimlikleri korunur.
Saf görev kesintide veya RetryableError durumunda bütçesi ölçüsünde yeniden
denenir. Belirsiz dış işlem INTERRUPTED olarak kalır. Önce dış kayıtlarla
sonucu uzlaştırın. Gerekirse kontrollü FAILED ve PENDING geçişlerinden sonra
yeni denemeye yeni onay verin. Çıktı, doğrulama kararı, sonuç olayı ve görev
başarısı ortak SQLite işleminde kaydedilir.

## Graf kullanımı

```python
from mas.artifacts import ArtifactStore
from mas.tasks import TaskGraph, Task, TaskStatus

store = ArtifactStore("workspace")
graph = TaskGraph(store, project="plaza", app_version="rev1")
source = graph.import_input("metin", kind="indexed_text")
check = graph.add_task(Task("validate", inputs=(source.id,)))
print(graph.ready_tasks())
```

Graf kod çalıştırmaz. ready_tasks() bağımlılıkları ve girdi koşulları sağlanmış
adayları derinlik ve kimlik sırasıyla verir. Onay gereken aday önce
AWAITING_APPROVAL durumuna geçer. scout.fetch ve deliver her zaman onay ister.
Onay bekleyen görevi yalnız operatör kapısını kullanan yürütücü başlatabilir.
approved=True reddedilir.
Doğrudan depoya erişebilen uygulama kodu güven sınırı içindedir. Graf API'si
tek başına kullanıcı kimliği doğrulamaz veya araç erişimi sağlamaz.

Görev türü en fazla 128 ASCII karakterdir ve küçük harfle başlar. Devamında
küçük harf, rakam, nokta, alt çizgi ve tire kullanılabilir. En fazla 256 girdi
kimliği (32 küçük onaltılık karakter) ve 64 KiB kanonik UTF-8 JSON parametresi
kabul edilir. Parametrelerin iç içe geçme derinliği en fazla 32'dir.

read_input ve open_input yalnız RUNNING durumunda erişim verir. Akış açılırken
durum tekrar kontrol edilir. Önceden açılmış akışları çağıran kapatmalıdır.
SUCCEEDED üretimi bildirir. Bağımlı görevin ilerlemesi için çıktı VERIFIED
olmalıdır. Yalnız validate açıkça girdi olarak bildirdiği DRAFT çıktıyı okuyabilir.
REJECTED çıktı, yalnızca bağımlılık kenarı üzerinden bağlı görevleri de engeller.

## Kayıt ve tekrar

- Görev kimliği proje, uygulama sürümü, tür, kanonik JSON parametreleri, sıralı
  üretim kimlikleri, sıralanmış benzersiz bağımlılık kimlikleri, onay gereksinimi
  ve tekrar bütçesinin SHA-256 değeridir. Girdilerin sırası anlamlıdır.
  Parametreler SQLite içinde açık JSON olarak saklanır. Sır yerine referans verin.
  Kayıt okunurken parametre özeti ve bağımlılıklar dahil görev kimliği yeniden
  doğrulanır. Tutarsızlık durumunda IntegrityError oluşur.
- add_task mevcut kimlikleri kabul eder. add_batch yerel adları önce döngü
  kontrolünden geçirir ve tek işlemde ekler. Kenarlar değiştirilemez.
- Yeniden ekleme durumu sıfırlamaz. Başarı halinde reused=True ve output_id
  döner. Reddedilmiş veya kayıp çıktı yeniden kullanılamaz. Bir çıktının
  üretilmiş olması doğrulandığı anlamına gelmez.
- Yalnız validate taslak okuyabilir. Diğer türler VERIFIED gerektirir.
  Kararı güvenilir kod store.decide ile kaydeder. Girdiler import_input veya
  complete üzerinden projeye bağlanır. Önceden kapsam atanmamış kayıtlar
  kendiliğinden sahiplenilmez. Aynı projede sürümler arası girdi paylaşılabilir.
  İzolasyon graf API'si düzeyindedir. Doğrudan SQLite veya ArtifactStore
  erişimini güvenilmeyen çağıranlara açmayın.
- Büyük girdileri `with graph.open_input(task_id, index) as stream:` ile
  parçalar halinde okuyun. Proje ve taslak kuralları read_input ile aynıdır.

## Durumlar

PENDING görev, karşılanmayan bağımlılık veya girdi varsa sorguda BLOCKED
görünür. İptal edilebilir. Hazır olan görev RUNNING veya onay bekleme
durumuna geçer. RUNNING için complete() çıktı ve SUCCEEDED kaydını aynı
işlemde yazar. Diğer seçenekler FAILED, INTERRUPTED ve CANCELLED.
FAILED için açık PENDING geçişi tekrar bütçesinden bir hak harcar.
INTERRUPTED otomatik tekrarlanmaz. Belirsiz dış işlemlerde sonuç
uzlaştırılmadan yeniden deneme yapılmamalıdır. SUCCEEDED ve CANCELLED son
durumlardır.
