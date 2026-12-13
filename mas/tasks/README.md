# Sprint 02 — kalıcı görev grafı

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
AWAITING_APPROVAL durumuna geçer. RUNNING için güvenilir çağıran açıkça
approved=True vermelidir. scout.fetch ve deliver her zaman onay ister.
Bu arayüz kimlik doğrulama, onay kaydı veya araç yetkilendirmesi sağlamaz.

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
durumlardır. Bu pakette Executor, dış çağrı veya otomatik kurtarma döngüsü yoktur.
