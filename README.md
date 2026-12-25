# YOKLA — Gitmeden Önce Mekanı Yokla (V4.0)

Türkiye genelindeki işletmeleri açık veriden derleyen, il / ilçe / kategori bazında aranabilen ve yalnız gerçek
müşteri yorumlarına dayanan yapay zekâ analizi gösteren web uygulaması.

**Canlı site:** https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/ · **Proje Hakkında:** [`#/hakkinda`](https://tastekinibrahim42-bit.github.io/yorum-analiz-sistemi/#/hakkinda)

## Kapsam (25.12.2026 itibarıyla; güncel değerler sitede canlı okunur)
| Gösterge | Değer |
|---|---|
| Yayınlanan işletme | 521.465 |
| İl / ilçe / kategori | 81 / 1.001 / 29 |
| Kaynak dağılımı | OpenStreetMap 209.263 · Overture Maps 312.189 · elle doğrulanmış 13 |
| Gerçek yorum / analiz edilen | 35 / 32 (Mangrove Reviews) |

Kapsam, kullanılan açık kaynakların kapsamı kadardır. Türkiye'deki tüm işletmeler için güvenilir bir resmî payda
bulunmadığından "gerçek kapsam yüzdesi" verilmez; ayrıntı: [`docs/KAPSAM_DENETIMI.md`](docs/KAPSAM_DENETIMI.md),
[`docs/KAPSAM_RESMI_ISTATISTIK.md`](docs/KAPSAM_RESMI_ISTATISTIK.md).

## İlkeler
- **Sahte veri yok:** puan, yorum, adres ya da analiz uydurulmaz. Yorumu olmayan işletmede analiz gösterilmez.
- **Dayanaklı analiz:** yerel açık modelin (Ollama, Gemma 3 4B) çıkardığı her tespit yorumdaki birebir alıntıya bağlanır;
  oranlar kodla hesaplanır.
- **Gerçek tarihler:** sitedeki güncelleme tarihleri yalnız başarıyla tamamlanan işlemlerden üretilir.
- **0 TL:** ücretli API, sunucu ya da anahtar kullanılmaz; depoda gizli anahtar yoktur.

## Mimari
```
OpenStreetMap (Geofabrik) ─┐
Overture Maps Places ──────┼─> pipeline/ ─> SQLite (yerel) ─> data/ (il/ilçe bölümlü JSON) ─> GitHub Pages (index.html)
Mangrove Reviews ──────────┘        └─ yerel yapay zekâ analizi (Ollama)
```
- Tarayıcı tüm Türkiye verisini indirmez: açılışta yalnız özet + il dizini, il seçilince o ilin arama dizini,
  ayrıntı gerektiğinde ilgili ilçe dosyası yüklenir.
- `admin/` yerel yönetim panelidir (yalnız `127.0.0.1`); herkese açık siteye kopyalanmaz.

## Dosyalar
| Yol | Görev |
|---|---|
| `index.html` | Kullanıcı sitesi (tek dosya) |
| `data/` | Yayınlanan veri; biçim: [`docs/DATA_CONTRACT.md`](docs/DATA_CONTRACT.md) |
| `pipeline/` | Veri hattı: keşif, Overture, yineleme denetimi, yorumlar, analiz, kapsam denetimi, dışa aktarma |
| `admin/`, `YOKLA_ADMIN.command` | YOKLA ADMIN PANEL (yerel) ve tek tıkla başlatıcı |
| `.github/workflows/` | `gunluk.yml` (her gün 03:00 TSİ güncelleme), `pages.yml` (yayın) |
| `scripts/` | Yerel günlük güncelleme ve zamanlayıcı kurulumu |
| `tests/` | Birim, panel ve tarayıcı testleri |
| `docs/` | Mimari, otomasyon, kapsam denetimi, veri sözleşmesi, hata kaydı |

## Çalıştırma
```bash
python3 -m venv .venv && .venv/bin/pip install -r pipeline/requirements.txt
.venv/bin/python -m pipeline.run discover update        # veri hattı
python3 -m http.server 18765 --bind 127.0.0.1           # site: http://127.0.0.1:18765/
open YOKLA_ADMIN.command                                 # yönetim paneli (macOS)
```

## Test
```bash
.venv/bin/python -m unittest tests.test_status tests.test_pipeline tests.test_scraper tests.test_coverage tests.test_reviews tests.test_admin
node tests/validate.mjs && .venv/bin/python validate.py
cd tests && node frontend_v4.mjs <URL> && node update_info.mjs <URL>
```

## Veri kaynakları ve lisans
- İşletme verileri: © OpenStreetMap katkıcıları — [ODbL 1.0](https://www.openstreetmap.org/copyright);
  © Overture Maps Foundation — [atıf ve lisanslar](https://docs.overturemaps.org/attribution/). `data/` klasörü ODbL ile sunulur.
- Yorumlar: [Mangrove Reviews](https://mangrove.reviews) — CC BY 4.0; her yorum kaynağına bağlantıyla gösterilir.
- Google, Yelp, Tripadvisor ve Foursquare yorum/puanları kullanım koşulları gereği toplanmaz ve saklanmaz. 27 kaynağın izin denetimi: [`docs/YORUM_KAYNAKLARI.md`](docs/YORUM_KAYNAKLARI.md).
- Yorum taraması (V4.1): bütün işletmeler Mangrove'da tarandı; kaynaktaki yorumların tamamı sayfalanarak okundu. Türkiye'de eşleşen yorum sayısı çok düşüktür; sayılar sitede canlı gösterilir.
