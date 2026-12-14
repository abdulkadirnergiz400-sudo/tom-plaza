# TOM PLAZA • Windows’ta ilk rapor

Python 3.10 veya üzeri gerekir. Önerilen sürüm 3.12. Güvenilir proje kopyasını yazılabilir, kısa bir yerel klasörde açın. PowerShell’i `requirements.txt` dosyasının olduğu kökte başlatın. Yönetici izni gerekmez.

## 1. Bir kez kurun

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Yalnız ikinci komut paket indirmek için internet kullanabilir. Sanal ortamı etkinleştirmeniz gerekmez. Python başlatıcısı yoksa kurulu Python 3.12 ile ilk satırda `py -3.12` yerine `python` kullanın.

## 2. Kontrol edin ve deneyin

```powershell
.\tom-doctor.cmd
.\tom-review.cmd
```

Doktor Python, sanal ortam, paketler, proje kökü, boş alan ve geçici SQLite yazımını denetler. Mevcut veritabanını açmaz. Kurulum yapmaz. FFmpeg ve TTS kapsam dışıdır.

İkinci komut tek başına da çalışır. İki sentetik belgeyi `.tom-review/first-use/inbox/demo` altında hazırlar. Bu dizine özel dosya eklemeyin. GitHub veya model çağrısı yapılmaz. Terminalde **APPROVE** yazıp boşluk bırakın, ekrandaki sekiz karakterli kodu ekleyin ve Enter’a basın. Reddetmek için aynı kodla **REJECT** kullanın. Ret kararı kaydedilir. Yeniden sıfırdan denemek için temiz proje kopyası kullanın.

Başarıda gösterilen göreli yollardan **rapor.md** ve **manifest.json** dosyalarını açın. Raporda iki belge, satır kaynakları ve kişisel veri riski görünür. Aynı girdilerle tekrar çalıştırmak önceki teslimi kullanır. Örnek [rapor](sprint08/rapor.md) ve [manifest](sprint08/manifest.json) otomatik test onayıyla üretildi.

## 3. İsteğe bağlı yerel model kontrolü

Aşağıdaki komutlar birbirinden bağımsızdır. İlki yalnızca yerel servis listesini okur. İkincisi için önceden kurulu ve izinli bir model gerekir.

```powershell
.\.venv\Scripts\python.exe -E -s -B -X utf8 -m mas.tasks.doctor --check-ollama
.\.venv\Scripts\python.exe -E -s -B -X utf8 -m mas.tasks.doctor --smoke-ollama qwen2.5:0.5b
```

Yalnız güvendiğiniz yerel Ollama servisiyle kullanın. **ONAY** yazınca 127.0.0.1 üzerinden sabit seçeneklerle tek deneme yapılır. Model indirilmez. Yalnız doğrulanan yanıt başarı sayılır. 4 GB VRAM ve 16 GB RAM bulunan sistemde de boş bellek ve yükleme süresi sonucu etkileyebilir. Bellek yetersizse çevrimdışı örnekle devam edin.

**Sorun giderme** — En az 32 MiB boş alan, yazma izni, bağlantısız bir klasör ve etkileşimli terminal kullanın. Sanal ortam veya paket hatasında ilk adımı kontrol edin. Çıktıları paylaşırken kişisel yolları ve özel belgeleri eklemeyin.
