# Proje Durumu — 2026-12-15

- Yerel: `main` = `origin/main` (81e1652). Değişiklikler commit edilmedi, push yapılmadı.
- Canlı: eski sürüm (v3.0). Düzeltmeler yalnızca yerelde.
- Testler: 109 tarayıcı testi (108 geçti, 1 bilinen veri sınırı) + 5 Python testi. Ayrıntı: `docs/TEST_RESULTS.md`.
- Hatalar: 19 kayıt; 14 düzeltildi (yerel), 5'i kısmen/onay/veri bekliyor — `docs/BUG_TRACKER.md`.

## Onay bekleyenler
1. `reviews_database.db` içindeki 15 sahte satırın silinmesi.
2. Commit + push (canlıya yayın) ve cron'un gerçek çalıştırılması.
3. Veri kaynağı kararı (Places API / elle doğrulama) ve Google Haritalar kullanım koşullarının incelenmesi.

## Çözülemeyenler (dış erişim/veri gerekir)
- Ham yorum metni ve doğrulama tarihi (veri yok).
- Place ID/koordinat (veri yok).
- GitHub Actions düzeltmesinin doğrulanması (push gerekir).
- `scraper.py`/`main.py` uçtan uca çalıştırma (Gemini anahtarı + Google erişimi).
