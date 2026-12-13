# Sprint 01 — Rev. A uyumluluk notları

Karşılaştırma tabanı `04dbbd2`. İlk çalıştırmada 142 unittest testi geçti.

## Kaynak doğrulaması

- V1. Unified Core Rev.1 ilk commit'in adıdır. Tek bir çekirdek dosyası yok. MAS çekirdeği `mas/` altında.
- V2. `mas/orchestration/orchestrator.py` içinde Orchestrator.handle(task, priority=1) sıcaklık almıyor. Satır 227'de model.backend.complete(model.id, messages) çağrılıyor. `mas/llm/backends.py` içindeki LLMBackend.complete(model_id, messages, *, temperature=0.2, max_tokens=512) bu ayarı destekliyor.
- V3. İçe aktarılabilen sınıflar Scout.discover(query, project='default', approved=False, sources=('github','huggingface')), Forge.review(directory, project='default'), Academy.ingest(path, project, department, *, approved=False) ve Academy.search(project, department, query).
- V4. Git'te SQLite dosyası yok. Kodda dokuz sabit dosya adı var. Çalışma zamanında yollar değişebilir. episodes.db ve live_episodes.db için episodes ve lessons, academy.db için books, archive.db için archive, bobo.db için revisions, commerce.db için offers, scout.db için skills kullanılıyor. operations.db ve ops.db adları operasyon kodunda geçiyor. Sentinel, Operations bağlantısında telegram_cursor oluşturuyor. Diğer tablolar jobs, missions, mission_steps, nexus_lock, nexus_runs, nexus_staff, alerts, inbox, schedules, characters, forge_reviews, radar_samples, evidence ve social_refs. Yeni tablo adları çakışmıyor.
- V5. mas/resilience/errors.py içinde MASError, TransientError, OutputError, CapabilityError, PermanentError, CircuitOpenError ve AllModelsFailedError mevcut.
- V6. Python 3.12.10, unittest. requirements.txt yalnızca pyyaml>=6.0 ve pypdf>=5,<6 içeriyor. Tam testler için ayrıca Pillow, ReportLab ve FFmpeg kullandık. Pytest gerekmedi.
- V7. mas/memory/store.py hâlâ check_same_thread=False kullanıyor. Yeni depoda yazma kilidi altında işlem başına bağlantı açılıyor. Okumalar ayrı bağlantılar kullanıyor.

## Artifact Store sözleşmesi

Varsayılan yazma sınırı 256 MiB (max_artifact_bytes), read() sınırı 8 MiB (max_read_bytes).
Her ikisi pozitif tam sayı olarak bayt cinsinden ayarlanır. Sınır aşımında SizeLimitError oluşur.
Metin boyutu satır sonları normalleştirilip UTF-8 kodlandıktan sonra ölçülür.
Büyük girdiler için ikili akış, büyük çıktılar için open_verified_bytes ile parçalı okuma kullanın.

Depo yolu, SQLite yan dosyaları ve içerik yollarındaki sembolik bağlantılar ve Windows
reparse noktaları reddedilir. Yol denetimi ile dosya işlemi arasında başka bir süreç
dizini değiştirebilir. Depo ve üst dizinleri yalnız güvenilir kullanıcıların yazabileceği
bir konumda tutun. Bu kontroller işletim sistemi erişim izinlerinin yerini tutmaz.

ArtifactStore(root) için güvenilir yerel bir çalışma dizini seçin. data/tom_core.db ve artifacts/ bu kökün altında oluşur. Her üretim yeni bir id alır. content_hash yalnızca baytları adresler. inputs üretim kimliklerini tutar. Metin için str, ham içerik için bytes veya açık ikili akış verin. Büyük dosyalarda open_verified_bytes kullanın.

write_atomic her kaydı DRAFT oluşturur. read yalnız VERIFIED içerik döndürür. Güvenilir doğrulayıcı read(id, for_validation=True) ile taslağı okuyup decide ile tek yönlü karar verir. Bu bayrak ve dosya yolu süreç içi yetki sınırı sağlamaz. Güvenilmeyen veriye depo nesnesi, dosya erişimi veya karar yetkisi verilmemelidir. Metadata içine sır yazmayın.

Başlangıçta recover yazıcı kilidi altında geçici dosyaları temizler, sahipsiz veya bozuk içeriği karantinaya taşır ve eksikleri recovery raporunda bildirir. Eksik içeriğin geçmişi korunur. Güvenilir yedekten aynı baytları tekrar yazmak eski kayıtları da erişilebilir kılar. Elle geri yüklemeden sonra recover çağırın. Açılış maliyeti toplam içerik boyutuyla artar.

## Sonraki sprint için zorunlu kararlar

Bu bölüm tasarımdır. Task Graph, çalıştırıcı, araç politikası ve model çağrıları bu PR'a dahil değildir.

1. Çalıştırmadan önce görev parametrelerinin kanonik JSON'unu kalıcı tutun. Sırlar için yalnız güvenli referans saklayın. Görev kimliğine proje, uygulama sürümü, tür, parametreler, sıralı girdiler ve bağımlılık kimliklerini katın.
2. Görev durumunu ve üretim kaydını aynı SQLite işlemiyle tamamlamak için yazma işlemini ortak bağlantıya taşıyın. Doğrulama düğümü DRAFT okuyabilir. Diğer tüketiciler VERIFIED gerektirir.
3. Dış çağrıdan önce kalıcı çağrı kimliği ve niyet kaydı yazın. Kesinti sonrası sonuç belirsizse otomatik tekrar yapmayın. Sağlayıcı kaydı veya insan onayıyla uzlaştırın.
4. Dış metin ve model yanıtı yalnız veridir. Araç erişimini model dışında varsayılan reddetme, izin listesi, şema ve kapsam denetimiyle sınırlayın. Metinsel etiket karar veremez.
5. Temperature=0 birebir tekrar garantisi vermez. Model, sürüm, backend, quantization ve prompt hash bilgilerini kaydedin. Gerçek model sonuçlarını yapısal olarak değerlendirin.
