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
