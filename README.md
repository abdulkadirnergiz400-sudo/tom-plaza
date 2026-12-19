# TOM Plaza — Local-first multi-agent AI orchestration

[Genel Müdürlük ile üst görev planlama](docs/GENEL_MUDURLUK.md)

[Scout teslim onayına güvenli dönüş](docs/TESLIM_KURTARMA.md)

[Scout ile herkese açık GitHub deposu inceleme ve üç ayrı terminal izni](docs/SCOUT_GOREV.md)

[Gerçek Görevler panosu ve bekleyen istekleri sürdürme](docs/GERCEK_GOREVLER.md)

[Academy görevi oluşturma ve terminalde teslim onayı](docs/ACADEMY_GOREV.md)

[Windows Kontrol Merkezi](docs/KONTROL_MERKEZI.md) · Mevcut ilk kullanım kayıtlarını görüntülemek için proje kökünde `.\tom-control.cmd` çalıştırın.

[Windows kurulumu ve ilk Türkçe rapor](docs/WINDOWS_TR.md) · Kurulumdan sonra PowerShell’de `.\tom-doctor.cmd` ve `.\tom-review.cmd` çalıştırın. Varsayılan örnek çevrimdışıdır.

**Experimental alpha | Python 3.10+ | Mock-first verification**

TOM Plaza explores capability-aware model routing, bounded fallback, output validation, consensus and benchmark feedback. The repository includes experimental departmental modules; the minimal Core candidate is separately packaged and tested.

