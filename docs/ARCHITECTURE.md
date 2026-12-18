# Mimari

```
Tarayıcı ── GitHub Pages (main /) ── index.html
                                      ├─ curatedDatabase (gömülü, 13 işletme)
                                      ├─ fetch ./reviews_database.json  → sanitizeBiz → birleştir (id tekil)
                                      └─ Google Haritalar embed/link (ad + açık adres)
GitHub Actions (cron) ── scraper.py ──> reviews_database.db ── export_json.py ──> reviews_database.json
```
- **Frontend:** tek dosya, Vanilla JS, Tailwind CDN (4.3.5, SRI), Plus Jakarta Sans. Durum değişkenleri: `currentCity`, `currentDistrict` (boş = tüm ilçeler), `currentCategory`, `customSearchResults`.
- **Güvenlik katmanı:** `esc()`, `sanitizeBiz()`, CSP meta, `rel=noopener`, olay yönlendirme (`data-biz`).
- **Arama:** `norm()` tr-TR harf katlama; tüm sözcükler ad+ilçe+il+kategoride geçmeli; eşleşme yoksa `similarBusinesses()` (Levenshtein, yalnızca doğrulanmış adlar).
- **AI:** Gemini (`google-generativeai`, model `genai.list_models()` ilk "flash"), yalnızca ilk 30 yorum prompt'a girer. Önbellek yoktur; her çalışmada aynı hedefler yeniden analiz edilir (15 hedef × 10 çalışma/gün).
- **API (`main.py`):** FastAPI, site kullanmıyor.
