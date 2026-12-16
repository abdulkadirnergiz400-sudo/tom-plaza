# Taslak RFC • Gelecekte arayüzden onay

Bu öneri etkin değildir. Sprint 10'da yalnız ApprovalGate'in etkileşimli terminali karar alır. GUI aynı Windows masaüstündeki yerel kullanıcıya yöneliktir.

## Tehditler

Sahte istemci, değiştirilmiş görev amacı, belge değişimi, tekrar gönderilen karar, başka Windows hesabı, süresi geçmiş görev sahipliği ve karar anında süreç çökmesi ele alınmalıdır. Aynı hesaptaki zararlı yazılım veya değiştirilmiş uygulama ikilisine karşı tam koruma varsayılmaz.

## Önerilen protokol

1. Güvenilir yürütücü OS oturum kimliğini ve erişim belirtecini kendisi doğrular. İstemcinin bildirdiği kullanıcı adı yeterli değildir. Yerel iletişim kanalını aynı SID ve oturumla sınırlar.
2. Yürütücü tek kullanımlık rastgele nonce üretir. Kullanıcı, proje, sürüm, görev, işlem türü, amaç özeti, belge kümesi, rapor özeti, hedef, deneme numarası, sahiplik kaydı ve kısa süreli geçerlilik tek karara bağlanır.
3. Güvenilir onay yüzeyi ilgili isteği gösterir. Belge içeriği düğme veya yetki oluşturamaz. Açık kabul veya ret gereklidir.
4. Yürütücü aynı işlem içinde OS kimliğini, sahipliği, özeti, süreyi ve kullanılmamış nonce değerini denetler. Çift yanıt, iptal, yarış, kapsam değişimi veya kayıp sahiplikte kararı reddeder. Denetim kaydına ham amaç ve nonce yazılmaz.
5. Kesinti sonrası belirsiz dış etki otomatik tekrarlanmaz. Yeni denemede yeni kullanıcı onayı gerekir.

Etkinleştirmeden önce sahte istemci, oturum değişimi, paralel karar, tekrar oynatma, zaman aşımı ve gerçek süreç sonlandırma testleri ile ayrı teknik inceleme gereklidir.
