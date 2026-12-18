# Değişiklik Günlüğü

## [Yayınlanmamış] — 2026-12-16 (yerel, push edilmedi)
- Kaynaksız yorum sayıları, yüzdeler, özet ve yedek değerler kaldırıldı; 13 kayıt yeniden doğrulanıp `reviews_database.json`a taşındı.
- `scraper.py` Places API'ye geçti; `validate.py` ve `tests/test_scraper.py` eklendi; cron haftalık.

## [Yayınlanmamış] — 2026-12-15 (yerel, push edilmedi)
### Düzeltildi
- Şehir seçince gerçek sonuçların gizlenmesi (YK-001), XSS (YK-002), Türkçe harf eşleşmesi (YK-003), 404 JSON istekleri (YK-004), öneri kutusunun sekmeleri engellemesi (YK-007), kopya kayıt (YK-008), yanıltıcı kapsam metni (YK-009), tek harfli aramalar (YK-011), taşma (YK-012), erişilebilirlik (YK-013), noopener/SRI/CSP (YK-016), favicon/og (YK-017), dokunma hedefleri (YK-018).
- `scraper.py` sahte yorum/analiz üretmiyor (YK-005); `cron.yml` yazma izni ve zaman aşımı (YK-006); `main.py` filtreleri (YK-015).
### Eklendi
- "Bunu mu demek istediniz?", tüm illerde arama önerisi, klavye gezintisi, kaynak/tarih notu, `export_json.py`, `reviews_database.json` (boş), `.gitignore`, `tests/`, `docs/`, `CLAUDE.md`.
### Performans
- Açılışta 26→6 istek, ~644→~211 KB; detay haritası gecikmeli yüklenir.

## 81e1652 — 2026-12-13
- Yokla yeni sürüm (v3.0).
