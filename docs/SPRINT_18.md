# Product Engine 2.0 • Windows kabul rehberi

## Plan ve üretim

1. Sprint 18 dalında proje kökünden `.\tom-control.cmd` çalıştırın. Sprint 17 ortamı kullanılabilir. Yeni bağımlılık yoktur.
2. Genel Müdürlük → Kayıtlı planlar → Dijital Ürünler ile eski bütçeyi seçin. student-budget-v1, Kıyı 1, aynı ürün kimliği ve dışa aktarım kayıtları görünmelidir.
3. Yeni plan → Dijital Ürünler seçin. Örneğin **Tasarruf 18** yazın. Aile **Finans**, tür **Tasarruf hedefi takipçisi**, tema **Modern** olsun. Kategori ve kitle katalogdan gelir. Serbest fikir seçeneği önceki taslak akışına döner.
4. Fikirleri göster → Planı kaydet → Çalıştır → Ürün oluştur. Kalite sonuçlarını, sayfa adlarını, temayı ve iki dosyanın SHA-256 bilgilerini inceleyin.
5. Excel dışa aktar ve PDF dışa aktar düğmelerini ayrı kullanın. Hedef ve özeti doğruladıktan sonra yalnızca istiyorsanız terminalde APPROVE, bir boşluk ve o an gösterilen kodu girin. Sonuç mesajını bekleyin. Enter ile kapatıp Yenile seçin. Dosyalar `.tom-review\exports\<ürün kimliği>` altındadır. Onay kodlarını paylaşmayın. Var olan hedefin üzerine yazılmaz. Testleri kopyalarda yapın.
6. Diğer aile ve temalarla farklı plan adlarında tekrarlayın. Uygulamayı yeniden açıp geçmişi, önceki kayıtları ve düğme durumlarını kontrol edin. Önceden verilmiş karar, bozuk kanıt veya belirsiz teslim varsa elle müdahale etmeyin.

## Hesap örnekleri

| Ürün | Giriş | Beklenen |
|---|---|---|
| Bütçe | Gelirler D6 5000, Giderler D6 5200 | Kalan −200 TL, açık uyarısı |
| Tasarruf | B6 5000, C6 1250, D6 800 | 3750 TL, 5 ay, %25 |
| Sınav | B6 ve B7 iki konu, D6 Tamamlandı, C6 28.02.2024, E6 1 | 29.02.2024 ve %50 |
| Alışkanlık | B4 01.02.2024, C6, C7, C34, C35, C36 Evet | 3/29, yaklaşık %10,3 |

Alışkanlıkta bir çalışma kitabı bir ay ve bir alışkanlık içindir. Haftalar 1–7, 8–14, 15–21, 22–28 ve kalan günlerdir. Excel'de ay dışındaki işaretler yok sayılır. PDF üzerinde ilgili günleri çizerek kapatın. Bütçe PDF'si beş, diğerleri üç A4 sayfadır. Başlıkları, Türkçe karakterleri ve yazma alanlarını baskı önizlemesinde kontrol edin.

## Tekrar üretilebilir kontrol

LibreOffice kuruluysa PowerShell'de proje kökünden `.\.venv\Scripts\python.exe -m unittest discover -s tests -p calc_acceptance.py` çalıştırın. Geçici profil ile on iki kitap yeniden hesaplanır. Gerçek kullanıcı dosyaları okunmaz. Bu test normal CI sayısına dahil değildir.

Üreticiler statik Python kayıtlarından seçilir. Yeni sürümler için ayrı şema kimliği kullanın ve eski tanımları değiştirmeyin. Tema ve tür seçimi yeni planın parçasıdır. Kayıtlı bir planın temasını yerinde değiştirmek desteklenmez. Yeni bir plan adı kullanın. Yeni ürün eklerken katalog, sabit tablo ve PDF düzenleri ile bağımsız hesaplama örneklerini kaydedin. Harici eklenti, ağ servisi veya model gerekmez.
