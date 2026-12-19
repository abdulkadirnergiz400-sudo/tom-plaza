# Scout teslim onayına dönüş

Terminal son teslim sorusunda kapandıysa aynı isteği açın. Yeni bir Scout görevi oluşturmayın. Bu işlem GitHub'a bağlanmaz, Forge taramasını veya tamamlanan diğer aşamaları çalıştırmaz. Yalnızca kayıtlı raporun yerel teslimi için yeni onay ister.

## Windows üzerinde deneme

Kontrol merkezini kapatın. Görevin oluşturulduğu çalışma kopyasında PowerShell açın. Aşağıdaki Git komutları inceleme dalını indirir ve GitHub bağlantısı gerektirir. Yerel değişiklik varsa önce koruyun. Bir komut hata verirse durun.

```powershell
git status --short
git fetch origin
git switch sprint-12-1-delivery-recovery
git pull --ff-only
.\tom-control.cmd
```

1. **Gerçek Görevler** ekranında Bölüm filtresinden **Scout** seçin. İstek kimliğini kontrol edin.
2. İlk altı adım başarılı ve son adım onay bekliyorsa **Teslim onayına dön** düğmesini kullanın. Düğme onay vermez. Ayrı terminal açılır.
3. İstek, kullanıcı, sabitlenmiş commit, rapor özeti ve hedef dizini kendi kayıtlarınızla karşılaştırın. Yalnızca kabul ediyorsanız terminalde gösterilen yeni kodu kullanarak `APPROVE <yeni-kod>` yazın. Köşeli parantezleri yazmayın. Önceki kodu kullanmayın.
4. Bilinçli ret için `REJECT <yeni-kod>` yazın. Ret kesindir. Terminali kapatmak veya hatalı giriş yapmak onay vermez.
5. İşlem bitince **Yenile** ile teslim durumunu kontrol edin. Doğrulanmış teslimde rapor ve manifest özetlerini kontrol edin. Aynı istek tekrar teslim edilemez.

## Düğme kapalıysa

Doğru çalışma kopyası ve kullanıcıyla açtığınızı kontrol edin. Başka bir yürütücü çalışıyorsa bitmesini bekleyip yenileyin. Demo, Academy, ağ onayı bekleyen veya reddedilmiş görevler kapsam dışıdır.

Sistem kayıtlı izinleri, görev zincirini, dosyaları ve teslim kanıtlarını yeniden doğrular. Eksik veya değişmiş kanıt, önceki karar, belirsiz dış işlem, kilit ya da mevcut hedef dizini teslimi engelleyebilir. Onay sırasında durum değişirse işlem durabilir. Otomatik düzeltme garantisi yoktur. Veritabanını, kilit dosyalarını veya teslim klasörünü elle değiştirmeyin. İstek kimliğini ve hata mesajını kaydedip teknik inceleme isteyin. Onay kodunu paylaşmayın.
