# Değişiklik Günlüğü

## [4.0] — 2026-12-22

### Overture Maps ve Data Center (22.12 akşam)
- Overture Maps Places (sürüm 2026-12-16.0, 2.050.281 Türkiye kaydı) eklendi: güven ≥ 0,9, kapalı değil, işletme kategorisi,
  il sınırı içinde, mevcut kayıtla çakışmıyor süzgeçlerinden geçen **312.233** yeni işletme. OSM kayıtları korunur.
  36.252 kayıt OSM'de zaten vardı, 1.123 kayıt Overture içi kopyaydı (eklenmedi). Toplam **520.037** işletme, 81 il, 29 kategori.
- `pipeline/import_overture.py`, `pipeline/admin_areas.py` (idari sınır önbelleği), `job.status` canlı ilerleme sözleşmesi.
- Yineleme önceliği: elle doğrulanmış > OSM > Overture. Doğrulayıcılar `overture` kaynağını tanır.
- Eski 13 kayıttan Google puanı ve yorum sayısı kaldırıldı (saklama izni yok); kayıtlar ve Haritalar bağlantıları duruyor.
- Yönetim paneli "YOKLA DATA CENTER" olarak genişletildi (yalnız yerel).
- Arayüz: Türkiye geneli arama, il/ilçe/kategori filtresi, harita, detay + dayanaklı yorum analizi, "Proje Hakkında".
### Eklendi
- Türkiye geneli işletme keşfi: OpenStreetMap (Geofabrik Türkiye özeti, ODbL) akış halinde işlenir (`pipeline/extract_osm.py`); 81 il, 207.804 işletme, 29 kategori. İl/ilçe/mahalle idari sınır poligonlarından atanır.
- Yerel ana veritabanı (SQLite, `data_local/`, git dışı) ve il/ilçe bölümlü statik veri (`data/`, 1.068 dosya, 50,4 MB); biçim: `docs/DATA_CONTRACT.md`.
- Yineleme denetimi (`pipeline/dedupe.py`): kesin kopya işaretlenir, belirsiz eşleşme inceleme kuyruğuna alınır, zincir şubeleri birleşmez.
- Gerçek yorum adaptörü: Mangrove Reviews (CC BY 4.0) — 35 yorum 35 işletmeyle eşleşti (`pipeline/reviews_mangrove.py`).
- Yerel yapay zekâ analizi (Ollama + gemma3:4b): her tespit yorumdan birebir alıntıya dayanır, sayılar koddan gelir, yorumcu puanıyla çelişen tespit yayınlanmaz (`pipeline/analyze.py`).
- Orkestratör `pipeline/run.py` (keşif ve güncelleme hatları, değişmeyen dosyayı indirmez/yazmaz, panelden duraklatma).
- Yerel yönetim paneli `admin/` (yalnız 127.0.0.1).
- Ortak doğrulama kuralları `validation_rules.json` (Python `validate.py` = JavaScript `tests/validate.mjs`).
- Testler: `tests/test_pipeline.py`, `tests/test_admin.py`, `tests/perf_scale.py`.
### Değişti
- GitHub Actions: Google Places betiği yerine veri hattı çalışır; varsayılan izin salt okunur; zamanlanmış çalıştırma YAYINLAMAZ (yalnız elle, `publish` işaretliyse); veri toplanamazsa iş başarısız olur.
- `validate.py` yeni `data/` ağacını da doğrular (kimlik tekilliği, dizin sayıları, koordinat, URL, analiz dayanağı).
### Bilinen sınırlar
- OSM kayıtlarında puan/yorum sayısı yoktur (NULL). İzinli ücretsiz dış yorum kaynağı yalnız Mangrove'dur.
- `scraper.py` (Google Places) otomasyondan çıkarıldı: Google koşulları içerik saklamayı yasaklıyor ve faturalandırma hesabı istiyor.

## [Yayınlanmamış] — 2026-12-16 (18.12'de f9bfc81 ile yayınlandı)
- Kaynaksız yorum sayıları, yüzdeler, özet ve yedek değerler kaldırıldı; 13 kayıt yeniden doğrulanıp `reviews_database.json`a taşındı.
- `scraper.py` Places API'ye geçti; `validate.py` ve `tests/test_scraper.py` eklendi; cron haftalık.

## [Yayınlanmamış] — 2026-12-15 (18.12'de f9bfc81 ile yayınlandı)
### Düzeltildi
- Şehir seçince gerçek sonuçların gizlenmesi (YK-001), XSS (YK-002), Türkçe harf eşleşmesi (YK-003), 404 JSON istekleri (YK-004), öneri kutusunun sekmeleri engellemesi (YK-007), kopya kayıt (YK-008), yanıltıcı kapsam metni (YK-009), tek harfli aramalar (YK-011), taşma (YK-012), erişilebilirlik (YK-013), noopener/SRI/CSP (YK-016), favicon/og (YK-017), dokunma hedefleri (YK-018).
- `scraper.py` sahte yorum/analiz üretmiyor (YK-005); `cron.yml` yazma izni ve zaman aşımı (YK-006); `main.py` filtreleri (YK-015).
### Eklendi
- "Bunu mu demek istediniz?", tüm illerde arama önerisi, klavye gezintisi, kaynak/tarih notu, `export_json.py`, `reviews_database.json` (boş), `.gitignore`, `tests/`, `docs/`, `CLAUDE.md`.
### Performans
- Açılışta 26→6 istek, ~644→~211 KB; detay haritası gecikmeli yüklenir.

## 81e1652 — 2026-12-13
- Yokla yeni sürüm (v3.0).
