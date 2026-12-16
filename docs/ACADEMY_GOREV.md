# TOM PLAZA • İlk Academy görevi

Windows'ta [kurulumu](WINDOWS_TR.md) tamamlayın. Proje kökünde kendi hesabınızla çalışın. Yalnız güvendiğiniz yerel uygulama kopyasını kullanın. Başka kullanıcıların yazabildiği dizinler desteklenmez.

## Örnek

PowerShell'de boş bir örnek klasörü hazırlamak için aşağıdaki komutları kullanın. Klasör zaten varsa içeriğini kontrol edin. Komut mevcut dosyanın üzerine yazmaz.

```powershell
New-Item -ItemType Directory -Path ".tom-review\inbox\İlk Proje" -Force
New-Item -ItemType File -Path ".tom-review\inbox\İlk Proje\ornek.md" -Value "Lisans: MIT"
.\tom-control.cmd
```

1. **Yeni Görev** ekranında proje adı olarak `İlk Proje` yazın. Yalnız mevcut klasörün adını girin. En fazla 48 karakter, Türkçe veya İngilizce harfler, rakamlar, iç boşluk, tire ve alt çizgi kullanılabilir. Harf veya rakamla başlayın. Demo ayrıdır.
2. Amaç alanına “Lisans beyanlarını incele” yazın. Metin en fazla 1500 karakter ve 4096 UTF-8 bayt olmalıdır. Amaç yerel SQLite kaydında açık metin saklanır. Parola veya anahtar eklemeyin. Amaç standart Academy incelemesini tanımlar, komut olarak çalışmaz ve raporu özelleştirmez.
3. **Görev Oluştur** ile kaydedin. İlk aşama beklemede görünür. Aynı proje, amaç ve belge kümesini tekrar kaydetmek aynı isteği bulur. Değişiklikte yeniden kaydedin.
4. **İncelemeyi başlat** ayrı Windows konsolu açar. Proje, istek kimliği ve belge özetini kontrol edin. Terminalde APPROVE veya REJECT yazıp boşluk ve gösterilen tek kullanımlık kodu ekleyin. Pencereyi kapatmak onay vermez. Kontrol merkezini kapatmak açık terminali sonlandırmaz.
5. **Yeni Görev** ekranında **Yenile** ile son 10 isteği okuyun. Tekrar açtığınızda proje adını yeniden girin. Onaylı ve doğrulanmış teslimin göreli klasörü `.tom-review` altındadır. `rapor.md` ve `manifest.json` dosyalarını orada bulabilirsiniz. Özel içerik için önizleme kapalıdır. Reddedilen istek kendiliğinden tekrar çalışmaz.

## Sınırlar

Yalnız inceleme yetkiniz olan UTF-8 TXT/MD belgelerini kullanın. En çok 32 dosya, dosya başına 64 KiB ve toplam 256 KiB kabul edilir. Dizin bağlantıları ve desteklenmeyen dosyalar engellenir. Eşzamanlı yazım veya doğrulama hatasında görünüm kapanabilir. Terminal işi bittikten sonra tekrar yenileyin. Önceki altı ekran Sprint 08 demosunu salt okunur göstermeye devam eder.

## Teknik sözleşme

Mevcut Academy çalışma alanı `.tom-review/data/tom_core.db` tek görev kaynağıdır. TaskGraph ve ArtifactStore bu dosyayı ilk kullanımda kendi standart şemalarıyla açar. Ek kuyruk veya tablo yoktur. Demo dizini `.tom-review/first-use` bu akışın dışındadır.

`academy.review` ilk katalog aşamasıdır. Proje anahtarı OS hesabı ve klasör adının hash'inden, sürüm ise `academy-gui-v1` ve kanonik proje, amaç, katalog SHA-256 parametrelerinin hash'inden oluşur. TaskGraph kimliği bütün bu alanlara bağlıdır. Katalog ham dosya ve normalize metin hash'lerini içerir. Terminal aynı kapsamı ve girdileri tekrar doğrular. Katalog adımının bitmesi teslim anlamına gelmez. Teslim kaydı, terminal kararı, beş üretim kaydı, kaynak özeti ve teslim dosyaları doğrulanınca yollar gösterilir.
