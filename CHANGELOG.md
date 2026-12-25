# Değişiklik Günlüğü

## [4.1 — Türkiye geneli yorum taraması] — 2026-12-25

### Yorum toplama
- Kaynak izin denetimi: 27 kaynak incelendi (`docs/YORUM_KAYNAKLARI.md`, `pipeline/review_sources.json`). Metni saklamaya ve
  yeniden yayınlamaya izin veren tek toplanabilir kaynak Mangrove Reviews (CC BY 4.0). Google Haritalar, Tripadvisor,
  Foursquare ve Yelp izinsiz; bu kaynaklara istek atılmaz.
- `pipeline/reviews.py`: kaynak adaptörlerini çalıştırır, özet üretir (`data_local/reviews/summary.json`).
- `pipeline/reviews_mangrove.py`: yalnız ilk sayfa değil, kaynağın tamamı sayfalanarak okunur (1.000'lik sayfalar, istekler arası
  1 sn, kesintide kaldığı sayfadan devam). Tarama durumu işletme başına saklanır (`review_scan`).
- Eşleştirme: (1) OSM kimliği birebir, (2) en çok 100 m + ad benzerliği ≥ 0,85. Web sitesi alan adıyla eşleştirme denendi,
  8/8 yanlış çıktığı için kaldırıldı. Farklı şubeler karışmaz (test edildi).
- Mükerrer yorum ve aynı metin engellenir; şikâyet edilen yorum gizlenir; düzenlenen yorumun eski sürümü gizlenir.
  Yaş, cinsiyet, ad-soyad gibi alanlar saklanmaz.
- Sonuç: 521.465 işletmenin 521.464'ü tarandı; kaynakta 29.944 yorum var, 35'i Türkiye'deki 35 işletmeyle eşleşti.

### Analiz
- Konu başlıkları işletme türüne göre (yeme-içme, konaklama, sağlık, perakende, bakım, araç, gezi, genel).
- Yeterlilik düzeyi: < 3 yorum "yetersiz" (oran hesaplanmaz), 3–9 "sınırlı", ≥ 10 "yeterli".
- Konu kümesi değişmedikçe aynı yorum yeniden analiz edilmez.

### Site, panel, denetim
- İşletme detayı: konu bazlı tablo (yorum adedi), yeterlilik düzeyi, yorum başına kaynak + lisans + toplanma tarihi.
- Yönetim paneli: Yorum Kontrol Merkezi (başlat, durdur, devam et, yeniden dene).
- `validate.py`: depolama sınırı (site 900 MB, dosya 50 MB) ve analiz tutarlılığı denetimi. `tests/test_reviews.py` (12 test).

## [4.0 — canlı yayın] — 2026-12-25

### Yayın ve otomasyon
- V4.0 GitHub Pages'te yayında. Yayın artık iş akışıyla yapılır (`.github/workflows/pages.yml`): yalnız `index.html`,
  `reviews_database.json` ve `data/` siteye gider; `admin/`, `pipeline/`, `tests/` yayınlanmaz.
- Günlük otomatik güncelleme (`gunluk.yml`, her gün 03:00 TSİ): bulut kipi (`pipeline.run --ci`, `pipeline/hydrate.py`)
  yayın verisinden veritabanı kurar, yalnız değişeni işler, doğrular, commit eder ve yayınlar. İlk gerçek çalıştırma başarılı.
- Yerel zamanlayıcı (`scripts/yokla_gunluk.sh`, launchd `com.yokla.guncelle`): yerel yapay zekâ analizi + yayın.
- Koruma: doğrulama kalırsa ya da işletme sayısı %2'den fazla düşerse `data/` geri alınır, tarihler değişmez.
### Güncelleme bilgisi
- `pipeline/status.py`: son başarılı işlem tarihleri ve geçmiş yalnız gerçek `runs` kayıtlarından üretilir
  (`manifest.updates`, `data/metadata/status.json`, `history.json`). Site ana sayfa, alt bilgi, Hakkında ve işletme
  detayında Türkiye saatiyle gösterir. Analiz dosyalarına `reviews_updated` ve `analyzed_at` eklendi.
- Alan doluluk oranları artık koda yazılmaz; `manifest.filled` üzerinden ölçülür.
### Kapsam denetimi
- `pipeline/coverage.py` (+ `docs/KAPSAM_DENETIMI.md`, `docs/KAPSAM_RESMI_ISTATISTIK.md`): OSM ve Overture'daki tüm Türkiye
  kayıtları veritabanıyla karşılaştırılır. Kaynak kapsamı ekleme öncesi %99,93 idi; hattın okumadığı OSM ilişki
  (çokgen) kayıtları ve eşlenmemiş işletme türleri (hamam, sanat merkezi, marina vb.) eklendi → kaynak kapsamı %100.
- Overture güven < 0,9 kayıtları (1.142.854) ölçülen teyit oranı düşük olduğu için ALINMADI.
- Türkiye'nin gerçek işletme kapsamı için güvenilir payda yoktur; yüzde verilmez (yalnız sektörel resmî sayılar raporlanır).
- Yayınlanan toplam: **521.465** işletme (OSM 209.263, Overture 312.189, elle doğrulanmış 13),
  81 il, 1.001 ilçe, 29 kategori; 35 gerçek yorum, 32 analiz edilen yorum.
### Yönetim paneli
- "YOKLA ADMIN PANEL" (yalnız 127.0.0.1; `YOKLA_ADMIN.command`): kontrol merkezi, veri yönetimi (Türkiye/il/ilçe
  güncelleme, yorum, analiz, mükerrer, yedek, işletme düzeltme, yayın), canlı işlem takibi, Türkiye Veri Kapsamı (harita).
- Yeni modüller: `pipeline/backup.py`, `pipeline/overrides.py` (elle düzeltmeler `data/metadata/overrides.json`).
### Düzeltildi
- Overture kayıtlarının detay özetinde yanlışlıkla "elle doğrulanmıştır" yazıyordu.
- İlçesi değişen/boşalan kayıtların eski ilçe dosyası artık kaldırılıyor (kopya kimlik oluşmaz).
- OSM veri tarihi artık çalıştırma günü değil, indirilen dosyanın kaynak tarihi.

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
