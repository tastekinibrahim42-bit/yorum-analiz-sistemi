# YOKLA — Hata Kayıt Defteri

Kaynak: `tests/audit.mjs` (Playwright, canlı site, 2026-12-15) + kaynak kod incelemesi.
Öncelik: P0 sistemi durdurur · P1 temel deneyimi bozar · P2 işlev/kullanım · P3 görsel/küçük.
"Önce" ekran görüntüleri: `docs/screenshots/before/`, "sonra": `docs/screenshots/after/`. Durum: 2026-12-15 itibarıyla. "Düzeltildi (yerel)" = yerelde yeniden test edildi (bkz. TEST_RESULTS.md), henüz GitHub'a gönderilmedi.

| No | Öncelik | Başlık | Durum |
|----|---------|--------|-------|
| YK-001 | P1 | Şehir değişince ilk ilçe otomatik seçilip gerçek sonuçlar gizleniyor | Düzeltildi (yerel) — 6/6 şehir testi geçti |
| YK-002 | P1 | Arama metni ve dış JSON alanları `innerHTML`'e kaçışsız yazılıyor (XSS) | Düzeltildi (yerel) — 4 XSS yükü + JSON XSS testi geçti |
| YK-003 | P1 | Türkçe büyük/küçük harf: "izmit", "İZMİT" ilçe olarak tanınmıyor | Düzeltildi (yerel) — "izmit", "İZMİT" tanınıyor |
| YK-004 | P1 | `reviews_database.json` yok: her açılışta 3 adet 404, "senkron" hiç çalışmıyor | Düzeltildi (yerel); canlıda 404 push sonrası kalkar |
| YK-005 | P1 | `scraper.py` yorum bulamazsa sahte yorum ve şablon puan (4.4) üretiyor; DB'deki 15 satırın tamamı sahte | Kod düzeltildi; DB'deki 15 sahte satır SİLİNMEDİ — onay bekliyor |
| YK-006 | P1 | Cron her çalışmada `403` ile düşüyor (yazma izni yok), 2,5 saat sürüyor | Workflow düzeltildi (yerel); Actions'ta doğrulanamadı — push gerekir |
| YK-007 | P2 | Öneri kutusu sekmelerin tıklamasını engelliyor; eşleşme yokken eski liste kalıyor | Düzeltildi (yerel) — sekme tıklaması engellenmiyor, Escape/ok tuşları çalışıyor |
| YK-008 | P2 | Aynı `id` dış veriden gelirse tekilleştirilmiyor (kopya kart) | Düzeltildi (yerel) |
| YK-009 | P2 | Yanıltıcı ifadeler: "81 il / 915 ilçedeki işletmelerin… yorumları", "Doğrulanmış Canlı Veri" | Düzeltildi (yerel) — metin ve rozet gerçek kapsamı söylüyor |
| YK-010 | P2 | Puan/yorum sayısı için kaynak ve doğrulama tarihi yok | Kısmen — kaynak notu eklendi; tarih uydurulmadı ("kayıtlı değil"). Veri sahibi gerekli |
| YK-011 | P2 | Tek harf ("a") ve alt metin eşleşmesi tüm 13 işletmeyi döndürüyor | Düzeltildi (yerel) — min. 2 karakter, ad/ilçe/il/kategori eşleşmesi |
| YK-012 | P2 | Uzun (500 karakter) girdi başlıkta yatay taşma yapıyor | Düzeltildi (yerel) |
| YK-013 | P2 | Erişilebilirlik: 3 etiketsiz alan, 1 adsız buton, 2 başlıksız iframe, öneri listesinde klavye yok | Düzeltildi (yerel) — etiketler, iframe başlıkları, ok tuşu/Escape |
| YK-014 | P2 | Yanlış yazımda "bunu mu demek istediniz" yok | Düzeltildi (yerel) — yalnızca doğrulanmış adlardan öneri |
| YK-015 | P2 | `main.py` `city`/`sector` parametrelerini yok sayıp son satırı döndürüyor; site bunu kullanmıyor | Kod düzeltildi (yalnızca derleme doğrulandı; çalıştırılmadı) |
| YK-016 | P3 | `target=_blank` bağlantılarda `rel=noopener` yok; CDN betiği sürüm/SRI kilitsiz; CSP yok | Düzeltildi (yerel) — rel=noopener, Tailwind 4.3.5 + SRI, CSP meta. Not: GitHub Pages HTTP başlığı eklemeye izin vermez, CSP meta ile sınırlı |
| YK-017 | P3 | og:title ve favicon yok | Düzeltildi (yerel) |
| YK-018 | P3 | 375/390 px: 9 dokunma hedefi < 36 px, en küçük yazı 10 px | Kısmen — dokunma hedefleri ≥36 px yapıldı; 10 px etiket yazıları duruyor |
| YK-019 | P3 | İlçe kutusuna şehre ait olmayan ilçe yazılınca sessizce yok sayılıyor | Düzeltildi (yerel) — Enter ile aria-invalid + uyarı |

## Ayrıntılar