[English overview](README.en.md) · [Core validation report](docs/CORE_VALIDATION_REPORT.md) · [CI results](https://github.com/abdulkadirnergiz400-sudo/tom-plaza/actions/runs/49146473019) · [Roadmap](docs/OSS_ROADMAP.md)

```sh
python -m pip install -r requirements.txt
python scripts/verify_oss_demo.py
python tests/test_smoke.py
```

BOBO Game Studios / Yitik Bobo (Lost Star) is an experimental game-design use case, not a released game. The standalone Core candidate excludes its game assets and departmental code. The repository is publicly visible, but the selected Core files are covered by the scoped [MIT license](LICENSE-CORE) as specified in [LICENSING.md](LICENSING.md). Other files are not covered by this grant. Production security and real-model quality are not certified.

---

# MAS — Çoklu Ajanlı, Uzmanlaşmış, Kendi Kendini Geliştiren Yerel Sistem

> **Bu bir chatbot değil.** Görev odaklı, gözlemlenebilir, hata toleranslı ve
> zamanla kendi performansını iyileştiren bir **karar boru hattıdır**:
> görev → sınıflandırma → routing → dayanıklı yürütme → karşılaştırma/karar →
> hafızaya yazma → benchmark ile geri besleme.

Python 3.10+, yalnızca `pyyaml` bağımlılığı, yerel makinede çalışır.
Demo, gerçek model gerektirmeden **deterministik mock arka uç** ile uçtan uca
koşar; gerçek modeller (`ollama`, `openai_compat`) aynı arayüzün altına takılır.

---

## 1. Çalıştırma

```bash
pip install -r requirements.txt
python main.py                 # uçtan uca demo (görevler + benchmark + rapor)
python tests/test_smoke.py     # 5 duman testi
```

Gerçek yerel model ile:

```yaml
# config.yaml
models:
  - id: qwen2.5:7b
    backend: ollama            # veya openai_compat (LM Studio / vLLM / llama.cpp)
    capabilities: [genel, kod, analiz]
    cost_in: 0.0
    cost_out: 0.0
    latency_ms: 400
```

---

## 2. Mimari

```
                        ┌──────────────────────────────────────────────┐
                        │              ORKESTRATÖR                     │
                        │  görev → profil → plan → yürüt → karar → yaz │
                        └──┬────────┬─────────┬─────────┬─────────┬────┘
                           │        │         │         │         │
              ┌────────────▼──┐ ┌───▼──────┐ ┌▼───────┐ ┌▼───────┐ ┌▼──────────┐
              │  YÖNLENDİRİCİ │ │  UZMAN   │ │ KARAR  │ │ HAFIZA │ │  HATA     │
              │  (routing)    │ │  AJANLAR │ │ MEK.   │ │ (3 kat)│ │  YÖNETİMİ │
              │  skor+softmax │ │ prompt   │ │gate/   │ │working │ │ retry +   │
              │  +yedek zincir│ │ uzmanlığı│ │ensemble│ │episodic│ │ circuit   │
              └──────┬────────┘ └────┬─────┘ │/judge  │ │lessons │ │ breaker   │
                     │               │        └┬──────┘ └┬──────┘ └────┬──────┘
              ┌──────▼───────────────▼─────────▼─────────▼─────────────▼──────┐
              │                     LLM BACKEND KATMANI                       │
              │      MockBackend │ OllamaBackend │ OpenAICompatBackend         │
              └───────────────────────────────────────────────────────────────┘
                                   ▲
              ┌────────────────────┴─────────────────────────────────────────┐
              │  BENCHMARK + GERİ BESLEME: altın küme → skor kartı → EMA →   │
              │  router kalitesi → regresyon kapısı → ders damıtımı          │
              └──────────────────────────────────────────────────────────────┘
```

### Dosya haritası

| Dosya | Sorumluluk |
|---|---|
| `mas/orchestration/orchestrator.py` | Yaşam döngüsü, eskalasyon, hakem çağrısı, iz (trace) |
| `mas/routing/router.py` | Görev sınıflandırıcı, model profili, skorlama, softmax yönlendirme |
| `mas/decision/consensus.py` | gate / ensemble / judge kararları, kümelenme, ağırlıklı oy |
| `mas/evaluation/benchmark.py` | Altın küme, checker'lar, skor kartı, EMA geri besleme, regresyon kapısı |
| `mas/memory/store.py` | Çalışan bellek + SQLite episod + ders mağazası + recall |
| `mas/resilience/errors.py` | Hata sınıflandırma, üstel geri çekilme, devre kesici |
| `mas/agents/agent.py` + `catalog.py` | Uzman ajan prompt'ları, çıktı doğrulayıcı |
| `mas/llm/backends.py` | Mock / Ollama / OpenAI-uyumlu arka uçlar |
| `mas/telemetry/metrics.py` | Çağrı kaydı, model özeti, maliyet, JSON dışa aktarım |
| `config.yaml` | Tüm ağırlıklar, eşikler, model kayıtları |

---

## 3. Model Routing

### 3.1 Görev profili (sınıflandırma)

`CapabilityClassifier` görevi anahtar kelime tabanlı, **sıfır maliyetli**
olarak etiketler: yetkinlik kümesi (`kod`, `özet`, `sınıflandırma`, `analiz`,
`yaratıcı`, `genel`), tür, zorluk (0–1) ve öncelik. Sınıflandırıcı
arayüzü sabittir; ileride yerel bir küçük sınıflandırıcı veya LLM tabanlı
bir *planner* ile değiştirilebilir — üst katman değişmez.

### 3.2 Skor formülü

Her model için bileşenler `[0,1]` aralığına normalize edilir:

```
S(m, t) = 0.40 · cap_match        # görev yetkinliklerinin karşılama oranı
        + 0.30 · quality          # benchmark EMA'sı (öğrenilen kalite)
        + 0.15 · cost_eff         # 1 / (1 + $/1k token)
        + 0.10 · latency_eff      # 1 / (1 + gecikme_saniye)
        + 0.05 · health           # devre kesici: closed=1, half_open=0.3, open=0
```

- **cap_match** yetkinlik eşleşmesini zorunlu kılar: `kod` görevinde
  `kod` yetkinliği olmayan model `0.40·0 = 0` kaybı yaşar — pratikte
  yarış dışı kalır.
- **quality** sistemin *kendi deneyiminden* gelir (bkz. §5): başlangıçta
  herkes `0.50`; benchmark sonrası güçlü modeller yükselir, zayıflar düşer.
- **cost_eff** yerel (0 $) modelleri öne çıkarır; ücretli API'ler aynı
  kalitede bile bir kademe geride kalır → *düşük maliyetli* davranış
  formülün içine gömülüdür.

### 3.3 Seçim: softmax + keşif

```
P(m) = exp(S(m)/T) / Σ exp(S(m)/T)        T = 0.35 (config)
```

- `T` küçük → neredeyse en iyi model (greedy); `T` büyük → çeşitlilik.
- %**8** olasılıkla (config: `exploration`) ilk 3 aday arasından rastgele
  bir model birincil seçilir → sistem keşfetmeyi bırakmaz, yeni/iyileşen
  modeller dışlanmaz (bandit benzeri keşif).
- Seçilen birincil + kalanlar sıralı → **yedek zincir**: bir model
  hata/ doğrulama hatası verirse sıradaki otomatik devreye girer.

### 3.4 Sağlık (health) ve devre kesici etkisi

`OPEN` durumdaki model aday listesine hiç girmez; `HALF_OPEN` %0.3 ceza
alır. Böylece arızalı model hem zaman hem maliyet kaybettirmez —
yönlendirme kararına sağlık durumu doğrudan yansır.

---

## 4. Karar Mekanizması

Tek bir modelin çıktısına körü körüne güvenilmez. `DecisionEngine`
görev profiline göre strateji seçer:

| Strateji | Ne zaman | Mekanizma |
|---|---|---|
| **gate** | normal görevler | Tek aday çağrılır; **güven ≥ 0.78** ise kabul. Altındaysa sistem kendiliğinden **eskalasyon** başlatır: zincirden ek modeller çağrılır, karar ensemble'a dönüşür. |
| **single** | `decision: single` (gecikme kritikse) | Bilinçli tek model seçimi. |
| **ensemble** | öncelik ≥ 2 veya zorluk ≥ 0.65 (veya eskalasyon) | 3 adaya kadar paralel çağrı → karşılaştırma → oy. |
| **judge** | anlaşma oranı < 0.75 | Tarafsız hakem model adayları görür, `KAZANAN: <harf>` verir; parse edilemezse ağırlıklı oya düşer. |

### Ensemble ayrıntısı

1. **Kümelenme (self-consistency):** yanıtlar normalize edilir; token
   kesişim benzerliği ≥ 0.5 ise aynı küme. "Aynı cevabı verenler" bulgu
   kümesini oluşturur.
2. **Ağırlıklı oy:** her aday için
   `w = 0.4·güven + 0.4·benchmark_kalitesi + 0.2·yönlendirme_skoru`.
   → Çoğunluk her zaman kazanmaz; *az ama güçlü ve kaliteli* blok
   kalitesiz çoğunluğu yenebilir.
3. **Anlaşma eşiği:** en büyük kümenin payı ≥ 0.75 ise karar kesindir.
   Altındaysa ve varsa **hakem** çağrılır.
4. Tüm adaylar başarısızsa hata `AllModelsFailedError` olarak yükselir
   (sessiz kötü yanıt asla üretilmez).

### Karar çıktısı denetlenebilir

Her `TaskResult` şu bilgileri taşır: strateji, güven, anlaşma oranı,
gerekçe (Türkçe), kullanılan modeller, aday listesi, maliyet, süre ve
`trace` (her adımın log'u). Karar *açıklanabilir*dir.

---

## 5. Benchmark ve Öz-Gelişim Döngüsü

```
  altın küme (6 vaka × N model, routing bypass)
        │  checker: regex / sayı / içerir / (isteğe bağlı LLM-judge)
        ▼
  skor kartı: başarı oranı, gecikme, maliyet
        │
        ├─► GERİ BESLEME:  q ← (1−α)·q + α·başarı_oranı     α = 0.40
        │       └── router'ın `quality` bileşeni bu değeri okur
        │           → zayıf model geriye, güçlü model öne çekilir
        │
        ├─► REGRESYON KAPISI: referans − yeni skor > 0.05 → uyarı
        │       (CI'da kırmızı bayrak; kalite düşüşü sessizce sızmaz)
        │
        └─► DERS DAMITIMI: başarısız vakalar → ortak hafızaya "ders"
                └── tekrar eden derslerin `support` sayacı artar
```

- **Checker türleri:** `number` (matematik), `regex` (etiket,
  `\bolumlu\b` ile `olumsuz`'dan ayrılır), `contains` (bilgi sadakati:
  özet `%32` ve `Avrupa` içermeli), `exact`, ve gerçek kullanımda
  `llm_judge` (rubrikli).
- **Ölçülen şey modelin *ham uzmanlığıdır*** — routing devre dışı
  bırakılır, böylece yönlendirme yanlılığı ölçümü bozmaz.
- Demo çıktısında görüleceği üzere: `local-tiny` 2/6 → kalite `0.43`,
  `local-14b` 5/6 → `0.63`; bir sonraki görevde yönlendirme sırası
  değişir. **Sistem kendi performansını zamanla geliştirir.**

---

## 6. Ortak Hafıza (Shared Memory)

Üç katman, tek arayüz (`SharedMemory`):

| Katman | İçerik | Rol |
|---|---|---|
| **Working** | son görev/yanıt çiftleri, 2400 karakter bütçeli kaydırıcı pencere | modele kısa vadeli bağlam |
| **Episodic** | SQLite: görev, tür, strateji, modeller, anlaşma, maliyet, hata, yanıt | "daha önce benzer görev neyle çözüldü?" |
| **Lessons** | damıtılmış dersler + `support` sayacı | kalıcı öğrenme; tekrar eden hata kalınlaşır |

**Recall:** sorgu ile ders/episod arasındaki *containment* benzerliği
(kelime kesişimi / daha kısa küme) — sıfır bağımlılık, ücretsiz, yerel.
Recall çıktısı doğrudan prompt'a `BAĞLAM` bloğu olarak enjekte edilir:
model, geçmiş hataları ve başarılı çözümleri görür.

Karar anlaşmazlığı (< 0.75) veya benchmark başarısızlığı otomatik olarak
ders üretir → **hata → ders → gelecekteki görevde bağlam → daha iyi karar**
döngüsü kapandır.

---

## 7. Hata Yönetimi

### 7.1 Hata sınıflandırması

| Sınıf | Örnek | Davranış |
|---|---|---|
| `TransientError` | timeout, 429, 502/503, bağlantı koptu | üstel geri çekilme ile yeniden dene |
| `OutputError` | boş çıktı, etiket yok, kod bloğu yok | yeniden üret; yetmezse yedek zincir |
| `CapabilityError` | model görevi reddetti | zincire geç, tekrar deneme |
| `PermanentError` | model yok (404), istek hatalı (400) | zincire geç |
| `CircuitOpenError` | devre kesici OPEN | o modeli çağırma, sıradaki |
| `AllModelsFailedError` | tüm zincir tükendi | yükselt → (gerekirse) görev reddi |

Ham istisnalar (`urllib`, socket, bilinmeyen) `classify()` ile bu sınıflara
eşlenir — backend katmanı değişse de üst mantık aynı kalır.

### 7.2 Yeniden deneme

`RetryPolicy`: en fazla 3 deneme, üstel geri çekilme (`0.15s → 0.3s → …`,
maks 1.5s) + %30 jitter. Yalnızca `retryable` hatalar yinelenir; kalıcı
hatalar anında zincire devredilir — zaman kaybı yok.

### 7.3 Devre kesici (model başına)

```
 CLOSED ──(eşik üst üste 3 başarısızlık)──► OPEN
    ▲                                        │
    │                                 20 sn sonra
    │                                        ▼
    └──(başarılı HALF_OPEN denemesi)── HALF_OPEN (1 deneme hakkı)
```

Arızalı model çağrılmayı bırakır; sınırlı denemeyle iyileşip kapandığını
kanıtlarsa geri döner. Demo'da `local-broken` (fail_rate=1.0) bu döngüyü
canlı gösterir: ilk çağrısında 3 deneme başarısız → `OPEN` → sonraki
görevlerde yönlendirme listesinden düşer.

### 7.4 Çıktı doğrulayıcı

Model yanıtı görev tipine göre şartlara uymazsa (`OutputValidator`:
sayısal sonuç var mı, `def ` bloğu var mı, duygu etiketi var mı) `OutputError`
fırlatılır → aynı model yeniden dener, olmazsa yedek zincir devreye girer.
**Koşulsuz güven yok; her yanıt doğrulanır.**

---

## 8. Telemetri ve Maliyet

Her çağrı; gecikme, giriş/çıktı token, `$` maliyet, deneme sayısı ve hata
türü ile kaydedilir (`MetricsLedger`). `report()` çıktısı:

- devre kesici durumları,
- benchmark öncesi/sonrası kalite farkı (`+0.13`, `−0.07` …),
- model bazlı çağrı/hata oranı ve toplam maliyet → `data/metrics.json`.

Ücretli model yalnızca gerçekten kullanıldığında faturalanır; routing'de
`cost` bileşeni, benchmark'ta `avg_cost` kolonu maliyeti görünür kılar.

---

## 9. Ölçeklenebilirlik Yol Haritası

Mevcut sürüm tek süreçte, sıfır altyapı ile çalışır. Büyüme yolu:

1. **Daha fazla model/backend:** `LLMBackend` alt sınıflandırması yeterli
   (ör. `transformers` yerel yükleme, `llama-cpp-python`).
2. **Paralel yürütme:** `fetch()` çağrıları `asyncio` veya
   `ThreadPoolExecutor` ile eşzamanlaştırılabilir; arayüz (`_call`)
   değişmez.
3. **Dağıtık kuyruk:** orkestratör fonksiyonu olduğu gibi bir
   Celery/RQ görevine sarılabilir; hafıza katmanı PostgreSQL'e taşınabilir
   (`SharedMemory` metot imzaları korunur).
4. **Gerçek semantik recall:** token kesişimi yerine yerel embedding
   (`sentence-transformers`) — `recall()` imzası aynı kalır.
5. **A/B ve bandit:** `exploration` oranı ve softmax `T` zamanla
   azaltılabilir; ödül = başarı − λ·maliyet ile Thompson Sampling'e
   geçilebilir.
6. **CI entegrasyonu:** `python main.py --benchmark-only` + regresyon
   kapısı çıkış kodu → kalite düşüşünde pipeline kırmızı.

## 10. Düşük Maliyet Tasarımının Özeti

- Yerel modeller `cost=0` → routing formülü yerel tercihini ödüllendirir.
- Önce **ucuz+ yetkin** model, güven tutmazsa pahalı model (kademe usulü).
- Ensemble yalnızca zor/kritik görevlerde; normal görevler 1 çağrı.
- Sınıflandırma/ölçme katmanları LLM'siz (anahtar kelime, regex, EMA).
- Hata ve deneme sınırları zaman/maliyet patlamasını engeller.

---

*Sürüm 1.0 · `python main.py` ile deneyin; her görevin izini (trace)
ekranda adım adım görebilirsiniz.*

## TOM PLAZA — Scout Alpha
`tom_scout.Scout` discovers public GitHub repositories and Hugging Face models with explicit network approval. SQLite registry isolates projects, deduplicates candidates and flags changed metadata. All security, hardware, cost and license checks remain unknown; no installation or execution. Skill manifests, authenticated GitHub, scheduler, notifications and Forge integration are pending. Tests use simulated responses.

## Forge Alpha
Local static review only: file hashes, skill/dependency/license inventory, heuristic flags. No execution or installation. Asia radar uses 5/3/2 search allocation; query language does not establish origin. Explicit network approval required; ten GitHub calls per batch. No live tests.

### TOM Plaza Memory Alpha
`tom_memory.Archive` adds six project-scoped archive categories, SQLite WAL/FTS5, provenance, version, deduplication, expiry and owner review. Pending records are excluded from normal retrieval. This is a local library, not an authenticated service: the controller must enforce caller identity and project access. Existing runtime and memory are unchanged; no automatic ingestion, semantic embeddings or media copying yet. No network required.

## Operations Alpha
Local scheduling, owner-ID command parser, approval inbox and alert ledger. No Telegram transport, background worker, or automatic execution yet. Departments include Capital and BOBO. Missed recurring ticks coalesce into one pending task.

## Scout 2.0 Alpha
`tom_radar.Radar(path).scan(department, approved=True)` performs up to ten public GitHub searches per department. `Radar.report(result)` renders Turkish output. Search allocation 5 China / 3 other Asia / 2 global is a query heuristic, not verified provenance. Star deltas require observed samples within three hours of each target; missing data is never estimated. Only rediscovered repositories are sampled; revision changes are push timestamps, not verified releases. No automatic installation, scheduling, or account connection. Tests use fixtures, not live internet.

### Social Intelligence Alpha
Local video intake via FFprobe, SHA-256 archive, operator-supplied scene notes and rights-gated draft briefs. No live platform API, automated vision, trend discovery or publishing. Rights declarations are not independently verified.

## TOM Vision Alpha
`tom_vision.inspect(social, project, ident, output)` extracts up to 12 JPEG samples and approximate visual-change candidates from a verified local reference. FFmpeg required; no semantic model or transcription yet. One-second sampling may miss short cuts; motion can cause false positives. Output is technical evidence only, not a production approval.

## Vision 2.0
Optional local Qwen2-VL and faster-whisper adapters. No model weights bundled; no automatic downloads. CPU vision baseline, hardware and license review pending. Semantic outputs are unverified. Director handoff requires existing rights-gated brief.

### Director Alpha
Versioned fictional adult character profiles and operator-supplied storyboard/prompt assembly. Reuses Vision reference and rights gate. No automatic script generation, visual consistency verification or publishing.

## Studio Alpha
`tom_studio.render_preview` renders approved storyboard still images to a silent 540x960 MP4 using local FFmpeg. Plan hash checks integrity, not authenticity or rights. No generative model, audio, or publishing. Tests: 85 passed; preview test uses Pillow and FFmpeg.

## TOM Digital Alpha
Offline CSV habit tracker generator, separate listing draft and configurable unit economics. No live Etsy data, publishing or verified demand. Run tests with unittest discovery.

## Commerce Alpha
Offline supplier quote registry, project isolation and expected unit economics. All monetary inputs must use one currency; return loss must include all unrecovered costs. No live sourcing, purchasing or marketplace integration.

## Academy Alpha
Local TXT, text PDF and EPUB ingestion, scoped FTS5 retrieval with source locations, deduplication and deletion. Owner approval is a controller flag, not authentication. No model training, OCR or automatic strategy extraction. Limits: 20 MiB input, 500 PDF pages, 5 million extracted characters. PDF parser is not sandboxed; use trusted files only. PDF test requires reportlab.

## Capital Alpha
Offline CSV date,close import and long-only moving-average simulation with next-day close execution, fees and drawdown stop. No Bloomberg connection, broker, live data, slippage or tax model. Final holdings marked to market.

## BOBO Game Studios Alpha
`tom_bobo.GameArchive`: yerel SQLite tasarım arşivi, sürüm geçmişi, tekrar önleme ve eski tasarım görüntüleme. seed() son hikâye kararlarını kaydeder. Oyun motoru, görsel üretim ve kod çalıştırma yoktur.

## CEO Alpha
Local CEO controller: Turkish keyword routing suggestions, explicit department selection, atomic pending assignments, owner-ID checks, approved project archive lookup and Öğrenici Ede brand seed. No autonomous execution, real authentication or live model integration. 118 unittest tests passed.

## Nexus Alpha
Local staff registry and approved single-job execution for trusted built-in handlers. No live models, MCP, automatic installation, GPU monitoring or crash recovery. A persistent lock blocks further work after interruption; manual investigation required.

## Plaza desktop alpha
PLAZA_BASLAT.bat Windows launcher; local Tkinter interface, task routing and approval, Academy upload/search, staff and resource views. No live AI, automatic execution or account connections. Data in ~/.tom_plaza.

### Activation Alpha
Görevler ekranında onaylı görevi seçip çalıştırın. Scout yalnızca GitHub public araması yapar; diğer departmanlar FreeLLMAPI loopback üzerinden tek model çağrısıyla doğrulanmamış metin taslağı üretir. Ağ aktarımı için ayrı onay gerekir; kitap alıntıları varsayılan olarak gönderilmez. Anahtar saklanmaz. Sonuçlar görev ekranında açılır. Model sağlayıcısının ücretsizliği ve gerçek bağlantı doğrulanmamıştır. Canlı testler yerine sahte adaptörlerle entegrasyon testi yapılmıştır. Otomatik yayın, alım satım, dosya üretimi veya model kaynaklı araç çalıştırma yoktur.

## Autonomy Alpha
`tom_autonomy.Autonomy` stores owner-approved plans of 1–3 sequential Activation tasks, records draft outputs, and stops on failure. Explicit network consent required. Plans are supplied by trusted application code, not generated automatically. No dependency context transfer, semantic quality validation, automatic recovery, daemon or UI integration yet. `tick` queues due schedules only.

## Sentinel Alpha
Telegram Bot API polling adapter, private owner-only commands, persistent update cursor and scheduler tick. Remote approval changes ledger state only; no network execution permission. `python tom_sentinel.py` is a developer-only standalone runner with a separate database, not integrated with the desktop UI. No live Telegram test, automatic alerts, file delivery or daily digest yet. Bot token stays in process memory. Replies are best effort and may be lost after cursor commit. Run only one polling instance per bot.
