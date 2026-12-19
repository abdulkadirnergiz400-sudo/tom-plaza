# Genel Müdürlük — Sprint 13 geliştirme durumu

Bu dal şu anda **yalnızca ilk salt-okunur plan önizleme altyapısını** içerir. Henüz yeni GUI paneli, üst görev kaydı, parent/child TaskGraph ilişkisi ve çalıştırma entegrasyonu yoktur. Bu özellikler tamamlanmadan Sprint 13 bitmiş sayılmaz.

## Plan şablonları

- **Yerel belge inceleme:** Academy belge kaydı ve dizinleme → Forge statik tarama → Academy rapor/doğrulama → terminal onaylı teslim.
- **Public GitHub inceleme:** Scout metadata izni → Scout sabit commit izni → Forge tarama → Scout rapor/doğrulama → terminal onaylı teslim.

`mas.tasks.directorate.preview(template, source)` yalnızca plan döndürür; kayıt oluşturmaz, ağ isteği yapmaz ve izin vermez. Yerel proje adları `submission.project_key`, public depo URL'leri `github_source.repository` doğrulamasından geçer.

## Yetki sınırları

Forge bu şablonlarda bağımsız ajan değildir. E-ticaret ve içerik departmanları katalogda planlanmış olarak görünür; gerçek yürütme yetkileri yoktur. Genel Müdürlük onay mekanizmasının yerine geçmez. Scout için üç ayrı terminal izni ve Sprint 12.1 teslim kurtarma akışı korunmalıdır.

## Tamamlanması gerekenler

1. Tkinter Genel Müdürlük sayfası ve plan önizleme etkileşimi.
2. Mevcut TaskGraph/ArtifactStore içinde güvenli üst görev kaydı ve alt görev bağlama.
3. Kullanıcının açık isteğiyle mevcut Academy/Scout terminal iş akışlarını başlatma.
4. Parent/child provenance ve gerçek durumların birleşik panoda gösterilmesi.
5. Headless GUI, güvenlik, Windows junction/symlink ve tüm platform CI testleri.

**Bu belge tamamlanmış ürün kullanım kılavuzu değildir.**
