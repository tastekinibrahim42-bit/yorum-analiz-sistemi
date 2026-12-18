# YOKLA — Kullanıcı Deneyimi Denetimi (2026-12-15)

Yöntem: Gerçek Chromium üzerinde (Playwright) canlı site ve düzeltilmiş yerel sürüm; 375–1920 px. Kaynak koda bakmadan önce senaryolar çalıştırıldı, sonra kök neden incelendi. Chrome eklentisi bağlı olmadığı için Playwright kullanıldı. Her bulgunun numarası BUG_TRACKER.md'dedir.

## Kullanıcı senaryoları (canlı site — ÖNCE)
| Kullanıcı | Ne yaptı | Ne yaşadı |
|---|---|---|
| Aydın'da restoran arayan öğrenci | İl: Aydın → Restoran sekmesi | Açılan öneri kutusu sekmeyi kapattı, tıklama 30 sn takıldı (YK-007). Veri yalnızca 1 işletme (Makarbox). |
| İstanbul'da otel arayan turist | İl: İstanbul → Otel | Dürüst "Doğrulanmış Veri Bulunamadı" + canlı Google Haritalar. Güvenli, ama YOKLA'nın ek değeri yok. |
| Konya'da aile yemeği | İl: Konya | **"Selçuklu · 0 işletme"** — oysa 2 doğrulanmış işletme var (YK-001). Kullanıcı sitenin boş olduğunu sanır. |
| Yeni bir kafeyi araştıran | "Zerl Ekspertis" gibi yazım hatası | Sadece "bulunamadı"; yönlendirme yok (YK-014). |
| Olumsuz yorumları öğrenmek isteyen | Detay → şikayet bölümü | AI özeti ve "bahsetme" sayısı var; ham yorum yok, kaynak/tarih yok (YK-010). |
| Teknolojiyle arası iyi olmayan | "izmit" yazdı | Tanınmadı (YK-003); hata mesajı bunun neden olduğunu söylemedi. |
| Telefonda hızlı bakan | 375/390 px | Yatay taşma yok; hızlı şehir düğmeleri 34 px (küçük, YK-018). |

## Sorulara gözlemlere dayalı yanıtlar
- **İlk 5 saniye:** Başlık ve arama çubuğu net. Ancak "81 il ve 915 ilçedeki işletmelerin… yorumları" iddiası gerçek kapsamı (6 ilde 13 işletme) abartıyordu ve rozet "Canlı Veri" diyordu (YK-009; düzeltildi).
- **Bulma kolaylığı:** İl seçince sonuçlar gizleniyordu (YK-001). Düzeltme sonrası Kocaeli/Balıkesir/Konya/Yozgat/Aydın/Antalya doğru sayıda işletme gösteriyor.
- **Öneriler:** Yalnızca seçili ilde arıyor, eşleşme yokken eski liste kalıyordu; artık tüm illerde, klavye destekli.
- **Gerçek yorumlar:** Ulaşılamıyor — arayüz yalnızca özet gösteriyor (test #24, çözülemedi: veri yok).
- **Puan/yorum sayısı doğrulanabilir mi:** Hayır. Kayıtlarda kaynak bağlantısı, Place ID ve doğrulama tarihi yok. Artık arayüz "Son doğrulama tarihi: kayıtlı değil" diyor; gerçek tarih için kayıtların yeniden doğrulanması gerekir.
- **Harita:** Bağlantılar ad + açık adres kullanıyor (13/13 kayıtta adres var). Pin konumunu gözle doğrulamadım; yalnızca URL içeriğini test ettim. Place ID/koordinat yok, aynı isimli işletme karışma riski bu yüzden sürüyor.
- **Veri yokken ne yapacağım:** Başlık, açıklama ve Google Haritalar bağlantısı net. Eksik olan: benzer ad önerisi (eklendi).
- **Hız:** Açılışta 26 istek, 19'u gizli duran harita içindi (düzeltildi, bkz. IMPROVEMENT_LOG).
- **Tasarım:** Sade, soft gölgeli, Plus Jakarta Sans; emoji yığını ve sert çerçeve yok. Başarılı kısımlar korundu. Zayıf noktalar: detay sayfasındaki "İşletme İyileştirme ve Aksiyon Tavsiyeleri" bölümü işletme sahibine yönelik, bir müşteri için gürültü; 10 px yazılar.
- **Tekrar kullanır mıyım / Google Haritalar yerine?** Bugün hayır: 13 işletme ile kapsam çok dar ve yorumlar doğrulanamıyor. Fark yaratacak şey: yorumları konu bazında özetleyip "şikayetler" ve "öne çıkanlar" olarak sunmak — ama bu ancak gerçek, tarihli yorum verisiyle güvenilir olur.

## 100 üzerinden değerlendirme (kanıta dayalı yargı, ölçüm değildir)
Puanlar yukarıdaki testlere dayanan öznel değerlendirmemdir; kendi kıyaslama ölçütüm: "Gerçek kullanıcı bu adımı hatasız tamamlar mı?" + ilgili test sonuçları.

| Ölçüt | Önce | Sonra | Dayanak |
|---|---|---|---|
| İlk izlenim | 70 | 78 | Net başlık; abartılı kapsam iddiası düzeltildi |
| Tasarım kalitesi | 78 | 80 | Büyük değişiklik yapılmadı |
| Kullanım kolaylığı | 55 | 80 | Şehir seçimi artık veriyi gizlemiyor, öneri kutusu engellemiyor |
| Arama deneyimi | 45 | 82 | Türkçe harf, yazım önerisi, tüm illerde öneri; 7 arama testi önce başarısız |
| Veri doğruluğu | 60 | 66 | Kayıtlar değişmedi; doğrulanamıyor; sahte DB satırları hâlâ DB'de |
| Güvenilirlik | 50 | 70 | Dürüst rozet/metin, kaynak notu; tarih yok |
| Harita doğruluğu | 70 | 72 | Adres tabanlı; Place ID yok, pin gözle doğrulanmadı |
| Mobil uyumluluk | 75 | 82 | Taşma yok; hedefler büyütüldü |
| Performans | 60 | 80 | 26→6 istek, ~644→~211 KB |
| Erişilebilirlik | 40 | 72 | Etiketler, klavye, başlıklar; renk kontrastı ölçülmedi |
| Güvenlik | 40 | 78 | XSS, SRI, CSP, noopener; CSP header değil meta |
| Kullanıcı memnuniyeti | 55 | 72 | Senaryolar tamamlanıyor |
| Gerçek hayattaki fayda | 40 | 45 | Kapsam 13 işletme; asıl sınır veri |
