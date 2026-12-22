# YOKLA — Gitmeden Önce Mekanı Yokla

Bir işletmeye gitmeden önce doğrulanmış Google Haritalar yorum analizini ve gerçek konumunu gösteren statik web uygulaması (GitHub Pages).
81 il / 915 ilçe filtresi vardır; **doğrulanmış analiz şu an 6 ilde 13 işletme için** mevcuttur. Veri yoksa uydurma yapılmaz: "Doğrulanmış Veri Bulunamadı" ve canlı Google Haritalar gösterilir.

## Çalıştırma
```
python3 -m http.server 18765 --bind 127.0.0.1   # sonra http://127.0.0.1:18765/
```
Derleme yoktur; `index.html` Tailwind'i CDN'den (sürüm sabit + SRI) kullanır.

## Dosyalar
| Dosya | Görev |
|---|---|
| `index.html` | Tüm arayüz; işletme verisini `reviews_database.json`'dan okur |
| `reviews_database.json` | Tek veri kaynağı (13 doğrulanmış işletme); `validate.py` ile doğrulanır |
| `scraper.py` | Google Places API ile adres/puan/yorum sayısı çeker → `reviews_database.json` |
| `.github/workflows/cron.yml` | Haftalık çalıştırma + `validate.py` |
| `tests/` | Playwright denetimi + Python testleri |
| `docs/` | Mimari, veri hattı, hata kaydı, test sonuçları, yol haritası |

## Gizli anahtarlar
`GEMINI_API_KEY` yalnızca ortam değişkeni / GitHub Secret olarak okunur. Koda veya commit'e yazma.

## Test
```
python3 -m unittest tests.test_pipeline
cd tests && node audit.mjs http://127.0.0.1:18765/index.html ../docs/screenshots/after sonuc.json
```

## Veri kaynakları ve lisans (v4.0)
- İşletme verileri: © OpenStreetMap katkıcıları — [ODbL 1.0](https://www.openstreetmap.org/copyright). `data/` klasörü OSM'den türetilmiş veritabanıdır ve ODbL ile sunulur.
- Yorumlar: [Mangrove Reviews](https://mangrove.reviews) — CC BY 4.0; her yorum kaynağına bağlantıyla gösterilir.
- Yorum analizi bilgisayarda yerel açık model ile yapılır; yalnız gerçekten erişilmiş yorumlara dayanır ve örneklem büyüklüğü gösterilir.
- Veri hattı: `pip install -r pipeline/requirements.txt` → `python -m pipeline.run discover update`.
