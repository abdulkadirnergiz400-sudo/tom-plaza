# Dijital Ürünler 1.0

Genel Müdürlük içinde çalışan bu şablon, tek bir kişi için tahmini iş günü aralıkları dahil üç ürün önerisini yerel kurallarla hazırlar. Hedef kitle ve kategori kullanıcı girdisidir. Öneriler, riskler ve süreler varsayımdır. Bütçe ve eğitim için özel örnekler, diğer kategoriler için genel alıştırmalar kullanılır. Pazar verisi veya gelir tahmini üretilmez.

## Windows kabul testi

1. Sprint 16 dalındaki proje kökünde PowerShell ile `.\tom-control.cmd` çalıştırın. İnternet bağlantısı gerekmez.
2. **Genel Müdürlük → Yeni plan → Şablon → Dijital Ürünler** seçin. Üst görev adı olarak **Ürün Deneme 16**, kategori olarak **Bütçe yönetimi**, hedef kitle olarak **Üniversite öğrencileri** girin. Daha önce kullanılmışsa yeni bir görev adı seçin.
3. **Fikirleri göster** seçeneğine basın. Alttaki metni kaydırın. Üç önerinin her birinde problem, kitle, zorluk, süre, farklılaşma ve rekabet riskini kontrol edin. Bu aşamada görev kaydedilmez.
4. **Seçilen fikir** listesinden **Karar tablosu** seçin. Önizleme başlığında seçiminiz görününce **Planı kaydet** düğmesine basın. Görev **Bekliyor** durumunda kalmalıdır.
5. Satırı seçin ve **Çalıştır** düğmesine bir kez basın. İki yerel aşama tamamlanmalı. Taslakta hedef kullanıcı, iki harcama planının karşılaştırılması, özellikler, MVP ve üretim kontrol listesi görünmelidir. Ağ veya teslim terminali açılmamalıdır.
6. Uygulamayı kapatıp yeniden açın. **Gerçek Görevler → Bölüm → Dijital Ürünler** altında görevi seçin. Aynı taslak görünmeli, teslim sayısı artmamalı ve terminal düğmeleri kapalı kalmalıdır.
7. **Genel Müdürlük → Kayıtlı planlar** altında tamamlanan görevin çalıştırma düğmesi kapalı olmalıdır. Başka adla ikinci bir plan kaydedin. Çalıştırmadan iptal edin. İlk taslağın ve önceki Academy ve Scout kayıtlarının değişmediğini kontrol edin.

## Kayıt ve yetki

Plan adı, işletim sistemi kullanıcısı, kategori, hedef kitle ve seçilen fikir görev kapsamını belirler. TaskExecutor yalnızca yerel ve yan etkisiz taslak üretimi ile doğrulamayı yürütür. ArtifactStore içindeki taslak ve doğrulama kanıtları yeniden okunur. Bütünlük doğrulaması pazar doğrulaması anlamına gelmez.

Bu sürümde dışa aktarım, yayın, satış, yapay zekâ çağrısı veya hesap bağlantısı yoktur. ApprovalGate değiştirilmemiştir. Bu akış için izin gerektiren bir dış işlem tanımlanmamıştır. Eksik ya da bozuk kanıtta içerik gizlenir. Planları ve çıktıları elle değiştirmeyin.
