# Veri Hattı

| Aşama | Durum (2026-12-15) |
|---|---|
| Kaynak → `scraper.py` | Playwright ile Google Haritalar arama sayfası; seçiciler (`span.wiI7pd`, `div[role=feed]`) kırılgan, çalıştırılıp doğrulanmadı. Google Haritalar kullanım koşulları incelenmedi. |
| Analiz | Gemini; prompt artık örnek sayı içermiyor, uydurma yasak. Hata/yorumsuzluk → kayıt yok. |
| `reviews_database.db` | 15 satır — **hepsi eski şablon/sahte veri** (3 yorum, 4.4 puan). Silme onay bekliyor. |
| `export_json.py` | Yeni. Zorunlu alanları olmayan kaydı atar → şu an `{}`. |
| `reviews_database.json` | `{}` (bilinçli boş). |
| GitHub Actions | Önceki 3 çalışma `403` ile düştü (yazma izni yok). Düzeltildi, doğrulanmadı. |
| Frontend | `./reviews_database.json` okunur; geçersiz kayıt atılır; rozet yalnızca kayıt eklenirse değişir. |

## Frontend'in beklediği şema
`{ "<İl>": [ {id, name, district, address, rating(0-5), reviews(≥1), category, categoryName, highlight, likes[{title,count,desc}], complaints[…], actions[{issue,cause,steps[],kpi}], sentiment{positive,neutral,negative}, verifiedAt} ] }`

## Temel boşluk
`scraper.py` il+sektör bazlı özet üretir; işletme adı, açık adres, puan, yorum sayısı üretmez. Bu yüzden hat, siteye kayıt AKTARAMAZ. Çözüm için bir işletme kaynağı gerekir (örn. Google Places API — anahtar/ücret ve kullanım koşulları nedeniyle sahibinin kararı).