### YK-001 — Şehir değişince gerçek sonuçlar gizleniyor (P1)
- **Senaryo:** Konya ailesi için yemek arıyor, açılır listeden "Konya" seçiyor.
- **Adımlar:** `#mainCitySelect` → Konya.
- **Beklenen:** Konya'daki 2 doğrulanmış işletme (Meram, Karatay).
- **Gerçekleşen:** "Konya — Selçuklu İşletmeleri · 0 İşletme" ve boş durum. Ölçüm: Kocaeli 0/1, Balıkesir 0/1, Konya 0/2, Yozgat 1/5.
- **Kaynak:** `index.html` şehir `change` işleyicisi ve `.quick-city` işleyicisi (`currentDistrict = dists[0] || "Merkez"`).
- **Kök neden:** İlçe listesinin alfabetik ilk elemanı filtre olarak atanıyor; veri setindeki ilçelerle ilgisi yok.
- **Çözüm:** Şehir değişince ilçe filtresi boş (tüm ilçeler) olsun.
- **Ekran görüntüsü:** `before/02_istanbul_otel_bos_durum.png` (benzer boş durum), ölçüm çıktısı `tests/results_before.json` #16.

### YK-002 — XSS (P1)
- **Adımlar:** Arama kutusuna `<img src=x onerror="window.__x1=1">` yaz, ara.
- **Gerçekleşen:** Yük çalıştı (`window.__x1 === 1`). Boş durum şablonunda `${searchVal}` kaçışsız.
- **Ek risk:** `b.name`, `b.address`, `b.district`, `likes[].title` vb. `innerHTML` şablonlarında kaçışsız; `reviews_database.json` ele geçirilirse kalıcı XSS. `onclick="selectBusiness('${b.id}')"` içinde `id` de kaçışsız.
- **Çözüm:** `escapeHTML()` ile tüm dinamik alanlar; `onclick` yerine `data-id` + olay yönlendirme; dış veri şema doğrulaması.

### YK-003 — Türkçe harf katlama (P1)
- **Adımlar:** Arama: `izmit` veya `İZMİT`.
- **Gerçekleşen:** "Doğrulanmış Veri Bulunamadı", harita sorgusunda yanlış ilçe (Selçuklu).
- **Kök neden:** `toLowerCase()` Türkçe `İ→i̇` ve `I→i` hatalı; ilçe karşılaştırması bozuluyor.
- **Çözüm:** `toLocaleLowerCase('tr-TR')` + aksan/ı-i normalizasyonu tek yardımcı fonksiyonda.

### YK-004 — JSON bağlantısı yok (P1)
- **Gerçekleşen:** `./reviews_database.json`, `./data.json`, raw.githubusercontent → 3×404 her açılışta. Repoda `.json` yok.
- **Çözüm:** Tek uç nokta, 404'te sessiz, şema doğrulama; rozet yalnızca geçerli kayıt birleştiyse değişsin. JSON üretimini pipeline'a ekle (YK-005/006).

### YK-005 — Sahte veri üretimi (P1, kural 5.1 ihlali)
- **Kaynak:** `scraper.py` — yorum yoksa 3 sabit cümle; Gemini hatasında sabit `avg_rating: 4.4`, `count: 25`.
- **Kanıt:** DB'de 15 satırın hepsi `total_reviews_analyzed=3`, `avg_rating=4.4`.
- **Çözüm:** Yedekleri kaldır, yorum yoksa kayıt yazma; sahte satırlar silinecek (silme onayı gerekir).

### YK-006 — Cron 403 (P1)
- **Kanıt:** Çalışma 49485874584: "Veritabanını Kaydet ve Pushla" → `403`, `exit code 128`. Son 3 çalışma başarısız, her biri ~2,5 saat.
- **Çözüm:** `permissions: contents: write`, `timeout-minutes`, `.json` dosyasını da commit et.
- **Not:** Workflow değişikliği push gerektirir → onay bekliyor.

### YK-007 — Öneri kutusu (P2)
- **Gerçekleşen:** `.cat-tab[data-cat="restoran"]` tıklaması 30 sn zaman aşımı: öneri kutusu tıklamayı yakalıyor. `input` işleyicisi eşleşme yokken kutuyu güncellemiyor (eski öneriler kalıyor, "ıspanak" yazınca Cezve Cafe).
- **Çözüm:** Eşleşme yoksa kutuyu gizle, şehir/ilçe değişince ve sekme tıklanınca kapat, Escape ile kapat.

### YK-008 — Kopya kayıt (P2)
- **Gerçekleşen:** Aynı `id` iki kez gelince Kocaeli 2 kayıt.
- **Çözüm:** `id` ile tekilleştir; çakışmada yerel doğrulanmış kayıt kazanır.

### YK-009 — Yanıltıcı ifade (P2)
- Hero: "81 il ve 915 ilçedeki işletmelerin Google Haritalar doğrulanmış yorumlarını… analiz edin" — veri seti 6 ilde 13 işletme (Kocaeli, Balıkesir, Yozgat, Aydın, Antalya, Konya). Rozet "Doğrulanmış Canlı Veri" — canlı veri yok.
- **Çözüm:** Hero metni "81 il / 915 ilçede arayın; doğrulanmış analiz şu an N işletme için", rozet "Doğrulanmış veri seti · N işletme".

### YK-010 — Kaynak/tarih yok (P2, veri sahibi gerekli)
- 13 kayıtta kaynak, doğrulama tarihi, Place ID yok. Tarih uydurulamaz; ancak arayüzde "Kaynak: Google Haritalar, doğrulama tarihi kayıtlı değil" şeklinde dürüstçe belirtilebilir. Gerçek tarih için kayıtların yeniden doğrulanması gerekir.

### YK-011…019
Ayrıntı `tests/results_before.json` içinde test numaralarıyla izlenebilir; düzeltme notları `docs/IMPROVEMENT_LOG.md` dosyasında.
