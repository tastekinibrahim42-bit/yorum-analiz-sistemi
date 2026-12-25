# YOKLA V4.0 — Otomatik güncelleme ve yayın

## Akış
| Nerede | Ne zaman | Ne yapar | Ne yapmaz |
|---|---|---|---|
| GitHub Actions `gunluk.yml` | Her gün 03:00 TSİ (00:00 UTC) + elle | Yayınlanmış `data/` ağacından çalışma veritabanı kurar (`pipeline.hydrate`), OpenStreetMap (Geofabrik) dosyasını okur, yalnız değişen kayıtları günceller, Mangrove'da yeni yorum olup olmadığına bakar, dışa aktarır, doğrular, değişiklik varsa commit eder ve siteyi yayınlar | Yerel yapay zekâ analizi (Ollama) yapmaz; analiz dosyalarına dokunmaz; Overture kayıtlarını yeniden indirmez (korur) |
| Yerel `scripts/yokla_gunluk.sh` (launchd `com.yokla.guncelle`) | Her gün 03:00 ve oturum açılışında; bilgisayar kapalıysa açıldığında. Son 20 saatte başarılı çalıştıysa atlar | `git pull`, tam hat (`discover update`), yeni yorumların yerel yapay zekâ analizi, doğrulama, commit + push | Hata olursa commit/push yapmaz |
| GitHub Actions `pages.yml` | `main`'e `index.html`/`data/` değişikliği gelince, ya da günlük iş çağırınca | `validate.py` geçerse yalnız `index.html`, `reviews_database.json`, `data/` dosyalarını GitHub Pages'e yükler | `admin/`, `pipeline/`, `tests/` yayınlanmaz |

Kurulum: `scripts/otomatik_guncelleme_kur.sh kur` · durum: `… durum` · kaldırma: `… kaldir`.

## Güvenlik kuralları (kodda)
- Aynı yorum yeniden analiz edilmez: `review_analysis` anahtarı `(text_hash, model)`.
- Yalnız değişen kayıt yazılır: OSM satırı `row_hash` ile karşılaştırılır; dışa aktarma içeriği aynı olan dosyaya dokunmaz.
- Koruma (`pipeline/run.py`): `validate.py` kalırsa, işletme sayısı bir çalıştırmada %2'den fazla düşerse ya da il sayısı 81'in altına inerse `data/` son yayınlanan hâline döndürülür, commit yapılmaz.
- Güncelleme tarihleri elle yazılmaz: `pipeline/status.py`, `runs` tablosundaki gerçek çalıştırmalardan `data/metadata/status.json` ve `history.json` üretir; `manifest.json → updates` alanı buradan gelir. Başarısız çalıştırma yalnız `last_attempt` ve geçmişe yazılır, `last_success` değişmez.
- Gizli anahtar yoktur: hat yalnız açık kaynaklara anonim erişir; depoya anahtar girmez.

## Güncelleme geçmişi
`data/metadata/history.json` (en yeni başta, en çok 300 kayıt): `{at, kind, ok, processed, new, updated, failed, error}`.
Yönetim panelinde "İşlem Geçmişi" bölümünde görünür.
